import pytest
from pydantic import ValidationError

from app.config import PROJECT_ROOT, Settings


def test_environment_defaults_to_development(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PR_SENTINEL_ENVIRONMENT", raising=False)

    assert Settings(_env_file=None).environment == "development"


def test_environment_is_read_from_env_variable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PR_SENTINEL_ENVIRONMENT", "production")

    assert Settings(_env_file=None).environment == "production"


def test_unknown_environment_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PR_SENTINEL_ENVIRONMENT", "prodution")

    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_project_root_is_the_folder_with_env_example() -> None:
    assert (PROJECT_ROOT / ".env.example").is_file()
