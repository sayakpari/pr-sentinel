"""Parse every file of a pull request."""

from app.diff.models import FileDiff, ParsedDiff
from app.diff.parser import DiffParseError, parse_file_patch
from app.github.models import PullRequest, SkippedFile, SkipReason


def build_diff(pr: PullRequest) -> tuple[ParsedDiff, list[SkippedFile]]:
    """Return the parsed files, and the files whose patch could not be trusted."""
    parsed: list[FileDiff] = []
    skipped: list[SkippedFile] = []
    for file in pr.files:
        try:
            parsed.append(parse_file_patch(file.path, file.patch, file.previous_path))
        except DiffParseError:
            skipped.append(SkippedFile(path=file.path, reason=SkipReason.UNREADABLE_PATCH))
    return ParsedDiff(tuple(parsed)), skipped
