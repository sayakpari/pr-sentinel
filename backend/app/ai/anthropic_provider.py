"""Adapter for the Anthropic API. The model gets no tools: it can only return text."""

import anthropic
from pydantic import BaseModel

from app.ai.provider import AIProvider, Completion, PermanentAIError, TransientAIError

# Room for the model's own thinking plus the JSON answer.
MAX_OUTPUT_TOKENS = 16_000
# With "schema_enforcement_failed" the text may be invalid JSON. The caller checks it and
# makes one repair attempt, so it is handled like a normal answer here.
_USABLE_STOP_REASONS = {"end_turn", "schema_enforcement_failed"}


class AnthropicProvider(AIProvider):
    name = "anthropic"

    def __init__(
        self,
        model: str,
        api_key: str,
        *,
        timeout_seconds: float = 180.0,
        client: anthropic.Anthropic | None = None,
    ) -> None:
        super().__init__(model)
        # max_retries=0 because our base class already retries, with a limit we can test.
        self._client = client or anthropic.Anthropic(
            api_key=api_key, timeout=timeout_seconds, max_retries=0
        )

    def _complete(
        self, system_prompt: str, user_content: str, output_schema: type[BaseModel]
    ) -> Completion:
        try:
            response = self._client.messages.create(
                model=self.model,
                max_tokens=MAX_OUTPUT_TOKENS,
                system=system_prompt,
                messages=[{"role": "user", "content": user_content}],
                output_config={
                    "format": {
                        "type": "json_schema",
                        "schema": anthropic.transform_schema(output_schema),
                    }
                },
            )
        except anthropic.APITimeoutError as error:
            raise TransientAIError("The AI provider took too long to answer.") from error
        except anthropic.APIConnectionError as error:
            raise TransientAIError("Could not connect to the AI provider.") from error
        except anthropic.APIStatusError as error:
            status = error.status_code
            if status in (408, 429) or status >= 500:
                raise TransientAIError(
                    f"The AI provider is busy (HTTP {status}).", _retry_after(error)
                ) from error
            # Only the status code: the provider's own message could repeat request details.
            raise PermanentAIError(
                f"The AI provider refused the request (HTTP {status})."
            ) from error

        completion = Completion(
            text="".join(block.text for block in response.content if block.type == "text"),
            input_tokens=response.usage.input_tokens,
            output_tokens=response.usage.output_tokens,
        )
        if response.stop_reason not in _USABLE_STOP_REASONS:
            raise PermanentAIError(
                f"The AI stopped before finishing its answer ({response.stop_reason}).", completion
            )
        return completion


def _retry_after(error: anthropic.APIStatusError) -> float | None:
    try:
        return float(error.response.headers["retry-after"])
    except (KeyError, ValueError):
        return None
