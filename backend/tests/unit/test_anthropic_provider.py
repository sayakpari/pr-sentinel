"""The Anthropic SDK runs for real here, but its HTTP layer is fake. No key, no cost."""

import json
from typing import Any

import anthropic
import httpx2 as http
import pytest

from app.ai.anthropic_provider import AnthropicProvider
from app.ai.provider import PermanentAIError, TransientAIError
from app.review.schemas import CandidateList


def make_provider(
    status: int, body: dict[str, Any], headers: dict[str, str] | None = None
) -> tuple[AnthropicProvider, list[dict[str, Any]]]:
    sent: list[dict[str, Any]] = []

    def handler(request: http.Request) -> http.Response:
        sent.append(json.loads(request.content))
        return http.Response(status, json=body, headers=headers)

    client = anthropic.Anthropic(
        api_key="test-key",
        max_retries=0,
        http_client=http.Client(transport=http.MockTransport(handler)),
    )
    return AnthropicProvider("claude-haiku-5-5", "test-key", client=client), sent


def message(text: str, stop_reason: str = "end_turn") -> dict[str, Any]:
    return {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": "claude-haiku-5-5",
        "content": [{"type": "text", "text": text}],
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {"input_tokens": 12, "output_tokens": 3},
    }


def test_sends_schema_and_no_tools() -> None:
    provider, sent = make_provider(200, message('{"findings": []}'))

    result = provider.generate_structured("rules", "code", CandidateList)

    assert result.output.findings == []
    assert (result.usage.input_tokens, result.usage.output_tokens) == (12, 3)
    assert sent[0]["system"] == "rules"
    assert sent[0]["messages"] == [{"role": "user", "content": "code"}]
    assert sent[0]["output_config"]["format"]["type"] == "json_schema"
    assert "tools" not in sent[0]


@pytest.mark.parametrize("status", [429, 500, 529])
def test_busy_errors_are_transient(status: int) -> None:
    provider, _ = make_provider(status, {}, {"retry-after": "4"})

    with pytest.raises(TransientAIError) as caught:
        provider._complete("s", "u", CandidateList)

    assert caught.value.retry_after_seconds == 4


@pytest.mark.parametrize("status", [400, 401, 403])
def test_other_errors_are_permanent_and_hide_details(status: int) -> None:
    provider, _ = make_provider(status, {"error": {"message": "test-key is bad"}})

    with pytest.raises(PermanentAIError) as caught:
        provider._complete("s", "u", CandidateList)

    assert "test-key" not in str(caught.value)


@pytest.mark.parametrize("reason", ["max_tokens", "refusal"])
def test_unfinished_answer_is_an_error(reason: str) -> None:
    provider, _ = make_provider(200, message('{"findings": []}', reason))

    with pytest.raises(PermanentAIError) as caught:
        provider.generate_structured("s", "u", CandidateList)

    assert caught.value.usage.input_tokens == 12
