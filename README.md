# Coverage Tracker App

A Flask app that tracks your stock coverage by sub-sector, computes performance **since the prior Friday close**, ranks stocks best-to-worst, and sends an email alert every Friday at **10:00pm UK time**.

## What this version improves

- Uses a true *"since prior Friday"* window rather than a fixed 5-row lookback.
- Loads news on hover via API (`/api/news/<ticker>`) so the page stays fast.
- Caches news queries server-side to reduce repeated RSS calls.

## Features

- Pulls price history from `yfinance`.
- Sub-sector table: average return since prior Friday.
- Per sub-sector stock ranking: best to worst.
- Hover over ticker to see up to 3 relevant news items.
- Weekly scheduled email at Friday 22:00 `Europe/London`.

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python app.py
```

Open `http://localhost:8000`.

## Email alert setup

Set env vars before running:

```bash
export ALERT_EMAIL_TO="you@example.com"
export ALERT_EMAIL_FROM="bot@example.com"
export SMTP_HOST="smtp.example.com"
export SMTP_PORT="587"
export SMTP_USER="smtp-user"
export SMTP_PASSWORD="smtp-password"
```

If these are incomplete, the scheduler still runs and logs a warning instead of crashing.

## API endpoints

- `GET /api/report` → full report payload.
- `GET /api/news/<ticker>` → up to 3 stories for hovered ticker.

## Notes

- Private/non-listed names show as `N/A`.
- Some international symbols use exchange suffixes such as `.L`, `.DE`, `.PA`, `.AS`, `.ST`, `.SW`.
