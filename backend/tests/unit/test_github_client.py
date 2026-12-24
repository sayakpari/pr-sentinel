"""All GitHub answers here are fake. No test in this file uses the network."""

from collections.abc import Callable
from typing import Any

import httpx2
import pytest

from app.core.errors import AppError
from app.github.client import GitHubClient
from app.github.errors import (
    GitHubAccessError,
    GitHubRateLimitError,
    GitHubTimeoutError,
    GitHubUnavailableError,
    PullRequestChangedError,
    PullRequestNotFoundError,
)
from app.github.models import PullRequest, PullRequestRef

REF = PullRequestRef(owner="o", repo="r", number=1)
HEAD = "a" * 40
PATCH = "@@ -1 +1 @@\n-old\n+new"


def raw_file(name: str = "a.py", **changes: Any) -> dict[str, Any]:
    file: dict[str, Any] = {
        "filename": name,
        "status": "modified",
        "changes": 2,
        "patch": PATCH,
        "contents_url": f"https://api.github.com/repos/o/r/contents/{name}?ref={HEAD}",
    }
    file.update(changes)
    return {key: value for key, value in file.items() if value is not None}


def fetch(
    files: list[dict[str, Any]], *, changed_files: int | None = None, **options: Any
) -> PullRequest:
    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path.endswith("/files"):
            return httpx2.Response(200, json=files)
        count = len(files) if changed_files is None else changed_files
        return httpx2.Response(
            200,
            json={
                "title": "T",
                "base": {"sha": "b" * 40},
                "head": {"sha": HEAD},
                "changed_files": count,
            },
        )

    with GitHubClient(transport=httpx2.MockTransport(handler), **options) as client:
        return client.fetch_pull_request(REF)


def skipped(pr: PullRequest) -> dict[str, str]:
    return {file.path: file.reason.value for file in pr.skipped_files}


def test_fetches_title_shas_and_files() -> None:
    pr = fetch([raw_file()])

    assert (pr.title, pr.base_sha, pr.head_sha) == ("T", "b" * 40, HEAD)
    assert [(file.path, file.patch) for file in pr.files] == [("a.py", PATCH)]
    assert pr.skipped_files == []


def test_reads_every_page() -> None:
    pages_asked: list[str] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        if not request.url.path.endswith("/files"):
            details = {"title": "T", "base": {"sha": "b"}, "head": {"sha": HEAD}}
            return httpx2.Response(200, json=details)
        page = request.url.params["page"]
        pages_asked.append(page)
        link = f'<{request.url}>; rel="next"' if page != "3" else ""
        return httpx2.Response(200, json=[raw_file(f"p{page}.py")], headers={"link": link})

    with GitHubClient(transport=httpx2.MockTransport(handler)) as client:
        pr = client.fetch_pull_request(REF)

    assert pages_asked == ["1", "2", "3"]
    assert [file.path for file in pr.files] == ["p1.py", "p2.py", "p3.py"]


def test_records_why_each_file_was_skipped() -> None:
    pr = fetch(
        [
            raw_file("notes.md"),
            raw_file("gone.py", status="removed"),
            raw_file("moved.py", status="renamed", changes=0, patch=None),
            raw_file("binary.py", changes=0, patch=None),
            raw_file("huge.py", changes=90_000, patch=None),
        ]
    )

    assert pr.files == []
    assert skipped(pr) == {
        "notes.md": "not_python",
        "gone.py": "deleted",
        "moved.py": "renamed_without_changes",
        "binary.py": "binary_or_empty",
        "huge.py": "patch_not_provided",
    }


def test_renamed_file_with_changes_keeps_its_old_path() -> None:
    pr = fetch([raw_file("new.py", status="renamed", previous_filename="old.py")])

    assert (pr.files[0].path, pr.files[0].previous_path) == ("new.py", "old.py")


def test_file_count_limit() -> None:
    pr = fetch([raw_file("doc.md"), raw_file("a.py"), raw_file("b.py")], max_files=1)

    assert [file.path for file in pr.files] == ["a.py"]
    assert skipped(pr) == {"doc.md": "not_python", "b.py": "too_many_files"}


def test_diff_size_limit_skips_only_files_that_do_not_fit() -> None:
    big = PATCH + "x" * 100
    pr = fetch(
        [raw_file("a.py"), raw_file("big.py", patch=big), raw_file("c.py")],
        max_diff_chars=len(PATCH) * 2,
    )

    assert [file.path for file in pr.files] == ["a.py", "c.py"]
    assert skipped(pr) == {"big.py": "diff_too_large"}


def test_counts_files_github_did_not_list() -> None:
    assert fetch([raw_file()], changed_files=5).unlisted_file_count == 4


def test_new_push_during_fetch_is_detected() -> None:
    other = "https://api.github.com/repos/o/r/contents/a.py?ref=" + "c" * 40

    with pytest.raises(PullRequestChangedError):
        fetch([raw_file(contents_url=other)])


@pytest.mark.parametrize(
    ("status", "headers", "expected"),
    [
        (404, {}, PullRequestNotFoundError),
        (401, {}, GitHubAccessError),
        (403, {"x-ratelimit-remaining": "42"}, GitHubAccessError),
        (403, {"x-ratelimit-remaining": "0"}, GitHubRateLimitError),
        (403, {"retry-after": "60"}, GitHubRateLimitError),
        (429, {}, GitHubRateLimitError),
        (500, {}, GitHubUnavailableError),
    ],
)
def test_http_errors(status: int, headers: dict[str, str], expected: type[AppError]) -> None:
    transport = httpx2.MockTransport(lambda _: httpx2.Response(status, headers=headers))

    with GitHubClient(transport=transport) as client, pytest.raises(expected):
        client.fetch_pull_request(REF)


def raising(error: Exception) -> Callable[[httpx2.Request], httpx2.Response]:
    def handler(_: httpx2.Request) -> httpx2.Response:
        raise error

    return handler


@pytest.mark.parametrize(
    ("raised", "expected"),
    [
        (httpx2.ReadTimeout("slow"), GitHubTimeoutError),
        (httpx2.ConnectError("down"), GitHubUnavailableError),
    ],
)
def test_network_errors(raised: Exception, expected: type[AppError]) -> None:
    transport = httpx2.MockTransport(raising(raised))

    with GitHubClient(transport=transport) as client, pytest.raises(expected):
        client.fetch_pull_request(REF)


def test_token_is_sent_only_when_set_and_never_in_errors() -> None:
    seen: list[str | None] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        seen.append(request.headers.get("authorization"))
        return httpx2.Response(401)

    for token in (None, "secret-value"):
        with (
            GitHubClient(token=token, transport=httpx2.MockTransport(handler)) as client,
            pytest.raises(GitHubAccessError) as caught,
        ):
            client.fetch_pull_request(REF)
        assert "secret-value" not in str(caught.value)

    assert seen == [None, "Bearer secret-value"]
