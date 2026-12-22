"""Veltrix application server."""
import asyncio
import contextlib
import hmac
import logging
import re
import sqlite3
import time
import threading
from collections import defaultdict, deque
from pathlib import Path
from urllib.parse import unquote, urlsplit

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from config import Settings, BASE
from store import Store, SESSION_TTL, MODES
from assistant import Assistant, AssistantError, extract_document
from telegram_bot import TelegramBot

logging.basicConfig(level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)
settings = Settings()

@contextlib.asynccontextmanager
async def lifespan(app):
    settings.validate()
    app.state.store = Store(settings.db)
    app.state.assistant = Assistant(settings,app.state.store)
    task = None
    if settings.telegram_mode == "polling":
        task = asyncio.create_task(TelegramBot(settings,app.state.store,app.state.assistant).run())
    try:
        yield
    finally:
        if task:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

app = FastAPI(title="Veltrix",version="1.0.0",lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)
app.mount("/static", StaticFiles(directory=BASE/"static"), name="static")
COOKIE = "veltrix_session"
auth_attempts = defaultdict(deque)
auth_lock = threading.Lock()

@app.middleware("http")
async def guards(request: Request, call_next):
    if request.method not in ("GET","HEAD","OPTIONS"):
        origin = request.headers.get("origin")
        if origin:
            parsed = urlsplit(origin)
            if parsed.scheme not in ("https","http") or parsed.netloc != request.headers.get("host"):
                return Response("Cross-origin request blocked",status_code=403)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response

def store():
    return app.state.store

def account(request):
    user = store().account(request.cookies.get(COOKIE))
    if not user:
        raise HTTPException(401,"Sign in to continue.")
    return user

def chat_for(request,chat_id):
    user = account(request)
    chat = store().chat(user["id"],chat_id)
    if not chat:
        raise HTTPException(404,"Conversation not found.")
    return user,chat

def auth_limit(request):
    now = time.monotonic()
    key = request.client.host if request.client else "unknown"
    with auth_lock:
        if len(auth_attempts)>5000:
            for k in list(auth_attempts):
                if not auth_attempts[k] or auth_attempts[k][-1] < now-60:
                    del auth_attempts[k]
        queue = auth_attempts[key]
        while queue and queue[0]<now-60:
            queue.popleft()
        if len(queue)>=12:
            raise HTTPException(429,"Too many sign-in attempts. Try again in one minute.")
        queue.append(now)

def set_session(response, user_id):
    response.set_cookie(COOKIE,store().session(user_id),max_age=SESSION_TTL,httponly=True,secure=settings.secure_cookie,samesite="strict",path="/")

class Credentials(BaseModel):
    username: str = Field(min_length=3,max_length=32)
    password: str = Field(min_length=8,max_length=128)
    access_code: str = Field(default="",max_length=256)

class CreateChat(BaseModel):
    mode: str = "general"

class EditChat(BaseModel):
    mode: str | None = None
    title: str | None = Field(default=None,min_length=1,max_length=80)

class Ask(BaseModel):
    text: str = Field(min_length=1,max_length=6000)
    attachment: str = Field(default="",max_length=12000)

@app.get("/")
async def index():
    return FileResponse(BASE/"static"/"index.html")

@app.get("/health")
async def health():
    return {"status":"ok"}

@app.get("/api/config")
async def config():
    return {"demo":settings.demo,"model":settings.model if not settings.demo else "Local demo","invite_required":bool(settings.invite),"telegram_enabled":settings.telegram_mode=="polling"}

@app.post("/api/register")
def register(body:Credentials,request:Request,response:Response):
    auth_limit(request)
    name = body.username.lower()
    if not re.fullmatch(r"[a-z0-9_]{3,32}",name):
        raise HTTPException(400,"Username must contain 3–32 letters, numbers, or underscores.")
    if settings.invite and not hmac.compare_digest(body.access_code.encode(),settings.invite.encode()):
        raise HTTPException(403,"Invalid access code.")
    try:
        uid = store().register(name,body.password)
    except sqlite3.IntegrityError:
        raise HTTPException(409,"Username is already taken.") from None
    set_session(response,uid)
    return {"username":name}

@app.post("/api/login")
def login(body:Credentials,request:Request,response:Response):
    auth_limit(request)
    uid = store().login(body.username.lower(),body.password)
    if not uid:
        raise HTTPException(401,"Incorrect username or password.")
    set_session(response,uid)
    return {"username":body.username.lower()}

@app.post("/api/logout")
def logout(request:Request,response:Response):
    token = request.cookies.get(COOKIE)
    if token:
        store().logout(token)
    response.delete_cookie(COOKIE,path="/",secure=settings.secure_cookie,samesite="strict",httponly=True)
    return {"ok":True}

@app.get("/api/me")
def me(request:Request):
    data = account(request)
    return {"username":data["username"],"telegram_linked":bool(data["telegram_id"])}

@app.get("/api/chats")
def chats(request:Request):
    return store().chats(account(request)["id"])

@app.post("/api/chats")
def new_chat(body:CreateChat,request:Request):
    if body.mode not in MODES:
        raise HTTPException(400,"Invalid mode.")
    user = account(request)
    return store().chat(user["id"],store().create_chat(user["id"],mode=body.mode))

@app.get("/api/chats/{chat_id}")
def get_chat(chat_id:int,request:Request):
    _,chat = chat_for(request,chat_id)
    return {"chat":chat,"messages":store().messages(chat_id)}

@app.patch("/api/chats/{chat_id}")
def edit_chat(chat_id:int,body:EditChat,request:Request):
    user,_ = chat_for(request,chat_id)
    if body.mode is not None and body.mode not in MODES:
        raise HTTPException(400,"Invalid mode.")
    if body.title is not None and not body.title.strip():
        raise HTTPException(400,"Name cannot be empty.")
    store().update_chat(user["id"],chat_id,body.title.strip() if body.title else None,body.mode)
    return {"ok":True}

@app.delete("/api/chats/{chat_id}")
async def delete_chat(chat_id:int,request:Request):
    user,_ = chat_for(request,chat_id)
    async with app.state.assistant.locks[chat_id]:
        store().delete_chat(user["id"],chat_id)
    return {"ok":True}

@app.post("/api/chats/{chat_id}/ask")
async def ask(chat_id:int,body:Ask,request:Request):
    user,_ = chat_for(request,chat_id)
    try:
        answer = await app.state.assistant.respond(user["id"],chat_id,body.text,body.attachment)
        return {"reply":answer}
    except AssistantError as exc:
        raise HTTPException(400,str(exc)) from None

@app.post("/api/document")
async def document(request:Request):
    account(request)
    filename = unquote(request.headers.get("x-filename",""))[:200]
    if not filename:
        raise HTTPException(400,"Choose a document.")
    chunks = bytearray()
    async for chunk in request.stream():
        chunks.extend(chunk)
        if len(chunks)>settings.max_file_bytes:
            raise HTTPException(413,"File exceeds 3 MB.")
    try:
        content = await asyncio.to_thread(extract_document,filename,bytes(chunks))
        return {"filename":filename,"text":content}
    except AssistantError as exc:
        raise HTTPException(400,str(exc)) from None

@app.post("/api/telegram/link")
def link(request:Request):
    user = account(request)
    if settings.telegram_mode == "off":
        raise HTTPException(400,"Telegram is disabled in server settings.")
    return {"code":store().new_link_code(user["id"]),"expires_in":600}

@app.post("/api/telegram/unlink")
def unlink(request:Request):
    store().unlink(account(request)["id"])
    return {"ok":True}
