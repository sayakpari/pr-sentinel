# Things only you can do

Work through this list from the top. Nothing here is needed to run the project with the fake AI. Gemini
comes last, as you decided.

## 1. Decide on the 38 benchmark cases (Phase 5)

You chose to decide on part of the cases yourself. 13 others are checked only by AI and count as final. Seven
cases still wait for you: security-01, security-02, security-04, security-05, security-09, clean-04 and clean-05. This command shows each case with a link to the
original commit, and saves your answer at once. You can stop with `q` and continue later. The notes in [CASE_NOTES.md](CASE_NOTES.md)
help you, with the unusual cases at the top.

```powershell
cd backend
uv run --no-sync python ../benchmarks/check.py cases
uv run --no-sync python ../benchmarks/check.py review
uv run --no-sync python ../benchmarks/check.py status
```

An `n` or a skip is saved with your reason in `benchmarks/case_answers.json`. Skipped cases come back the
next time. A case with an `n` comes back after it is changed. To answer one case again, put its name after
`cases`. `review` goes through your saved answers again: `y` or `n` replaces an answer, and Enter keeps it.

Look for: is the described bug real, are the marked lines right, and does anything in the diff give
the answer away? If a case is wrong, tell me its name and I will fix or remove it.

## 2. Run Semgrep and decide its matches (Phase 5)

**Done on 2026-12-27** for the test cases. It had no findings, so there are no matches to decide.

**It must run again**, because four test cases changed after that run (clean-01, clean-05, clean-10 and
security-04).
Wait until all 38 cases are final, and then do these steps once more.

Semgrep makes no AI call, so you can do this before Gemini. It runs on GitHub, because Windows blocks it
on this computer. You need only the website:

1. Open <https://github.com/sayakpari/pr-sentinel/actions/workflows/semgrep-benchmark.yml> and sign in.
2. Click **Run workflow** on the right. Keep the branch `main` and the split `test`. Click the green
   **Run workflow** button.
3. Reload the page after a few seconds and click the new run. Wait for the green check mark.
4. On the page of the run, scroll down to **Artifacts** and click **semgrep-test**. This downloads
   `semgrep-test.zip`.
5. Right-click the zip file, choose **Extract All**, and move the three files (`.json`,
   `.decisions.json` and `.md`) directly into `benchmarks/results/`, without a folder around them.
   Do not rename them.

If the run is red: click the job **semgrep**, open the step with the red cross, and send me its text.

If the run has findings near a known bug, its `.decisions.json` file lists them. Replace `NAME` with the
name of your file:

```powershell
cd backend
uv run --no-sync python ../benchmarks/check.py matches ../benchmarks/results/NAME.decisions.json
uv run --no-sync python ../benchmarks/run.py report ../benchmarks/results/NAME.json
```

## 3. Put the demo online with the fake AI (Phase 7)

Choose a host and follow [DEPLOY.md](DEPLOY.md). My recommendation is Railway Free. You need an account
there, so I cannot do this part.

## 4. Connect Gemini, in this order

### Step 1: add your key and make one small call (Phase 3)

You chose **Gemini on the free tier**. The model is `gemini-3.8-flash`: Google's newest stable Flash
model, with a free tier and structured output. The adapter is tested with mocked answers only.

Paid prices in US dollars per million tokens, from <https://ai.google.dev/gemini-api/docs/pricing>, read
on 2026-12-25. We use them to show what a run would cost, even when you pay nothing:

| Until | Input | Output, with thinking |
|---|---|---|
| 2026-12-31 | 0.75 | 3.75 |
| from 2027-01-01 | 1.50 | 7.50 |

Good to know before you start:

- **On the free tier, Google may use what you send to improve its products.** Review only public code.
- Google does not publish the free limits of this model. You see yours at
  <https://aistudio.google.com/rate-limit>.
- The daily limit resets at midnight Pacific time. Limits belong to the project, so a second key in the
  same project does not help.

Steps:

1. Create a key at <https://aistudio.google.com/apikey>. **Do not turn on billing for its project**, or
   the calls cost real money.
2. Open the rate limit page above and write down the requests per minute and per day for Gemini 3.8 Flash.
3. In the project folder, copy the example file if you have no `.env` yet: `Copy-Item .env.example .env`
4. Open `.env` yourself and set these lines. Do not paste the key in chat.

   ```text
   PR_SENTINEL_AI_PROVIDER=gemini
   PR_SENTINEL_AI_MODEL=gemini-3.8-flash
   PR_SENTINEL_GEMINI_API_KEY=your key
   PR_SENTINEL_GEMINI_REQUESTS_PER_MINUTE=your limit per minute
   ```

5. Finish the Phase 3 check with one small real review. **This makes a real AI call.**

   ```powershell
   cd backend
   uv run --no-sync python -m app.cli review https://github.com/pallets/click/pull/2800
   ```

   The last line prints the tokens and the cost at paid prices.

The Anthropic adapter still works. For it, set `PR_SENTINEL_AI_PROVIDER=anthropic`,
`PR_SENTINEL_AI_MODEL=claude-haiku-5-5` and `PR_SENTINEL_ANTHROPIC_API_KEY`. It has no free tier.

### Step 2: run the real benchmark (Phases 5 and 6)

**The `run` command makes real AI calls.** It needs step 1. See the number of calls and the estimated
price first, without any call:

```powershell
cd backend
uv run --no-sync python ../benchmarks/run.py estimate --split all
```

With `gemini-3.8-flash` this is at least 36 calls for the development cases and 78 for the test cases.
Retries and repairs add more. At paid prices they would cost about 0.39 and 0.84 US dollars, or twice
that from 2027-01-01.

**If the daily limit stops the run, nothing finished is lost.** Run the same command again the next day
and it continues. Do not change prompts or cases in between: the program then refuses to continue,
because the results would not be comparable. `--restart` deletes the saved progress and starts again.

1. Improve prompts only with the development cases:
   `uv run --no-sync python ../benchmarks/run.py run --split development --yes`
2. When the prompts are final, run the test cases once:
   `uv run --no-sync python ../benchmarks/run.py run --split test --yes`
3. Decide which findings describe the known bug. Use the decisions file that the run printed:
   `uv run --no-sync python ../benchmarks/check.py matches ../benchmarks/results/NAME.decisions.json`
4. Write the final report:
   `uv run --no-sync python ../benchmarks/run.py report ../benchmarks/results/NAME.json`
5. Copy the numbers from the report of the **test** split into the README table.

### Step 3: decide between one reviewer and two agents (Phase 6)

The benchmark in step 2 runs both. Compare `one reviewer, with validator` with
`two agents, with validator`: quality, AI seconds per review and cost per review. If two agents are
clearly better, set `PR_SENTINEL_REVIEW_MODE=multi`. Write the result in
`docs/adr/0005-langgraph-and-agents.md`, also if two agents are worse.

### Step 4: add a real example review (Phase 7)

The only saved example is sample data from the fake AI, and it says so.

1. Start the server, review a small public pull request, and copy the review ID from the address.
2. `uv run --no-sync python -m app.cli export REVIEW_ID`
3. Read the new file in `backend/app/web/examples/` before you commit it. It will be public.
4. Take new screenshots for `docs/images/`.

### Step 5: switch the online demo to Gemini

Follow the last part of [DEPLOY.md](DEPLOY.md).

## 5. Finish the README and your CV

1. Fill in the AI rows of the benchmark table and the demo link.
2. Write "What I learned" in your own words.
3. Use [CV.md](CV.md), and answer the questions there and in [LEARN.md](LEARN.md) aloud.
