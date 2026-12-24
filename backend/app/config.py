"""Application settings, read from environment variables or the root `.env` file."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

# app/config.py -> app -> backend -> project root.
# An absolute path means `.env` is found whichever folder the server starts from.
PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env",
        env_file_encoding="utf-8",
        env_prefix="PR_SENTINEL_",
        extra="ignore",
    )

    environment: Literal["development", "test", "production"] = "development"


@lru_cache
def get_settings() -> Settings:
    """Read the settings once and reuse them."""
    return Settings()
