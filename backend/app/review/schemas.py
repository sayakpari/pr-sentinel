"""The finding format. A candidate comes from the AI; a finding is decided by our code."""

from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

LineNumber = Annotated[int, Field(ge=0, le=10_000_000)]


class Category(StrEnum):
    SECURITY = "security"
    BUG = "bug"
    RELIABILITY = "reliability"
    TESTING = "testing"


class Severity(StrEnum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class ValidationStatus(StrEnum):
    ACCEPTED = "accepted"
    ADVISORY = "advisory"
    REJECTED = "rejected"


class ReviewStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    PARTIAL = "partial"
    FAILED = "failed"


class FindingCandidate(BaseModel):
    """What the AI may say. `extra="forbid"` refuses any attempt to set a trusted field."""

    model_config = ConfigDict(extra="forbid")

    category: Category
    severity: Severity
    title: str = Field(min_length=1, max_length=300)
    file_path: str = Field(max_length=1_000)
    start_line: LineNumber
    end_line: LineNumber
    explanation: str = Field(max_length=5_000)
    evidence: str = Field(max_length=5_000, description="Code copied exactly from the diff.")
    suggested_fix: str | None = Field(max_length=5_000)
    confidence: float = Field(ge=0, le=1)


class CandidateList(BaseModel):
    """The full answer of a reviewer. An empty list is a good answer."""

    model_config = ConfigDict(extra="forbid")

    findings: list[FindingCandidate] = Field(max_length=50)


class Finding(FindingCandidate):
    """A candidate after our checks. Only our code creates this."""

    finding_id: str
    is_on_changed_line: bool
    validation_status: ValidationStatus
    rejection_reason: str | None = None
    agent_name: str
    prompt_version: str
