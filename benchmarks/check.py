"""Your part of the benchmark: check the cases, then decide the matches.

    python ../benchmarks/check.py cases                     is each case correct?
    python ../benchmarks/check.py matches <decisions file>  is each finding the same problem?

Answer y or n. Press Enter to skip, or q to stop. Every answer is saved at once.
"""

import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent / "backend")]

from benchmarks.models import Case  # noqa: E402


def ask(question: str) -> bool | None:
    """Return True or False, or None to skip."""
    answer = input(f"{question} [y/n/Enter/q] ").strip().lower()
    if answer == "q":
        raise SystemExit("Stopped. Your answers are saved.")
    return {"y": True, "n": False}.get(answer)


def check_cases() -> None:
    for path in sorted((HERE / "cases").glob("*.json")):
        case = Case.model_validate_json(path.read_text(encoding="utf-8"))
        if case.reviewer_verified:
            continue
        print("\n" + "=" * 90)
        print(f"{case.case_id}  ({case.kind}, {case.category or 'no known bug'}, {case.split})")
        print(f"Original commit: https://github.com/{case.repository}/commit/{case.source_commit}")
        print(f"Licence: {case.licence}\nDescription: {case.description}")
        for bug in case.bug_locations:
            print(f"Bug marked at {bug.file_path}:{bug.start_line}-{bug.end_line}")
        for file in case.files:
            print(f"\n--- {file.path}\n{file.patch}")
        if ask("\nIs the description right, and are the bug lines right?"):
            case.reviewer_verified = True
            path.write_text(case.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n")


def check_matches(path: Path) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    for key, item in data.items():
        if item["same_problem"] is not None:
            continue
        print("\n" + "=" * 90)
        print(f"{key}\nKnown bug: {item['known_bug']}\nFinding:   {item['finding']}")
        item["same_problem"] = ask("Is this the same problem?")
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    if sys.argv[1:] == ["cases"]:
        check_cases()
    elif len(sys.argv) == 3 and sys.argv[1] == "matches":
        check_matches(Path(sys.argv[2]))
    else:
        raise SystemExit(__doc__)
