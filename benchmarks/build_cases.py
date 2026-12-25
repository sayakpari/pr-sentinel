"""Build the benchmark cases from real commits listed in `case_sources.json`.

    python ../benchmarks/build_cases.py <folder with cloned repositories>

A buggy case is a real bug fix in reverse: the diff goes from the fixed code back to the buggy
code. This script only runs `git diff`. It never runs any code from those repositories.
"""

import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent / "backend")]

from app.diff.models import DiffLine, Hunk, LineKind  # noqa: E402
from app.diff.parser import parse_file_patch  # noqa: E402
from app.github.models import ChangedFile  # noqa: E402
from benchmarks.models import BugLocation, Case  # noqa: E402

MARKERS = {LineKind.ADDED: "+", LineKind.REMOVED: "-", LineKind.CONTEXT: " "}


def git(repo: Path, *args: str) -> str:
    command = ["git", "-C", str(repo), *args]
    return subprocess.run(command, capture_output=True, check=True).stdout.decode()  # noqa: S603


def patch_line(line: DiffLine) -> str:
    """Write one patch line. A comment at the end of a removed line can also explain the bug."""
    text = line.text
    if line.kind is LineKind.REMOVED:
        text = re.sub(r"\s{2,}#.*$", "", text)
    return MARKERS[line.kind] + text


def is_clue(line: DiffLine, clues: list[str]) -> bool:
    """Removed comments and documentation of the fix often explain the bug, so they must go."""
    if line.kind is not LineKind.REMOVED:
        return False
    return line.text.strip().startswith("#") or any(clue in line.text for clue in clues)


def remove_clues(hunks: tuple[Hunk, ...], clues: list[str]) -> str:
    """Write the patch again without clue lines. New line numbers never change."""
    output: list[str] = []
    dropped = 0
    for hunk in hunks:
        kept = [line for line in hunk.lines if not is_clue(line, clues)]
        old_numbers = [line.old_line for line in hunk.lines if line.old_line is not None]
        new_numbers = [line.new_line for line in hunk.lines if line.new_line is not None]
        if any(line.kind is not LineKind.CONTEXT for line in kept):
            old_count = sum(line.kind is not LineKind.ADDED for line in kept)
            section = hunk.header.split("@@", 2)[2]
            output.append(
                f"@@ -{old_numbers[0] - dropped},{old_count} "
                f"+{new_numbers[0]},{len(new_numbers)} @@{section}"
            )
            output += [patch_line(line) for line in kept]
        dropped += len(hunk.lines) - len(kept)
    return "\n".join(output)


def find_bug_locations(path: str, patch: str, not_bug: list[str]) -> list[BugLocation]:
    """Each block of changed lines is one location, except imports and listed documentation."""
    locations: list[BugLocation] = []
    for hunk in parse_file_patch(path, patch).hunks:
        block: list[int] = []
        lines = list(hunk.lines)
        for index, line in enumerate([*lines, None]):
            if line is not None and line.kind is not LineKind.CONTEXT:
                block.append(index)
                continue
            text = "\n".join(lines[i].text for i in block)
            if any(is_meaningful(lines[i]) for i in block) and not any(s in text for s in not_bug):
                locations.append(block_location(path, lines, block))
            block = []
    return locations


def is_meaningful(line: DiffLine) -> bool:
    text = line.text.strip()
    return bool(text) and not text.startswith(("import ", "from ", "#"))


def block_location(path: str, lines: list[DiffLine], block: list[int]) -> BugLocation:
    added = [number for i in block if (number := lines[i].new_line) is not None]
    if not added:
        # Only removed lines: the bug is between the two neighbouring lines that still exist.
        before = [line.new_line for line in lines[: block[0]] if line.new_line is not None]
        after = [line.new_line for line in lines[block[-1] :] if line.new_line is not None]
        added = before[-1:] + after[:1]
    return BugLocation(file_path=path, start_line=min(added), end_line=max(added))


def build(source: dict[str, Any], repos: Path) -> Case:
    repository = str(source["repository"])
    repo = repos / repository.split("/")[1]
    commit = git(repo, "rev-parse", str(source["commit"])).strip()
    parent = git(repo, "rev-parse", f"{commit}^1").strip()
    buggy = source["kind"] == "buggy"
    before, after = (commit, parent) if buggy else (parent, commit)
    clues, not_bug = source.get("clues", []), source.get("not_bug", [])

    changed = git(repo, "diff", "--name-only", before, after, "--", "*.py").split()
    paths = [p for p in changed if "test" not in p and not p.startswith(("docs/", "examples/"))]
    files: list[ChangedFile] = []
    locations: list[BugLocation] = []
    for path in paths:
        diff = git(repo, "diff", "-U3", "--no-color", before, after, "--", path)
        patch = diff[diff.index("\n@@ ") + 1 :].removesuffix("\n")
        if buggy:
            patch = remove_clues(parse_file_patch(path, patch).hunks, clues)
        if not patch:
            continue
        files.append(ChangedFile(path=path, status="modified", patch=patch))
        if buggy:
            locations += find_bug_locations(path, patch, not_bug)

    names = " and ".join(Path(file.path).name for file in files)
    return Case.model_validate(
        {
            **{k: v for k, v in source.items() if k not in ("commit", "clues", "not_bug")},
            "source_commit": commit,
            "parent_commit": parent,
            "commit_date": git(repo, "log", "-1", "--format=%as", commit).strip(),
            "category": source.get("category"),
            "bug_locations": locations,
            "pr_title": f"Update {names}",
            "files": files,
        }
    )


def main() -> None:
    repos = Path(sys.argv[1])
    sources = json.loads((HERE / "case_sources.json").read_text(encoding="utf-8"))
    folder = HERE / "cases"
    folder.mkdir(exist_ok=True)
    for source in sources:
        case = build(source, repos)
        target = folder / f"{case.case_id}.json"
        if target.exists():
            old = Case.model_validate_json(target.read_text(encoding="utf-8"))
            # Your check stays valid only if nothing in the case changed.
            case.reviewer_verified = old.reviewer_verified and (
                old.model_copy(update={"reviewer_verified": False}) == case
            )
        target.write_text(case.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(sources)} cases written to {folder}")


if __name__ == "__main__":
    main()
