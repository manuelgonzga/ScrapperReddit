# Reddit Intent Worker

## Setup

1. `cd worker`
2. `python -m venv .venv && source .venv/bin/activate` (or `.venv\Scripts\activate` on Windows)
3. `pip install -r requirements.txt`
4. Copy `.env.example` to `.env` and fill in:
   - `REDDIT_CLIENT_ID` / `REDDIT_CLIENT_SECRET` / `REDDIT_USER_AGENT`: create a "script" app at https://www.reddit.com/prefs/apps
   - `DATABASE_URL`: your Supabase Postgres connection string
   - `GEMINI_API_KEY`: from Google AI Studio
   - `TELEGRAM_BOT_TOKEN`: create a bot via @BotFather on Telegram
5. Apply `migrations/001_init.sql` to your Postgres database.

## Running tests

```bash
python -m pytest -v
```

## Manual staging validation (before each release)

The PRAW stream loop in `main.py` cannot be exercised in CI — validate manually:

1. Insert a test user, an active keyword (e.g. `text="programador React"`, low `threshold` like `10` so it's easy to trigger), and a Discord notification channel row (webhook URL of a private test server) directly into the staging database.
2. Run `python -m reddit_worker.main` from the `worker/` directory.
3. Post a test submission on a low-traffic subreddit you control that contains the keyword text, or wait for an organic match on `r/all`.
4. Confirm within a few seconds:
   - A message arrives in the test Discord channel with subreddit, score, link, and suggested reply.
   - A row appears in the `hits` table with `notified = true`.
5. Kill the network connection briefly (e.g. disable Wi-Fi for 10s) and confirm the worker logs a reconnect attempt and resumes processing afterward without crashing.
