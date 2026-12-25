"""Merge findings that describe the same problem."""

from app.review.schemas import Finding, Severity, ValidationStatus

_SEVERITY_ORDER = list(Severity)  # critical first


def deduplicate(findings: list[Finding]) -> list[Finding]:
    """Keep the best finding of each group and mark the others as rejected, with a reason.

    The input order is kept, and nothing is thrown away.
    """
    kept: list[Finding] = []
    replaced: dict[str, Finding] = {}
    usable = [item for item in findings if item.validation_status is not ValidationStatus.REJECTED]

    for finding in sorted(usable, key=_rank):
        original = next((other for other in kept if _is_same_problem(finding, other)), None)
        if original is None:
            kept.append(finding)
        else:
            replaced[finding.finding_id] = finding.model_copy(
                update={
                    "validation_status": ValidationStatus.REJECTED,
                    "rejection_reason": f"Duplicate of finding {original.finding_id}.",
                }
            )
    return [replaced.get(item.finding_id, item) for item in findings]


def _rank(finding: Finding) -> tuple[bool, int, float]:
    """Best first: accepted before advisory, then more severe, then more confident."""
    return (
        finding.validation_status is not ValidationStatus.ACCEPTED,
        _SEVERITY_ORDER.index(finding.severity),
        -finding.confidence,
    )


def _is_same_problem(a: Finding, b: Finding) -> bool:
    """Same file and overlapping lines, plus the same category or the same quoted code."""
    if a.file_path != b.file_path:
        return False
    if a.start_line > b.end_line or b.start_line > a.end_line:
        return False
    return a.category == b.category or a.evidence.split() == b.evidence.split()
