"""Small helpers that build test data."""

import json
from typing import Any

from app.github.models import ChangedFile, PullRequest, PullRequestRef
from app.review.schemas import FindingCandidate

# New file lines: 1 def, 2 changed, 3 added, 4 unchanged. The guard on old line 2 was removed.
PATCH = """@@ -1,4 +1,4 @@
 def total(items, count):
-    if count == 0:
-        return 0
+    result = sum(items) / count
+    print(result)
     return result"""


def make_pr(**patches: str) -> PullRequest:
    patches = patches or {"app": PATCH}
    return PullRequest(
        ref=PullRequestRef(owner="o", repo="r", number=1),
        title="Simplify total",
        base_sha="b" * 40,
        head_sha="a" * 40,
        files=[
            ChangedFile(path=f"{name}.py", status="modified", patch=patch)
            for name, patch in patches.items()
        ],
    )


def candidate_data(**changes: Any) -> dict[str, Any]:
    return {
        "category": "bug",
        "severity": "high",
        "title": "Division by zero",
        "file_path": "app.py",
        "start_line": 2,
        "end_line": 2,
        "explanation": "count can be 0",
        "evidence": "result = sum(items) / count",
        "suggested_fix": None,
        "confidence": 0.8,
        **changes,
    }


def make_candidate(**changes: Any) -> FindingCandidate:
    return FindingCandidate.model_validate(candidate_data(**changes))


def ai_answer(*candidates: dict[str, Any]) -> str:
    return json.dumps({"findings": list(candidates)})
