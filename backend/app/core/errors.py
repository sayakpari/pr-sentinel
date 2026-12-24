"""Errors with a safe message that can be shown to a user."""


class AppError(Exception):
    """Base class for expected problems. `message` must never contain a secret."""

    code = "app_error"
    http_status = 500

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message
