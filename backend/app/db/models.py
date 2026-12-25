"""Database tables."""

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from sqlalchemy import (
    JSON,
    DateTime,
    Dialect,
    ForeignKey,
    String,
    Text,
    TypeDecorator,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utc_now() -> datetime:
    return datetime.now(UTC)


class UtcDateTime(TypeDecorator[datetime]):
    """SQLite forgets the time zone. We always store UTC, so we add it back when reading."""

    impl = DateTime
    cache_ok = True

    def process_result_value(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        return value.replace(tzinfo=UTC) if value is not None else None


class Base(DeclarativeBase):
    pass


class ReviewRow(Base):
    __tablename__ = "reviews"
    # The database itself refuses a duplicate, even if two requests arrive at the same moment.
    __table_args__ = (
        UniqueConstraint(
            "repository",
            "pr_number",
            "head_sha",
            "model",
            "prompt_version",
            "run_number",
            name="uq_reviews_same_input",
        ),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: uuid4().hex)
    repository: Mapped[str] = mapped_column(String(150))  # lower case "owner/repo"
    pr_number: Mapped[int]
    pr_url: Mapped[str] = mapped_column(String(300))
    pr_title: Mapped[str] = mapped_column(Text)
    base_sha: Mapped[str] = mapped_column(String(64))
    head_sha: Mapped[str] = mapped_column(String(64))
    model: Mapped[str] = mapped_column(String(100))
    prompt_version: Mapped[str] = mapped_column(String(200))
    run_number: Mapped[int]

    status: Mapped[str] = mapped_column(String(20), index=True)
    errors: Mapped[list[str]] = mapped_column(JSON, default=list)
    skipped_files: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)
    unlisted_file_count: Mapped[int] = mapped_column(default=0)

    ai_calls: Mapped[int] = mapped_column(default=0)
    input_tokens: Mapped[int] = mapped_column(default=0)
    output_tokens: Mapped[int] = mapped_column(default=0)
    ai_duration_ms: Mapped[int] = mapped_column(default=0)
    cost_usd: Mapped[float | None]  # set when the review has finished
    reserved_cost_usd: Mapped[float] = mapped_column(default=0.0)  # highest possible cost

    created_at: Mapped[datetime] = mapped_column(UtcDateTime, default=utc_now)
    finished_at: Mapped[datetime | None] = mapped_column(UtcDateTime)

    findings: Mapped[list["FindingRow"]] = relationship(
        back_populates="review", cascade="all, delete-orphan", order_by="FindingRow.position"
    )


class FindingRow(Base):
    __tablename__ = "findings"

    finding_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    review_id: Mapped[str] = mapped_column(ForeignKey("reviews.id"), index=True)
    position: Mapped[int]
    category: Mapped[str] = mapped_column(String(20))
    severity: Mapped[str] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(Text)
    file_path: Mapped[str] = mapped_column(Text)
    start_line: Mapped[int]
    end_line: Mapped[int]
    explanation: Mapped[str] = mapped_column(Text)
    evidence: Mapped[str] = mapped_column(Text)
    suggested_fix: Mapped[str | None] = mapped_column(Text)
    confidence: Mapped[float]
    is_on_changed_line: Mapped[bool]
    validation_status: Mapped[str] = mapped_column(String(20))
    rejection_reason: Mapped[str | None] = mapped_column(Text)
    agent_name: Mapped[str] = mapped_column(String(50))
    prompt_version: Mapped[str] = mapped_column(String(100))
    code_context: Mapped[str] = mapped_column(Text, default="")  # diff lines shown in the UI

    review: Mapped[ReviewRow] = relationship(back_populates="findings")
