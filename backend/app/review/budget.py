"""Estimate the highest possible cost of a review, before any AI call is made."""

from app.ai.anthropic_provider import MAX_OUTPUT_TOKENS
from app.ai.pricing import estimate_cost_usd
from app.ai.reviewer import Agent, build_user_content, load_prompt
from app.core.errors import AppError
from app.diff.build import build_diff
from app.diff.chunker import split_into_chunks
from app.github.models import PullRequest

# On purpose lower than normal (about 3), so that we expect too many tokens and not too few.
CHARS_PER_TOKEN = 2
SCHEMA_CHARS = 3_000
CALLS_PER_CHUNK = 2  # the answer, and one possible repair attempt


class DailyLimitError(AppError):
    code = "daily_ai_limit_reached"
    http_status = 503


def highest_cost_usd(pr: PullRequest, agents: tuple[Agent, ...], model: str) -> float | None:
    """None means that the price of this model is unknown."""
    if estimate_cost_usd(model, 0, 0) is None:
        return None
    total = 0.0
    for chunk in split_into_chunks(build_diff(pr)[0]):
        content_chars = len(build_user_content(pr.title, chunk)) + SCHEMA_CHARS
        for agent in agents:
            chars = len(load_prompt(agent.prompt_version)) + content_chars
            cost = estimate_cost_usd(model, chars // CHARS_PER_TOKEN, MAX_OUTPUT_TOKENS)
            total += CALLS_PER_CHUNK * (cost or 0.0)
    return total


def check_daily_limit(reserved_usd: float | None, spent_today_usd: float, limit_usd: float) -> None:
    if reserved_usd is None:
        raise DailyLimitError(
            "The price of the configured AI model is unknown, so the spending limit cannot work."
        )
    if reserved_usd > 0 and spent_today_usd + reserved_usd > limit_usd:
        raise DailyLimitError(
            "This review could go over today's AI spending limit. Try a smaller pull request, come "
            "back tomorrow, or open an example."
        )
