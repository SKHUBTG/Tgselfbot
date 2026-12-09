import asyncio, hashlib, hmac, json, logging, os, sqlite3, time
from contextlib import asynccontextmanager, contextmanager
from pathlib import Path
from urllib.parse import parse_qsl

import httpx
from aiogram import Bot, Dispatcher
from aiogram.filters import Command, CommandStart
from aiogram.types import Message, WebAppInfo, InlineKeyboardMarkup, InlineKeyboardButton
from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from dotenv import load_dotenv
from app.plugins import get_plugins

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
log = logging.getLogger("my-panel")
ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT.parent / ".env")
DB = Path(os.getenv("DB_PATH", str(ROOT.parent / "data.sqlite3")))
TOKEN = os.getenv("BOT_TOKEN", "").strip()
ADMIN = int(os.getenv("ADMIN_ID", "0") or 0)
PUBLIC = os.getenv("PUBLIC_URL", "").strip().rstrip("/")
AI_BASE = os.getenv("AI_API_BASE", "https://openrouter.ai/api/v1").strip().rstrip("/")
AI_KEY = os.getenv("AI_API_KEY", "").strip()
AI_MODEL = os.getenv("AI_MODEL", "openrouter/free").strip()
bot = Bot(TOKEN) if TOKEN else None
dp = Dispatcher()
bot_username = ""
broadcast_lock = asyncio.Lock()


@contextmanager
def db():
    DB.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB, timeout=30)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    with db() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY, username TEXT, first_name TEXT,
            joined INTEGER NOT NULL, referrer INTEGER, consent INTEGER NOT NULL DEFAULT 0
        )""")
        c.execute("""CREATE TABLE IF NOT EXISTS chats(
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
            role TEXT NOT NULL, content TEXT NOT NULL, created INTEGER NOT NULL
        )""")
        c.execute("CREATE TABLE IF NOT EXISTS app_meta(key TEXT PRIMARY KEY,value TEXT NOT NULL)")
        cols = {r["name"] for r in c.execute("PRAGMA table_info(users)")}
        if "consent" not in cols:
            c.execute("ALTER TABLE users ADD COLUMN consent INTEGER NOT NULL DEFAULT 0")
        # Previous versions opted all users in by default. Reset those legacy values once.
        if not c.execute("SELECT 1 FROM app_meta WHERE key='explicit_consent_v1'").fetchone():
            c.execute("UPDATE users SET consent=0")
            c.execute("INSERT INTO app_meta(key,value) VALUES('explicit_consent_v1','done')")


def verify_init_data(raw: str) -> dict:
    if not TOKEN:
        raise HTTPException(503, "Бот не настроен: добавьте BOT_TOKEN.")
    try:
        data = dict(parse_qsl(raw, keep_blank_values=True, strict_parsing=True))
        received = data.pop("hash")
        auth_date = int(data["auth_date"])
        now = int(time.time())
        if now - auth_date > 86400 or auth_date > now + 60:
            raise ValueError("expired")
        check = "\n".join(f"{k}={v}" for k, v in sorted(data.items()))
        secret = hmac.new(b"WebAppData", TOKEN.encode(), hashlib.sha256).digest()
        expected = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected, received):
            raise ValueError("signature")
        user = json.loads(data["user"])
        user["id"] = int(user["id"])
        if user["id"] <= 0:
            raise ValueError("user")
        return user
    except (KeyError, TypeError, ValueError, json.JSONDecodeError):
        raise HTTPException(401, "Данные Telegram недействительны. Откройте приложение через бота.")


def auth_user(authorization: str | None) -> dict:
    if not authorization or not authorization.startswith("tma "):
        raise HTTPException(401, "Требуется вход через Telegram.")
    return verify_init_data(authorization[4:])


def save_user(u: dict, ref: int | None = None):
    uid = int(u["id"])
    with db() as c:
        exists = c.execute("SELECT id FROM users WHERE id=?", (uid,)).fetchone()
        if not exists:
            valid_ref = None
            if ref and ref != uid and c.execute("SELECT id FROM users WHERE id=?", (ref,)).fetchone():
                valid_ref = ref
            c.execute("INSERT INTO users(id,username,first_name,joined,referrer,consent) VALUES(?,?,?,?,?,0)",
                      (uid, u.get("username"), u.get("first_name", ""), int(time.time()), valid_ref))
        else:
            c.execute("UPDATE users SET username=?,first_name=? WHERE id=?",
                      (u.get("username"), u.get("first_name", ""), uid))


@dp.message(CommandStart())
async def start(m: Message):
    u = m.from_user
    if not u:
        return
    ref = None
    args = (m.text or "").split(maxsplit=1)
    if len(args) > 1 and args[1].startswith("ref_"):
        try:
            ref = int(args[1][4:])
        except ValueError:
            pass
    save_user({"id": u.id, "username": u.username, "first_name": u.first_name}, ref)
    if PUBLIC.startswith("https://"):
        markup = InlineKeyboardMarkup(inline_keyboard=[[
            InlineKeyboardButton(text="Открыть MY PANEL", web_app=WebAppInfo(url=PUBLIC))
        ]])
        await m.answer(
            "Добро пожаловать! Открой панель кнопкой ниже. Рассылки выключены, "
            "пока ты сам не включишь согласие в профиле.",
            reply_markup=markup,
        )
    else:
        await m.answer("MY PANEL установлен. Администратору осталось опубликовать HTTPS-адрес в PUBLIC_URL.")


@dp.message(Command("id"))
async def get_id(m: Message):
    if m.from_user:
        await m.answer(f"Telegram ID: {m.from_user.id}")


@dp.message(Command("help"))
async def help_cmd(m: Message):
    await m.answer("/start — открыть MY PANEL\n/id — показать Telegram ID\n/help — помощь")


async def polling():
    if bot:
        try:
            await bot.delete_webhook(drop_pending_updates=False)
            await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("Telegram polling stopped")


@asynccontextmanager
async def lifespan(app):
    global bot_username
    init_db()
    task = asyncio.create_task(polling()) if bot else None
    if bot:
        try:
            bot_username = (await bot.get_me()).username or ""
        except Exception:
            log.exception("Could not read Telegram bot profile")
    yield
    if task:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
    if bot:
        await bot.session.close()


app = FastAPI(title="MY PANEL", version="1.1.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(ROOT / "static")), name="static")


@app.get("/")
async def home():
    return FileResponse(ROOT / "static" / "index.html")


@app.get("/health")
async def health():
    return {"ok": True, "app": "MY PANEL", "bot_configured": bool(TOKEN), "ai_configured": bool(AI_KEY)}


@app.get("/api/plugins")
async def plugins():
    return {"plugins": get_plugins(ai_enabled=bool(AI_KEY))}


@app.get("/api/me")
async def me(authorization: str | None = Header(default=None)):
    u = auth_user(authorization)
    save_user(u)
    uid = int(u["id"])
    with db() as c:
        refs = c.execute("SELECT COUNT(*) n FROM users WHERE referrer=?", (uid,)).fetchone()["n"]
        total = c.execute("SELECT COUNT(*) n FROM users").fetchone()["n"]
        consent = c.execute("SELECT consent FROM users WHERE id=?", (uid,)).fetchone()["consent"]
    link = f"https://t.me/{bot_username}?start=ref_{uid}" if bot_username else ""
    return {"id": uid, "name": u.get("first_name") or "Пользователь",
            "username": u.get("username"), "referrals": refs, "users": total,
            "consent": bool(consent), "ref_link": link, "admin": uid == ADMIN and ADMIN != 0}


class Chat(BaseModel):
    message: str = Field(min_length=1, max_length=4000)


@app.post("/api/chat")
async def chat(body: Chat, authorization: str | None = Header(default=None)):
    u = auth_user(authorization)
    uid, question = int(u["id"]), body.message.strip()
    if not question:
        raise HTTPException(400, "Введите сообщение.")
    if not AI_KEY:
        raise HTTPException(503, "AI не настроен. Добавьте AI_API_KEY в Render.")
    with db() as c:
        history = c.execute("SELECT role,content FROM chats WHERE user_id=? ORDER BY id DESC LIMIT 16", (uid,)).fetchall()
    messages = [{"role": "system", "content": "Ты полезный русскоязычный AI-помощник MY PANEL. Отвечай ясно и безопасно."}]
    messages.extend({"role": r["role"], "content": r["content"]} for r in reversed(history))
    messages.append({"role": "user", "content": question})
    headers = {"Authorization": "Bearer " + AI_KEY, "Content-Type": "application/json", "X-Title": "MY PANEL"}
    if PUBLIC:
        headers["HTTP-Referer"] = PUBLIC
    try:
        async with httpx.AsyncClient(timeout=75) as client:
            response = await client.post(AI_BASE + "/chat/completions", headers=headers,
                json={"model": AI_MODEL, "messages": messages, "temperature": 0.7})
            response.raise_for_status()
            answer = response.json()["choices"][0]["message"]["content"]
        if not isinstance(answer, str) or not answer.strip():
            raise ValueError("empty response")
    except (httpx.HTTPError, KeyError, IndexError, ValueError):
        log.exception("AI provider request failed")
        raise HTTPException(502, "AI-сервис недоступен. Проверьте адрес, ключ, модель и лимиты.")
    now = int(time.time())
    with db() as c:
        c.execute("INSERT INTO chats(user_id,role,content,created) VALUES(?,?,?,?)", (uid, "user", question, now))
        c.execute("INSERT INTO chats(user_id,role,content,created) VALUES(?,?,?,?)", (uid, "assistant", answer, now))
        c.execute("DELETE FROM chats WHERE user_id=? AND id NOT IN (SELECT id FROM chats WHERE user_id=? ORDER BY id DESC LIMIT 100)", (uid, uid))
    return {"reply": answer}


class Consent(BaseModel):
    enabled: bool


@app.post("/api/consent")
async def consent(body: Consent, authorization: str | None = Header(default=None)):
    u = auth_user(authorization)
    with db() as c:
        c.execute("UPDATE users SET consent=? WHERE id=?", (int(body.enabled), int(u["id"])))
    return {"ok": True, "consent": body.enabled}


class Broadcast(BaseModel):
    text: str = Field(min_length=1, max_length=3500)


def require_admin(u: dict):
    if not ADMIN or int(u["id"]) != ADMIN:
        raise HTTPException(403, "Нет доступа.")


@app.post("/api/admin/broadcast")
async def broadcast(body: Broadcast, authorization: str | None = Header(default=None)):
    u = auth_user(authorization)
    require_admin(u)
    if not bot:
        raise HTTPException(503, "BOT_TOKEN не задан.")
    text = body.text.strip()
    if not text:
        raise HTTPException(400, "Введите текст рассылки.")
    if broadcast_lock.locked():
        raise HTTPException(409, "Рассылка уже выполняется.")
    async with broadcast_lock:
        with db() as c:
            ids = [r["id"] for r in c.execute("SELECT id FROM users WHERE consent=1").fetchall()]
        sent = failed = 0
        for uid in ids:
            try:
                await bot.send_message(uid, text)
                sent += 1
                await asyncio.sleep(0.04)
            except Exception:
                failed += 1
                log.warning("Broadcast failed for user %s", uid)
    return {"sent": sent, "failed": failed, "total": len(ids)}


@app.get("/api/admin/stats")
async def stats(authorization: str | None = Header(default=None)):
    u = auth_user(authorization)
    require_admin(u)
    with db() as c:
        users = c.execute("SELECT COUNT(*) n FROM users").fetchone()["n"]
        subs = c.execute("SELECT COUNT(*) n FROM users WHERE consent=1").fetchone()["n"]
        refs = c.execute("SELECT COUNT(*) n FROM users WHERE referrer IS NOT NULL").fetchone()["n"]
        messages = c.execute("SELECT COUNT(*) n FROM chats").fetchone()["n"]
    return {"users": users, "subscribers": subs, "referrals": refs, "messages": messages}
