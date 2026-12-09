# MY PANEL

Telegram Mini App + bot. AI chat, referrals, admin tools, opt-in broadcasts and payment integration foundations.

## Deploy
Create a Render Web Service from this repository. Build: `pip install -r requirements.txt`. Start: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.

Set secrets only in Render Environment: `BOT_TOKEN`, `ADMIN_ID`, `APP_SECRET`, `AI_API_KEY`, `AI_API_BASE`, `AI_MODEL`, `PUBLIC_URL`. Never commit credentials.

FanPay integration must be configured with official merchant credentials and verified server-side callbacks before enabling paid access. OpenRouter offers an OpenAI-compatible API and free-model catalog, subject to current quotas and model availability.
