from typing import Any

import pytest

from app.diff.build import build_diff
from app.review import validator
from app.review.schemas import Finding, ValidationStatus
from tests.factories import make_candidate, make_pr


def check(patches: dict[str, str] | None = None, **changes: Any) -> Finding:
    diff, _ = build_diff(make_pr(**(patches or {})))
    return validator.validate(
        make_candidate(**changes), diff, agent_name="general", prompt_version="v1"
    )


def lines(finding: Finding) -> tuple[int, int]:
    return finding.start_line, finding.end_line


def test_real_finding_is_accepted() -> None:
    finding = check()

    assert finding.validation_status is ValidationStatus.ACCEPTED
    assert finding.is_on_changed_line
    assert finding.rejection_reason is None
    assert (finding.agent_name, finding.prompt_version) == ("general", "v1")


def test_invented_file_is_rejected() -> None:
    finding = check(file_path="secrets.py")

    assert finding.validation_status is ValidationStatus.REJECTED
    assert finding.rejection_reason == validator.FILE_NOT_IN_DIFF
    assert not finding.is_on_changed_line


@pytest.mark.parametrize(
    "evidence",
    [
        "os.system(user_input)",
        "result = sum(items) / count\nos.system(x)",  # one real line, one invented line
        "def total(items, count):\nprint(result)",  # real lines that are not next to each other
        "result = ... / count",
    ],
)
def test_invented_evidence_is_rejected(evidence: str) -> None:
    finding = check(evidence=evidence)

    assert finding.validation_status is ValidationStatus.REJECTED
    assert finding.rejection_reason == validator.EVIDENCE_NOT_FOUND


@pytest.mark.parametrize("evidence", ["", "  \n ", ")"])
def test_evidence_that_proves_nothing_is_rejected(evidence: str) -> None:
    assert check(evidence=evidence).rejection_reason == validator.EVIDENCE_TOO_SHORT


def test_evidence_from_another_file_is_rejected() -> None:
    patches = {"app": "@@ -1 +1 @@\n-a = 1\n+a = 2", "other": "@@ -1 +1 @@\n-b = 1\n+b = 2"}

    assert check(patches, evidence="b = 2").validation_status is ValidationStatus.REJECTED


def test_unchanged_line_is_advisory() -> None:
    finding = check(evidence="return result", start_line=4, end_line=4)

    assert finding.validation_status is ValidationStatus.ADVISORY
    assert not finding.is_on_changed_line


def test_wrong_line_number_is_replaced_by_the_real_one() -> None:
    finding = check(start_line=999, end_line=1_005)

    assert finding.validation_status is ValidationStatus.ACCEPTED
    assert lines(finding) == (2, 2)


def test_wrong_line_number_cannot_make_unchanged_code_look_changed() -> None:
    finding = check(evidence="return result", start_line=2, end_line=2)

    assert finding.validation_status is ValidationStatus.ADVISORY
    assert lines(finding) == (4, 4)


def test_removed_code_uses_the_nearest_new_line() -> None:
    finding = check(evidence="if count == 0:\n    return 0", start_line=1, end_line=1)

    assert finding.validation_status is ValidationStatus.ACCEPTED
    assert lines(finding) == (2, 2)


def test_removed_code_at_the_end_uses_the_previous_line() -> None:
    finding = check({"app": "@@ -1,2 +1 @@\n a = 1\n-check(a)"}, evidence="check(a)")

    assert (finding.validation_status, lines(finding)) == (ValidationStatus.ACCEPTED, (1, 1))


def test_multi_line_evidence_covers_all_its_lines_and_ignores_indentation() -> None:
    finding = check(evidence="result = sum(items) / count\n\nprint(result)")

    assert lines(finding) == (2, 3)


def test_evidence_can_mix_old_and_new_lines_as_shown_in_the_diff() -> None:
    assert check(evidence="return 0\nresult = sum(items) / count").is_on_changed_line


def test_repeated_evidence_uses_the_place_closest_to_the_claimed_line() -> None:
    patch = "@@ -0,0 +1,5 @@\n+save()\n+a = 1\n+b = 1\n+c = 1\n+save()"

    assert lines(check({"app": patch}, evidence="save()", start_line=1)) == (1, 1)
    assert lines(check({"app": patch}, evidence="save()", start_line=6)) == (5, 5)
