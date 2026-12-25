"""A small fake world around the real app: fake GitHub, fake AI, real database and routes."""

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.ai.fake_provider import ScriptedProvider
from app.ai.provider import AIProvider
from app.core.rate_limit import RateLimiter
from app.github.models import PullRequest, PullRequestRef
from app.main import create_app
from app.review.service import ReviewService
from tests.factories import make_pr

URL = "https://github.com/o/r/pull/1"
Sessions = sessionmaker[Session]


class World:
    """What GitHub and the AI will answer. Tests change these fields."""

    def __init__(self, sessions: Sessions) -> None:
        self.pr = make_pr()
        self.fetch_error: Exception | None = None
        self.provider: AIProvider = ScriptedProvider([])
        self.sessions = sessions
        self.service = self.make_service()

    def make_service(self, **options: Any) -> ReviewService:
        return ReviewService(self.sessions, self._fetch, lambda: self.provider, **options)

    def _fetch(self, _: PullRequestRef) -> PullRequest:
        if self.fetch_error:
            raise self.fetch_error
        return self.pr

    def ai_will_answer(self, *answers: str | Exception) -> None:
        self.provider = ScriptedProvider(answers)


@pytest.fixture
def world(session_factory: Sessions) -> World:
    return World(session_factory)


@pytest.fixture
def client(world: World) -> Iterator[TestClient]:
    with TestClient(create_app(world.service, RateLimiter(100))) as test_client:
        yield test_client
