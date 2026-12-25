"""The whole path from HTTP request to saved findings, with fake GitHub and fake AI answers."""

from collections.abc import Iterator

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.ai.factory import AINotConfiguredError
from app.ai.fake_provider import ScriptedProvider
from app.ai.provider import AIProvider, PermanentAIError
from app.db.models import ReviewRow
from app.github.errors import PullRequestNotFoundError
from app.github.models import PullRequest, PullRequestRef
from app.main import create_app
from app.review.service import RESTART_MESSAGE, ReviewService
from tests.conftest import alembic_config
from tests.factories import ai_answer, candidate_data, make_pr

URL = "https://github.com/o/r/pull/1"
Sessions = sessionmaker[Session]


class World:
    """What GitHub and the AI will answer. Tests change these fields."""

    def __init__(self, sessions: Sessions) -> None:
        self.pr = make_pr()
        self.fetch_error: Exception | None = None
        self.provider: AIProvider = ScriptedProvider([])
        self.sessions = sessions
        self.service = ReviewService(sessions, self._fetch, lambda: self.provider)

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
    with TestClient(create_app(world.service)) as test_client:
        yield test_client


def start(client: TestClient, **body: object) -> dict[str, object]:
    response = client.post("/api/v1/reviews", json={"pull_request_url": URL, **body})
    assert response.status_code == 202
    data: dict[str, object] = response.json()
    return data


def test_from_request_to_saved_findings(client: TestClient, world: World) -> None:
    world.ai_will_answer(
        ai_answer(
            candidate_data(start_line=77, end_line=77),  # wrong line
            candidate_data(severity="low"),  # duplicate
            candidate_data(file_path="invented.py"),
            candidate_data(evidence="os.system(x)"),  # invented evidence
            candidate_data(evidence="return result"),  # line not changed
        )
    )

    created = start(client)
    review = client.get(f"/api/v1/reviews/{created['review_id']}").json()
    findings = client.get(f"/api/v1/reviews/{created['review_id']}/findings").json()

    assert created["created"] is True
    assert review["status"] == "completed"
    assert review["finding_counts"] == {"accepted": 1, "advisory": 1, "rejected": 3}
    assert (review["ai_calls"], review["input_tokens"]) == (1, 100)
    assert review["created_at"].endswith("Z")
    assert [item["validation_status"] for item in findings] == [
        "accepted",
        "rejected",
        "rejected",
        "rejected",
        "advisory",
    ]
    assert findings[0]["start_line"] == 2
    assert "     2 +     result = sum(items) / count" in findings[0]["code_context"]
    assert all(item["rejection_reason"] for item in findings[1:4])


def test_findings_can_be_filtered(client: TestClient, world: World) -> None:
    world.ai_will_answer(ai_answer(candidate_data(), candidate_data(file_path="no.py")))
    review_id = start(client)["review_id"]

    found = client.get(f"/api/v1/reviews/{review_id}/findings?status=accepted").json()

    assert [item["file_path"] for item in found] == ["app.py"]


def test_same_review_is_not_created_twice(client: TestClient, world: World) -> None:
    world.ai_will_answer(ai_answer(), ai_answer())
    first, second = start(client), start(client)
    rerun = start(client, rerun=True)

    assert second == {"review_id": first["review_id"], "status": "completed", "created": False}
    assert rerun["review_id"] != first["review_id"]
    assert rerun["created"] is True


def test_new_commit_gets_a_new_review(client: TestClient, world: World) -> None:
    world.ai_will_answer(ai_answer(), ai_answer())
    first = start(client)
    world.pr = world.pr.model_copy(update={"head_sha": "c" * 40})

    assert start(client)["review_id"] != first["review_id"]


def test_failed_review_can_be_started_again(client: TestClient, world: World) -> None:
    world.ai_will_answer(PermanentAIError("refused"), ai_answer())
    first = start(client)
    review = client.get(f"/api/v1/reviews/{first['review_id']}").json()

    assert (review["status"], review["errors"]) == ("failed", ["general: refused"])
    assert start(client)["created"] is True


def test_unexpected_error_does_not_leave_a_running_review(client: TestClient, world: World) -> None:
    world.ai_will_answer(RuntimeError("bug with secret details"))

    review = client.get(f"/api/v1/reviews/{start(client)['review_id']}").json()

    assert (review["status"], review["errors"]) == ("failed", ["An unexpected error happened."])


def test_restart_marks_unfinished_reviews_as_failed(world: World) -> None:
    job = world.service.create(URL)  # created, but the job never runs
    assert job.job is not None

    with TestClient(create_app(world.service)) as restarted:
        review = restarted.get(f"/api/v1/reviews/{job.review.id}").json()

    assert (review["status"], review["errors"]) == ("failed", [RESTART_MESSAGE])


def test_database_refuses_an_exact_duplicate(world: World) -> None:
    world.service.create(URL)
    with world.sessions() as session:
        original = session.query(ReviewRow).one()
        names = [c.name for c in ReviewRow.__table__.columns if c.name != "id"]
        session.add(ReviewRow(**{name: getattr(original, name) for name in names}))
        with pytest.raises(IntegrityError):
            session.commit()


@pytest.mark.parametrize(
    ("error", "status", "code"),
    [
        (PullRequestNotFoundError("gone"), 404, "pull_request_not_found"),
        (AINotConfiguredError("no key"), 503, "ai_not_configured"),
    ],
)
def test_expected_errors_are_json(
    client: TestClient, world: World, error: Exception, status: int, code: str
) -> None:
    world.fetch_error = error

    response = client.post("/api/v1/reviews", json={"pull_request_url": URL})

    assert response.status_code == status
    assert response.json()["error"]["code"] == code


def test_bad_url_and_unknown_review(client: TestClient) -> None:
    bad = client.post("/api/v1/reviews", json={"pull_request_url": "https://evil.example/1"})

    assert bad.status_code == 422
    assert bad.json()["error"]["code"] == "invalid_pull_request_url"
    assert client.get("/api/v1/reviews/nope").status_code == 404
    assert client.get("/api/v1/reviews/nope/findings").status_code == 404


def test_migrations_match_the_models(database_url: str) -> None:
    command.check(alembic_config(database_url))
