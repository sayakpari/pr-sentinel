import pytest
from fastapi.testclient import TestClient

from app.ai.fake_provider import ScriptedProvider
from app.ai.provider import PermanentAIError
from app.core.rate_limit import RateLimiter
from app.main import create_app
from app.web.pages import load_examples
from tests.factories import ai_answer, candidate_data
from tests.integration.conftest import URL, World

ATTACK = "<script>alert(1)</script>"


def test_home_page(client: TestClient) -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert 'action="/reviews"' in response.text
    assert "script-src" not in response.headers["content-security-policy"]
    assert "default-src 'none'" in response.headers["content-security-policy"]
    assert client.get("/static/style.css").status_code == 200


def test_form_starts_a_review_and_shows_the_result(client: TestClient, world: World) -> None:
    world.ai_will_answer(
        ai_answer(
            candidate_data(suggested_fix="check count first"), candidate_data(file_path="no.py")
        )
    )

    started = client.post("/reviews", data={"pull_request_url": URL}, follow_redirects=False)
    page = client.get(started.headers["location"])

    assert started.status_code == 303
    assert page.status_code == 200
    for text in ("Division by zero", "check count first", "Findings (1)", "app.py:2", "no.py"):
        assert text in page.text
    assert "Rejected by our checks (1)" in page.text
    assert "refresh" not in page.text


def test_everything_from_outside_is_escaped(client: TestClient, world: World) -> None:
    patch = f"@@ -0,0 +1 @@\n+x = '{ATTACK}'"
    world.pr.title = ATTACK
    world.pr.files[0].patch = patch
    world.pr.files[0].path = f"{ATTACK}.py"
    world.ai_will_answer(
        ai_answer(
            candidate_data(
                title=ATTACK,
                explanation=ATTACK,
                suggested_fix=ATTACK,
                evidence=f"x = '{ATTACK}'",
                file_path=f"{ATTACK}.py",
            )
        )
    )

    page = client.post("/reviews", data={"pull_request_url": URL})

    assert "Findings (1)" in page.text
    assert "<script" not in page.text
    assert page.text.count("&lt;script&gt;") >= 6


def test_unfinished_review_updates_itself(client: TestClient, world: World) -> None:
    new = world.service.create(URL)

    page = client.get(f"/reviews/{new.review.id}")

    assert 'http-equiv="refresh"' in page.text
    assert "queued" in page.text


def test_failed_review_is_not_shown_as_no_problems(client: TestClient, world: World) -> None:
    world.ai_will_answer(PermanentAIError("refused"))

    page = client.post("/reviews", data={"pull_request_url": URL})

    assert "The review failed, so there is no result." in page.text
    assert "No problems found" not in page.text


@pytest.mark.parametrize("url", ["", f'"><{ATTACK}'])
def test_wrong_url_shows_a_message_and_keeps_the_input_safe(client: TestClient, url: str) -> None:
    page = client.post("/reviews", data={"pull_request_url": url})

    assert page.status_code == 422
    assert "Enter a GitHub pull request URL" in page.text
    assert "<script" not in page.text


def test_unknown_review_and_example(client: TestClient) -> None:
    assert client.get("/reviews/nope").status_code == 404
    assert client.get("/examples/nope").status_code == 404
    assert client.get("/examples/..%2F..%2Fconfig").status_code == 404


@pytest.mark.parametrize("path", ["/no/such/page", "/reviews"])  # /reviews only accepts POST
def test_unknown_address_shows_a_page_but_the_api_answers_json(
    client: TestClient, path: str
) -> None:
    page = client.get(path)
    api = client.get("/api/v1/nope")

    assert page.status_code == 404
    assert "There is no such page." in page.text
    assert 'action="/reviews"' in page.text
    assert api.status_code == 404
    assert api.json() == {"detail": "Not Found"}


def test_icon_exists(client: TestClient) -> None:
    assert "/static/favicon.svg" in client.get("/").text
    assert client.get("/static/favicon.svg").status_code == 200


def test_saved_examples_need_no_ai_and_no_database_entry(client: TestClient) -> None:
    examples = load_examples()

    assert examples
    for name, example in examples.items():
        page = client.get(f"/examples/{name}")
        assert page.status_code == 200
        assert "saved example" in page.text
        assert ("Sample data from the fake AI" in page.text) == (example.review.model == "fake")


def test_rate_limit_covers_the_form_and_the_api_together(world: World) -> None:
    world.ai_will_answer(ai_answer())
    with TestClient(create_app(world.service, RateLimiter(2))) as client:
        client.post("/reviews", data={"pull_request_url": URL})
        client.post("/api/v1/reviews", json={"pull_request_url": URL})
        form = client.post("/reviews", data={"pull_request_url": URL})
        api = client.post("/api/v1/reviews", json={"pull_request_url": URL})
        reading = client.get("/")

    assert (form.status_code, api.status_code, reading.status_code) == (429, 429, 200)
    assert api.json()["error"]["code"] == "too_many_requests"


def test_daily_limit_refuses_a_review_before_any_ai_call(world: World) -> None:
    provider = ScriptedProvider([ai_answer()], model="claude-haiku-5-5")
    world.provider = provider
    service = world.make_service(daily_ai_limit_usd=0.001)

    with TestClient(create_app(service, RateLimiter(100))) as client:
        response = client.post("/api/v1/reviews", json={"pull_request_url": URL})

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "daily_ai_limit_reached"
    assert provider.requests == []


def test_waiting_reviews_reserve_their_highest_cost(world: World) -> None:
    world.provider = ScriptedProvider([], model="claude-haiku-5-5")
    one_review = world.make_service(daily_ai_limit_usd=10).create(URL).review.reserved_cost_usd
    assert one_review > 0
    world.pr = world.pr.model_copy(update={"head_sha": "d" * 40})

    # The first review has not finished, so its reserve still counts. Two do not fit in 1.5.
    with pytest.raises(Exception, match="spending limit"):
        world.make_service(daily_ai_limit_usd=one_review * 1.5).create(URL)
    assert world.make_service(daily_ai_limit_usd=one_review * 2.5).create(URL).job


def test_finished_reviews_count_with_their_real_cost(world: World) -> None:
    world.provider = ScriptedProvider([ai_answer()], model="claude-haiku-5-5")
    first = world.make_service(daily_ai_limit_usd=10).create(URL)
    assert first.job
    first.job()
    world.pr = world.pr.model_copy(update={"head_sha": "d" * 40})

    limit = first.review.reserved_cost_usd * 1.5
    assert world.make_service(daily_ai_limit_usd=limit).create(URL).job


def test_model_with_unknown_price_is_refused(world: World) -> None:
    world.provider = ScriptedProvider([], model="brand-new-model")

    with pytest.raises(Exception, match="price"):
        world.service.create(URL)
