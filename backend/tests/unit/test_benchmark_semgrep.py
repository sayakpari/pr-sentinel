import json
import subprocess
from pathlib import Path

import pytest
from benchmarks import run_semgrep
from benchmarks.results_file import load_cases
from benchmarks.run_semgrep import to_case_run


def test_keeps_only_results_on_changed_lines_of_this_case() -> None:
    case = next(case for case in load_cases() if case.case_id.startswith("bug-02"))
    [bug] = case.bug_locations

    def result(line: int, case_id: str = case.case_id) -> dict[str, object]:
        return {
            "check_id": "rule",
            "path": f"C:\\x\\{case_id}\\{bug.file_path}".replace("/", "\\"),
            "start": {"line": line},
            "end": {"line": line},
            "extra": {"severity": "WARNING", "message": "m"},
        }

    results = [result(bug.start_line), result(1), result(bug.start_line, "another-case")]
    [finding] = to_case_run(case, results, "v").findings

    assert (finding.file_path, finding.start_line) == (bug.file_path, bug.start_line)
    assert finding.severity == "medium"


def start_with_fake_semgrep(monkeypatch: pytest.MonkeyPatch, folder: Path, skip: int) -> Path:
    """Run the whole script without Semgrep and without the internet. Returns the results folder,
    which does not exist at the start, as in a new clone."""
    scanned = [
        f"/x/{case.case_id}/{file.path}" for case in load_cases("test") for file in case.files
    ]
    output = {"version": "1", "results": [], "paths": {"scanned": scanned[skip:]}}
    answer = subprocess.CompletedProcess([], 0, stdout=json.dumps(output), stderr="")
    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: answer)
    monkeypatch.setattr(run_semgrep, "download", lambda case, client: None)
    monkeypatch.setattr(run_semgrep, "RESULTS", folder / "results")
    monkeypatch.setattr("sys.argv", ["run_semgrep.py", "--split", "test"])
    return folder / "results"


def test_saves_all_three_files_in_a_new_clone(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    results = start_with_fake_semgrep(monkeypatch, tmp_path, skip=0)

    run_semgrep.main()

    endings = sorted(path.name.partition("-semgrep")[2] for path in results.iterdir())
    assert endings == [".decisions.json", ".json", ".md"]


def test_a_skipped_file_is_an_error_and_not_a_clean_result(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    results = start_with_fake_semgrep(monkeypatch, tmp_path, skip=1)

    with pytest.raises(SystemExit, match="did not scan"):
        run_semgrep.main()

    assert not results.exists()
