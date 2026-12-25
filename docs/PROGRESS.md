# Progress

## Finished phases

- **Phase 0, setup (2026-12-25):** FastAPI server, `GET /health`, settings, tests, Ruff, MyPy, CI
  workflow.
- **Phase 1, fetch a pull request:** URL check, read-only GitHub client, pagination, limits, skip reasons. 41 tests pass. Real PR fetched: pallets/click#2800.
- **Phase 2, diff parser and line map:** parser, `is_changed_line`, chunker. 63 tests pass. Added and removed line counts also matched GitHub's own counts for 9 files from 3 real PRs.
- **Phase 3, first AI reviewer: WAITING FOR ME.** Provider base class with retries, one repair attempt and cost tracking; Anthropic adapter; fake provider; prompt `reviewer_v1`. 87 tests pass with mocked answers. No real AI call has been made. See [NEEDS_ME.md](NEEDS_ME.md), part 1.
- **Phase 4, validator, database and API:** evidence-based validator, duplicate merging, SQLite with Alembic, three review endpoints, restart handling. 129 tests pass.

## Decisions

- The repository root is the existing `AI_Code-reader` folder, not a nested `pr-sentinel` folder.
- uv manages Python 3.12 and the lock file. See [ADR 0001](adr/0001-uv-for-python-and-dependencies.md).
- Our environment variables start with `PR_SENTINEL_`, so they cannot clash with other programs.
- On 2026-12-25 the plan changed: Phases 1-7 are built in one go, and Claude also writes the parser, validator and metrics.
- Only .py and .pyi files are reviewed. Every other file is recorded as skipped, with a reason.
- Anthropic is a provisional provider choice until the owner decides.
- Line numbers come from the quoted evidence, not from the AI. See [ADR 0003](adr/0003-evidence-decides-the-line-number.md).
- The pull request is fetched during the POST request, so a wrong URL fails at once and the background job uses one fixed snapshot.

## Known problems

- Windows Smart App Control is on and blocks some unsigned files. It always blocked `pytest.exe`, so
  run tools with `python -m`. It also blocked a compiled MyPy file once, then allowed it. A new or
  updated package with compiled files could be blocked in the same way.
- The CI workflow has not run yet, because nothing has been pushed to GitHub.
- `docs/spec.pdf` is not present. The master build prompt is the only specification.
- GitHub's file list is read up to 1000 files. Any beyond that are counted in `unlisted_file_count`.
- The prompt has never been tried on a real model.
- Restart handling assumes one server process. Two processes would mark each other's reviews as failed.
- Two different problems with the same category on the same line are merged as duplicates.

## Next step

Phase 5: benchmark.
