"""Run the reviewer on every case and save everything it said.

A free tier can stop us in the middle, so the progress is saved after every review.
"""

import hashlib
import json
import threading
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from app.ai.pricing import estimate_cost_usd
from app.ai.provider import (
    AIError,
    AIProvider,
    DailyQuotaError,
    RequestRefusedError,
    TransientAIError,
)
from app.ai.reviewer import REVIEW_MODES, Agent, build_user_content, load_prompt, prompt_versions
from app.diff.build import build_diff
from app.diff.chunker import split_into_chunks
from app.github.models import PullRequest
from app.review.pipeline import ReviewResult, run_review
from app.review.schemas import CandidateList
from benchmarks.metrics import LINE_TOLERANCE
from benchmarks.models import Case
from benchmarks.results_file import CaseRun, Run, StoppedAttempt, dataset_version

CONFIGURATIONS: dict[str, tuple[Agent, ...]] = {
    "one reviewer": REVIEW_MODES["single"],
    "two agents": REVIEW_MODES["multi"],
}

CASES_AT_ONCE = 4
MAX_OUTAGES_PER_CASE = 3
# Rough guesses for the cost estimate. A run reports the real numbers.
CHARS_PER_TOKEN = 3
OUTPUT_TOKENS_PER_CALL = 2_500


def estimate(cases: list[Case], model: str) -> tuple[int, float | None]:
    """Return the number of AI calls and the estimated cost, without calling the AI."""
    calls, cost = 0, 0.0
    for agents in CONFIGURATIONS.values():
        for case in cases:
            diff, _ = build_diff(case.as_pull_request())
            for chunk in split_into_chunks(diff):
                content = build_user_content(case.pr_title, chunk)
                for agent in agents:
                    chars = len(load_prompt(agent.prompt_version)) + len(content) + 2_000
                    price = estimate_cost_usd(
                        model, chars // CHARS_PER_TOKEN, OUTPUT_TOKENS_PER_CALL
                    )
                    if price is None:
                        return calls, None
                    calls, cost = calls + 1, cost + price
    return calls, cost


class BenchmarkStoppedError(Exception):
    """The run cannot continue now. Everything finished so far is saved."""


class ProgressMismatchError(Exception):
    """The saved progress was made with other cases, prompts or another model."""


def settings_hash() -> str:
    """A fingerprint of everything we send besides the cases."""
    agents = {agent.prompt_version for agents in CONFIGURATIONS.values() for agent in agents}
    parts = [load_prompt(version) for version in sorted(agents)]
    parts.append(json.dumps(CandidateList.model_json_schema(), sort_keys=True))
    return hashlib.sha256("\0".join(parts).encode()).hexdigest()[:12]


def run_case(
    case: Case, review: Callable[[PullRequest], ReviewResult]
) -> tuple[CaseRun, AIError | None]:
    """Return the result, and the error that made it useless if the AI was not available."""
    started = time.monotonic()
    result = review(case.as_pull_request())
    case_run = CaseRun(
        case_id=case.case_id,
        status=result.status,
        errors=result.errors,
        candidates=result.candidates,
        findings=result.findings,
        ai_calls=result.usage.calls,
        input_tokens=result.usage.input_tokens,
        output_tokens=result.usage.output_tokens,
        seconds=time.monotonic() - started,
        ai_seconds=result.usage.duration_ms / 1000,
        cost_usd=result.usage.cost_usd,
    )
    # A refusal or a broken answer is a real result: the reviewer failed on this case.
    # These errors say nothing about the reviewer, so the case must run again.
    fatal = (DailyQuotaError, RequestRefusedError)
    errors = sorted(result.ai_errors, key=lambda error: not isinstance(error, fatal))
    not_available = (*fatal, TransientAIError)
    return case_run, next((error for error in errors if isinstance(error, not_available)), None)


def load_or_start(
    progress: Path | None, cases: list[Case], split: str, provider: AIProvider
) -> Run:
    new = Run(
        created_at=datetime.now(UTC),
        dataset_version=dataset_version(cases),
        split=split,
        provider=provider.name,
        model=provider.model,
        line_tolerance=LINE_TOLERANCE,
        configurations={name: prompt_versions(agents) for name, agents in CONFIGURATIONS.items()},
        runs={name: [] for name in CONFIGURATIONS},
        settings_hash=settings_hash(),
    )
    if progress is None or not progress.exists():
        return new
    saved = Run.model_validate_json(progress.read_text(encoding="utf-8"))
    changing = {"created_at", "runs", "stopped"}
    if saved.model_dump(exclude=changing) != new.model_dump(exclude=changing):
        raise ProgressMismatchError(
            "The cases, prompts or model changed since the saved run started."
        )
    return saved


def save_progress(run: Run, progress: Path | None) -> None:
    """Write a second file and swap it in, so a crash can never leave half a file."""
    if progress is None:
        return
    progress.parent.mkdir(parents=True, exist_ok=True)
    temporary = progress.with_suffix(".tmp")
    temporary.write_text(run.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n")
    temporary.replace(progress)


def run_benchmark(
    cases: list[Case], split: str, provider: AIProvider, *, progress: Path | None = None
) -> Run:
    """Review every case. With a `progress` file, a stopped run continues where it was."""
    run = load_or_start(progress, cases, split, provider)
    # One price for the whole run, even if it takes several days and the price changes.
    provider.price_date = run.created_at.date()
    lock = threading.Lock()
    stop = threading.Event()
    reasons: list[str] = []

    def do_case(configuration: str, case: Case) -> None:
        if stop.is_set():
            return
        agents = CONFIGURATIONS[configuration]
        case_run, error = run_case(case, lambda pr: run_review(pr, provider, agents))
        with lock:
            if error is not None:
                is_outage = isinstance(error, TransientAIError)
                earlier = sum(
                    old.is_outage
                    and (old.configuration, old.case_id) == (configuration, case.case_id)
                    for old in run.stopped
                )
                # A case that breaks the AI every time must not block the benchmark for ever.
                if not is_outage or earlier + 1 < MAX_OUTAGES_PER_CASE:
                    run.stopped.append(
                        StoppedAttempt(
                            **case_run.model_dump(),
                            configuration=configuration,
                            is_outage=is_outage,
                        )
                    )
                    save_progress(run, progress)
                    reasons.append(str(error))
                    stop.set()
                    return
            run.runs[configuration].append(case_run)
            save_progress(run, progress)

    for name in CONFIGURATIONS:
        done = {item.case_id for item in run.runs[name]}
        with ThreadPoolExecutor(CASES_AT_ONCE) as pool:
            waiting = [
                pool.submit(do_case, name, case) for case in cases if case.case_id not in done
            ]
            try:
                for future in waiting:
                    future.result()
            except BaseException:  # also Ctrl+C: start no new case, but save the running ones
                stop.set()
                raise
        if stop.is_set():
            raise BenchmarkStoppedError(reasons[0])
    order = [case.case_id for case in cases]
    for case_runs in run.runs.values():
        case_runs.sort(key=lambda item: order.index(item.case_id))
    return run
