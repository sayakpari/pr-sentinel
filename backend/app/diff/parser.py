"""Turn GitHub's patch text into lines with real old and new line numbers.

A patch is a list of hunks. Each hunk starts with a header such as `@@ -10,3 +12,4 @@`:
the old part starts at line 10 and has 3 lines, the new part starts at line 12 and has 4.
Every following line starts with one character: `+` added, `-` removed, space unchanged.
"""

import re

from app.diff.models import DiffLine, FileDiff, Hunk, LineKind

# The count is left out when it is 1, for example `@@ -1 +1 @@`.
_HUNK_HEADER = re.compile(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@(?: .*)?", re.DOTALL)


class DiffParseError(ValueError):
    """The patch does not match its own hunk headers, so its line numbers cannot be trusted."""


def parse_file_patch(path: str, patch: str, previous_path: str | None = None) -> FileDiff:
    # Split only on "\n". `splitlines()` also splits on characters such as form feed,
    # which can appear inside a line of code and would shift every later line number.
    lines = patch.split("\n")
    hunks: list[Hunk] = []
    index = 0

    while index < len(lines):
        if lines[index] == "" and index == len(lines) - 1:
            break  # the patch was empty or ended with a newline
        hunk, index = _parse_hunk(path, lines, index)
        hunks.append(hunk)

    return FileDiff(path=path, hunks=tuple(hunks), previous_path=previous_path)


def _parse_hunk(path: str, lines: list[str], index: int) -> tuple[Hunk, int]:
    """Read one hunk that starts at `index`. Return it and the index after its last line."""
    header = lines[index]
    match = _HUNK_HEADER.fullmatch(header)
    if match is None:
        raise DiffParseError(f"{path}: expected a hunk header at patch line {index + 1}")

    old_line, new_line = int(match[1]), int(match[3])
    # The header says how many lines to expect. Counting them, instead of looking for the next
    # "@@", means that code which itself looks like a diff cannot confuse the parser.
    old_left = int(match[2]) if match[2] is not None else 1
    new_left = int(match[4]) if match[4] is not None else 1
    index += 1
    parsed: list[DiffLine] = []

    while old_left > 0 or new_left > 0:
        if index >= len(lines):
            raise DiffParseError(f"{path}: the patch ends in the middle of a hunk")
        raw = lines[index]
        index += 1
        marker, text = raw[:1], raw[1:]

        if marker == "+":
            parsed.append(DiffLine(LineKind.ADDED, text, None, new_line))
            new_line, new_left = new_line + 1, new_left - 1
        elif marker == "-":
            parsed.append(DiffLine(LineKind.REMOVED, text, old_line, None))
            old_line, old_left = old_line + 1, old_left - 1
        elif marker in (" ", ""):  # some tools remove the space from an empty unchanged line
            parsed.append(DiffLine(LineKind.CONTEXT, text, old_line, new_line))
            old_line, old_left = old_line + 1, old_left - 1
            new_line, new_left = new_line + 1, new_left - 1
        elif marker == "\\":
            continue  # "\ No newline at end of file" is a note, not a line of code
        else:
            raise DiffParseError(f"{path}: unexpected text at patch line {index}")

        if old_left < 0 or new_left < 0:
            raise DiffParseError(f"{path}: a hunk has more lines than its header says")

    # The same note can also come after the last counted line.
    while index < len(lines) and lines[index].startswith("\\"):
        index += 1
    return Hunk(header=header, lines=tuple(parsed)), index
