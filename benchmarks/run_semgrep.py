"""The Semgrep baseline. Semgrep is a free tool that finds problems with fixed rules, not AI.

    python ../benchmarks/run_semgrep.py --split test --semgrep "uvx semgrep@1.190.0"

Semgrep needs whole files, so this downloads each buggy or clean file from GitHub first. The files
are only read by Semgrep. Nothing in them is executed.
"""

import argparse
import json
import shlex
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent / "backend")]

import httpx2  # noqa: E402

from app.diff.build import build_diff  # noqa: E402
from app.review.schemas import Category, Finding, Severity, ValidationStatus  # noqa: E402
from benchmarks.metrics import LINE_TOLERANCE  # noqa: E402
from benchmarks.models import Case  # noqa: E402
from benchmarks.results_file import SEMGREP, CaseRun, Run, dataset_version, load_cases  # noqa: E402
from benchmarks.run import RESULTS, save_report  # noqa: E402

RULES = "p/python"
FILES_FOLDER = HERE / ".semgrep-files"
SEVERITIES = {"CRITICAL": "critical", "ERROR": "high", "HIGH": "high", "WARNING": "medium"}


def download(case: Case, client: httpx2.Client) -> None:
    head_sha = case.as_pull_request().head_sha
    for file in case.files:
        target = FILES_FOLDER / case.case_id / file.path
        if target.exists():
            continue
        response = client.get(f"/{case.repository}/{head_sha}/{file.path}")
        response.raise_for_status()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(response.content)


def to_case_run(case: Case, results: list[dict[str, Any]], version: str) -> CaseRun:
    """Keep only results on changed lines. Old problems are not the fault of this pull request."""
    diff, _ = build_diff(case.as_pull_request())
    findings: list[Finding] = []
    for result in results:
        _, _, path = str(result["path"]).replace("\\", "/").partition(f"{case.case_id}/")
        if not path:
            continue
        start, end = result["start"]["line"], result["end"]["line"]
        if not any(diff.is_changed_line(path, line) for line in range(start, end + 1)):
            continue
        findings.append(
            Finding(
                category=Category.SECURITY,
                severity=Severity(SEVERITIES.get(result["extra"]["severity"], "low")),
                title=result["check_id"][:300],
                file_path=path,
                start_line=start,
                end_line=end,
                explanation=result["extra"]["message"][:5_000],
                evidence=f"lines {start}-{end}",
                suggested_fix=None,
                confidence=1.0,
                finding_id=f"semgrep-{len(findings)}",
                is_on_changed_line=True,
                validation_status=ValidationStatus.ACCEPTED,
                agent_name=SEMGREP,
                prompt_version=version,
            )
        )
    return CaseRun(case_id=case.case_id, status="completed", findings=findings)


def not_scanned(cases: list[Case], scanned: list[str]) -> list[str]:
    """A skipped file would look like a file without problems, so we must know about it."""
    paths = [path.replace("\\", "/") for path in scanned]
    wanted = [f"{case.case_id}/{file.path}" for case in cases for file in case.files]
    return [name for name in wanted if not any(path.endswith(f"/{name}") for path in paths)]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", choices=["development", "test", "all"], required=True)
    parser.add_argument("--semgrep", default="semgrep", help="the command that starts Semgrep")
    args = parser.parse_args()

    cases = load_cases(args.split)
    with httpx2.Client(base_url="https://raw.githubusercontent.com", timeout=30) as client:
        for case in cases:
            download(case, client)

    folders = [str(FILES_FOLDER / case.case_id) for case in cases]
    options = ["scan", "--config", RULES, "--json", "--metrics=off", "--no-git-ignore"]
    completed = subprocess.run(  # noqa: S603 - the command comes from the person running it
        [*shlex.split(args.semgrep), *options, *folders], capture_output=True, text=True
    )
    if completed.returncode != 0:
        raise SystemExit(f"Semgrep failed:\n{completed.stderr[-3_000:]}")
    output = json.loads(completed.stdout)
    if missing := not_scanned(cases, output["paths"]["scanned"]):
        raise SystemExit(f"Semgrep did not scan these files: {', '.join(missing)}")

    now = datetime.now(UTC)
    version = f"{output['version']} with {RULES}"
    run = Run(
        created_at=now,
        dataset_version=dataset_version(cases),
        split=args.split,
        provider=SEMGREP,
        model=version,
        line_tolerance=LINE_TOLERANCE,
        configurations={SEMGREP: RULES},
        runs={SEMGREP: [to_case_run(case, output["results"], version) for case in cases]},
    )
    RESULTS.mkdir(exist_ok=True)  # Git does not store an empty folder
    path = RESULTS / f"{now:%Y%m%d-%H%M%S}-{args.split}-semgrep.json"
    path.write_text(run.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n")
    save_report(path)


if __name__ == "__main__":
    main()
