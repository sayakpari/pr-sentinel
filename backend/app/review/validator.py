"""Check every AI finding against the real diff. This is normal code, not another AI call.

The idea: a model can invent a line number, but it cannot invent code that is really in the diff.
So we search the diff for the quoted evidence, and take the line numbers from the place we find it.
"""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from itertools import chain
from uuid import uuid4

from app.diff.models import DiffLine, FileDiff, Hunk, LineKind, ParsedDiff
from app.review.schemas import Finding, FindingCandidate, ValidationStatus

FILE_NOT_IN_DIFF = "The file is not in the reviewed diff."
EVIDENCE_TOO_SHORT = "The quoted evidence is too short to check."
EVIDENCE_NOT_FOUND = "The quoted evidence is not in the diff of this file."

MIN_EVIDENCE_CHARS = 3


@dataclass(frozen=True, slots=True)
class _CodeLine:
    text: str
    new_line: int  # a removed line has no new number, so it uses its nearest neighbour's
    is_changed: bool


@dataclass(frozen=True, slots=True)
class Location:
    start_line: int
    end_line: int
    is_changed: bool


def validate(
    candidate: FindingCandidate, diff: ParsedDiff, *, agent_name: str, prompt_version: str
) -> Finding:
    """Turn a candidate into a finding that is accepted, advisory or rejected."""
    location: Location | None = None
    reason: str | None = None

    file = diff.get_file(candidate.file_path)
    if file is None:
        reason = FILE_NOT_IN_DIFF
    elif len("".join(candidate.evidence.split())) < MIN_EVIDENCE_CHARS:
        reason = EVIDENCE_TOO_SHORT
    else:
        location = locate_evidence(file, candidate.evidence, near_line=candidate.start_line)
        if location is None:
            reason = EVIDENCE_NOT_FOUND

    values = candidate.model_dump()
    if location is None:
        status = ValidationStatus.REJECTED
    else:
        status = ValidationStatus.ACCEPTED if location.is_changed else ValidationStatus.ADVISORY
        values.update(start_line=location.start_line, end_line=location.end_line)

    return Finding(
        **values,
        finding_id=uuid4().hex,
        is_on_changed_line=location is not None and location.is_changed,
        validation_status=status,
        rejection_reason=reason,
        agent_name=agent_name,
        prompt_version=prompt_version,
    )


def locate_evidence(file: FileDiff, evidence: str, *, near_line: int) -> Location | None:
    """Find the evidence in the diff. If it is there more than once, use the closest place."""
    wanted = [text for line in evidence.splitlines() if (text := _normalise(line))]
    if not wanted:
        return None
    places = [
        place
        for hunk in file.hunks
        for version in _versions(hunk)
        for place in _matches(version, wanted)
    ]
    if not places:
        return None
    return min(places, key=lambda place: (_distance(place, near_line), not place.is_changed))


def _versions(hunk: Hunk) -> Iterator[list[_CodeLine]]:
    """The new code, the old code, and both mixed as shown in the diff.

    Evidence may quote any of them. Quoting removed code is how a model reports a deleted check.
    """
    lines = [
        _CodeLine(text, _nearest_new_line(hunk.lines, index), line.kind is not LineKind.CONTEXT)
        for index, line in enumerate(hunk.lines)
        if (text := _normalise(line.text))
    ]
    kinds = [line.kind for line in hunk.lines if _normalise(line.text)]
    pairs = list(zip(lines, kinds, strict=True))
    yield [line for line, kind in pairs if kind is not LineKind.REMOVED]
    yield [line for line, kind in pairs if kind is not LineKind.ADDED]
    yield lines


def _nearest_new_line(lines: Sequence[DiffLine], index: int) -> int:
    """The line's own new number or, for a removed line, the next one (else the previous one)."""
    for position in chain(range(index, len(lines)), range(index - 1, -1, -1)):
        new_line = lines[position].new_line
        if new_line is not None:
            return new_line
    return 1  # everything was removed, so the new file has no lines at all


def _matches(lines: list[_CodeLine], wanted: list[str]) -> Iterator[Location]:
    """Slide a window over the code. Each wanted line must be inside the line at its position."""
    for start in range(len(lines) - len(wanted) + 1):
        window = lines[start : start + len(wanted)]
        if all(text in line.text for text, line in zip(wanted, window, strict=True)):
            yield Location(
                start_line=window[0].new_line,
                end_line=window[-1].new_line,
                is_changed=any(line.is_changed for line in window),
            )


def _normalise(text: str) -> str:
    """Ignore differences in spaces, because models often change indentation."""
    return " ".join(text.split())


def _distance(place: Location, line: int) -> int:
    if place.start_line <= line <= place.end_line:
        return 0
    return min(abs(place.start_line - line), abs(place.end_line - line))
