"""The adapter runs for real here, but its HTTP layer is fake. No key, no network, no cost."""

import json
from collections.abc import Callable
from datetime import date
from typing import Any

import httpx2
import pytest
from pydantic import SecretStr

from app.ai.factory import AINotConfiguredError, create_provider
from app.ai.gemini_provider import URL, GeminiProvider
from app.ai.pacing import Pacer
from app.ai.provider import (
    DailyQuotaError,
    PermanentAIError,
    RequestRefusedError,
    TransientAIError,
)
from app.config import Settings
from app.review.schemas import CandidateList

EMPTY = '{"findings": []}'
Reply = tuple[int, Any] | Exception


def answer(text: str = EMPTY, status: str = "completed") -> dict[str, Any]:
    """The same shape as the example in Google's Interactions API reference."""
    return {
        "id": "v1_x",
        "object": "interaction",
        "status": status,
        "steps": [
            {"type": "thought", "signature": "abc"},
            {"type": "model_output", "content": [{"type": "text", "text": text}]},
        ],
        "usage": {
            "total_input_tokens": 1_000,
            "total_output_tokens": 200,
            "total_thought_tokens": 300,
            "total_tokens": 1_500,
        },
    }


def refusal(code: str, message: str = "details") -> dict[str, Any]:
    return {"error": {"code": code, "message": message}}


def make_provider(
    *replies: Reply,
    headers: dict[str, str] | None = None,
    sleep: Callable[[float], None] | None = None,
) -> tuple[GeminiProvider, list[httpx2.Request]]:
    sent: list[httpx2.Request] = []
    left = iter(replies)

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(request)
        reply = next(left)
        if isinstance(reply, Exception):
            raise reply
        return httpx2.Response(reply[0], json=reply[1], headers=headers)

    provider = GeminiProvider(
        "gemini-3.8-flash",
        "test-key",
        transport=httpx2.MockTransport(handler),
        sleep=sleep or (lambda _: None),
    )
    return provider, sent


def test_sends_the_documented_request() -> None:
    provider, sent = make_provider((200, answer()))

    result = provider.generate_structured("rules", "code", CandidateList)

    body = json.loads(sent[0].content)
    assert result.output.findings == []
    assert str(sent[0].url) == URL
    assert sent[0].headers["x-goog-api-key"] == "test-key"
    assert (body["model"], body["system_instruction"], body["input"]) == (
        "gemini-3.8-flash",
        "rules",
        "code",
    )
    assert body["response_format"]["mime_type"] == "application/json"
    assert body["response_format"]["schema"] == CandidateList.model_json_schema()
    assert body["store"] is False
    assert "tools" not in body


def test_thinking_counts_as_output_and_cost_is_the_paid_price() -> None:
    provider, _ = make_provider((200, answer()), (200, answer()))

    provider.price_date = date(2026, 12, 31)
    before = provider.generate_structured("s", "u", CandidateList).usage
    provider.price_date = date(2027, 1, 1)
    after = provider.generate_structured("s", "u", CandidateList).usage

    assert (before.input_tokens, before.output_tokens) == (1_000, 500)
    assert before.cost_usd == pytest.approx((1_000 * 0.75 + 500 * 3.75) / 1_000_000)
    assert after.cost_usd == pytest.approx((1_000 * 1.50 + 500 * 7.50) / 1_000_000)


def test_missing_usage_gives_an_unknown_cost_not_zero() -> None:
    body = answer()
    del body["usage"]
    provider, _ = make_provider((200, body))

    assert provider.generate_structured("s", "u", CandidateList).usage.cost_usd is None


def test_waits_longer_and_longer_after_a_rate_limit() -> None:
    waits: list[float] = []
    limited = (429, refusal("rate_limit_exceeded"))
    provider, sent = make_provider(*[limited] * 5, (200, answer()), sleep=waits.append)

    provider.generate_structured("s", "u", CandidateList)

    assert len(sent) == 6
    for wait, expected in zip(waits, [4, 8, 16, 32, 60], strict=True):
        assert expected <= wait <= min(expected + 1, 60)


def test_retries_have_a_limit() -> None:
    provider, sent = make_provider(*[(429, refusal("too_many_requests"))] * 20)

    with pytest.raises(TransientAIError):
        provider.generate_structured("s", "u", CandidateList)

    assert len(sent) == 6


def test_daily_limit_is_not_retried() -> None:
    provider, sent = make_provider((429, refusal("quota_exceeded")))

    with pytest.raises(DailyQuotaError, match="midnight Pacific"):
        provider.generate_structured("s", "u", CandidateList)

    assert len(sent) == 1


@pytest.mark.parametrize(
    "reply",
    [
        (503, refusal("service_unavailable")),
        (500, "not an object"),
        (429, {"error": {"code": 429, "status": "RESOURCE_EXHAUSTED"}}),
        (200, "not an object"),
        httpx2.ReadTimeout("slow"),
        httpx2.ConnectError("no network"),
    ],
)
def test_temporary_problems_are_transient(reply: Reply) -> None:
    provider, _ = make_provider(reply)

    with pytest.raises(TransientAIError):
        provider._complete("s", "u", CandidateList)


def test_uses_retry_after_if_google_sends_it() -> None:
    provider, _ = make_provider((429, refusal("rate_limit_exceeded")), headers={"retry-after": "9"})

    with pytest.raises(TransientAIError) as caught:
        provider._complete("s", "u", CandidateList)

    assert caught.value.retry_after_seconds == 9


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (400, "invalid_request"),
        (401, "authentication"),
        (402, "payment_required"),
        (403, "permission_denied"),
        (404, "model_not_found"),
    ],
)
def test_refused_requests_are_not_retried_and_hide_details(status: int, code: str) -> None:
    provider, sent = make_provider((status, refusal(code, "test-key is bad")))

    with pytest.raises(RequestRefusedError, match=code) as caught:
        provider.generate_structured("s", "u", CandidateList)

    assert "test-key" not in str(caught.value)
    assert len(sent) == 1


def test_blocked_content_is_a_problem_of_this_content_only() -> None:
    provider, _ = make_provider((400, refusal("prohibited_content")))

    with pytest.raises(PermanentAIError) as caught:
        provider.generate_structured("s", "u", CandidateList)

    assert not isinstance(caught.value, RequestRefusedError)


def test_cut_off_answer_is_an_error_but_its_tokens_count() -> None:
    provider, _ = make_provider((200, answer('{"findi', status="incomplete")))

    with pytest.raises(PermanentAIError, match="incomplete") as caught:
        provider.generate_structured("s", "u", CandidateList)

    assert caught.value.usage.output_tokens == 500
    assert caught.value.usage.cost_usd


def test_pacer_spreads_requests() -> None:
    waits: list[float] = []
    now = 100.0
    pacer = Pacer(5, clock=lambda: now, sleep=waits.append)

    for _ in range(3):
        pacer.wait()
    now = 1_000.0
    pacer.wait()

    assert waits == [12, 24]


def test_factory_needs_a_gemini_key_and_a_gemini_model() -> None:
    settings = Settings(_env_file=None, ai_provider="gemini", gemini_api_key=None)
    with pytest.raises(AINotConfiguredError, match="PR_SENTINEL_GEMINI_API_KEY"):
        create_provider(settings)

    settings.gemini_api_key = SecretStr("k")
    provider = create_provider(settings)
    assert (provider.name, provider.model) == ("gemini", "gemini-3.8-flash")

    settings.ai_model = "claude-haiku-5-5"
    with pytest.raises(AINotConfiguredError, match="PR_SENTINEL_AI_MODEL"):
        create_provider(settings)
