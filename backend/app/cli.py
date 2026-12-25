"""Small command line tool.

python -m app.cli fetch <pull request URL>     show what we read from GitHub
python -m app.cli review <pull request URL>    also ask the AI reviewer, without saving anything
python -m app.cli export <review ID>           save a finished review as a public example page
"""

import argparse
import sys

from app.ai.factory import create_provider
from app.ai.provider import AIError, Usage
from app.ai.reviewer import GENERAL_REVIEWER, review_chunk
from app.api.reviews import read_findings, read_review
from app.config import get_settings
from app.core.errors import AppError
from app.diff.build import build_diff
from app.diff.chunker import split_into_chunks
from app.github.client import GitHubClient
from app.github.models import PullRequest
from app.github.url import parse_pr_url
from app.main import create_review_service
from app.web.pages import WEB_FOLDER, Example


def fetch(url: str) -> PullRequest:
    with GitHubClient.from_settings(get_settings()) as client:
        return client.fetch_pull_request(parse_pr_url(url))


def show_pull_request(pr: PullRequest) -> None:
    print(f"{pr.title}\nbase {pr.base_sha}\nhead {pr.head_sha}")
    for file in pr.files:
        print(f"  review  {file.path} ({file.status}, {len(file.patch)} characters)")
    for skipped in pr.skipped_files:
        print(f"  skip    {skipped.path} ({skipped.reason})")


def show_candidates(pr: PullRequest) -> None:
    provider = create_provider(get_settings())
    diff, _ = build_diff(pr)
    usage = Usage()
    for chunk in split_into_chunks(diff):
        result = review_chunk(provider, GENERAL_REVIEWER, pr.title, chunk)
        usage += result.usage
        for item in result.output.findings:
            print(f"\n[{item.severity}] {item.title}\n  {item.file_path}:{item.start_line}")
            print(f"  evidence: {item.evidence}\n  {item.explanation}")
    print(f"\nmodel {provider.model}, prompt {GENERAL_REVIEWER.prompt_version}, {usage}")


def export_example(review_id: str) -> None:
    service = create_review_service(get_settings())
    example = Example(
        review=read_review(service, review_id), findings=read_findings(service, review_id)
    )
    ref = parse_pr_url(example.review.pr_url)
    name = f"{ref.owner}-{ref.repo}-{ref.number}-{example.review.model}".lower()
    path = WEB_FOLDER / "examples" / f"{name}.json"
    path.write_text(example.model_dump_json(indent=2) + "\n", encoding="utf-8", newline="\n")
    print(f"Saved {path}. Read it before you commit it, because it will be public.")


def main() -> int:
    parser = argparse.ArgumentParser(prog="app.cli")
    parser.add_argument("command", choices=["fetch", "review", "export"])
    parser.add_argument("target", help="a pull request URL, or a review ID for export")
    args = parser.parse_args()

    try:
        if args.command == "export":
            export_example(args.target)
            return 0
        pr = fetch(args.target)
        show_pull_request(pr)
        if args.command == "review":
            show_candidates(pr)
    except AppError as error:
        print(f"{error.code}: {error.message}", file=sys.stderr)
        return 1
    except AIError as error:
        print(f"ai_error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
