"""Create reviews, run them in the background and read them back."""

import logging
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, time

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from app.ai.provider import AIProvider, Usage
from app.ai.reviewer import GENERAL_REVIEWER, Agent, prompt_versions
from app.core.errors import AppError
from app.db.models import FindingRow, ReviewRow, utc_now
from app.diff.chunker import render_context
from app.diff.models import ParsedDiff
from app.github.models import PullRequest, PullRequestRef
from app.github.url import parse_pr_url
from app.review.budget import check_daily_limit, highest_cost_usd
from app.review.pipeline import ReviewResult, run_review
from app.review.schemas import Finding, ReviewStatus

logger = logging.getLogger(__name__)

RESTART_MESSAGE = "The server restarted while this review was running. Start it again."


class ReviewNotFoundError(AppError):
    code = "review_not_found"
    http_status = 404


@dataclass(frozen=True)
class NewReview:
    """`job` runs the review. It is None when the same review already exists."""

    review: ReviewRow
    job: Callable[[], None] | None


class ReviewService:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        fetch_pull_request: Callable[[PullRequestRef], PullRequest],
        provider_factory: Callable[[], AIProvider],
        agents: tuple[Agent, ...] = (GENERAL_REVIEWER,),
        max_parallel_ai_calls: int = 4,
        daily_ai_limit_usd: float = 0.50,
    ) -> None:
        self._sessions = session_factory
        self._fetch = fetch_pull_request
        self._make_provider = provider_factory
        self._agents = agents
        self._prompt_version = prompt_versions(agents)
        self._max_parallel_ai_calls = max_parallel_ai_calls
        self._daily_ai_limit_usd = daily_ai_limit_usd
        self._create_lock = threading.Lock()

    def create(self, url: str, *, rerun: bool = False) -> NewReview:
        ref = parse_pr_url(url)
        provider = self._make_provider()
        # Fetched here, once. The background job reviews exactly this snapshot, even if someone
        # pushes a new commit in the meantime.
        pr = self._fetch(ref)

        # One at a time. Otherwise two requests could both see room in the budget for one review.
        with self._create_lock, self._sessions() as session:
            latest = self._find_latest(session, pr, provider.model)
            if latest and not rerun and latest.status != ReviewStatus.FAILED:
                return NewReview(latest, None)
            reserved = highest_cost_usd(pr, self._agents, provider.model)
            check_daily_limit(reserved, _spent_today_usd(session), self._daily_ai_limit_usd)
            review = ReviewRow(
                reserved_cost_usd=reserved,
                repository=_repository_key(ref),
                pr_number=ref.number,
                pr_url=ref.url,
                pr_title=pr.title,
                base_sha=pr.base_sha,
                head_sha=pr.head_sha,
                model=provider.model,
                prompt_version=self._prompt_version,
                run_number=latest.run_number + 1 if latest else 1,
                status=ReviewStatus.QUEUED,
                skipped_files=[file.model_dump(mode="json") for file in pr.skipped_files],
                unlisted_file_count=pr.unlisted_file_count,
            )
            session.add(review)
            try:
                session.commit()
            except IntegrityError:
                # Another request created the same review a moment ago. Use that one.
                session.rollback()
                winner = self._find_latest(session, pr, provider.model)
                if winner is None:
                    raise
                return NewReview(winner, None)
        return NewReview(review, lambda: self._run(review.id, pr, provider))

    def get(self, review_id: str) -> ReviewRow:
        with self._sessions() as session:
            review = session.get(ReviewRow, review_id)
        if review is None:
            raise ReviewNotFoundError("There is no review with this ID.")
        return review

    def get_findings(self, review_id: str) -> Sequence[FindingRow]:
        self.get(review_id)
        query = select(FindingRow).where(FindingRow.review_id == review_id)
        with self._sessions() as session:
            return session.scalars(query.order_by(FindingRow.position)).all()

    def count_findings(self, review_id: str) -> dict[str, int]:
        query = select(FindingRow.validation_status, func.count()).group_by(
            FindingRow.validation_status
        )
        with self._sessions() as session:
            rows = session.execute(query.where(FindingRow.review_id == review_id)).all()
        return {status: count for status, count in rows}

    def fail_interrupted_reviews(self) -> int:
        """Call this once at startup. A background task cannot survive a restart."""
        unfinished = [ReviewStatus.QUEUED, ReviewStatus.RUNNING]
        with self._sessions.begin() as session:
            ids = session.scalars(
                update(ReviewRow)
                .where(ReviewRow.status.in_(unfinished))
                .values(status=ReviewStatus.FAILED, errors=[RESTART_MESSAGE], finished_at=utc_now())
                .returning(ReviewRow.id)
            ).all()
        return len(ids)

    def _find_latest(self, session: Session, pr: PullRequest, model: str) -> ReviewRow | None:
        return session.scalars(
            select(ReviewRow)
            .where(
                ReviewRow.repository == _repository_key(pr.ref),
                ReviewRow.pr_number == pr.ref.number,
                ReviewRow.head_sha == pr.head_sha,
                ReviewRow.model == model,
                ReviewRow.prompt_version == self._prompt_version,
            )
            .order_by(ReviewRow.run_number.desc())
            .limit(1)
        ).first()

    def _run(self, review_id: str, pr: PullRequest, provider: AIProvider) -> None:
        self._set_status(review_id, ReviewStatus.RUNNING)
        try:
            run_review(
                pr,
                provider,
                self._agents,
                save=lambda result: self._save(review_id, result),
                max_concurrency=self._max_parallel_ai_calls,
            )
        except Exception:
            # Without this, an unexpected bug would leave the review "running" for ever.
            logger.exception("Review %s stopped because of an unexpected error", review_id)
            failed = ReviewResult(
                ReviewStatus.FAILED,
                errors=["An unexpected error happened."],
                usage=Usage(cost_usd=None),  # unknown, so the daily limit counts the reserve
            )
            self._save(review_id, failed)

    def _set_status(self, review_id: str, status: ReviewStatus) -> None:
        with self._sessions.begin() as session:
            session.get_one(ReviewRow, review_id).status = status

    def _save(self, review_id: str, result: ReviewResult) -> None:
        """Save the findings and the final status together, so nobody sees half a result."""
        with self._sessions.begin() as session:
            review = session.get_one(ReviewRow, review_id)
            review.findings = [
                _finding_row(index, finding, result.diff)
                for index, finding in enumerate(result.findings)
            ]
            review.status = result.status
            review.errors = result.errors
            if result.skipped_files:
                review.skipped_files = [
                    file.model_dump(mode="json") for file in result.skipped_files
                ]
            _set_usage(review, result.usage)
            review.finished_at = utc_now()


def _spent_today_usd(session: Session) -> float:
    """Finished reviews count with their real cost, all others with their highest possible cost."""
    midnight = datetime.combine(utc_now().date(), time.min)
    cost = func.coalesce(ReviewRow.cost_usd, ReviewRow.reserved_cost_usd)
    query = select(func.coalesce(func.sum(cost), 0.0)).where(ReviewRow.created_at >= midnight)
    return float(session.scalar(query) or 0.0)


def _repository_key(ref: PullRequestRef) -> str:
    # GitHub ignores upper and lower case in names, so "Pallets/Click" is the same repository.
    return f"{ref.owner}/{ref.repo}".lower()


def _set_usage(review: ReviewRow, usage: Usage) -> None:
    review.ai_calls = usage.calls
    review.input_tokens = usage.input_tokens
    review.output_tokens = usage.output_tokens
    review.ai_duration_ms = usage.duration_ms
    review.cost_usd = usage.cost_usd


def _finding_row(position: int, finding: Finding, diff: ParsedDiff) -> FindingRow:
    file = diff.get_file(finding.file_path)
    context = render_context(file, finding.start_line, finding.end_line) if file else ""
    return FindingRow(**finding.model_dump(), position=position, code_context=context)
