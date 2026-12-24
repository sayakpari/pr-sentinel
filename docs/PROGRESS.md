# Progress

## Finished phases

- **Phase 0, setup (2026-12-25):** FastAPI server, `GET /health`, settings, tests, Ruff, MyPy, CI
  workflow.

## Decisions

- The repository root is the existing `AI_Code-reader` folder, not a nested `pr-sentinel` folder.
- uv manages Python 3.12 and the lock file. See [ADR 0001](adr/0001-uv-for-python-and-dependencies.md).
- Our environment variables start with `PR_SENTINEL_`, so they cannot clash with other programs.

## Known problems

- Windows Smart App Control is on and blocks some unsigned files. It always blocked `pytest.exe`, so
  run tools with `python -m`. It also blocked a compiled MyPy file once, then allowed it. A new or
  updated package with compiled files could be blocked in the same way.
- The CI workflow has not run yet, because nothing has been pushed to GitHub.
- `docs/spec.pdf` is not present. The master build prompt is the only specification.

## Next step

Phase 1: fetch a pull request. Wait for `NEXT`.
