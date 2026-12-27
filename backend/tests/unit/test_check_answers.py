"""The script for the person who checks the cases. An answer must never get lost."""

import json
import shutil
from collections.abc import Callable
from pathlib import Path

import pytest
from benchmarks import check
from benchmarks.models import Case
from benchmarks.results_file import dataset_version

NAMES = ["bug-01-aiohttp-forwarded-regex", "bug-02-aiohttp-zero-length-part"]
CLEAN = "clean-04-urllib3-parse-url-speed"
Answers = Callable[..., list[str]]


@pytest.fixture
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Three copied cases without an answer. The real files are never touched."""
    cases = tmp_path / "cases"
    cases.mkdir()
    for name in [*NAMES, CLEAN]:
        shutil.copy(check.CASES / f"{name}.json", cases)
    monkeypatch.setattr(check, "CASES", cases)
    monkeypatch.setattr(check, "ANSWERS", tmp_path / "case_answers.json")
    for path, case in check.load_all():
        check.save_verified(path, case, False)
    return cases


@pytest.fixture
def type_in(monkeypatch: pytest.MonkeyPatch) -> Answers:
    """Type these answers, one after the other. Return the questions that were asked."""

    def start(*answers: str) -> list[str]:
        waiting = iter(answers)
        questions: list[str] = []

        def fake_input(question: str) -> str:
            questions.append(question)
            try:
                return next(waiting)
            except StopIteration:
                raise EOFError from None

        monkeypatch.setattr("builtins.input", fake_input)
        return questions

    return start


def load(folder: Path, name: str) -> Case:
    return Case.model_validate_json((folder / f"{name}.json").read_text(encoding="utf-8"))


def test_every_answer_is_saved_before_you_stop(
    folder: Path, type_in: Answers, capsys: pytest.CaptureFixture[str]
) -> None:
    version = dataset_version([case for _, case in check.load_all()])
    type_in("y", "n", "wrong line", "q")

    with pytest.raises(SystemExit, match="Your answers are saved"):
        check.check_cases()

    assert load(folder, NAMES[0]).reviewer_verified
    assert not load(folder, NAMES[1]).reviewer_verified
    saved = check.load_answers()
    assert list(saved) == [NAMES[1]]
    assert (saved[NAMES[1]].answer, saved[NAMES[1]].reason) == ("no", "wrong line")
    assert dataset_version([case for _, case in check.load_all()]) == version
    output = capsys.readouterr().out
    assert "case 1 of 3" in output and "case 3 of 3" in output


def test_yes_and_no_do_not_come_back_but_a_skip_does(
    folder: Path, type_in: Answers, capsys: pytest.CaptureFixture[str]
) -> None:
    type_in("y", "n", "wrong line", "", "")
    check.check_cases()
    assert "1 yes, 1 no, 1 skipped, 0 not answered yet" in capsys.readouterr().out

    questions = type_in("y")
    check.check_cases()

    assert len(questions) == 1
    output = capsys.readouterr().out
    assert "case 3 of 3" in output
    assert "Your last answer: skipped, because: not sure" in output
    assert "2 yes, 1 no, 0 skipped" in output


def test_a_changed_case_is_asked_again_after_a_no(folder: Path, type_in: Answers) -> None:
    type_in("y", "n", "wrong line", "y")
    check.check_cases()
    path = folder / f"{NAMES[1]}.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["description"] = "A better description."
    path.write_text(json.dumps(data), encoding="utf-8")

    type_in("y")
    check.check_cases()

    assert load(folder, NAMES[1]).reviewer_verified
    assert check.load_answers() == {}


@pytest.mark.parametrize("wrong", ["yes", "j", "1", "nn", "?"])
def test_other_input_is_an_error_and_not_an_answer(
    folder: Path, type_in: Answers, capsys: pytest.CaptureFixture[str], wrong: str
) -> None:
    type_in(wrong, "q")

    with pytest.raises(SystemExit):
        check.check_cases()

    assert f"Error: '{wrong}' is not a valid answer" in capsys.readouterr().out
    assert not load(folder, NAMES[0]).reviewer_verified
    assert check.load_answers() == {}


def test_a_no_needs_a_reason(folder: Path, type_in: Answers) -> None:
    type_in("n", "", " ", "wrong line")

    with pytest.raises(SystemExit):
        check.check_cases()

    assert check.load_answers()[NAMES[0]].reason == "wrong line"


def test_one_case_can_be_answered_again(folder: Path, type_in: Answers) -> None:
    type_in("y", "y", "y")
    check.check_cases()

    type_in("")
    check.check_cases(NAMES[0])
    assert load(folder, NAMES[0]).reviewer_verified  # a skip keeps the old answer

    type_in("n", "I looked again")
    check.check_cases(NAMES[0])
    assert not load(folder, NAMES[0]).reviewer_verified
    assert load(folder, NAMES[1]).reviewer_verified
    assert check.load_answers()[NAMES[0]].answer == "no"


def test_an_unknown_case_name_is_an_error(folder: Path) -> None:
    with pytest.raises(SystemExit, match="no case with the name 'bug-99'"):
        check.main(["cases", "bug-99"])


def test_matches_are_saved_and_a_skip_stays_open(tmp_path: Path, type_in: Answers) -> None:
    path = tmp_path / "decisions.json"
    item = {"same_problem": None, "known_bug": "a", "finding": "b"}
    path.write_text(json.dumps({"one": item, "two": item, "three": item}), encoding="utf-8")
    type_in("maybe", "y", "", "n")

    check.main(["matches", str(path)])

    saved = json.loads(path.read_text(encoding="utf-8"))
    assert [entry["same_problem"] for entry in saved.values()] == [True, None, False]
