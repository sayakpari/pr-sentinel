"""Read-only GitHub client. It only ever sends GET requests."""

from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx2

from app.config import Settings
from app.github.errors import (
    GitHubAccessError,
    GitHubRateLimitError,
    GitHubTimeoutError,
    GitHubUnavailableError,
    PullRequestChangedError,
    PullRequestNotFoundError,
)
from app.github.models import ChangedFile, PullRequest, PullRequestRef, SkippedFile, SkipReason

API_URL = "https://api.github.com"
FILES_PER_PAGE = 100
MAX_PAGES = 10


class GitHubClient:
    def __init__(
        self,
        *,
        token: str | None = None,
        max_files: int = 50,
        max_diff_chars: int = 200_000,
        timeout_seconds: float = 15.0,
        transport: httpx2.BaseTransport | None = None,
    ) -> None:
        self._max_files = max_files
        self._max_diff_chars = max_diff_chars
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "pr-sentinel",
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"
        # Redirects happen when a repository is renamed. The HTTP library removes the
        # Authorization header if a redirect goes to a different host.
        self._http = httpx2.Client(
            base_url=API_URL,
            headers=headers,
            timeout=timeout_seconds,
            follow_redirects=True,
            transport=transport,
        )

    @classmethod
    def from_settings(cls, settings: Settings) -> "GitHubClient":
        token = settings.github_token
        return cls(
            token=token.get_secret_value() if token else None,
            max_files=settings.max_files,
            max_diff_chars=settings.max_diff_chars,
        )

    def __enter__(self) -> "GitHubClient":
        return self

    def __exit__(self, *_: object) -> None:
        self._http.close()

    def fetch_pull_request(self, ref: PullRequestRef) -> PullRequest:
        path = f"/repos/{ref.owner}/{ref.repo}/pulls/{ref.number}"
        details = self._get(path).json()
        head_sha = details["head"]["sha"]

        raw_files = self._list_files(f"{path}/files")
        _check_same_commit(raw_files, head_sha)
        files, skipped = self._select_files(raw_files)

        return PullRequest(
            ref=ref,
            title=details["title"],
            base_sha=details["base"]["sha"],
            head_sha=head_sha,
            files=files,
            skipped_files=skipped,
            unlisted_file_count=max(0, details.get("changed_files", 0) - len(raw_files)),
        )

    def _list_files(self, path: str) -> list[dict[str, Any]]:
        """Read page after page until GitHub says there is no next page."""
        files: list[dict[str, Any]] = []
        for page in range(1, MAX_PAGES + 1):
            response = self._get(path, params={"per_page": FILES_PER_PAGE, "page": page})
            files.extend(response.json())
            if "next" not in response.links:
                break
        return files

    def _select_files(
        self, raw_files: list[dict[str, Any]]
    ) -> tuple[list[ChangedFile], list[SkippedFile]]:
        """Choose the files to review. Every other file gets a recorded reason."""
        selected: list[ChangedFile] = []
        skipped: list[SkippedFile] = []
        total_chars = 0

        for raw in raw_files:
            path, patch = raw["filename"], raw.get("patch")
            reason = _content_skip_reason(raw)
            if reason is None and len(selected) >= self._max_files:
                reason = SkipReason.TOO_MANY_FILES
            if reason is None and total_chars + len(patch or "") > self._max_diff_chars:
                reason = SkipReason.DIFF_TOO_LARGE

            if reason is not None or patch is None:
                skipped.append(
                    SkippedFile(path=path, reason=reason or SkipReason.PATCH_NOT_PROVIDED)
                )
                continue

            total_chars += len(patch)
            selected.append(
                ChangedFile(
                    path=path,
                    previous_path=raw.get("previous_filename"),
                    status=raw["status"],
                    patch=patch,
                )
            )
        return selected, skipped

    def _get(self, path: str, params: dict[str, int] | None = None) -> httpx2.Response:
        try:
            response = self._http.get(path, params=params)
        except httpx2.TimeoutException as error:
            raise GitHubTimeoutError("GitHub took too long to answer. Try again.") from error
        except httpx2.HTTPError as error:
            raise GitHubUnavailableError("Could not connect to GitHub. Try again.") from error
        _raise_for_status(response)
        return response


def _content_skip_reason(raw: dict[str, Any]) -> SkipReason | None:
    if not raw["filename"].endswith((".py", ".pyi")):
        return SkipReason.NOT_PYTHON
    if raw["status"] == "removed":
        return SkipReason.DELETED
    if raw.get("patch"):
        return None
    if raw.get("changes", 0) > 0:
        # GitHub leaves out the patch when it is very large.
        return SkipReason.PATCH_NOT_PROVIDED
    if raw["status"] == "renamed":
        return SkipReason.RENAMED_WITHOUT_CHANGES
    return SkipReason.BINARY_OR_EMPTY


def _check_same_commit(raw_files: list[dict[str, Any]], head_sha: str) -> None:
    """Stop if someone pushed between our two requests: the diff would not match the SHA."""
    for raw in raw_files:
        if raw["status"] == "removed":
            continue
        ref = parse_qs(urlsplit(raw.get("contents_url") or "").query).get("ref")
        if ref and ref[0] != head_sha:
            raise PullRequestChangedError(
                "The pull request changed while it was being fetched. Try again."
            )


def _raise_for_status(response: httpx2.Response) -> None:
    status = response.status_code
    if status == 200:
        return
    if status == 429 or (
        status == 403
        and (
            response.headers.get("x-ratelimit-remaining") == "0"
            or "retry-after" in response.headers
        )
    ):
        raise GitHubRateLimitError(
            "GitHub's request limit is used up. Wait, or add a read-only token to .env."
        )
    if status == 404:
        # GitHub answers 404 for private repositories too, so it does not reveal they exist.
        raise PullRequestNotFoundError(
            "Pull request not found. It may not exist, or the repository may be private."
        )
    if status == 401:
        raise GitHubAccessError("GitHub did not accept the token in .env.")
    if status == 403:
        raise GitHubAccessError("GitHub refused access to this pull request.")
    raise GitHubUnavailableError(f"GitHub returned an unexpected answer (HTTP {status}).")
