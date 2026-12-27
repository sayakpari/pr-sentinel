"""Your part of the benchmark: check the cases, then decide the matches.

    python ../benchmarks/check.py cases                     is each case correct?
    python ../benchmarks/check.py cases <case name>         answer one case again
    python ../benchmarks/check.py review                    go through your saved answers again
    python ../benchmarks/check.py review <case name>        the same, but start at this case
    python ../benchmarks/check.py status                    count your answers
    python ../benchmarks/check.py matches <decisions file>  is each finding the same problem?

Answer y or n. Press Enter to skip, or q to stop. Every answer is saved at once.

A y is saved in the case file. An n or a skip is saved with your reason in case_answers.json, so the
cases do not change. A case with an n comes back only if somebody changes the case.

In a review, y or n replaces your old answer, and Enter keeps it.

A case that only an AI checked is final too, but it never counts as your answer. `cases <case name>`
lets you decide on it yourself. Your answer then counts, and an n removes the check by the AI.
"""

import json
import sys
from pathlib import Path
from typing import Literal

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent / "backend")]

from pydantic import BaseModel, TypeAdapter  # noqa: E402

from benchmarks.models import Case  # noqa: E402
from benchmarks.results_file import count_checks, dataset_version  # noqa: E402

CASES = HERE / "cases"
ANSWERS = HERE / "case_answers.json"
STOPPED = "Stopped. Your answers are saved."


class Answer(BaseModel):
    """An n or a skip. A y is `reviewer_verified` in the case itself."""

    answer: Literal["no", "skipped"]
    reason: str
    case_version: str  # shows if the case was changed after this answer


ANSWER_FILE = TypeAdapter(dict[str, Answer])


def read_input(question: str) -> str:
    try:
        return input(question).strip()
    except (EOFError, KeyboardInterrupt):
        raise SystemExit(f"\n{STOPPED}") from None


def ask(question: str, enter: str = "skip") -> bool | None:
    """Return True or False, or None for Enter. Ask again after any other input."""
    while True:
        answer = read_input(f"{question} [y/n/Enter to {enter}/q] ").lower()
        if answer == "q":
            raise SystemExit(STOPPED)
        if answer in ("y", "n", ""):
            return {"y": True, "n": False}.get(answer)
        print(
            f"Error: '{answer}' is not a valid answer. Type y, n or q, or press Enter to {enter}."
        )


def ask_reason(verified: bool | None) -> str:
    """An n needs a reason, because somebody must repair the case. A skip can go without one."""
    if verified is None:
        return read_input("Why do you skip it? (short, Enter for 'not sure') ") or "not sure"
    while not (reason := read_input("What is wrong? (short) ")):
        print("Error: please write a few words, so that the case can be repaired.")
    return reason


def load_answers() -> dict[str, Answer]:
    return ANSWER_FILE.validate_json(ANSWERS.read_bytes()) if ANSWERS.exists() else {}


def save_answers(answers: dict[str, Answer]) -> None:
    text = ANSWER_FILE.dump_json(dict(sorted(answers.items())), indent=2).decode()
    ANSWERS.write_text(text + "\n", encoding="utf-8", newline="\n")


def load_all() -> list[tuple[Path, Case]]:
    paths = sorted(CASES.glob("*.json"))
    return [(path, Case.model_validate_json(path.read_text(encoding="utf-8"))) for path in paths]


def is_done(case: Case, answer: Answer | None) -> bool:
    return case.is_final or is_valid_no(case, answer)


def is_valid_no(case: Case, answer: Answer | None) -> bool:
    return (
        answer is not None
        and answer.answer == "no"
        and answer.case_version == dataset_version([case])
    )


def show(case: Case, position: str, answer: Answer | None) -> None:
    print("\n" + "=" * 90)
    print(position)
    print(f"{case.case_id}  ({case.kind}, {case.category or 'no known bug'}, {case.split})")
    if case.reviewer_verified:
        print("Your last answer: yes")
    elif answer:
        print(f"Your last answer: {answer.answer}, because: {answer.reason}")
    elif case.ai_checked:
        print("Checked only by AI. You have not answered.")
    print(f"Original commit: https://github.com/{case.repository}/commit/{case.source_commit}")
    print(f"Licence: {case.licence}\nDescription: {case.description}")
    for bug in case.bug_locations:
        print(f"Bug marked at {bug.file_path}:{bug.start_line}-{bug.end_line}")
    print(f"Notes: docs/CASE_NOTES.md, heading {case.case_id}")
    for file in case.files:
        print(f"\n--- {file.path}\n{file.patch}")


def save_marks(path: Path, case: Case, *, verified: bool, ai_checked: bool) -> None:
    if (case.reviewer_verified, case.ai_checked) != (verified, ai_checked):
        case.reviewer_verified, case.ai_checked = verified, ai_checked
        path.write_text(case.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n")


def ask_about(case: Case, enter: str) -> bool | None:
    if case.kind == "buggy":
        question = "Is the description right, and are the bug lines right?"
    else:
        question = "Is the description right, and is this an ordinary change without a bug?"
    return ask(f"\n{question}", enter)


def save_answer(path: Path, case: Case, verified: bool | None) -> None:
    """Ask for the reason first, so that stopping there leaves the old answer as it was."""
    answers = load_answers()
    if verified:
        answers.pop(case.case_id, None)
    else:
        answers[case.case_id] = Answer(
            answer="skipped" if verified is None else "no",
            reason=ask_reason(verified),
            case_version=dataset_version([case]),
        )
    ai_checked = case.ai_checked and verified is not False  # your no is stronger than the AI
    save_marks(path, case, verified=verified is True, ai_checked=ai_checked)
    save_answers(answers)


def must_exist(name: str | None, cases: list[tuple[Path, Case]]) -> None:
    if name and name not in {case.case_id for _, case in cases}:
        raise SystemExit(f"Error: there is no case with the name '{name}'.")


def check_cases(only: str | None = None) -> None:
    cases = load_all()
    must_exist(only, cases)
    for number, (path, case) in enumerate(cases, start=1):
        old = load_answers().get(case.case_id)
        if case.case_id != only if only else is_done(case, old):
            continue
        keeps = is_done(case, old)
        show(case, f"case {number} of {len(cases)}", old)
        verified = ask_about(case, "change nothing" if keeps else "skip")
        if verified is None and keeps:
            print("Nothing changed.")
            continue
        save_answer(path, case, verified)
    print_status()


def review_answers(start: str | None = None) -> None:
    """Show every y and n of yours again. Only a new y or n changes something."""
    cases = load_all()
    must_exist(start, cases)
    answers = load_answers()
    saved = [
        (number, path, case)
        for number, (path, case) in enumerate(cases, start=1)
        if (case.reviewer_verified or is_valid_no(case, answers.get(case.case_id)))
        and case.case_id >= (start or "")
    ]
    for count, (number, path, case) in enumerate(saved, start=1):
        position = f"case {number} of {len(cases)}, saved answer {count} of {len(saved)}"
        show(case, position, answers.get(case.case_id))
        print(f"To continue here later: python ../benchmarks/check.py review {case.case_id}")
        verified = ask_about(case, "keep your answer")
        if verified is None:
            print("Your last answer stays.")
        else:
            save_answer(path, case, verified)
    print_status()


def print_status() -> None:
    cases = [case for _, case in load_all()]
    answers = load_answers()
    yes, ai_only, _ = count_checks(cases)
    open_answers = {c.case_id: answers.get(c.case_id) for c in cases if not c.is_final}
    no = [name for name, item in open_answers.items() if item and item.answer == "no"]
    skipped = [name for name, item in open_answers.items() if item and item.answer == "skipped"]
    print(
        f"\n{len(cases)} cases. Your answers: {yes} yes, {len(no)} no, {len(skipped)} skipped. "
        f"Checked only by AI: {ai_only}. "
        f"Still open: {len(open_answers) - len(no) - len(skipped)}."
    )
    for name in [*no, *skipped]:
        if item := open_answers[name]:
            print(f"  {item.answer}: {name}: {item.reason}")


def check_matches(path: Path) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    for number, (key, item) in enumerate(data.items(), start=1):
        if item["same_problem"] is not None:
            continue
        print("\n" + "=" * 90)
        print(f"match {number} of {len(data)}")
        print(f"{key}\nKnown bug: {item['known_bug']}\nFinding:   {item['finding']}")
        item["same_problem"] = ask("Is this the same problem?")
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8", newline="\n")


def main(arguments: list[str]) -> None:
    match arguments:
        case ["cases"]:
            check_cases()
        case ["cases", name]:
            check_cases(name)
        case ["review"]:
            review_answers()
        case ["review", name]:
            review_answers(name)
        case ["status"]:
            print_status()
        case ["matches", file]:
            check_matches(Path(file))
        case _:
            raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
