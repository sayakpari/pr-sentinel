"""The parsed form of a diff."""

from dataclasses import dataclass, field
from enum import StrEnum


class LineKind(StrEnum):
    ADDED = "added"
    REMOVED = "removed"
    CONTEXT = "context"


@dataclass(frozen=True, slots=True)
class DiffLine:
    kind: LineKind
    text: str
    old_line: int | None  # None for an added line: it does not exist in the old file
    new_line: int | None  # None for a removed line: it does not exist in the new file


@dataclass(frozen=True, slots=True)
class Hunk:
    """One continuous block of changes, with a few unchanged lines around it."""

    header: str
    lines: tuple[DiffLine, ...]


@dataclass(frozen=True, slots=True)
class FileDiff:
    path: str
    hunks: tuple[Hunk, ...]
    previous_path: str | None = None


@dataclass(frozen=True)
class ParsedDiff:
    """All files of a pull request. This is the only source of truth for line numbers."""

    files: tuple[FileDiff, ...]
    _added_lines: dict[str, frozenset[int]] = field(init=False, repr=False, compare=False)

    def __post_init__(self) -> None:
        added = {
            file.path: frozenset(
                line.new_line
                for hunk in file.hunks
                for line in hunk.lines
                if line.kind is LineKind.ADDED and line.new_line is not None
            )
            for file in self.files
        }
        object.__setattr__(self, "_added_lines", added)

    def get_file(self, path: str) -> FileDiff | None:
        return next((file for file in self.files if file.path == path), None)

    def is_changed_line(self, file_path: str, line: int) -> bool:
        """True if this line of the new file was added or modified by the pull request."""
        return line in self._added_lines.get(file_path, frozenset())
