"""The benchmark arithmetic. No AI, no files: only numbers, so every rule can be tested.

Words used here:
- true positive (TP):  a known bug that was found
- false negative (FN): a known bug that was missed
- false positive (FP): a finding that does not match the known bug of its case
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from benchmarks.models import BugLocation, Case

# Written down before any run. A finding may be a few lines away from the changed lines.
LINE_TOLERANCE = 5


@dataclass(frozen=True, slots=True)
class ScoredFinding:
    """The parts of a finding that matter for scoring."""

    key: str  # identifies the finding in the file with your decisions
    file_path: str
    start_line: int
    end_line: int
    is_on_changed_line: bool


@dataclass(frozen=True, slots=True)
class CaseScore:
    is_buggy: bool
    failed: bool  # the review itself failed, so there is no real answer
    found: bool
    exact_location: bool
    false_positives: int
    findings: int
    findings_on_changed_lines: int
    undecided: int


@dataclass(frozen=True, slots=True)
class Metrics:
    """`None` means "cannot be calculated", for example precision without any finding."""

    true_positives: int
    false_negatives: int
    false_positives: int
    precision: float | None
    recall: float | None
    f1: float | None
    location_accuracy: float | None  # found bugs where the finding overlaps the exact lines
    changed_line_rate: float | None  # findings that point at a line the PR really changed
    clean_cases: int
    clean_cases_with_false_alarm: int
    false_alarms_on_clean: int
    failed_cases: int
    undecided_matches: int


def divide(numerator: float, denominator: float) -> float | None:
    return numerator / denominator if denominator else None


def line_distance(finding: ScoredFinding, bug: BugLocation) -> int | None:
    """0 if the line ranges overlap, otherwise the gap. None if it is another file."""
    if finding.file_path != bug.file_path:
        return None
    return max(0, bug.start_line - finding.end_line, finding.start_line - bug.end_line)


def closest_distance(finding: ScoredFinding, case: Case) -> int | None:
    distances = [line_distance(finding, bug) for bug in case.bug_locations]
    return min((d for d in distances if d is not None), default=None)


def is_near_bug(finding: ScoredFinding, case: Case) -> bool:
    distance = closest_distance(finding, case)
    return distance is not None and distance <= LINE_TOLERANCE


def score_case(
    case: Case,
    findings: Sequence[ScoredFinding],
    decisions: Mapping[str, bool | None],
    *,
    failed: bool = False,
    accept_undecided: bool = False,
) -> CaseScore:
    """Compare the findings of one case with its known bug.

    Being near the bug is not enough: a person must decide if it is the same problem. The pull
    requests are so small that almost any finding is near the bug. `accept_undecided` says how to
    count a match that nobody has decided yet, which gives a worst case and a best case.
    """
    near = [finding for finding in findings if is_near_bug(finding, case)]
    matches = [
        finding for finding in near if _is_match(decisions.get(finding.key), accept_undecided)
    ]
    return CaseScore(
        is_buggy=case.kind == "buggy",
        failed=failed,
        found=bool(matches),
        exact_location=any(closest_distance(finding, case) == 0 for finding in matches),
        # Two findings about the same known bug are one success, not one success and one mistake.
        false_positives=len(findings) - len(matches),
        findings=len(findings),
        findings_on_changed_lines=sum(finding.is_on_changed_line for finding in findings),
        undecided=sum(decisions.get(finding.key) is None for finding in near),
    )


def _is_match(decision: bool | None, accept_undecided: bool) -> bool:
    return accept_undecided if decision is None else decision


def calculate(scores: Sequence[CaseScore]) -> Metrics:
    buggy = [score for score in scores if score.is_buggy]
    # A failed review found nothing. For a buggy case that is a miss. For a clean case it must
    # not count as "no false alarm", because nothing was really checked.
    clean = [score for score in scores if not score.is_buggy and not score.failed]

    tp = sum(score.found for score in buggy)
    fn = len(buggy) - tp
    fp = sum(score.false_positives for score in scores)
    total_findings = sum(score.findings for score in scores)
    return Metrics(
        true_positives=tp,
        false_negatives=fn,
        false_positives=fp,
        precision=divide(tp, tp + fp),
        recall=divide(tp, tp + fn),
        f1=divide(2 * tp, 2 * tp + fp + fn),
        location_accuracy=divide(sum(score.exact_location for score in buggy), tp),
        changed_line_rate=divide(
            sum(score.findings_on_changed_lines for score in scores), total_findings
        ),
        clean_cases=len(clean),
        clean_cases_with_false_alarm=sum(score.false_positives > 0 for score in clean),
        false_alarms_on_clean=sum(score.false_positives for score in clean),
        failed_cases=sum(score.failed for score in scores),
        undecided_matches=sum(score.undecided for score in scores),
    )
