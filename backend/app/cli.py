"""Small command line tool: `python -m app.cli fetch <pull request URL>`."""

import argparse
import sys

from app.config import get_settings
from app.core.errors import AppError
from app.github.client import GitHubClient
from app.github.models import PullRequest
from app.github.url import parse_pr_url


def fetch(url: str) -> PullRequest:
    with GitHubClient.from_settings(get_settings()) as client:
        return client.fetch_pull_request(parse_pr_url(url))


def main() -> int:
    parser = argparse.ArgumentParser(prog="app.cli")
    commands = parser.add_subparsers(dest="command", required=True)
    fetch_parser = commands.add_parser("fetch", help="show what we read from a pull request")
    fetch_parser.add_argument("url")
    args = parser.parse_args()

    try:
        pr = fetch(args.url)
    except AppError as error:
        print(f"{error.code}: {error.message}", file=sys.stderr)
        return 1

    print(f"{pr.title}\nbase {pr.base_sha}\nhead {pr.head_sha}")
    for file in pr.files:
        print(f"  review  {file.path} ({file.status}, {len(file.patch)} characters)")
    for skipped in pr.skipped_files:
        print(f"  skip    {skipped.path} ({skipped.reason})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
