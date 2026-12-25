"""Adapter for the Gemini Interactions API. The model gets no tools: it can only return text.

Written from these official pages, read on 2026-12-25:
https://ai.google.dev/gemini-api/docs/structured-output
https://ai.google.dev/gemini-api/docs/api-errors
https://ai.google.dev/gemini-api/docs/thinking
"""

import re
import time
from collections.abc import Callable
from typing import Any

import httpx2
from pydantic import BaseModel

from app.ai.pacing import Pacer
from app.ai.provider import (
    MAX_OUTPUT_TOKENS,
    AIProvider,
    Completion,
    DailyQuotaError,
    PermanentAIError,
    RequestRefusedError,
    TransientAIError,
)

URL = "https://generativelanguage.googleapis.com/v1beta/interactions"
API_REVISION = "2026-05-20"
# This is the default for gemini-3.8-flash. It is written here so that a changed default
# cannot silently change our benchmark.
THINKING_LEVEL = "medium"

# Per-minute limits need patience: the waits are about 4, 8, 16, 32 and 60 seconds.
MAX_ATTEMPTS = 6
FIRST_WAIT_SECONDS = 4.0
MAX_WAIT_SECONDS = 60.0

# Google refused this content. The key and the request format are fine.
_BLOCKED_CODES = {
    "safety",
    "recitation",
    "language",
    "prohibited_content",
    "spii",
    "blocklist",
    "content_blocked",
}


class GeminiProvider(AIProvider):
    name = "gemini"

    def __init__(
        self,
        model: str,
        api_key: str,
        *,
        pacer: Pacer | None = None,
        timeout_seconds: float = 180.0,
        transport: httpx2.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        super().__init__(
            model,
            max_attempts=MAX_ATTEMPTS,
            first_wait_seconds=FIRST_WAIT_SECONDS,
            max_wait_seconds=MAX_WAIT_SECONDS,
            pacer=pacer,
            sleep=sleep,
        )
        self._http = httpx2.Client(
            headers={"x-goog-api-key": api_key, "Api-Revision": API_REVISION},
            timeout=timeout_seconds,
            transport=transport,
        )

    def _complete(
        self, system_prompt: str, user_content: str, output_schema: type[BaseModel]
    ) -> Completion:
        body = {
            "model": self.model,
            "system_instruction": system_prompt,
            "input": user_content,
            "response_format": {
                "type": "text",
                "mime_type": "application/json",
                "schema": output_schema.model_json_schema(),
            },
            "generation_config": {
                "max_output_tokens": MAX_OUTPUT_TOKENS,
                "thinking_level": THINKING_LEVEL,
            },
            "store": False,  # by default Google keeps every request for later retrieval
        }
        try:
            response = self._http.post(URL, json=body)
        except httpx2.TimeoutException as error:
            raise TransientAIError("The AI provider took too long to answer.") from error
        except httpx2.TransportError as error:
            raise TransientAIError("Could not connect to the AI provider.") from error
        if response.status_code != 200:
            raise _http_error(response)

        answer = _json_object(response)
        if "status" not in answer:
            raise TransientAIError("The AI provider sent an unreadable answer.")
        completion = _completion(answer)
        if answer["status"] != "completed":
            # For example "incomplete": the answer was cut off at the token limit.
            raise PermanentAIError(
                f"The AI stopped before finishing its answer ({_safe_code(answer['status'])}).",
                completion,
            )
        return completion


def _completion(answer: dict[str, Any]) -> Completion:
    text = "".join(
        part.get("text", "")
        for step in answer.get("steps") or []
        if step.get("type") == "model_output"
        for part in step.get("content") or []
        if part.get("type") == "text"
    )
    usage = answer.get("usage") or {}
    if "total_input_tokens" not in usage or "total_output_tokens" not in usage:
        return Completion(text, input_tokens=None, output_tokens=None)
    # Google counts thinking separately, but the output price includes it.
    output = usage["total_output_tokens"] + (usage.get("total_thought_tokens") or 0)
    return Completion(text, input_tokens=usage["total_input_tokens"], output_tokens=output)


def _http_error(response: httpx2.Response) -> TransientAIError | PermanentAIError:
    """Use only the status and the short code. Google's message could repeat request details."""
    status = response.status_code
    error = _json_object(response).get("error")
    code = _safe_code(error.get("code") if isinstance(error, dict) else None)
    if code == "quota_exceeded":
        return DailyQuotaError(
            "The daily request limit of the AI provider is used up. "
            "It resets at midnight Pacific time."
        )
    if code in _BLOCKED_CODES:
        return PermanentAIError(f"The AI provider blocked this content ({code}).")
    if status in (408, 429) or (status >= 500 and status != 501):
        return TransientAIError(
            f"The AI provider is busy (HTTP {status}, {code}).", _retry_after(response)
        )
    return RequestRefusedError(f"The AI provider refused the request (HTTP {status}, {code}).")


def _json_object(response: httpx2.Response) -> dict[str, Any]:
    try:
        data = response.json()
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _safe_code(value: object) -> str:
    return value if isinstance(value, str) and re.fullmatch(r"[a-z_]{1,40}", value) else "no code"


def _retry_after(response: httpx2.Response) -> float | None:
    # The Gemini pages do not mention this header. If it is there, it is better than our guess.
    try:
        return float(response.headers["retry-after"])
    except (KeyError, ValueError):
        return None
