# ADR 0001: Use uv for Python and dependencies

**Status:** accepted, 2026-12-25

## Context

The project needs Python 3.12, but the default Python on the development computer is 3.15. It also
needs a lock file, so that every computer and CI install the same versions.

## Decision

Use uv. `backend/.python-version` selects Python 3.12, `backend/pyproject.toml` lists the direct
dependencies, and `backend/uv.lock` records the exact version of every package.

## Alternatives

- **pip and venv:** already known to most people, but the lock file needs another tool.
- **Poetry:** has a lock file, but would be a new install. uv was already on the computer.

## Consequences

- Anyone running the project from source must install uv.
- CI uses `uv sync --locked`, which fails if the lock file is out of date.
