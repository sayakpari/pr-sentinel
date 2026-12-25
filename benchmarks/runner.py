"""Run the reviewer on every case and save everything it said."""

import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

from app.ai.pricing import estimate_cost_usd
from app.ai.provider import AIProvider
from app.ai.reviewer import REVIEW_MODES, Agent, build_user_content, load_prompt, prompt_versions
from app.diff.build import build_diff
from app.diff.chunker import split_into_chunks
from app.github.models import PullRequest
from app.review.pipeline import ReviewResult, run_review
from benchmarks.metrics import LINE_TOLERANCE
from benchmarks.models import Case
from benchmarks.results_file import CaseRun, Run, dataset_version

CONFIGURATIONS: dict[str, tuple[Agent, ...]] = {
    "one reviewer": REVIEW_MODES["single"],
    "two agents": REVIEW_MODES["multi"],
}

CASES_AT_ONCE = 4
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


def run_case(case: Case, review: Callable[[PullRequest], ReviewResult]) -> CaseRun:
    started = time.monotonic()
    result = review(case.as_pull_request())
    return CaseRun(
        case_id=case.case_id,
        status=result.status,
        errors=result.errors,
        candidates=result.candidates,
        findings=result.findings,
        ai_calls=result.usage.calls,
        input_tokens=result.usage.input_tokens,
        output_tokens=result.usage.output_tokens,
        seconds=time.monotonic() - started,
        cost_usd=result.usage.cost_usd,
    )


def run_benchmark(cases: list[Case], split: str, provider: AIProvider) -> Run:
    runs: dict[str, list[CaseRun]] = {}
    for name, agents in CONFIGURATIONS.items():

        def review(pr: PullRequest, agents: tuple[Agent, ...] = agents) -> ReviewResult:
            return run_review(pr, provider, agents)

        with ThreadPoolExecutor(CASES_AT_ONCE) as pool:
            runs[name] = list(pool.map(lambda case, run=review: run_case(case, run), cases))
    return Run(
        created_at=datetime.now(UTC),
        dataset_version=dataset_version(cases),
        split=split,
        provider=provider.name,
        model=provider.model,
        line_tolerance=LINE_TOLERANCE,
        configurations={name: prompt_versions(agents) for name, agents in CONFIGURATIONS.items()},
        runs=runs,
    )
