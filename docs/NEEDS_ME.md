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
