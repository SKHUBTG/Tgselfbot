# MY PANEL

Telegram Mini App and bot: secure Telegram login, AI chat, referral tracking, opt-in broadcasts, admin stats, and payment webhook foundation.

## Deploy on Render
Create a Web Service from this repo. Build: `pip install -r requirements.txt`. Start: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.

Set Render environment variables: BOT_TOKEN, ADMIN_ID, APP_SECRET, PUBLIC_URL, AI_API_BASE, AI_API_KEY, AI_MODEL. For OpenRouter use `https://openrouter.ai/api/v1`; its free model router is `openrouter/free`, subject to changing model availability and quotas. Never commit secrets.

## Payments
A FanPay webhook endpoint scaffold is present. Do not activate fulfilment until the exact FanPay provider, official API documentation, webhook signature format and event schema are confirmed. Payment access must be granted only after a verified server-side paid event. Set FANPAY_API_BASE, FANPAY_API_KEY and FANPAY_WEBHOOK_SECRET only after provider docs are confirmed.

## Storage
For durable SQLite on Render, attach a persistent disk and set DB_PATH, e.g. `/var/data/my-panel.sqlite3`. Free instances may sleep.
