"""Review routes. They only translate between HTTP and the review service."""

from datetime import datetime
from typing import Annotated, cast

from fastapi import APIRouter, BackgroundTasks, Depends, Request
from pydantic import BaseModel, ConfigDict

from app.core.rate_limit import RateLimiter
from app.db.models import ReviewRow
from app.github.models import SkippedFile
from app.review.schemas import Finding, ReviewStatus, ValidationStatus
from app.review.service import ReviewService

router = APIRouter(prefix="/api/v1/reviews", tags=["reviews"])


def get_review_service(request: Request) -> ReviewService:
    return cast(ReviewService, request.app.state.review_service)


Service = Annotated[ReviewService, Depends(get_review_service)]


class CreateReviewRequest(BaseModel):
    pull_request_url: str
    rerun: bool = False


class CreateReviewResponse(BaseModel):
    review_id: str
    status: ReviewStatus
    created: bool


class ReviewResponse(BaseModel):
    review_id: str
    status: ReviewStatus
    pr_url: str
    pr_title: str
    base_sha: str
    head_sha: str
    model: str
    prompt_version: str
    run_number: int
    finding_counts: dict[ValidationStatus, int]
    errors: list[str]
    skipped_files: list[SkippedFile]
    unlisted_file_count: int
    ai_calls: int
    input_tokens: int
    output_tokens: int
    ai_duration_ms: int
    estimated_cost_usd: float | None
    created_at: datetime
    finished_at: datetime | None


class FindingResponse(Finding):
    model_config = ConfigDict(from_attributes=True, extra="ignore")

    code_context: str


def limit_requests(request: Request) -> None:
    """Every start counts, because even a repeated one uses our GitHub request limit."""
    visitor = request.client.host if request.client else "unknown"
    cast(RateLimiter, request.app.state.rate_limiter).check(visitor)


@router.post("", status_code=202, dependencies=[Depends(limit_requests)])
def create_review(
    body: CreateReviewRequest, service: Service, background_tasks: BackgroundTasks
) -> CreateReviewResponse:
    """Start a review, or return the existing one for the same commit, model and prompt."""
    new = service.create(body.pull_request_url, rerun=body.rerun)
    if new.job is not None:
        background_tasks.add_task(new.job)
    return CreateReviewResponse(
        review_id=new.review.id,
        status=ReviewStatus(new.review.status),
        created=new.job is not None,
    )


@router.get("/{review_id}")
def get_review(review_id: str, service: Service) -> ReviewResponse:
    return read_review(service, review_id)


@router.get("/{review_id}/findings")
def get_findings(
    review_id: str, service: Service, status: ValidationStatus | None = None
) -> list[FindingResponse]:
    """All findings, including rejected ones with their reason. Filter with `status`."""
    findings = read_findings(service, review_id)
    return [item for item in findings if status is None or item.validation_status == status]


def read_review(service: ReviewService, review_id: str) -> ReviewResponse:
    return _to_response(service.get(review_id), service.count_findings(review_id))


def read_findings(service: ReviewService, review_id: str) -> list[FindingResponse]:
    return [FindingResponse.model_validate(row) for row in service.get_findings(review_id)]


def _to_response(row: ReviewRow, counts: dict[str, int]) -> ReviewResponse:
    return ReviewResponse(
        review_id=row.id,
        status=ReviewStatus(row.status),
        pr_url=row.pr_url,
        pr_title=row.pr_title,
        base_sha=row.base_sha,
        head_sha=row.head_sha,
        model=row.model,
        prompt_version=row.prompt_version,
        run_number=row.run_number,
        finding_counts={status: counts.get(status, 0) for status in ValidationStatus},
        errors=row.errors,
        skipped_files=[SkippedFile.model_validate(file) for file in row.skipped_files],
        unlisted_file_count=row.unlisted_file_count,
        ai_calls=row.ai_calls,
        input_tokens=row.input_tokens,
        output_tokens=row.output_tokens,
        ai_duration_ms=row.ai_duration_ms,
        estimated_cost_usd=row.cost_usd,
        created_at=row.created_at,
        finished_at=row.finished_at,
    )
