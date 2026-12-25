# Build from the project folder: docker build -t pr-sentinel .
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.8.12 /uv /usr/local/bin/uv

# The same folders as in the repository, because the settings look for files relative to them.
WORKDIR /srv/backend
ENV UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never PYTHONUNBUFFERED=1 PATH="/srv/backend/.venv/bin:$PATH"

# Dependencies first, so that a code change does not install them again. No dev tools.
COPY backend/pyproject.toml backend/uv.lock backend/.python-version ./
RUN uv sync --locked --no-cache

COPY backend/alembic.ini ./
COPY backend/alembic ./alembic
COPY backend/app ./app

# Run without administrator rights. Only /data can be written.
RUN useradd --create-home app && mkdir /data && chown app /data
USER app
ENV PR_SENTINEL_ENVIRONMENT=production PR_SENTINEL_DATABASE_URL=sqlite:////data/pr_sentinel.db PORT=8000
EXPOSE 8000

# One process only: the rate limit and the background reviews live in its memory.
CMD ["sh", "-c", "python -m alembic upgrade head && exec python -m uvicorn app.main:app --host 0.0.0.0 --port ${PORT}"]
