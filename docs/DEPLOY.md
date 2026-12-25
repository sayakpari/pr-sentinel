# Put the demo online

Nothing is deployed yet. All prices come from the official pages, read on 2026-12-25, in US dollars.
Check them again before you pay.

## Options

The app is one Docker container with one process and a SQLite file. It needs a place that keeps that file,
because the file holds the reviews **and today's AI spending count**.

| Host | Cost | Card | Keeps the file? | When nobody visits |
|---|---|---|---|---|
| [Railway Free](https://docs.railway.com/pricing/free-plan) | 0, with 5 dollars of usage each month | No | **Yes**, 0.5 GB volume | Sleeps after 5 to 10 minutes |
| [Render Free](https://render.com/docs/free) | 0, up to 750 hours a month | Not stated | No, lost at every sleep and deploy | Sleeps after 15 minutes, about 1 minute to wake |
| [Koyeb Free](https://www.koyeb.com/docs/reference/instances) | 0 | Yes, says the [FAQ](https://www.koyeb.com/docs/faqs/pricing) | No | Sleeps after 1 hour |
| [Fly.io](https://docs.fly.io/about/pricing), 512 MB | 3.69 a month if always on, plus 0.15 per GB of volume. 5 dollars of usage a month are included once you add a card | Yes, after a 1 dollar trial | Yes | Can stop to save money |
| [Railway Hobby](https://railway.com/pricing) | 5 a month, with 5 dollars of usage | Yes | Yes | Can stay awake |
| [Render, 512 MB](https://render.com/pricing) | 7 a month, plus 0.25 per GB of disk | Yes | Yes, with a disk | Stays awake |
| [Hugging Face Spaces](https://huggingface.co/docs/hub/spaces-overview) | 9 a month (PRO), because Docker Spaces need a paid plan | Yes | Not by default | Sleeps on free hardware |

Google Cloud Run is left out. It can start several copies of the app and has no simple disk, and this app
needs exactly one process and one file.

**Recommendation: Railway Free.** It is the only free option here that keeps the file, and it needs no
card. When the monthly 5 dollars are used up, the service stops until the next month, so it cannot create
a surprise bill. Second choice: Render Free, if you accept that reviews and the spending count are lost
at every sleep.

## Steps for Railway

Deploy first with the fake AI. That needs no key and shows that everything else works.

1. Create an account on <https://railway.com> with your GitHub account. Railway checks that account. If it
   says **Limited Trial**, outgoing connections are restricted, and the app may not reach GitHub.
   You can ask for the check again at <https://railway.com/verify>.
2. Create a project from your GitHub repository. Railway finds the `Dockerfile` by itself.
3. Add a **volume** to the service with the mount path `/data`.
4. Open **Variables** of the service and add these:

   ```text
   PR_SENTINEL_AI_PROVIDER=fake
   PR_SENTINEL_DAILY_AI_LIMIT_USD=0.50
   PR_SENTINEL_REVIEWS_PER_HOUR=10
   RAILWAY_RUN_UID=0
   FORWARDED_ALLOW_IPS=*
   ```

   - `RAILWAY_RUN_UID=0` runs the app as root inside its container. Railway asks for this when an image
     uses a normal user, as ours does, because it mounts volumes as root.
   - `FORWARDED_ALLOW_IPS=*` lets the rate limit see the visitor's address instead of the proxy's. A
     visitor can fake that address, so the daily limit is the real protection.
   - Do not set `PORT`. Railway sets it.
5. In **Settings**, add an HTTP healthcheck with the path `/health`, and keep one replica.
6. In **Settings**, **Networking**, choose **Generate Domain**, then deploy.
7. Test the public address:
   - `/health` answers `{"status":"ok","environment":"production"}`.
   - The start page says "Fake AI mode", and the saved example opens.
   - A review of `https://github.com/pallets/click/pull/2800` finishes.
   - Choose **Redeploy**, then open that review again. If it is still there, the volume works.
8. Put the address in the README behind **Demo**.

After 30 days the trial ends and the service stops. Choose the **Free** plan on the Plans page, then
redeploy.

If GitHub answers "rate limit", create a token with **no** extra permissions on
<https://github.com/settings/personal-access-tokens> and add it as `PR_SENTINEL_GITHUB_TOKEN`. Without a
token, GitHub allows 60 requests an hour for one address, and a host can share its address with others.

## Steps for Render Free

1. Create an account on <https://render.com>, choose **New**, **Web Service**, and connect the repository.
2. Choose the **Free** plan and set the health check path to `/health`.
3. Add the same variables as above, but without `RAILWAY_RUN_UID`.
4. Test it as in step 7 above. A redeploy deletes the saved reviews here. That is expected.

## Switch the demo to Gemini

Do this last, after the Gemini steps in [NEEDS_ME.md](NEEDS_ME.md) work on your computer. Add these
variables on the host, never in the repository:

```text
PR_SENTINEL_AI_PROVIDER=gemini
PR_SENTINEL_AI_MODEL=gemini-3.8-flash
PR_SENTINEL_GEMINI_API_KEY=your key
PR_SENTINEL_GEMINI_REQUESTS_PER_MINUTE=your limit per minute
```

Every visitor then uses your daily Gemini limit. Use a separate Google project without billing for the
demo, so that visitors cannot use up the limit of your benchmark or cost you money.
