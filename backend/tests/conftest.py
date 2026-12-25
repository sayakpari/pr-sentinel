from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy.orm import Session, sessionmaker

from app.config import PROJECT_ROOT
from app.db.session import make_engine, make_session_factory


def alembic_config(database_url: str) -> Config:
    config = Config(PROJECT_ROOT / "backend" / "alembic.ini")
    config.attributes["database_url"] = database_url
    return config


@pytest.fixture
def database_url(tmp_path: Path) -> str:
    """A temporary database created by the real migrations."""
    url = f"sqlite:///{(tmp_path / 'test.db').as_posix()}"
    command.upgrade(alembic_config(url), "head")
    return url


@pytest.fixture
def session_factory(database_url: str) -> sessionmaker[Session]:
    return make_session_factory(make_engine(database_url))
