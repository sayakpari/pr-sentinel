"""Alembic runs this file for every migration command."""

from alembic import context

from app.config import get_settings
from app.db.models import Base
from app.db.session import make_engine

# Tests pass their own temporary database. Otherwise the normal settings are used.
url = context.config.attributes.get("database_url") or get_settings().database_url

engine = make_engine(url)
with engine.connect() as connection:
    # Batch mode copies a table to change it, because SQLite cannot alter most columns.
    context.configure(connection=connection, target_metadata=Base.metadata, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()
engine.dispose()
