"""Run a review on a pull request that is already fetched."""

from collections.abc import Callable

from app.ai.graph import ReviewContext, ReviewResult, run_review_graph
from app.ai.provider import AIProvider
from app.ai.reviewer import Agent
from app.github.models import PullRequest

__all__ = ["ReviewResult", "run_review"]


def run_review(
    pr: PullRequest,
    provider: AIProvider,
    agents: tuple[Agent, ...],
    *,
    save: Callable[[ReviewResult], None] = lambda _: None,
    max_concurrency: int = 4,
) -> ReviewResult:
    context = ReviewContext(load=lambda: pr, provider=provider, agents=agents, save=save)
    return run_review_graph(context, max_concurrency=max_concurrency)
