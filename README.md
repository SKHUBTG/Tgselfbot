# MY PANEL

Telegram bot and Mini App with AI chat, referral links, opt-in broadcasts, admin statistics, and a module status page.

## Features
- Telegram commands: /start, /id, /help.
- Server-side Telegram Mini App initData signature and age validation.
- AI chat through an OpenAI-compatible API (OpenRouter defaults).
- Personal referral links and referral tracking.
- Admin dashboard and broadcasts restricted to ADMIN_ID.
- Broadcast consent is OFF by default. A user must enable it in Profile. Legacy default-on consent records are reset once during migration.
- Module status page.
- FunPay is intentionally deferred; no session cookies or payment credentials are stored.

## Deploy on Render
1. Create a Web Service from this repository: https://github.com/SKHUBTG/Tgselfbot
2. Use the included render.yaml (build: pip install -r requirements.txt; start: uvicorn app.main:app --host 0.0.0.0 --port $PORT).
3. Add these environment variables in Render:
   - BOT_TOKEN — token from @BotFather.
   - ADMIN_ID — your numeric Telegram ID (send /id to the bot).
   - PUBLIC_URL — the HTTPS URL Render assigns to the service.
   - AI_API_KEY — key from your AI provider.
   - AI_API_BASE and AI_MODEL — adjust if using a provider other than the defaults.
4. Deploy and open https://YOUR-SERVICE/health to check the service.
5. Send /start to your Telegram bot. It will show the Mini App button after PUBLIC_URL is configured.

Never put bot tokens, API keys, passwords, or FunPay session cookies in GitHub or in this chat. Add secrets only in Render environment settings. Revoke any token that has been exposed and generate a new one.

## Storage
SQLite uses the service filesystem by default. On an ephemeral host filesystem, data can be lost when the service is recreated. For durable storage, attach a persistent disk and set DB_PATH to a path on that disk. Free hosting may sleep and has usage limits; it is not guaranteed to deliver messages around the clock.

## FunPay
Integration is deferred until a safe and verifiable provider flow is selected. Never share golden_key in chat or commit it to the repository. Fulfil orders only after trusted server-side payment confirmation.

## Local run
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```
