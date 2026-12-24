"""Turn a pull request URL into owner, repository and number."""

import re

from app.github.errors import InvalidPullRequestUrlError
from app.github.models import PullRequestRef

# The whole text must match, so another host, a port or a username can never slip through.
_PR_URL = re.compile(
    r"https://github\.com/"
    r"(?P<owner>[A-Za-z0-9](?:[A-Za-z0-9-]{0,38}))/"
    r"(?P<repo>[A-Za-z0-9._-]{1,100})/"
    r"pull/(?P<number>[1-9][0-9]{0,9})"
    r"(?:/(?:files|changes|commits|checks))?/?(?:[?#]\S*)?"
)


def parse_pr_url(url: str) -> PullRequestRef:
    match = _PR_URL.fullmatch(url.strip())
    if match is None or match["repo"] in {".", ".."}:
        raise InvalidPullRequestUrlError(
            "Enter a GitHub pull request URL such as https://github.com/owner/repo/pull/123"
        )
    return PullRequestRef(owner=match["owner"], repo=match["repo"], number=int(match["number"]))
