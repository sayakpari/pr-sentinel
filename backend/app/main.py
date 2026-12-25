"""Application entry point."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from app.ai.factory import create_provider
from app.ai.reviewer import REVIEW_MODES
from app.api import health, reviews
from app.config import Settings, get_settings
from app.core.errors import AppError
from app.core.rate_limit import RateLimiter
from app.db.session import make_engine, make_session_factory
from app.github.client import GitHubClient
from app.github.models import PullRequest, PullRequestRef
from app.review.service import ReviewService
from app.web import pages


def create_review_service(settings: Settings) -> ReviewService:
    def fetch(ref: PullRequestRef) -> PullRequest:
        with GitHubClient.from_settings(settings) as client:
            return client.fetch_pull_request(ref)

    return ReviewService(
        session_factory=make_session_factory(make_engine(settings.database_url)),
        fetch_pull_request=fetch,
        provider_factory=lambda: create_provider(settings),
        agents=REVIEW_MODES[settings.review_mode],
        max_parallel_ai_calls=settings.max_parallel_ai_calls,
        daily_ai_limit_usd=settings.daily_ai_limit_usd,
    )


def create_app(
    review_service: ReviewService | None = None, rate_limiter: RateLimiter | None = None
) -> FastAPI:
    """Build the app. Tests pass their own service, with a temporary database and fake AI."""

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        app.state.review_service.fail_interrupted_reviews()
        yield

    app = FastAPI(title="PR Sentinel", version="0.1.0", lifespan=lifespan)
    app.state.review_service = review_service or create_review_service(get_settings())
    app.include_router(health.router)
    app.include_router(reviews.router)
    app.state.rate_limiter = rate_limiter or RateLimiter(get_settings().reviews_per_hour)
    app.include_router(pages.router)
    app.mount("/static", StaticFiles(directory=pages.WEB_FOLDER / "static"), name="static")

    @app.exception_handler(AppError)
    async def show_app_error(_: Request, error: AppError) -> JSONResponse:
        return JSONResponse(
            {"error": {"code": error.code, "message": error.message}}, status_code=error.http_status
        )

    return app


app = create_app()
