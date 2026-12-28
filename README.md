# PR Sentinel

PR Sentinel reviews Python pull requests on GitHub with AI. It looks for bugs and security problems,
and it checks every AI finding against the real diff before showing it.

**The problem:** AI reviewers sometimes invent files, code or line numbers. PR Sentinel makes the model
quote the code it means, searches the real diff for that quote, and rejects the finding if the quote is
not there.

**Demo:** not deployed yet. **Accuracy of the AI:** not measured yet. See [Benchmark](#benchmark).

![The start page](docs/images/home.png)
![A finished review, with sample data from the fake AI](docs/images/review.png)

**The findings in the screenshots are sample data from a fake AI.** They show the interface, not the
quality of a real review.

## How it works

```mermaid
flowchart LR
    U[Web page or API] --> F[Fetch PR from GitHub]
    F --> Q[(Save review as queued)]
    Q --> P[Parse diff]
    P --> S[Split into chunks]
    S --> A[AI reviewer, or two agents in parallel]
    A --> V[Validate evidence and lines]
    V --> D[Merge duplicates]
    D --> R[(Save findings)]
    R --> U
```

- **Line numbers** come only from our diff parser, never from the AI.
- **Pull request content is untrusted.** The model gets no tools, and code from a pull request is never
  executed.
- **Failures are visible.** If one part fails, the review is marked `partial` and keeps the rest.
- **Costs are limited.** A review that could go over the daily limit is refused before any AI call.

Why things are built this way: [docs/adr](docs/adr). A simple explanation of each part:
[docs/LEARN.md](docs/LEARN.md).

## Setup (Windows PowerShell)

You need Git and [uv](https://docs.astral.sh/uv/). uv downloads Python 3.12 if it is missing. Run these
commands from the project folder. No API key is needed, because the fake AI is the default.

```powershell
Copy-Item .env.example .env
cd backend
uv sync --locked --extra dev
uv run --no-sync python -m alembic upgrade head
uv run --no-sync python -m uvicorn app.main:app
```

Open <http://127.0.0.1:8000>. The API documentation is at <http://127.0.0.1:8000/docs>.

For real reviews, set the provider and your key in `.env`. A Gemini key without billing
is free but has request limits, and Google may use what you send to improve its products. **With
billing, or with Anthropic, real reviews cost money.** See
[docs/NEEDS_ME.md](docs/NEEDS_ME.md). To put it online, see [docs/DEPLOY.md](docs/DEPLOY.md).

### API

| Request | Result |
|---|---|
| `POST /api/v1/reviews` with `{"pull_request_url": "..."}` | 202 and a review ID |
| `GET /api/v1/reviews/{id}` | status, counts, tokens and estimated cost at paid prices |
| `GET /api/v1/reviews/{id}/findings` | all findings, including rejected ones with the reason |

The same commit, model and prompt give the same review again. Add `"rerun": true` for a new one.

## Benchmark

The dataset has 28 real bug fixes, used in reverse so that the diff adds the bug, and 10 ordinary
commits with no known bug. They come from 12 open source Python projects.

| Configuration | Precision | Recall | F1 | Clean PRs with false alarm |
|---|---|---|---|---|
| Semgrep (older dataset) | n/a, no findings | 0% (0 of 19) | 0% | 0 of 7 |
| One reviewer, no validator | not measured yet | not measured yet | not measured yet | not measured yet |
| One reviewer, with validator | not measured yet | not measured yet | not measured yet | not measured yet |
| Two agents, with validator | not measured yet | not measured yet | not measured yet | not measured yet |

The numbers are for the 26 test cases: 19 with a known bug and 7 clean. **The Semgrep row is provisional.
It was measured before four test cases were corrected or replaced. All cases are final now, and Semgrep
must run again.** Semgrep 1.190.0 with its free `p/python` rules reported
nothing on the changed lines, so it missed every known bug and raised no false alarm. Those rules look for
known risky patterns, and most of these bugs are mistakes in logic. See the
[full report](benchmarks/results/20261227-163723-test-semgrep.md).

**How the cases were checked:**

| Who | Cases |
|---|---|
| Decided by the author | 25 of 38 |
| Checked only by AI | 13 of 38 |
| Not final yet | 0 of 38 |

An AI (Claude) compared every case with its original commit and wrote [notes](docs/CASE_NOTES.md) with small
examples. The author decided on some cases using those notes, and studied some of them in detail. The AI
checked the others a second time, and these count as final too. **The author did not independently verify
every case.** Every benchmark report shows both numbers.

A finding counts as correct only if a person agrees that
it describes the known bug. See [ADR 0004](docs/adr/0004-benchmark-design.md).

```powershell
cd backend
uv run --no-sync python ../benchmarks/run.py estimate --split test
uv run --no-sync python ../benchmarks/run.py run --split test
```

With the fake AI, `run` is only a practice run. With a real provider it also needs `--yes`, because it
makes real AI calls. If a rate limit stops it, run the same command later and it continues. Reports
always show the cost at paid prices, never zero because of a free tier.

## Checks

```powershell
cd backend
uv run --no-sync python -m pytest
uv run --no-sync python -m ruff check --config pyproject.toml . ../benchmarks
uv run --no-sync python -m ruff format --config pyproject.toml --check . ../benchmarks
uv run --no-sync python -m mypy
```

The commands use `python -m` because Windows Smart App Control can block unsigned files such as
`pytest.exe`. Tests use fake GitHub and AI answers, so they need no key and cost nothing.

## Limitations

- The reviewer sees only the diff, not the whole project. It can miss bugs that need more context.
- The validator proves that a finding points at real changed code. It does not prove that the finding
  is correct.
- The same AI helped to build the benchmark dataset and checked it. For some cases no person made a decision.
  It can miss its own mistakes, so a wrong label is possible.
- The benchmark is small, reversed fixes are not natural pull requests, and a model may have seen these
  public bugs in its training.
- Only public pull requests and `.py` or `.pyi` files are reviewed.
- One server process only: the rate limit and running reviews are kept in its memory.

## What I learned

To be written by the author after the first real benchmark run.
