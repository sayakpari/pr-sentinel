"""The benchmark command. Run it from the `backend` folder.

python ../benchmarks/run.py estimate --split test     show the expected cost, call nothing
python ../benchmarks/run.py run --split test --yes    run it with the provider from .env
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
from benchmarks.results_file import (  # noqa: E402
    Run,
    decisions_template,
    load_cases,
    read_decisions,
    write_report,
)
from benchmarks.runner import estimate, run_benchmark  # noqa: E402

RESULTS = HERE / "results"
PRACTICE = HERE / ".practice"  # fake runs go here. Git ignores it, so they can never look real.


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
    commands.add_parser("report").add_argument("results", type=Path)
    args = parser.parse_args()

    if args.command == "report":
        save_report(args.results)
        return 0

    settings = get_settings()
    cases = load_cases(args.split)
    unverified = sum(not case.reviewer_verified for case in cases)
    print(f"{len(cases)} cases, {unverified} not checked by a person yet.")
    calls, cost = estimate(cases, settings.ai_model)
    price = "unknown" if cost is None else f"about {cost:.2f} US dollars"
    print(f"With {settings.ai_model}: {calls} AI calls, estimated cost {price}.")
    if args.command == "estimate":
        return 0

    provider = create_provider(settings)
    if provider.name != "fake" and not args.yes:
        print("This makes paid AI calls. Add --yes to accept the cost.")
        return 1

    run = run_benchmark(cases, args.split, provider)
    folder = PRACTICE if provider.name == "fake" else RESULTS
    folder.mkdir(exist_ok=True)
    path = folder / f"{run.created_at:%Y%m%d-%H%M%S}-{args.split}-{provider.model}.json"
    path.write_text(run.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n")
    save_report(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
