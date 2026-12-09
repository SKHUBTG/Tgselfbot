import asyncio, hashlib, hmac, json, os, sqlite3, time
from pathlib import Path
from contextlib import asynccontextmanager
from urllib.parse import parse_qsl
import httpx
from aiogram import Bot, Dispatcher
from aiogram.filters import CommandStart, Command
from aiogram.types import Message, WebAppInfo, InlineKeyboardMarkup, InlineKeyboardButton
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

ROOT=Path(__file__).resolve().parent
DB=Path(os.getenv("DB_PATH",str(ROOT.parent/"data.sqlite3")))
TOKEN=os.getenv("BOT_TOKEN","").strip()
ADMIN=int(os.getenv("ADMIN_ID","0") or 0)
PUBLIC=os.getenv("PUBLIC_URL","").rstrip("/")
AI_BASE=os.getenv("AI_API_BASE","https://openrouter.ai/api/v1").rstrip("/")
AI_KEY=os.getenv("AI_API_KEY","").strip()
AI_MODEL=os.getenv("AI_MODEL","openrouter/free")
PAY_BASE=os.getenv("FANPAY_API_BASE","").rstrip("/")
PAY_KEY=os.getenv("FANPAY_API_KEY","").strip()
PAY_SECRET=os.getenv("FANPAY_WEBHOOK_SECRET","").encode()
bot=Bot(TOKEN) if TOKEN else None
dp=Dispatcher()

def db():
    DB.parent.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(DB); c.row_factory=sqlite3.Row; return c

def init():
    with db() as c:
        c.execute("CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY,username TEXT,first_name TEXT,joined INTEGER,referrer INTEGER,consent INTEGER DEFAULT 1)")
        c.execute("CREATE TABLE IF NOT EXISTS chats(id INTEGER PRIMARY KEY AUTOINCREMENT,user_id INTEGER,role TEXT,content TEXT,created INTEGER)")
        c.execute("CREATE TABLE IF NOT EXISTS payments(id TEXT PRIMARY KEY,user_id INTEGER,amount TEXT,status TEXT,created INTEGER)")
        c.execute("CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY,kind TEXT,created INTEGER)")

def verify(raw):
    if not TOKEN: raise HTTPException(503,"Бот не настроен: добавьте BOT_TOKEN.")
    try:
        p=dict(parse_qsl(raw,keep_blank_values=True)); signature=p.pop("hash")
        age=int(p.get("auth_date","0"))
        if time.time()-age>86400 or age>time.time()+60: raise ValueError()
        check="\n".join(k+"="+v for k,v in sorted(p.items()))
        secret=hmac.new(b"WebAppData",TOKEN.encode(),hashlib.sha256).digest()
        expected=hmac.new(secret,check.encode(),hashlib.sha256).hexdigest()
        if not hmac.compare_digest(expected,signature): raise ValueError()
        u=json.loads(p["user"])
        if not u.get("id"): raise ValueError()
        return u
    except Exception: raise HTTPException(401,"Telegram initData недействителен. Откройте приложение через бота.")

def user_from(auth):
    if not auth or not auth.startswith("tma "): raise HTTPException(401,"Требуется вход через Telegram.")
    return verify(auth[4:])

def upsert(u,ref=None):
    uid=int(u["id"])
    with db() as c:
        row=c.execute("SELECT id FROM users WHERE id=?",(uid,)).fetchone()
        if not row:
            valid=ref if ref and ref!=uid and c.execute("SELECT id FROM users WHERE id=?",(ref,)).fetchone() else None
            c.execute("INSERT INTO users(id,username,first_name,joined,referrer,consent) VALUES(?,?,?,?,?,1)",(uid,u.get("username"),u.get("first_name",""),int(time.time()),valid))
        else: c.execute("UPDATE users SET username=?,first_name=? WHERE id=?",(u.get("username"),u.get("first_name",""),uid))

@dp.message(CommandStart())
async def start(m:Message):
    u=m.from_user
    if not u:return
    ref=None; args=(m.text or "").split(maxsplit=1)
    if len(args)>1 and args[1].startswith("ref_"):
        try:ref=int(args[1][4:])
        except ValueError:pass
    upsert({"id":u.id,"username":u.username,"first_name":u.first_name},ref)
    if PUBLIC:
        kb=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="Открыть MY PANEL",web_app=WebAppInfo(url=PUBLIC))]])
        await m.answer("Добро пожаловать! Открой свою панель:",reply_markup=kb)
    else: await m.answer("MY PANEL установлен. Веб-приложение ещё не опубликовано. Используй /id для своего ID.")
@dp.message(Command("id"))
async def getid(m:Message): await m.answer("Telegram ID: "+str(m.from_user.id if m.from_user else ""))

async def polling():
    if bot: await dp.start_polling(bot)
@asynccontextmanager
async def lifespan(app):
    init(); task=asyncio.create_task(polling()) if bot else None
    yield
    if task:
        task.cancel()
        try: await task
        except asyncio.CancelledError: pass
    if bot: await bot.session.close()

app=FastAPI(title="MY PANEL",version="1.0.0",lifespan=lifespan)
app.mount("/static",StaticFiles(directory=str(ROOT/"static")),name="static")
@app.get("/")
async def home():return FileResponse(ROOT/"static"/"index.html")
@app.get("/health")
async def health():return {"ok":True,"app":"MY PANEL","bot_configured":bool(TOKEN),"ai_configured":bool(AI_KEY),"payments_configured":bool(PAY_BASE and PAY_KEY)}

@app.get("/api/me")
async def me(authorization:str|None=Header(default=None)):
    u=user_from(authorization);upsert(u);uid=int(u["id"])
    with db() as c:
        refs=c.execute("SELECT COUNT(*) n FROM users WHERE referrer=?",(uid,)).fetchone()["n"]
        total=c.execute("SELECT COUNT(*) n FROM users").fetchone()["n"]
        consent=c.execute("SELECT consent FROM users WHERE id=?",(uid,)).fetchone()["consent"]
    name=(await bot.me()).username if bot else ""
    return {"id":uid,"name":u.get("first_name","Пользователь"),"username":u.get("username"),"referrals":refs,"users":total,"consent":bool(consent),"ref_link":("https://t.me/"+name+"?start=ref_"+str(uid)) if name else "","admin":uid==ADMIN and ADMIN!=0}

class Chat(BaseModel):message:str
@app.post("/api/chat")
async def chat(body:Chat,authorization:str|None=Header(default=None)):
    u=user_from(authorization);uid=int(u["id"]);q=body.message.strip()
    if not q or len(q)>4000:raise HTTPException(400,"Сообщение должно быть от 1 до 4000 символов.")
    if not AI_KEY:raise HTTPException(503,"AI не настроен. Добавьте AI_API_KEY в переменные Render.")
    with db() as c: hist=c.execute("SELECT role,content FROM chats WHERE user_id=? ORDER BY id DESC LIMIT 16",(uid,)).fetchall()
    msgs=[{"role":"system","content":"Ты полезный русскоязычный AI-помощник MY PANEL. Отвечай ясно и безопасно."}]
    msgs += [{"role":r["role"],"content":r["content"]} for r in reversed(hist)]
    msgs.append({"role":"user","content":q})
    headers={"Authorization":"Bearer "+AI_KEY,"Content-Type":"application/json","HTTP-Referer":PUBLIC,"X-Title":"MY PANEL"}
    try:
        async with httpx.AsyncClient(timeout=75) as client:
            r=await client.post(AI_BASE+"/chat/completions",headers=headers,json={"model":AI_MODEL,"messages":msgs,"temperature":0.7})
            r.raise_for_status();answer=r.json()["choices"][0]["message"]["content"]
    except Exception:raise HTTPException(502,"AI-провайдер недоступен. Проверьте API-адрес, ключ, модель и лимиты.")
    with db() as c:
        now=int(time.time())
        c.execute("INSERT INTO chats(user_id,role,content,created) VALUES(?,?,?,?)",(uid,"user",q,now))
        c.execute("INSERT INTO chats(user_id,role,content,created) VALUES(?,?,?,?)",(uid,"assistant",answer,now))
    return {"reply":answer}

class Consent(BaseModel):enabled:bool
@app.post("/api/consent")
async def consent(body:Consent,authorization:str|None=Header(default=None)):
    u=user_from(authorization)
    with db() as c:c.execute("UPDATE users SET consent=? WHERE id=?",(int(body.enabled),int(u["id"])))
    return {"ok":True}

class Broadcast(BaseModel):text:str
@app.post("/api/admin/broadcast")
async def broadcast(body:Broadcast,authorization:str|None=Header(default=None)):
    u=user_from(authorization)
    if not ADMIN or int(u["id"])!=ADMIN:raise HTTPException(403,"Нет доступа.")
    if not bot:raise HTTPException(503,"BOT_TOKEN не задан.")
    text=body.text.strip()
    if not text or len(text)>3500:raise HTTPException(400,"Текст должен быть до 3500 символов.")
    with db() as c:ids=[r["id"] for r in c.execute("SELECT id FROM users WHERE consent=1").fetchall()]
    sent=failed=0
    for uid in ids:
        try:await bot.send_message(uid,text);sent+=1;await asyncio.sleep(.04)
        except Exception:failed+=1
    return {"sent":sent,"failed":failed,"total":len(ids)}

@app.get("/api/admin/stats")
async def stats(authorization:str|None=Header(default=None)):
    u=user_from(authorization)
    if not ADMIN or int(u["id"])!=ADMIN:raise HTTPException(403,"Нет доступа.")
    with db() as c:
        users=c.execute("SELECT COUNT(*) n FROM users").fetchone()["n"]
        subs=c.execute("SELECT COUNT(*) n FROM users WHERE consent=1").fetchone()["n"]
        refs=c.execute("SELECT COUNT(*) n FROM users WHERE referrer IS NOT NULL").fetchone()["n"]
        pays=c.execute("SELECT COUNT(*) n FROM payments WHERE status='paid'").fetchone()["n"]
    return {"users":users,"subscribers":subs,"referrals":refs,"payments":pays}

@app.post("/api/payments/fanpay/webhook")
async def fanpay_webhook(request:Request):
    raw=await request.body()
    if not PAY_SECRET:raise HTTPException(503,"Webhook secret not configured.")
    signature=request.headers.get("X-FanPay-Signature","")
    expected=hmac.new(PAY_SECRET,raw,hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected,signature):raise HTTPException(401,"Invalid webhook signature.")
    try:event=json.loads(raw)
    except Exception:raise HTTPException(400,"Invalid JSON.")
    event_id=str(event.get("id") or "")
    if not event_id:raise HTTPException(400,"Missing event id.")
    with db() as c:
        if c.execute("SELECT id FROM events WHERE id=?",(event_id,)).fetchone():return {"ok":True,"duplicate":True}
        c.execute("INSERT INTO events(id,kind,created) VALUES(?,?,?)",(event_id,str(event.get("type","unknown")),int(time.time())))
    # Fulfilment deliberately remains disabled until the exact FanPay product/API webhook schema is confirmed.
    return {"ok":True,"accepted":True,"fulfilment":"pending-provider-schema"}
