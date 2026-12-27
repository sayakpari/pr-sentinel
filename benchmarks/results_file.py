"""What a saved run looks like, and how it becomes a report."""

import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from app.ai.pricing import PRICES, price_on
from app.diff.build import build_diff
from app.review.schemas import Finding, FindingCandidate, ValidationStatus
from benchmarks.metrics import Metrics, ScoredFinding, calculate, is_near_bug, score_case
from benchmarks.models import Case

SEMGREP = "semgrep"
CHECK_MARKS = {"reviewer_verified", "ai_checked"}  # they say who checked, not what the case is
CASES_FOLDER = Path(__file__).resolve().parent / "cases"


class CaseRun(BaseModel):
    """Everything one configuration said about one case."""

    case_id: str
    status: str
    errors: list[str] = []
    candidates: list[FindingCandidate] = []  # the raw AI answer, before any check
    findings: list[Finding] = []  # after our checks
    ai_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    seconds: float = 0.0  # real time, with every wait for a rate limit
    ai_seconds: float = 0.0  # the time of the AI calls only, added up
    cost_usd: float | None = 0.0  # at paid prices, also on a free tier


class StoppedAttempt(CaseRun):
    """A review that did not finish because the AI was not available. It is not a result, but its
    tokens count in the total cost."""

    configuration: str
    is_outage: bool  # True for a busy AI. False for a used up daily limit or a refused key.


class Run(BaseModel):
    created_at: datetime
    dataset_version: str
    split: str
    provider: str
    model: str
    line_tolerance: int
    configurations: dict[str, str]  # name -> prompt versions
    runs: dict[str, list[CaseRun]]  # name -> one entry per case
    settings_hash: str = ""  # changes if a prompt text or the answer format changes
    stopped: list[StoppedAttempt] = []


def load_cases(split: str = "all") -> list[Case]:
    cases = [
        Case.model_validate_json(path.read_text(encoding="utf-8"))
        for path in sorted(CASES_FOLDER.glob("*.json"))
    ]
    return [case for case in cases if split in ("all", case.split)]


def dataset_version(cases: list[Case]) -> str:
    """A fingerprint of the case content. It changes if any case changes."""
    content = "".join(case.model_dump_json(exclude=CHECK_MARKS) for case in cases)
    return hashlib.sha256(content.encode()).hexdigest()[:12]


def count_checks(cases: list[Case]) -> tuple[int, int, int]:
    """Decided by the author, checked only by AI, and not final. No case counts twice."""
    author = sum(case.reviewer_verified for case in cases)
    ai_only = sum(case.ai_checked and not case.reviewer_verified for case in cases)
    return author, ai_only, len(cases) - author - ai_only


def finding_key(case: Case, item: FindingCandidate) -> str:
    """The same finding has the same key with and without the validator, so you decide once."""
    content = "\0".join([case.case_id, item.file_path, item.title, item.evidence])
    return f"{case.case_id}#{hashlib.sha256(content.encode()).hexdigest()[:10]}"


def variants(configuration: str, run: CaseRun, case: Case) -> dict[str, list[ScoredFinding]]:
    """Score the same AI answers twice: as they came, and after our validator."""
    diff, _ = build_diff(case.as_pull_request())

    def scored(item: FindingCandidate, on_changed_line: bool) -> ScoredFinding:
        return ScoredFinding(
            key=finding_key(case, item),
            file_path=item.file_path,
            start_line=item.start_line,
            end_line=max(item.start_line, item.end_line),
            is_on_changed_line=on_changed_line,
        )

    raw = [
        scored(
            item,
            any(
                diff.is_changed_line(item.file_path, line)
                for line in range(item.start_line, min(item.end_line, item.start_line + 500) + 1)
            ),
        )
        for item in run.candidates
    ]
    checked = [
        scored(item, item.is_on_changed_line)
        for item in run.findings
        if item.validation_status is ValidationStatus.ACCEPTED
    ]
    if configuration == SEMGREP:
        return {"Semgrep, changed lines only": checked}
    return {f"{configuration}, no validator": raw, f"{configuration}, with validator": checked}


def score_run(
    run: Run,
    cases: list[Case],
    decisions: dict[str, bool | None],
    *,
    accept_undecided: bool = False,
) -> dict[str, Metrics]:
    by_id = {case.case_id: case for case in cases}
    scores: dict[str, list[Any]] = {}
    for configuration, case_runs in run.runs.items():
        for case_run in case_runs:
            case = by_id[case_run.case_id]
            for name, findings in variants(configuration, case_run, case).items():
                scores.setdefault(name, []).append(
                    score_case(
                        case,
                        findings,
                        decisions,
                        failed=case_run.status == "failed",
                        accept_undecided=accept_undecided,
                    )
                )
    return {name: calculate(case_scores) for name, case_scores in scores.items()}


def decisions_template(run: Run, cases: list[Case]) -> dict[str, dict[str, Any]]:
    """List every finding near a known bug, for a person to decide."""
    by_id = {case.case_id: case for case in cases}
    template: dict[str, dict[str, Any]] = {}
    for configuration, case_runs in run.runs.items():
        for case_run in case_runs:
            case = by_id[case_run.case_id]
            near = {
                finding.key
                for findings in variants(configuration, case_run, case).values()
                for finding in findings
                if is_near_bug(finding, case)
            }
            for item in [*case_run.candidates, *case_run.findings]:
                key = finding_key(case, item)
                if key in near:
                    template[key] = {
                        "same_problem": None,
                        "known_bug": case.description,
                        "finding": f"{item.title} | {item.explanation}",
                    }
    return template


def read_decisions(path: Path) -> dict[str, bool | None]:
    if not path.exists():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    return {key: value["same_problem"] for key, value in data.items()}


def percent(worst: float | None, best: float | None) -> str:
    """One number, or a range while some matches are not decided."""
    texts = ["n/a" if value is None else f"{value:.0%}" for value in (worst, best)]
    return texts[0] if texts[0] == texts[1] else f"{texts[0]} to {texts[1]}"


def cost_lines(run: Run) -> list[str]:
    """Total tokens and cost of the whole run, including reviews that had to be repeated."""
    day = run.created_at.date()
    price = price_on(run.model, day)
    if run.provider in ("fake", SEMGREP) or price is None:
        return []
    everything = [*(item for items in run.runs.values() for item in items), *run.stopped]
    costs = [item.cost_usd for item in everything]
    known = sum(cost for cost in costs if cost is not None)
    total = f"{known:.4f} US dollars"
    if None in costs:
        total = f"unknown, at least {total}, because the AI did not report all tokens"
    lines = [
        "",
        f"- Whole run: {sum(item.input_tokens for item in everything)} input and "
        f"{sum(item.output_tokens for item in everything)} output tokens (output includes "
        "thinking)",
        f"- Cost at paid prices: {total}",
        f"- Prices of {day}: {price.input:.2f} for input and {price.output:.2f} for output, in US "
        "dollars per million tokens. On a free tier you are not charged, but this is what the same "
        "run would cost.",
    ]
    lines += [
        f"- From {first_day} the price is {later.input:.2f} and {later.output:.2f}."
        for first_day, later in PRICES[run.model]
        if first_day > day
    ]
    if run.stopped:
        lines.append(
            f"- {len(run.stopped)} reviews were stopped and repeated. Their tokens are in the "
            "whole run, but not in the cost per review."
        )
    return lines


def write_report(run: Run, cases: list[Case], decisions: dict[str, bool | None]) -> str:
    worst = score_run(run, cases, decisions, accept_undecided=False)
    best = score_run(run, cases, decisions, accept_undecided=True)
    used = [case for case in cases if case.split == run.split or run.split == "all"]
    author, ai_only, not_final = count_checks(used)
    undecided = max((item.undecided_matches for item in worst.values()), default=0)
    lines = [f"# Benchmark run {run.created_at:%Y-%m-%d %H:%M} UTC", ""]
    if run.provider == "fake":
        lines += ["**NOT A RESULT: this run used the fake AI provider.**", ""]
    if any(len(case_runs) < len(used) for case_runs in run.runs.values()):
        lines += ["**UNFINISHED: some cases are missing, so do not use these numbers.**", ""]
    if not_final or undecided:
        lines += [
            f"**PROVISIONAL.** {not_final} of {len(used)} cases are not final, and up to "
            f"{undecided} matches are not decided yet. A range such as `0% to 89%` goes from "
            "refusing all of them to accepting all of them.",
            "",
        ]
    lines += [
        f"- Dataset `{run.dataset_version}`, split `{run.split}`, {len(used)} cases",
        f"- Who checked the cases: **{author} decided by the author, {ai_only} checked only "
        f"by AI**, {not_final} not final",
        f"- Provider `{run.provider}`, model `{run.model}`",
        *(f"- `{name}` uses prompts `{prompts}`" for name, prompts in run.configurations.items()),
        f"- Match rule: same file, at most {run.line_tolerance} lines away, and a person agrees "
        "that it is the same problem",
        "",
        "| Configuration | Precision | Recall | F1 | Exact location | On changed line "
        "| Clean PRs with false alarm | Decided TP / FN / FP | Failed |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for name, item in worst.items():
        top = best[name]
        lines.append(
            f"| {name} | {percent(item.precision, top.precision)} "
            f"| {percent(item.recall, top.recall)} | {percent(item.f1, top.f1)} "
            f"| {percent(item.location_accuracy, top.location_accuracy)} "
            f"| {percent(item.changed_line_rate, top.changed_line_rate)} "
            f"| {item.clean_cases_with_false_alarm} of {item.clean_cases} "
            f"| {item.true_positives} / {item.false_negatives} / {item.false_positives} "
            f"| {item.failed_cases} |"
        )
    lines += ["", "| Configuration | AI calls | Seconds per review | AI seconds per review "]
    lines[-1] += "| Cost per review (USD, paid prices) |"
    lines += ["|---|---|---|---|---|"]
    for name, case_runs in run.runs.items():
        count = len(case_runs) or 1
        costs = [item.cost_usd for item in case_runs]
        known = [cost for cost in costs if cost is not None]
        cost = f"{sum(known) / count:.5f}" if len(known) == len(costs) else "unknown"
        seconds = sum(item.seconds for item in case_runs) / count
        ai_seconds = sum(item.ai_seconds for item in case_runs) / count
        lines.append(
            f"| {name} | {sum(item.ai_calls for item in case_runs)} | {seconds:.1f} "
            f"| {ai_seconds:.1f} | {cost} |"
        )
    lines += [
        "",
        "`Seconds` includes waiting for rate limits. `AI seconds` adds up the AI calls only.",
        *cost_lines(run),
        "",
        "## Limits",
        "",
        f"- An AI compared each case with its original commit. The author decided on {author} of "
        f"{len(used)} cases using its notes, and did not independently verify every case. "
        f"{ai_only} cases were checked only by the AI.",
        "- The same AI helped to build the dataset, so it can miss its own mistakes.",
        "- The dataset is small, so one case changes the numbers by several points.",
        "- A reversed fix is not a natural pull request. It often removes a check, which can make "
        "the bug easier to notice.",
        "- The bugs are public, so the model may have seen them during training.",
        "- The pull requests are very small, so a finding is often near the bug by luck. In a "
        "practice run, a fake reviewer that always points at the first added line was near 25 of "
        "28 bugs. Only matches that a person has decided mean anything.",
        "- A finding that matches no known bug counts as wrong, but it may be a real problem that "
        "nobody labelled.",
        "- The clean pull requests have no known bug. That does not prove they have none.",
        "",
    ]
    return "\n".join(lines)
