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
