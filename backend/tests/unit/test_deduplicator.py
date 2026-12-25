from typing import Any

from app.diff.build import build_diff
from app.review.deduplicator import deduplicate
from app.review.schemas import Finding, ValidationStatus
from app.review.validator import validate
from tests.factories import make_candidate, make_pr


def make(**changes: Any) -> Finding:
    diff, _ = build_diff(make_pr())
    return validate(make_candidate(**changes), diff, agent_name="a", prompt_version="v")


def statuses(findings: list[Finding]) -> list[str]:
    return [finding.validation_status.value for finding in findings]


def test_keeps_the_more_severe_duplicate_and_records_why() -> None:
    low, critical = make(severity="low"), make(severity="critical")

    result = deduplicate([low, critical])

    assert statuses(result) == ["rejected", "accepted"]
    assert result[0].rejection_reason == f"Duplicate of finding {critical.finding_id}."


def test_accepted_wins_over_advisory() -> None:
    advisory = make(severity="critical").model_copy(
        update={"validation_status": ValidationStatus.ADVISORY}
    )

    assert statuses(deduplicate([advisory, make(severity="low")])) == ["rejected", "accepted"]


def test_same_code_in_two_categories_is_one_problem() -> None:
    assert statuses(deduplicate([make(), make(category="security")])).count("rejected") == 1


def test_different_places_are_not_merged() -> None:
    assert statuses(deduplicate([make(), make(evidence="print(result)")])) == ["accepted"] * 2


def test_different_problems_on_one_line_in_other_categories_are_kept() -> None:
    other = make(category="security", evidence="sum(items)")

    assert statuses(deduplicate([make(), other])) == ["accepted"] * 2


def test_rejected_findings_do_not_absorb_real_ones() -> None:
    invented = make(file_path="nope.py", severity="critical")

    assert statuses(deduplicate([invented, make()])) == ["rejected", "accepted"]
