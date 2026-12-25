"""Split a large diff into parts that are small enough for one AI request."""

from dataclasses import dataclass

from app.diff.models import DiffLine, FileDiff, Hunk, LineKind, ParsedDiff

_MARKERS = {LineKind.ADDED: "+", LineKind.REMOVED: "-", LineKind.CONTEXT: " "}


@dataclass(frozen=True, slots=True)
class Chunk:
    text: str
    file_paths: tuple[str, ...]


def render_line(line: DiffLine) -> str:
    """Show the new line number beside the code. A removed line has none."""
    number = "" if line.new_line is None else str(line.new_line)
    return f"{number:>6} {_MARKERS[line.kind]} {line.text}"


def _render_section(path: str, hunk_header: str, lines: list[str]) -> str:
    # repr() keeps a strange file name, for example one with a newline in it, on one line.
    return "\n".join([f"File: {path if path.isprintable() else repr(path)}", hunk_header, *lines])


def _split_hunk(path: str, hunk: Hunk, max_chars: int) -> list[str]:
    """Render a hunk in one or more sections. Line numbers are already fixed, so none are lost."""
    sections: list[str] = []
    current: list[str] = []
    size = overhead = len(_render_section(path, hunk.header, []))
    for line in hunk.lines:
        rendered = render_line(line)
        if current and size + len(rendered) + 1 > max_chars:
            sections.append(_render_section(path, hunk.header, current))
            current, size = [], overhead
        current.append(rendered)
        size += len(rendered) + 1
    if current:
        sections.append(_render_section(path, hunk.header, current))
    return sections


def split_into_chunks(diff: ParsedDiff, max_chars: int = 24_000) -> list[Chunk]:
    """Pack hunks into chunks in order. A single line longer than the limit is kept whole."""
    chunks: list[Chunk] = []
    texts: list[str] = []
    paths: list[str] = []
    size = 0

    def close_chunk() -> None:
        if texts:
            chunks.append(Chunk("\n\n".join(texts), tuple(dict.fromkeys(paths))))
            texts.clear()
            paths.clear()

    for file in diff.files:
        for hunk in file.hunks:
            for section in _split_hunk(file.path, hunk, max_chars):
                if texts and size + len(section) + 2 > max_chars:
                    close_chunk()
                    size = 0
                texts.append(section)
                paths.append(file.path)
                size += len(section) + 2
    close_chunk()
    return chunks


def render_context(file: FileDiff, start_line: int, end_line: int, around: int = 3) -> str:
    """Show the diff lines near a finding, for people to read."""
    first, last = start_line - around, end_line + around
    shown: list[str] = []
    for hunk in file.hunks:
        position = 0  # a removed line uses the position of the line before it
        for line in hunk.lines:
            position = line.new_line if line.new_line is not None else position
            if first <= position <= last:
                shown.append(render_line(line))
    return "\n".join(shown)
