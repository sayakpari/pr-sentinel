"""Choose the AI provider from the settings."""

from app.ai.anthropic_provider import AnthropicProvider
from app.ai.fake_provider import FakeProvider
from app.ai.provider import AIProvider
from app.config import Settings
from app.core.errors import AppError


class AINotConfiguredError(AppError):
    code = "ai_not_configured"
    http_status = 503


def create_provider(settings: Settings) -> AIProvider:
    if settings.ai_provider == "fake":
        return FakeProvider()
    if settings.anthropic_api_key is None:
        raise AINotConfiguredError("PR_SENTINEL_ANTHROPIC_API_KEY is missing in .env.")
    return AnthropicProvider(settings.ai_model, settings.anthropic_api_key.get_secret_value())
