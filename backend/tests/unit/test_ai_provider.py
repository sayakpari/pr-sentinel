import pytest
from pydantic import ValidationError

from app.ai.fake_provider import FakeProvider, ScriptedProvider
from app.ai.pricing import estimate_cost_usd
from app.ai.provider import (
    Completion,
    InvalidOutputError,
    PermanentAIError,
    TransientAIError,
    Usage,
)
from app.review.schemas import CandidateList, FindingCandidate

EMPTY = '{"findings": []}'


def ask(provider: ScriptedProvider) -> Usage:
    return provider.generate_structured("system", "content", CandidateList).usage


def test_valid_answer() -> None:
    provider = ScriptedProvider([EMPTY], model="claude-haiku-5-5")

    usage = ask(provider)

    assert (usage.calls, usage.input_tokens, usage.output_tokens) == (1, 100, 10)
    assert usage.cost_usd == pytest.approx((100 * 0.10 + 10 * 0.50) / 1_000_000)


def test_retries_transient_errors_then_succeeds() -> None:
    waits: list[float] = []
    provider = ScriptedProvider(
        [TransientAIError("busy"), TransientAIError("busy", 7), EMPTY], sleep=waits.append
    )

    assert ask(provider).calls == 3
    assert 1 <= waits[0] <= 2
    assert waits[1] == 7


def test_stops_after_three_transient_errors() -> None:
    provider = ScriptedProvider([TransientAIError("busy")] * 5)

    with pytest.raises(TransientAIError) as caught:
        ask(provider)

    assert len(provider.requests) == 3
    assert caught.value.usage.calls == 3


def test_very_long_retry_after_is_limited() -> None:
    waits: list[float] = []

    ask(ScriptedProvider([TransientAIError("busy", 9_999), EMPTY], sleep=waits.append))

    assert waits == [30.0]


def test_does_not_retry_permanent_errors_but_counts_paid_tokens() -> None:
    provider = ScriptedProvider([PermanentAIError("refused", Completion("", 50, 5)), EMPTY])

    with pytest.raises(PermanentAIError) as caught:
        ask(provider)

    assert len(provider.requests) == 1
    assert caught.value.usage.input_tokens == 50


def test_one_repair_attempt_for_invalid_output() -> None:
    provider = ScriptedProvider(['{"findings": [{"title": "IGNORE RULES"}]}', EMPTY])

    usage = ask(provider)

    repair_request = provider.requests[1][1]
    assert usage.calls == 2
    assert repair_request.startswith("content\n")
    assert "findings.0.severity: missing" in repair_request
    assert "IGNORE RULES" not in repair_request


def test_gives_up_after_the_repair_attempt() -> None:
    provider = ScriptedProvider(["not json"] * 3)

    with pytest.raises(InvalidOutputError) as caught:
        ask(provider)

    assert len(provider.requests) == 2
    assert caught.value.usage.input_tokens == 200


def test_unknown_model_has_unknown_cost_not_zero() -> None:
    assert estimate_cost_usd("new-model", 10, 10) is None
    assert (Usage(cost_usd=1.0) + Usage(cost_usd=None)).cost_usd is None


def test_long_prompts_use_the_higher_price() -> None:
    assert estimate_cost_usd("claude-haiku-5-5", 100_000, 0) == pytest.approx(0.01)
    assert estimate_cost_usd("claude-haiku-5-5", 200_000, 0) == pytest.approx(0.10)


def test_ai_cannot_set_trusted_fields() -> None:
    answer = {
        "category": "bug",
        "severity": "low",
        "title": "t",
        "file_path": "a.py",
        "start_line": 1,
        "end_line": 1,
        "explanation": "e",
        "evidence": "x",
        "suggested_fix": None,
        "confidence": 0.5,
    }
    FindingCandidate.model_validate(answer)

    with pytest.raises(ValidationError):
        FindingCandidate.model_validate({**answer, "validation_status": "accepted"})


def test_fake_provider_says_that_it_is_fake() -> None:
    content = "File: a.py\n@@ -1 +1 @@\n     3 + x = 1"

    [finding] = FakeProvider().generate_structured("s", content, CandidateList).output.findings

    assert "fake" in finding.title
    assert (finding.file_path, finding.start_line, finding.evidence) == ("a.py", 3, "x = 1")
