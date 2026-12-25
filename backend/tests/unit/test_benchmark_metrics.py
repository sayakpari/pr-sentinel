"""Every expected number here can be checked by hand."""

import pytest
from benchmarks.metrics import (
    CaseScore,
    ScoredFinding,
    calculate,
    is_near_bug,
    line_distance,
    score_case,
)
from benchmarks.models import BugLocation, Case


def make_case(kind: str = "buggy") -> Case:
    bugs = [{"file_path": "a.py", "start_line": 10, "end_line": 12}] if kind == "buggy" else []
    return Case.model_validate(
        {
            "case_id": "c1",
            "kind": kind,
            "split": "test",
            "repository": "o/r",
            "licence": "MIT",
            "source_commit": "a",
            "parent_commit": "b",
            "commit_date": "2026-01-01",
            "category": "bug" if kind == "buggy" else None,
            "description": "d",
            "bug_locations": bugs,
            "pr_title": "Update a.py",
            "files": [],
        }
    )


def finding(
    start: int, end: int | None = None, path: str = "a.py", key: str = "k"
) -> ScoredFinding:
    return ScoredFinding(key, path, start, end or start, is_on_changed_line=True)


@pytest.mark.parametrize(
    ("start", "end", "distance"),
    [(10, 12, 0), (12, 20, 0), (1, 10, 0), (13, 13, 1), (17, 17, 5), (4, 8, 2)],
)
def test_line_distance(start: int, end: int, distance: int) -> None:
    bug = BugLocation(file_path="a.py", start_line=10, end_line=12)

    assert line_distance(finding(start, end), bug) == distance
    assert line_distance(finding(start, end, path="b.py"), bug) is None


def test_near_means_at_most_five_lines_away() -> None:
    case = make_case()

    assert is_near_bug(finding(17), case)
    assert not is_near_bug(finding(18), case)
    assert not is_near_bug(finding(10, path="b.py"), case)
    assert not is_near_bug(finding(10), make_case("clean"))


def test_two_findings_about_the_known_bug_are_one_success() -> None:
    score = score_case(
        make_case(), [finding(10, key="x"), finding(14, key="y")], {"x": True, "y": True}
    )

    assert (score.found, score.exact_location, score.false_positives) == (True, True, 0)


def test_near_finding_that_a_person_refused_is_a_false_positive() -> None:
    score = score_case(make_case(), [finding(10)], {"k": False})

    assert (score.found, score.false_positives, score.undecided) == (False, 1, 0)


@pytest.mark.parametrize("decisions", [{}, {"k": None}])
def test_undecided_match_is_not_a_success_by_default(decisions: dict[str, bool | None]) -> None:
    worst = score_case(make_case(), [finding(10)], decisions)
    best = score_case(make_case(), [finding(10)], decisions, accept_undecided=True)

    assert (worst.found, worst.false_positives, worst.undecided) == (False, 1, 1)
    assert (best.found, best.false_positives, best.undecided) == (True, 0, 1)


def score(
    *,
    buggy: bool = True,
    found: bool = False,
    exact: bool = False,
    fp: int = 0,
    failed: bool = False,
) -> CaseScore:
    findings = int(found) + fp
    return CaseScore(buggy, failed, found, exact, fp, findings, int(found), 0)


def test_calculates_all_metrics() -> None:
    metrics = calculate(
        [
            score(found=True, exact=True),
            score(found=True, exact=False, fp=1),
            score(found=True, exact=True),
            score(found=False),
            score(buggy=False, fp=2),
            score(buggy=False),
        ]
    )

    assert (metrics.true_positives, metrics.false_negatives, metrics.false_positives) == (3, 1, 3)
    assert metrics.precision == pytest.approx(3 / 6)
    assert metrics.recall == pytest.approx(3 / 4)
    assert metrics.f1 == pytest.approx(0.6)
    assert metrics.location_accuracy == pytest.approx(2 / 3)
    assert metrics.changed_line_rate == pytest.approx(3 / 6)
    assert (metrics.clean_cases, metrics.clean_cases_with_false_alarm) == (2, 1)
    assert metrics.false_alarms_on_clean == 2


def test_no_cases_gives_no_numbers_instead_of_an_error() -> None:
    metrics = calculate([])

    assert metrics.precision is None
    assert metrics.recall is None
    assert metrics.f1 is None
    assert metrics.location_accuracy is None
    assert metrics.changed_line_rate is None


def test_finding_nothing_has_zero_recall_but_unknown_precision() -> None:
    metrics = calculate([score()])

    assert (metrics.recall, metrics.precision, metrics.f1) == (0, None, 0)


def test_failed_reviews_do_not_make_the_numbers_look_better() -> None:
    metrics = calculate([score(failed=True), score(buggy=False, failed=True)])

    assert (metrics.false_negatives, metrics.clean_cases, metrics.failed_cases) == (1, 0, 2)
