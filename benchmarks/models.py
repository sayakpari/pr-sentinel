"""The shape of a benchmark case."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.github.models import ChangedFile, PullRequest, PullRequestRef
from app.review.schemas import Category


class BugLocation(BaseModel):
    """Where the bug is, in line numbers of the new (buggy) file."""

    file_path: str
    start_line: int
    end_line: int


class Case(BaseModel):
    model_config = ConfigDict(extra="forbid")

    case_id: str
    kind: Literal["buggy", "clean"]
    split: Literal["development", "test"]
    repository: str
    licence: str
    source_commit: str = Field(description="The real fix, or the ordinary commit for a clean case.")
    parent_commit: str
    commit_date: str
    category: Category | None  # None for a clean case
    description: str
    bug_locations: list[BugLocation]
    pr_title: str = Field(description="Neutral, so it gives no clue.")
    files: list[ChangedFile]
    # The author's final decision, made with AI notes. It does not mean an independent verification.
    reviewer_verified: bool = False
    # An AI checked the case and the author did not. This is never a decision of the author.
    ai_checked: bool = False

    @property
    def is_final(self) -> bool:
        return self.reviewer_verified or self.ai_checked

    def as_pull_request(self) -> PullRequest:
        owner, repo = self.repository.split("/")
        return PullRequest(
            ref=PullRequestRef(owner=owner, repo=repo, number=1),
            title=self.pr_title,
            base_sha=self.source_commit if self.kind == "buggy" else self.parent_commit,
            head_sha=self.parent_commit if self.kind == "buggy" else self.source_commit,
            files=self.files,
        )
