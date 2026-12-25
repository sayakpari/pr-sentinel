"""The LangGraph flow with two agents. The answers depend on the agent, not on the order."""

import threading
import time
from collections.abc import Callable

import pytest
from pydantic import BaseModel

from app.ai.provider import AIProvider, Completion, PermanentAIError, TransientAIError
from app.ai.reviewer import REVIEW_MODES, load_prompt
from app.diff.build import build_diff
from app.diff.chunker import split_into_chunks
from app.review.pipeline import ReviewResult, run_review
from app.review.schemas import ReviewStatus, ValidationStatus
from tests.factories import ai_answer, candidate_data, make_pr

TWO_AGENTS = REVIEW_MODES["multi"]
MANY_CHUNKS = "@@ -0,0 +1,2400 @@\n" + "\n".join(f"+v_{n} = {'x' * 100}" for n in range(2400))
Reply = Callable[[], str]


class AgentProvider(AIProvider):
    """Gives each agent its own answer, and counts how many requests run at the same time."""

    name = "test"

    def __init__(self, security: Reply, bug: Reply, delay: float = 0) -> None:
        super().__init__("fake", sleep=lambda _: None)
        self._replies = {load_prompt("security_v1"): security, load_prompt("bug_v1"): bug}
        self._delay = delay
        self._lock = threading.Lock()
        self._active = 0
        self.most_active = 0
        self.calls = 0

    def _complete(
        self, system_prompt: str, user_content: str, output_schema: type[BaseModel]
    ) -> Completion:
        with self._lock:
            self.calls += 1
            self._active += 1
            self.most_active = max(self.most_active, self._active)
        try:
            time.sleep(self._delay)
            return Completion(self._replies[system_prompt](), 100, 10)
        finally:
            with self._lock:
                self._active -= 1


def nothing() -> str:
    return ai_answer()


def refuse() -> str:
    raise PermanentAIError("refused")


def security_finding() -> str:
    return ai_answer(candidate_data(category="security", evidence="print(result)"))


def bug_finding() -> str:
    return ai_answer(candidate_data())


def test_joins_the_findings_of_both_agents() -> None:
    saved: list[ReviewResult] = []
    provider = AgentProvider(security_finding, bug_finding)

    result = run_review(make_pr(), provider, TWO_AGENTS, save=saved.append)

    assert result.status is ReviewStatus.COMPLETED
    assert [(item.agent_name, item.prompt_version) for item in result.findings] == [
        ("security", "security_v1"),
        ("bug", "bug_v1"),
    ]
    assert (result.usage.calls, result.usage.input_tokens) == (2, 200)
    assert saved == [result]


def test_same_problem_from_both_agents_is_kept_once() -> None:
    result = run_review(make_pr(), AgentProvider(bug_finding, bug_finding), TWO_AGENTS)

    statuses = [item.validation_status for item in result.findings]
    assert sorted(statuses) == [ValidationStatus.ACCEPTED, ValidationStatus.REJECTED]


def test_one_failed_agent_gives_a_partial_review() -> None:
    result = run_review(make_pr(), AgentProvider(refuse, bug_finding), TWO_AGENTS)

    assert result.status is ReviewStatus.PARTIAL
    assert result.errors == ["security: refused"]
    assert [item.agent_name for item in result.findings] == ["bug"]


def test_all_agents_failing_gives_a_failed_review() -> None:
    result = run_review(make_pr(), AgentProvider(refuse, refuse), TWO_AGENTS)

    assert result.status is ReviewStatus.FAILED
    assert result.errors == ["security: refused", "bug: refused"]


def test_an_agent_is_retried_without_repeating_the_other_one() -> None:
    failures = iter([TransientAIError("busy"), None])

    def busy_once() -> str:
        if error := next(failures):
            raise error
        return security_finding()

    provider = AgentProvider(busy_once, bug_finding)
    result = run_review(make_pr(), provider, TWO_AGENTS)

    assert result.status is ReviewStatus.COMPLETED
    assert provider.calls == 3
    assert len(result.findings) == 2


@pytest.mark.parametrize("limit", [1, 3])
def test_max_concurrency_is_respected_and_used(limit: int) -> None:
    pr = make_pr(big=MANY_CHUNKS)
    requests = 2 * len(split_into_chunks(build_diff(pr)[0]))
    provider = AgentProvider(nothing, nothing, delay=0.02)

    run_review(pr, provider, TWO_AGENTS, max_concurrency=limit)

    assert requests > 12
    assert provider.calls == requests
    assert provider.most_active == limit  # never more, and the limit is really reached


def test_without_a_low_limit_more_requests_run_together() -> None:
    """Shows that the limit is the reason for the numbers above, not luck."""
    provider = AgentProvider(nothing, nothing, delay=0.05)

    run_review(make_pr(big=MANY_CHUNKS), provider, TWO_AGENTS, max_concurrency=8)

    assert provider.most_active > 3
