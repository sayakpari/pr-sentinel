# Things only you can do

Work through this list from the top. Nothing here is needed to run the project with the fake AI.

## 1. Choose an AI provider and add a key (Phase 3)

The adapter is written for **Anthropic** as a provisional choice, because its documentation could be
checked fully during the build. You can still choose another one: only
`backend/app/ai/anthropic_provider.py`, the factory and the price table would change.

Prices in US dollars per million tokens, read from the official pages on 2026-12-25:

| Provider | Model | Input | Output | Free tier |
|---|---|---|---|---|
| Anthropic | Claude Haiku 5.5 | 0.10 | 0.50 | No. Smallest credit purchase is 5 dollars. |
| Anthropic | Claude Sonnet 5.6 | 2.00 | 10.00 | No |
| Anthropic | Claude Opus 5.6 | 4.00 | 20.00 | No |
| Google | Gemini 3.8 Flash | 0.75 (1.50 from 2027-01-01) | 3.75 (7.50 from 2027-01-01) | Yes, with request limits |
| OpenAI | gpt-5.6-luna | 0.20 | 1.20 | Not checked |

The Haiku price is for prompts up to 100,000 tokens. The Google and OpenAI numbers came from a search
summary that showed conflicting copies of some prices, so check
<https://ai.google.dev/gemini-api/docs/pricing> and <https://developers.openai.com/api/docs/pricing>
before you rely on them. Anthropic: <https://platform.claude.com/docs/en/about-claude/pricing>.

To use Anthropic:

1. Create a key at <https://platform.claude.com/> and buy credits.
2. Open `.env` in the project folder yourself and set these lines. Do not paste the key in chat.

   ```text
   PR_SENTINEL_AI_PROVIDER=anthropic
   PR_SENTINEL_AI_MODEL=claude-haiku-5-5
   PR_SENTINEL_ANTHROPIC_API_KEY=your key
   ```

3. Finish the Phase 3 check with one small real review. **This makes a paid call.**

   ```powershell
   cd backend
   uv run --no-sync python -m app.cli review https://github.com/pallets/click/pull/2800
   ```

   The last line prints the tokens and the estimated cost.

## 2. Check the 38 benchmark cases by hand (Phase 5)

No case counts as final until you confirm it. This command shows each case with a link to the
original commit, and saves your answer at once. You can stop with `q` and continue later.

```powershell
cd backend
uv run --no-sync python ../benchmarks/check.py cases
```

Look for: is the described bug real, are the marked lines right, and does anything in the diff give
the answer away? If a case is wrong, tell me its name and I will fix or remove it.

## 3. Run the real benchmark (Phases 5 and 6)

**The `run` command makes paid calls.** It needs part 1. See the estimated price first, for free:

```powershell
cd backend
uv run --no-sync python ../benchmarks/run.py estimate --split all
```

1. Improve prompts only with the development cases:
   `uv run --no-sync python ../benchmarks/run.py run --split development --yes`
2. When the prompts are final, run the test cases once:
   `uv run --no-sync python ../benchmarks/run.py run --split test --yes`
3. Decide which findings describe the known bug. Use the decisions file that the run printed:
   `uv run --no-sync python ../benchmarks/check.py matches ../benchmarks/results/NAME.decisions.json`
4. Write the final report:
   `uv run --no-sync python ../benchmarks/run.py report ../benchmarks/results/NAME.json`
5. Copy the numbers from the report into the README table.

## 4. Push to GitHub, then run CI and Semgrep (Phases 0 and 5)

Semgrep could not run on this computer. Windows Smart App Control blocks its engine
(`semgrep-core.exe`), and Docker and WSL are not installed. I did not go around the block. A GitHub
Actions workflow runs it instead. That workflow has never run yet.

1. Create an empty repository on <https://github.com/new>. Do not add a README there.
2. In the project folder, with your own address:

   ```powershell
   git remote add origin https://github.com/YOUR_NAME/pr-sentinel.git
   git push -u origin main
   ```

3. Open the **Actions** tab and check that **CI** is green.
4. Choose **Semgrep benchmark**, then **Run workflow**, once for each split you need.
5. Copy the JSON from the last step of the log into a new file in `benchmarks/results/`, then run the
   `report` command from part 3 on it.

## 5. Decide between one reviewer and two agents (Phase 6)

The benchmark in part 3 runs both. Compare `one reviewer, with validator` with
`two agents, with validator`: quality, seconds per review and cost per review. If two agents are clearly
better, set `PR_SENTINEL_REVIEW_MODE=multi`. Write the result in
`docs/adr/0005-langgraph-and-agents.md`, also if two agents are worse.

## 6. Put the demo online (Phase 7)

The Dockerfile was never built on this computer, because Docker is not installed. The CI workflow builds
and starts it after your first push. Check that the **docker** job is green before you deploy.

Prices read on 2026-12-25 from search summaries of the official pages. Check them again before you pay.

| Host | Cost | Good to know |
|---|---|---|
| [Render](https://render.com/pricing), free | 0 | Sleeps after 15 minutes, then needs about a minute to wake up. Saved reviews are lost at every sleep. |
| Render, paid | from 7 dollars a month, plus 0.25 per GB of disk | Does not sleep. A disk keeps the reviews. |
| [Fly.io](https://fly.io/pricing/), 512 MB | about 3.69 dollars a month, plus 0.15 per GB of volume | A volume keeps the reviews. |
| Hugging Face Spaces with Docker | needs a paid subscription now | Not a good fit. |

**My recommendation:** start with Render free. The saved examples always work, which is enough for a CV
link. One warning: on the free plan the spending count is also lost at every sleep, because it is in the
same database. **Also set a hard monthly limit in your AI provider's account.**

Steps for Render:

1. Do part 4 first, so that the code is on GitHub.
2. Create an account on <https://render.com>, choose **New**, **Web Service**, and connect the repository.
   Render finds the `Dockerfile`.
3. Choose the **Free** plan and set the health check path to `/health`.
4. Type the environment variables in Render yourself: `PR_SENTINEL_AI_PROVIDER`,
   `PR_SENTINEL_AI_MODEL`, `PR_SENTINEL_ANTHROPIC_API_KEY`, `PR_SENTINEL_DAILY_AI_LIMIT_USD`, and
   `FORWARDED_ALLOW_IPS=*`. The last one lets the rate limit see the visitor's address instead of
   Render's. A visitor can fake that address, so the daily limit is the real protection.
   For a demo with no AI cost at all, leave the provider out: it then uses the fake AI.
5. Open the page and test it, then put the link in the README.

## 7. Add a real example review (Phase 7)

The only saved example was made with the fake AI and says so. After part 1 works:

1. Start the server, review a small public pull request, and copy the review ID from the address.
2. `uv run --no-sync python -m app.cli export REVIEW_ID`
3. Read the new file in `backend/app/web/examples/` before you commit it. It will be public.
4. Take new screenshots for `docs/images/`.

## 8. Finish the README and your CV

1. Fill in the benchmark table and the demo link.
2. Write "What I learned" in your own words.
3. Use [CV.md](CV.md), and answer the questions there and in [LEARN.md](LEARN.md) aloud.
