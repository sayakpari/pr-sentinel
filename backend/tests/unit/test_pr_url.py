import pytest

from app.github.errors import InvalidPullRequestUrlError
from app.github.url import parse_pr_url


@pytest.mark.parametrize(
    "url",
    [
        "https://github.com/pallets/click/pull/2800",
        "  https://github.com/pallets/click/pull/2800/  ",
        "https://github.com/pallets/click/pull/2800/files",
        "https://github.com/pallets/click/pull/2800?diff=split#top",
    ],
)
def test_accepts_pull_request_urls(url: str) -> None:
    ref = parse_pr_url(url)

    assert (ref.owner, ref.repo, ref.number) == ("pallets", "click", 2800)
    assert ref.url == "https://github.com/pallets/click/pull/2800"


@pytest.mark.parametrize(
    "url",
    [
        "",
        "not a url",
        "http://github.com/a/b/pull/1",
        "https://gitlab.com/a/b/pull/1",
        "https://github.com.evil.example/a/b/pull/1",
        "https://github.com@evil.example/a/b/pull/1",
        "https://evil.example/https://github.com/a/b/pull/1",
        "https://github.com:8080/a/b/pull/1",
        "https://github.com/a/b/issues/1",
        "https://github.com/a/b/pull/0",
        "https://github.com/a/b/pull/abc",
        "https://github.com/a/../pull/1",
        "https://github.com/a/b/pull/1/../../../x",
        "https://github.com/a/b/pull/1\nhttps://evil.example",
    ],
)
def test_rejects_everything_else(url: str) -> None:
    with pytest.raises(InvalidPullRequestUrlError):
        parse_pr_url(url)
