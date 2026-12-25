"""The one door between our code and any AI model.

A real provider only implements `_complete`. Retries, the repair attempt and usage counting
live here, so they are the same for every provider and can be tested without any network.
"""

import random
import time
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

from pydantic import BaseModel, ValidationError

from app.ai.pacing import Pacer
from app.ai.pricing import estimate_cost_usd


@dataclass(frozen=True, slots=True)
class Usage:
    """What one or more AI calls used, with the cost at paid prices.

    `cost_usd` is None when we do not know it. It is never 0 just because a free tier was used.
    """

    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    duration_ms: int = 0
    cost_usd: float | None = 0.0

    def __add__(self, other: "Usage") -> "Usage":
        known = self.cost_usd is not None and other.cost_usd is not None
        return Usage(
            calls=self.calls + other.calls,
            input_tokens=self.input_tokens + other.input_tokens,
            output_tokens=self.output_tokens + other.output_tokens,
            duration_ms=self.duration_ms + other.duration_ms,
            cost_usd=(self.cost_usd or 0) + (other.cost_usd or 0) if known else None,
        )


@dataclass(frozen=True, slots=True)
class Completion:
    """One raw answer from a model. Tokens are None if the provider did not report them."""

    text: str
    input_tokens: int | None
    output_tokens: int | None


@dataclass(frozen=True, slots=True)
class StructuredResult[T: BaseModel]:
    output: T
    usage: Usage


class AIError(Exception):
    """An AI request failed. `usage` still counts what was already paid for."""

    def __init__(self, message: str, usage: Usage | None = None) -> None:
        super().__init__(message)
        self.usage = usage or Usage()


class TransientAIError(AIError):
    """Timeout, rate limit or server error: the same request may work later."""

    def __init__(self, message: str, retry_after_seconds: float | None = None) -> None:
        super().__init__(message)
        self.retry_after_seconds = retry_after_seconds


class PermanentAIError(AIError):
    """A refusal or a cut-off answer: trying again would not help.

    `completion` is set when the model did answer, because that answer still costs money.
    """

    def __init__(self, message: str, completion: Completion | None = None) -> None:
        super().__init__(message)
        self.completion = completion


class RequestRefusedError(PermanentAIError):
    """The request itself was refused: wrong key, wrong model name, no credit or a bad format.

    It says nothing about the reviewed code, so every other request would probably fail too.
    """


class DailyQuotaError(PermanentAIError):
    """The limit for today is used up. It works again tomorrow."""


class InvalidOutputError(AIError):
    """The answer did not match the schema, even after one repair attempt."""


# Room for the model's own thinking plus the JSON answer.
MAX_OUTPUT_TOKENS = 16_000


class AIProvider(ABC):
    name: str

    def __init__(
        self,
        model: str,
        *,
        max_attempts: int = 3,
        first_wait_seconds: float = 1.0,
        max_wait_seconds: float = 30.0,
        pacer: Pacer | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.model = model
        # Set this to use the prices of one fixed day. Otherwise each call uses today's price.
        self.price_date: date | None = None
        self._max_attempts = max_attempts
        self._first_wait_seconds = first_wait_seconds
        self._max_wait_seconds = max_wait_seconds
        self._pacer = pacer
        self._sleep = sleep

    @abstractmethod
    def _complete(
        self, system_prompt: str, user_content: str, output_schema: type[BaseModel]
    ) -> Completion:
        """Send one request. Raise TransientAIError or PermanentAIError if it fails."""

    def generate_structured[T: BaseModel](
        self, system_prompt: str, user_content: str, output_schema: type[T]
    ) -> StructuredResult[T]:
        """Return an answer that matches `output_schema`, or raise an AIError."""
        usage = Usage()
        content = user_content
        for is_repair in (False, True):
            try:
                completion, call_usage = self._complete_with_retry(
                    system_prompt, content, output_schema
                )
            except AIError as error:
                error.usage = usage + error.usage
                raise
            usage += call_usage
            try:
                return StructuredResult(output_schema.model_validate_json(completion.text), usage)
            except ValidationError as error:
                if is_repair:
                    raise InvalidOutputError(
                        "The AI answer did not match the expected format.", usage
                    ) from error
                content = f"{user_content}\n\n{_repair_note(error)}"
        raise AssertionError("unreachable")

    def _complete_with_retry(
        self, system_prompt: str, user_content: str, output_schema: type[BaseModel]
    ) -> tuple[Completion, Usage]:
        usage = Usage()
        for attempt in range(1, self._max_attempts + 1):
            if self._pacer:
                self._pacer.wait()
            started = time.monotonic()  # after the wait, so that only the AI is measured
            try:
                completion = self._complete(system_prompt, user_content, output_schema)
            except AIError as error:
                answered = error.completion if isinstance(error, PermanentAIError) else None
                usage += self._usage(started, answered)
                if not isinstance(error, TransientAIError) or attempt == self._max_attempts:
                    error.usage = usage
                    raise
                self._sleep(self._wait_seconds(attempt, error.retry_after_seconds))
            else:
                return completion, usage + self._usage(started, completion)
        raise AssertionError("unreachable")

    def _usage(self, started: float, completion: Completion | None) -> Usage:
        tokens_in = completion.input_tokens if completion else 0
        tokens_out = completion.output_tokens if completion else 0
        cost = None
        if tokens_in is not None and tokens_out is not None:
            cost = estimate_cost_usd(self.model, tokens_in, tokens_out, self.price_date)
        return Usage(
            calls=1,
            input_tokens=tokens_in or 0,
            output_tokens=tokens_out or 0,
            duration_ms=round((time.monotonic() - started) * 1000),
            cost_usd=cost,
        )

    def _wait_seconds(self, attempt: int, retry_after: float | None) -> float:
        """Wait longer after each failure. The random part stops many clients retrying together."""
        if retry_after is not None:
            return min(max(retry_after, 0.0), self._max_wait_seconds)
        backoff = self._first_wait_seconds * 2 ** (attempt - 1)
        jitter = random.uniform(0, 1)  # noqa: S311 - not for security
        return min(backoff + jitter, self._max_wait_seconds)


def _repair_note(error: ValidationError) -> str:
    # Only field names and error types. The bad answer itself is not repeated, because text
    # copied from an untrusted pull request could be inside it.
    problems = {
        f"- {'.'.join(str(part) for part in item['loc']) or 'answer'}: {item['type']}"
        for item in error.errors(include_input=False, include_url=False)
    }
    return (
        "Your previous answer to this request did not match the required JSON format:\n"
        + "\n".join(sorted(problems)[:10])
        + "\nReview the same content again and return only valid JSON."
    )
