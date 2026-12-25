"""Choose the AI provider from the settings."""

from functools import lru_cache

from app.ai.anthropic_provider import AnthropicProvider
from app.ai.fake_provider import FakeProvider
from app.ai.gemini_provider import GeminiProvider
from app.ai.pacing import Pacer
from app.ai.provider import AIProvider
from app.config import Settings
from app.core.errors import AppError

_MODEL_PREFIX = {"anthropic": "claude-", "gemini": "gemini-"}


class AINotConfiguredError(AppError):
    code = "ai_not_configured"
    http_status = 503


@lru_cache
def _gemini_pacer(requests_per_minute: int) -> Pacer:
    """One pacer for the whole program, because Google counts all our requests together."""
    return Pacer(requests_per_minute)


def create_provider(settings: Settings) -> AIProvider:
    if settings.ai_provider == "fake":
        return FakeProvider()
    prefix = _MODEL_PREFIX[settings.ai_provider]
    if not settings.ai_model.startswith(prefix):
        raise AINotConfiguredError(
            f"PR_SENTINEL_AI_MODEL must start with '{prefix}' for the {settings.ai_provider} "
            "provider."
        )
    if settings.ai_provider == "gemini":
        if settings.gemini_api_key is None:
            raise AINotConfiguredError("PR_SENTINEL_GEMINI_API_KEY is missing in .env.")
        return GeminiProvider(
            settings.ai_model,
            settings.gemini_api_key.get_secret_value(),
            pacer=_gemini_pacer(settings.gemini_requests_per_minute),
        )
    if settings.anthropic_api_key is None:
        raise AINotConfiguredError("PR_SENTINEL_ANTHROPIC_API_KEY is missing in .env.")
    return AnthropicProvider(settings.ai_model, settings.anthropic_api_key.get_secret_value())
