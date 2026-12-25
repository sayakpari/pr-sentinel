"""The web pages. Jinja2 escapes every value, because all of them come from strangers."""

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any

from fastapi import APIRouter, BackgroundTasks, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from app.api.reviews import (
    FindingResponse,
    ReviewResponse,
    Service,
    limit_requests,
    read_findings,
    read_review,
)
from app.config import get_settings
from app.core.errors import AppError
from app.review.schemas import ReviewStatus, Severity, ValidationStatus
from app.review.service import ReviewNotFoundError

WEB_FOLDER = Path(__file__).parent
router = APIRouter(include_in_schema=False)
templates = Jinja2Templates(directory=WEB_FOLDER / "templates")

# A second wall behind the escaping: the browser runs no scripts at all on these pages.
SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'none'; style-src 'self'; img-src 'self'; "
    "form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


class PageNotFoundError(AppError):
    code = "page_not_found"
    http_status = 404


class Example(BaseModel):
    """A finished review saved as a file, so it can be shown without any AI call."""

    review: ReviewResponse
    findings: list[FindingResponse]


@lru_cache
def load_examples() -> dict[str, Example]:
    return {
        path.stem: Example.model_validate_json(path.read_text(encoding="utf-8"))
        for path in sorted((WEB_FOLDER / "examples").glob("*.json"))
    }


def render(request: Request, name: str, status_code: int = 200, **values: Any) -> HTMLResponse:
    return templates.TemplateResponse(
        request, name, values, status_code=status_code, headers=SECURITY_HEADERS
    )


def render_home(request: Request, error: AppError | None = None, url: str = "") -> HTMLResponse:
    return render(
        request,
        "home.html",
        status_code=error.http_status if error else 200,
        error=error.message if error else None,
        url=url,
        examples=load_examples(),
        uses_fake_ai=get_settings().ai_provider == "fake",
    )


def render_review(
    request: Request, review: ReviewResponse, findings: list[FindingResponse], *, is_example: bool
) -> HTMLResponse:
    order = list(Severity)
    findings = sorted(findings, key=lambda item: order.index(item.severity))
    groups = {
        status.value: [item for item in findings if item.validation_status is status]
        for status in ValidationStatus
    }
    return render(
        request,
        "review.html",
        review=review,
        groups=groups,
        is_example=is_example,
        is_unfinished=review.status in (ReviewStatus.QUEUED, ReviewStatus.RUNNING),
    )


@router.get("/")
def home(request: Request) -> HTMLResponse:
    return render_home(request)


@router.post("/reviews")
def start_review(
    request: Request,
    service: Service,
    background_tasks: BackgroundTasks,
    pull_request_url: Annotated[str, Form(max_length=500)] = "",
) -> Response:
    try:
        limit_requests(request)
        new = service.create(pull_request_url)
    except AppError as error:
        return render_home(request, error, pull_request_url)
    if new.job is not None:
        background_tasks.add_task(new.job)
    # 303 makes the browser open the review with GET, so a page refresh does not start it again.
    return RedirectResponse(f"/reviews/{new.review.id}", status_code=303)


@router.get("/reviews/{review_id}")
def show_review(request: Request, review_id: str, service: Service) -> HTMLResponse:
    try:
        review = read_review(service, review_id)
        findings = read_findings(service, review_id)
    except AppError as error:
        return render_home(request, error)
    return render_review(request, review, findings, is_example=False)


@router.get("/examples/{name}")
def show_example(request: Request, name: str) -> HTMLResponse:
    # The name is only looked up in a dictionary. It is never used as a file path.
    example = load_examples().get(name)
    if example is None:
        return render_home(request, ReviewNotFoundError("There is no such example."))
    return render_review(request, example.review, example.findings, is_example=True)
