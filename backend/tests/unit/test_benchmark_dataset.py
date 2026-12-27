"""Check the real case files, and a full run with a scripted AI."""

import pytest
from benchmarks.models import Case
from benchmarks.results_file import (
    count_checks,
    dataset_version,
    decisions_template,
    load_cases,
    score_run,
    write_report,
)
from benchmarks.runner import estimate, run_benchmark

from app.ai.fake_provider import FakeProvider, ScriptedProvider
from app.diff.build import build_diff
from app.diff.models import LineKind
from tests.factories import ai_answer, candidate_data

CASES = load_cases()


def test_dataset_size_and_splits() -> None:
    buggy = [case for case in CASES if case.kind == "buggy"]

    assert 20 <= len(buggy) <= 30
    assert len(CASES) - len(buggy) == 10
    assert len({case.case_id for case in CASES}) == len(CASES)
    assert not {case.source_commit for case in load_cases("development")} & {
        case.source_commit for case in load_cases("test")
    }


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.case_id)
def test_case_is_consistent(case) -> None:  # type: ignore[no-untyped-def]
    diff, unreadable = build_diff(case.as_pull_request())

    assert unreadable == []
    assert case.files
    assert case.licence in {"MIT", "BSD-3-Clause", "Apache-2.0"}
    assert (case.category is not None) == bool(case.bug_locations) == (case.kind == "buggy")
    for bug in case.bug_locations:
        file = diff.get_file(bug.file_path)
        assert file is not None
        numbers = {line.new_line for hunk in file.hunks for line in hunk.lines}
        assert {bug.start_line, bug.end_line} <= numbers


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.case_id)
def test_case_gives_no_clues(case) -> None:  # type: ignore[no-untyped-def]
    diff, _ = build_diff(case.as_pull_request())
    removed = [
        line.text
        for file in diff.files
        for hunk in file.hunks
        for line in hunk.lines
        if line.kind is LineKind.REMOVED
    ]

    assert case.pr_title.startswith("Update ")
    assert not any("test" in file.path for file in case.files)
    if case.kind == "buggy":
        assert not any(line.strip().startswith("#") or "  # " in line for line in removed)


def test_dataset_version_ignores_your_check_marks() -> None:
    for mark in ("reviewer_verified", "ai_checked"):
        checked = [case.model_copy(update={mark: True}) for case in CASES]
        assert dataset_version(checked) == dataset_version(CASES)
    assert dataset_version(CASES[1:]) != dataset_version(CASES)


def test_full_run_with_and_without_validator() -> None:
    case = next(case for case in CASES if case.case_id.startswith("bug-02"))
    [bug] = case.bug_locations
    real = candidate_data(
        file_path=bug.file_path, evidence="if self._length:", start_line=1, end_line=1
    )
    invented = candidate_data(file_path=bug.file_path, evidence="os.system(x)", title="Invented")
    provider = ScriptedProvider([ai_answer(real, invented)] * 3)

    run = run_benchmark([case], "test", provider)
    metrics = score_run(run, [case], {}, accept_undecided=True)
    raw = metrics["one reviewer, no validator"]
    checked = metrics["one reviewer, with validator"]

    assert (raw.true_positives, raw.false_positives) == (0, 2)  # the line number was wrong
    assert (checked.true_positives, checked.false_positives) == (1, 0)
    assert checked.undecided_matches == 1
    assert len(decisions_template(run, [case])) == 1
    report = write_report(run, [case], {})
    assert "PROVISIONAL" in report
    assert "did not independently verify every case" in report
    assert "0% to 100%" in report


def test_report_shows_who_checked_the_cases() -> None:
    def marked(case: Case, author: bool, ai: bool) -> Case:
        return case.model_copy(update={"reviewer_verified": author, "ai_checked": ai})

    author, both, ai, nobody = (True, False), (True, True), (False, True), (False, False)
    cases = [marked(CASES[i], *marks) for i, marks in enumerate([author, both, ai, nobody])]
    assert count_checks(cases) == (2, 1, 1)

    run = run_benchmark(cases, "all", FakeProvider())
    report = write_report(run, cases, {})
    assert "**2 decided by the author, 1 checked only by AI**, 1 not final" in report
    assert "1 of 4 cases are not final" in report
    assert "The same AI helped to build the dataset" in report

    final = [marked(case, *ai) for case in cases]
    assert "4 of 4 cases are not final" not in write_report(run, final, {})
    assert "**0 decided by the author, 4 checked only by AI**, 0 not final" in write_report(
        run, final, {}
    )


def test_fake_run_is_labelled_as_not_a_result() -> None:
    run = run_benchmark(CASES[:2], "all", FakeProvider())

    assert "NOT A RESULT" in write_report(run, CASES[:2], {})


def test_cost_estimate_makes_no_ai_call() -> None:
    calls, cost = estimate(CASES, "claude-haiku-5-5")

    assert calls >= 3 * len(CASES)  # one general reviewer, and two agents
    assert cost is not None and cost > 0
    assert estimate(CASES, "unknown-model")[1] is None
