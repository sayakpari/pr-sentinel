"""Everything that can go wrong while fetching a pull request."""

from app.core.errors import AppError


class InvalidPullRequestUrlError(AppError):
    code = "invalid_pull_request_url"
    http_status = 422


class PullRequestNotFoundError(AppError):
    code = "pull_request_not_found"
    http_status = 404


class GitHubAccessError(AppError):
    code = "github_access_denied"
    http_status = 502


class GitHubRateLimitError(AppError):
    code = "github_rate_limited"
    http_status = 503


class GitHubTimeoutError(AppError):
    code = "github_timeout"
    http_status = 504


class GitHubUnavailableError(AppError):
    code = "github_unavailable"
    http_status = 502


class PullRequestChangedError(AppError):
    code = "pull_request_changed"
    http_status = 409
