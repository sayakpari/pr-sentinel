"""A stopped run must continue without losing or repeating finished reviews."""

import sys
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import pytest
from benchmarks import run as command
from benchmarks import runner
from benchmarks.results_file import Run, load_cases, write_report
from benchmarks.runner import BenchmarkStoppedError, ProgressMismatchError, run_benchmark

from app.ai.fake_provider import ScriptedProvider
from app.ai.provider import (
    AIError,
    DailyQuotaError,
    PermanentAIError,
    RequestRefusedError,
    TransientAIError,
)

CASES = load_cases()[:3]
CALLS = 9  # three cases, each with one general reviewer and two agents
EMPTY = '{"findings": []}'
MODEL = "gemini-3.8-flash"


@pytest.fixture(autouse=True)
def one_case_at_a_time(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(runner, "CASES_AT_ONCE", 1)  # so the scripted answers have a fixed order


@pytest.fixture
def progress(tmp_path: Path) -> Path:
    return tmp_path / "folder" / "progress.json"


def script(*answers: str | Exception) -> ScriptedProvider:
    return ScriptedProvider(answers, model=MODEL)


def saved(progress: Path) -> Run:
    return Run.model_validate_json(progress.read_text(encoding="utf-8"))


def stop_after_two(progress: Path, error: AIError) -> None:
    with pytest.raises(BenchmarkStoppedError):
        run_benchmark(CASES, "all", script(EMPTY, EMPTY, error), progress=progress)


@pytest.mark.parametrize("error", [DailyQuotaError("limit"), RequestRefusedError("wrong key")])
def test_continues_after_a_stop(progress: Path, error: AIError) -> None:
    stop_after_two(progress, error)
    assert len(saved(progress).runs["one reviewer"]) == 2

    provider = script(*[EMPTY] * (CALLS - 2))
    run = run_benchmark(CASES, "all", provider, progress=progress)

    assert len(provider.requests) == CALLS - 2  # finished reviews are not paid for twice
    for case_runs in run.runs.values():
        assert [item.case_id for item in case_runs] == [case.case_id for case in CASES]
        assert all(item.status == "completed" for item in case_runs)


def test_tokens_of_a_stopped_review_stay_in_the_total(progress: Path) -> None:
    # In the "two agents" part, the first agent answers and then the daily limit is reached.
    answers = [EMPTY] * 4 + [DailyQuotaError("limit")]
    with pytest.raises(BenchmarkStoppedError):
        run_benchmark(CASES, "all", script(*answers), progress=progress)
    [stopped] = saved(progress).stopped
    assert (stopped.input_tokens, stopped.is_outage) == (100, False)

    run = run_benchmark(CASES, "all", script(*[EMPTY] * 6), progress=progress)

    report = write_report(run, CASES, {})
    assert "1000 input and 100 output tokens" in report  # ten answers, nine of them useful
    assert "1 reviews were stopped and repeated" in report


def test_outage_stops_the_run_but_not_for_ever(progress: Path) -> None:
    busy = [TransientAIError("busy") for _ in range(3)]  # one review gives up after three
    for _ in range(2):
        with pytest.raises(BenchmarkStoppedError):
            run_benchmark(CASES, "all", script(*busy), progress=progress)

    run = run_benchmark(CASES, "all", script(*busy, *[EMPTY] * (CALLS - 1)), progress=progress)

    assert [item.status for item in run.runs["one reviewer"]] == [
        "failed",
        "completed",
        "completed",
    ]


def test_refused_content_is_a_result_and_does_not_stop_the_run(progress: Path) -> None:
    provider = script(PermanentAIError("blocked"), *[EMPTY] * (CALLS - 1))

    run = run_benchmark(CASES, "all", provider, progress=progress)

    assert run.runs["one reviewer"][0].status == "failed"
    assert run.stopped == []


def test_does_not_mix_different_prompts(progress: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    stop_after_two(progress, DailyQuotaError("limit"))
    monkeypatch.setattr(runner, "settings_hash", lambda: "changed prompt")

    with pytest.raises(ProgressMismatchError):
        run_benchmark(CASES, "all", script(), progress=progress)


def test_uses_one_price_even_if_it_changes_during_the_run(progress: Path) -> None:
    stop_after_two(progress, DailyQuotaError("limit"))
    old = saved(progress).model_copy(update={"created_at": datetime(2026, 12, 31, tzinfo=UTC)})
    progress.write_text(old.model_dump_json(), encoding="utf-8")

    run = run_benchmark(CASES, "all", script(*[EMPTY] * (CALLS - 2)), progress=progress)

    last = run.runs["two agents"][-1]
    assert last.cost_usd == pytest.approx(2 * (100 * 0.75 + 10 * 3.75) / 1_000_000)
    report = write_report(run, CASES, {})
    assert "Cost at paid prices: 0.00" in report
    assert "From 2027-01-01 the price is 1.50 and 7.50" in report


def test_report_warns_about_an_unfinished_run(progress: Path) -> None:
    stop_after_two(progress, DailyQuotaError("limit"))

    assert "UNFINISHED" in write_report(saved(progress), CASES, {})


@pytest.fixture
def run_command(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Callable[..., int]:
    monkeypatch.setattr(command, "RESULTS", tmp_path / "results")
    monkeypatch.setattr(command, "PROGRESS", tmp_path / "progress")
    monkeypatch.setattr(command, "load_cases", lambda *_: CASES)

    def call(provider: ScriptedProvider, *options: str) -> int:
        monkeypatch.setattr(command, "create_provider", lambda _: provider)
        monkeypatch.setattr(sys, "argv", ["run.py", "run", "--split", "all", *options])
        return command.main()

    return call


def test_command_stops_continues_and_cleans_up(
    run_command: Callable[..., int], tmp_path: Path
) -> None:
    assert run_command(script()) == 1  # no --yes, so no call

    assert run_command(script(EMPTY, DailyQuotaError("limit")), "--yes") == 2
    assert not (tmp_path / "results").exists()

    assert run_command(script(*[EMPTY] * (CALLS - 1)), "--yes") == 0
    assert list((tmp_path / "progress").iterdir()) == []
    assert len(list((tmp_path / "results").glob("*.md"))) == 1


def test_command_can_start_again(run_command: Callable[..., int]) -> None:
    run_command(script(EMPTY, DailyQuotaError("limit")), "--yes")
    provider = script(*[EMPTY] * CALLS)

    assert run_command(provider, "--yes", "--restart") == 0
    assert len(provider.requests) == CALLS
