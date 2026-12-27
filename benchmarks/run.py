"""The benchmark command. Run it from the `backend` folder.

python ../benchmarks/run.py estimate --split test     show the expected cost, call nothing
python ../benchmarks/run.py run --split test --yes    run it with the provider from .env
                                                      the same command continues a stopped run
python ../benchmarks/run.py report <results file>     use your decisions and write the report
"""

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent / "backend")]

from app.ai.factory import create_provider  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.core.errors import AppError  # noqa: E402
from benchmarks.results_file import (  # noqa: E402
    Run,
    count_checks,
    decisions_template,
    load_cases,
    read_decisions,
    write_report,
)
from benchmarks.runner import (  # noqa: E402
    BenchmarkStoppedError,
    ProgressMismatchError,
    estimate,
    run_benchmark,
)

RESULTS = HERE / "results"
PRACTICE = HERE / ".practice"  # fake runs go here. Git ignores it, so they can never look real.
PROGRESS = HERE / ".progress"  # unfinished runs. Git ignores it too.


def save_report(result_path: Path) -> None:
    run = Run.model_validate_json(result_path.read_text(encoding="utf-8"))
    cases = load_cases()
    decisions_path = result_path.with_suffix(".decisions.json")
    report = write_report(run, cases, read_decisions(decisions_path))
    if not decisions_path.exists():
        template = decisions_template(run, cases)
        decisions_path.write_text(json.dumps(template, indent=2) + "\n", encoding="utf-8")
    report_path = result_path.with_suffix(".md")
    report_path.write_text(report, encoding="utf-8", newline="\n")
    print(report)
    print(f"Report: {report_path}\nYour decisions: {decisions_path}")


def main() -> int:
    parser = argparse.ArgumentParser(prog="benchmarks/run.py")
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("estimate", "run"):
        command = commands.add_parser(name)
        command.add_argument("--split", choices=["development", "test", "all"], required=True)
        if name == "run":
            command.add_argument("--yes", action="store_true", help="accept the estimated cost")
            command.add_argument(
                "--restart", action="store_true", help="delete the saved progress and start again"
            )
    commands.add_parser("report").add_argument("results", type=Path)
    args = parser.parse_args()

    if args.command == "report":
        save_report(args.results)
        return 0

    settings = get_settings()
    cases = load_cases(args.split)
    author, ai_only, not_final = count_checks(cases)
    print(
        f"{len(cases)} cases: {author} decided by the author, {ai_only} checked only by AI, "
        f"{not_final} not final."
    )
    calls, cost = estimate(cases, settings.ai_model)
    price = "unknown" if cost is None else f"about {cost:.2f} US dollars"
    print(f"With {settings.ai_model}: {calls} AI calls, estimated cost at paid prices {price}.")
    if args.command == "estimate":
        return 0

    try:
        provider = create_provider(settings)
    except AppError as error:
        print(error.message)
        return 1
    if provider.name != "fake" and not args.yes:
        print("This makes real AI calls, which cost money unless your key is on a free tier.")
        print("Add --yes to accept that.")
        return 1

    progress = PROGRESS / f"{args.split}-{provider.model}.json"
    if args.restart:
        progress.unlink(missing_ok=True)
    elif progress.exists():
        print("Continuing the saved run.")
    try:
        run = run_benchmark(cases, args.split, provider, progress=progress)
    except ProgressMismatchError as error:
        print(f"{error} Use --restart to delete the saved run and start again.")
        return 1
    except BenchmarkStoppedError as error:
        print(f"Stopped: {error}")
        print("Everything finished is saved. Run the same command later to continue.")
        return 2
    folder = PRACTICE if provider.name == "fake" else RESULTS
    folder.mkdir(exist_ok=True)
    path = folder / f"{run.created_at:%Y%m%d-%H%M%S}-{args.split}-{provider.model}.json"
    path.write_text(run.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n")
    progress.unlink(missing_ok=True)  # only now, because the result is safe in its own file
    save_report(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
