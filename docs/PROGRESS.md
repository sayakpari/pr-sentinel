# Progress

## Finished phases

- **Phase 0, setup (2026-12-25):** FastAPI server, `GET /health`, settings, tests, Ruff, MyPy, CI
  workflow.
- **Phase 1, fetch a pull request:** URL check, read-only GitHub client, pagination, limits, skip reasons. 41 tests pass. Real PR fetched: pallets/click#2800.
- **Phase 2, diff parser and line map:** parser, `is_changed_line`, chunker. 63 tests pass. Added and removed line counts also matched GitHub's own counts for 9 files from 3 real PRs.
- **Phase 3, first AI reviewer: WAITING FOR ME.** Provider base class with retries, one repair attempt and cost tracking; Gemini and Anthropic adapters; fake provider; prompt `reviewer_v1`. 87 tests pass with mocked answers. No real AI call has been made. See [NEEDS_ME.md](NEEDS_ME.md), part 4, step 1.
- **Phase 4, validator, database and API:** evidence-based validator, duplicate merging, SQLite with Alembic, three review endpoints, restart handling. 129 tests pass.
- **Phase 5, benchmark: WAITING FOR ME.** 28 bug cases and 10 clean cases from 12 projects (12 development, 26 test), metrics, runner, reports, Semgrep script and workflow. 226 tests pass. All 476 case lines were compared with the real files on GitHub. The owner is deciding on the cases, and no real AI run exists. See [NEEDS_ME.md](NEEDS_ME.md), parts 1, 2 and 4.
- **Phase 6, two agents with LangGraph: WAITING FOR ME.** Security and bug agents run in parallel. Tests cover success, one agent failing, all failing, retry, and the `max_concurrency` limit. 234 tests pass. The comparison with the single reviewer needs the real benchmark run. See [NEEDS_ME.md](NEEDS_ME.md), part 4, steps 2 and 3.
- **Phase 7, UI, deployment and README: WAITING FOR ME.** Web pages, rate limit, daily spending limit, saved examples, Dockerfile, README, [LEARN.md](LEARN.md) and [CV.md](CV.md). 250 tests pass. Not done: demo link, real example, real AI benchmark numbers. CI builds and starts the Docker image successfully.

- **Work without a key (2026-12-25):** 287 tests pass. No secret found in the files or in the Git history. The whole app was tested in Edge with the fake AI, on a desktop and at 375 and 320 pixels: running, completed, partial and failed reviews, all finding groups, wrong addresses. Fixed: long titles made the page scroll sideways, unknown addresses showed raw JSON, the page icon was missing. The README commands work in a clean clone. Hosting options and steps are in [DEPLOY.md](DEPLOY.md). The code goes to <https://github.com/sayakpari/pr-sentinel>, where CI also builds the Docker image.
- **Semgrep baseline (2026-12-27):** ran on GitHub at commit `707cc26` with the 26 test cases. All files were scanned, 0 findings on changed lines: recall 0% (0 of 19), precision cannot be calculated, false alarms on 0 of 7 clean cases. There are no matches to decide. **Provisional**, because the owner has not decided on all cases. Checking a case does not change the dataset version, but editing or removing a test case does, and then Semgrep must run again.
- **Case check (2026-12-27, in progress):** an AI compared all 38 cases with their original commits. The owner makes the final decision on each case using those notes, and studied some cases in detail, but did not independently verify every case. 17 of 38 cases have a decision. `check.py status` shows the current count. The owner decided on six doubtful cases: clean-01 and clean-03 were replaced, clean-05 and security-09 got better descriptions, security-04 became a `bug`, and security-08 stays with a remark. The five edited cases are unchecked again. [CASE_NOTES.md](CASE_NOTES.md) has AI notes for all 38 cases. `check.py` saves `n` answers and skips with a reason, and `check.py review` goes through saved answers again. **Semgrep must run again** when all 38 cases are final, because three test cases changed.

## Decisions

- The repository root is the existing `AI_Code-reader` folder, not a nested `pr-sentinel` folder.
- uv manages Python 3.12 and the lock file. See [ADR 0001](adr/0001-uv-for-python-and-dependencies.md).
- Our environment variables start with `PR_SENTINEL_`, so they cannot clash with other programs.
- On 2026-12-25 the plan changed: Phases 1-7 are built in one go, and Claude also writes the parser, validator and metrics.
- Only .py and .pyi files are reviewed. Every other file is recorded as skipped, with a reason.
- The owner chose Gemini on the free tier (2026-12-25), with the model `gemini-3.8-flash`. The Anthropic adapter stays as a second option.
- The Gemini adapter uses the Interactions API, because Google calls the older `generateContent` legacy. It sends `store: false`, so Google does not keep requests for later retrieval.
- The owner chose Render Free for the demo (2026-12-27), not Railway. Reviews and the spending count are lost there at every sleep and deploy.
- Gemini is connected last. Until then only the fake AI is used, and its output is labelled as sample data.
- Cost is always counted at paid prices, with thinking tokens as output. One benchmark run uses the prices of its first day, because the Gemini prices double on 2027-01-01.
- A benchmark run saves its progress after every review. A rate limit, outage or refused key stops it and is never recorded as a result, except when the same case hits an outage three times.
- Line numbers come from the quoted evidence, not from the AI. See [ADR 0003](adr/0003-evidence-decides-the-line-number.md).
- The pull request is fetched during the POST request, so a wrong URL fails at once and the background job uses one fixed snapshot.
- A benchmark match needs a person's decision. See [ADR 0004](adr/0004-benchmark-design.md).
- The single reviewer stays the default until a real run shows that two agents are better. See [ADR 0005](adr/0005-langgraph-and-agents.md).
- Each review reserves its highest possible cost before it starts, so the daily limit also works while reviews are running.

## Known problems

- Windows Smart App Control is on and blocks some unsigned files. It always blocked `pytest.exe`, so
  run tools with `python -m`. It also blocks MyPy's compiled files on some days and allows them on
  others. CI runs MyPy on Linux, so its result there counts.
- `docs/spec.pdf` is not present. The master build prompt is the only specification.
- GitHub's file list is read up to 1000 files. Any beyond that are counted in `unlisted_file_count`.
- The prompts have never been tried on a real model, and the Gemini adapter has only seen mocked answers.
- Google does not publish the free limits of `gemini-3.8-flash`, so the default of 5 requests per minute is a guess.
- The daily spending limit counts paid prices, so it can refuse reviews on the free tier too.
- Restart handling assumes one server process. Two processes would mark each other's reviews as failed.
- Two different problems with the same category on the same line are merged as duplicates.
- Semgrep cannot run on this computer because Smart App Control blocks its engine. It runs in a GitHub Actions workflow instead.
- Docker is not installed on this computer, so only CI builds the image.
- On a host without a permanent disk, a restart clears the database and with it today's spending count.
- The rate limit is kept in memory, and behind a proxy it depends on an address that a visitor can fake.

## Next step

Work through [NEEDS_ME.md](NEEDS_ME.md). Part A is complete only when every phase above is no longer waiting. Do not start Part B before the owner asks.
