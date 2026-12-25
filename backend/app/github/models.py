"""What we keep from GitHub's answers."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict


class SkipReason(StrEnum):
    NOT_PYTHON = "not_python"
    DELETED = "deleted"
    RENAMED_WITHOUT_CHANGES = "renamed_without_changes"
    BINARY_OR_EMPTY = "binary_or_empty"
    PATCH_NOT_PROVIDED = "patch_not_provided"
    TOO_MANY_FILES = "too_many_files"
    DIFF_TOO_LARGE = "diff_too_large"
    UNREADABLE_PATCH = "unreadable_patch"


class PullRequestRef(BaseModel):
    """Which pull request we mean."""

    model_config = ConfigDict(frozen=True)

    owner: str
    repo: str
    number: int

    @property
    def url(self) -> str:
        return f"https://github.com/{self.owner}/{self.repo}/pull/{self.number}"


class ChangedFile(BaseModel):
    """A file we will review. `patch` is always real text."""

    path: str
    previous_path: str | None = None
    status: str
    patch: str


class SkippedFile(BaseModel):
    path: str
    reason: SkipReason


class PullRequest(BaseModel):
    ref: PullRequestRef
    title: str
    base_sha: str
    head_sha: str
    files: list[ChangedFile]
    skipped_files: list[SkippedFile] = []
    # GitHub lists a limited number of files. This counts the ones we never saw.
    unlisted_file_count: int = 0
