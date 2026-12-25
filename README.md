# PR Sentinel

PR Sentinel will review Python GitHub pull requests with AI and tie each finding to a real changed line.

**Status:** early development. Only the server setup and a health check exist today. See
[docs/PROGRESS.md](docs/PROGRESS.md).

## Setup (Windows PowerShell)

You need Git and [uv](https://docs.astral.sh/uv/). uv downloads Python 3.12 if it is missing.
Run these commands from the project folder.

```powershell
Copy-Item .env.example .env
cd backend
uv sync --locked --extra dev
uv run --no-sync python -m alembic upgrade head
uv run --no-sync python -m uvicorn app.main:app --reload
```

Then open <http://127.0.0.1:8000/health>. The API docs are at <http://127.0.0.1:8000/docs>.

## Checks

Run these from `backend`:

```powershell
uv run --no-sync python -m pytest
uv run --no-sync python -m ruff check --config pyproject.toml . ../benchmarks
uv run --no-sync python -m ruff format --config pyproject.toml --check . ../benchmarks
uv run --no-sync python -m mypy
```

The commands use `python -m` because Windows Smart App Control can block unsigned files such as
`pytest.exe`.
