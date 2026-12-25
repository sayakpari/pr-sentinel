"""Application settings, read from environment variables or the root `.env` file."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

# app/config.py -> app -> backend -> project root.
# An absolute path means `.env` is found whichever folder the server starts from.
PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        env_prefix="PR_SENTINEL_",
        env_ignore_empty=True,
        extra="ignore",
    )

    environment: Literal["development", "test", "production"] = "development"

    database_url: str = f"sqlite:///{(PROJECT_ROOT / 'backend' / 'pr_sentinel.db').as_posix()}"

    # SecretStr hides the value if the settings are ever printed or logged.
    github_token: SecretStr | None = None
    max_files: int = Field(default=50, ge=1, le=300)
    max_diff_chars: int = Field(default=200_000, ge=1_000, le=1_000_000)

    # "fake" costs nothing and never uses the network.
    ai_provider: Literal["fake", "gemini", "anthropic"] = "fake"
    # "single" is one general reviewer. "multi" is a security agent and a bug agent in parallel.
    review_mode: Literal["single", "multi"] = "single"
    max_parallel_ai_calls: int = Field(default=4, ge=1, le=20)
    # Reviews that could go over this amount per day (UTC) are refused before any AI call.
    daily_ai_limit_usd: float = Field(default=0.50, ge=0)
    reviews_per_hour: int = Field(default=10, ge=1)
    ai_model: str = "gemini-3.8-flash"
    gemini_api_key: SecretStr | None = None
    # Google shows the real limit only in your own account. 5 is a careful guess, not a fact.
    gemini_requests_per_minute: int = Field(default=5, ge=1, le=10_000)
    anthropic_api_key: SecretStr | None = None


@lru_cache
def get_settings() -> Settings:
    """Read the settings once and reuse them."""
    return Settings()
