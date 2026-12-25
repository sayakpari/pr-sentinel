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
