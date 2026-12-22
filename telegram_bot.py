"""Telegram long polling; runs alongside the web server in one process."""
import asyncio
import logging
import httpx
from assistant import AssistantError, MODES

log = logging.getLogger(__name__)

class TelegramBot:
    def __init__(self, settings, store, assistant):
        self.settings, self.store, self.assistant = settings, store, assistant

    async def api(self, client, method, payload=None):
        r = await client.post(
            f"https://api.telegram.org/bot{self.settings.telegram_token}/{method}",
            json=payload or {})
        if r.status_code == 409:
            raise RuntimeError("Telegram conflict: stop any other bot process or remove the existing webhook.")
        if r.status_code in (401,403,404):
            raise RuntimeError("Telegram rejected the configured token.")
        r.raise_for_status()
        result = r.json()
        if not result.get("ok"):
            raise RuntimeError("Telegram request rejected.")
        return result.get("result")

    async def send(self, client, chat_id, text):
        for start in range(0,len(text),3500):
            await self.api(client,"sendMessage",{"chat_id":chat_id,"text":text[start:start+3500]})

    async def handle(self, client, update):
        msg = update.get("message") or {}
        if msg.get("chat",{}).get("type") != "private":
            return
        cid = msg["chat"]["id"]
        uid = str(msg.get("from",{}).get("id",""))
        if not uid:
            return
        text = (msg.get("text") or "").strip()
        if not text:
            await self.send(client,cid,"Send a text message. Document upload is available in the web dashboard.")
            return
        command, _, arg = text.partition(" ")
        command = command.split("@")[0].lower()
        if command in ("/start","/help"):
            await self.send(client,cid,"Welcome to Veltrix.\nOn the website, create an account, open Telegram integration, and generate a code. Send /link CODE here to sync your conversations.\n\nCommands: /new, /mode general|study|coding|writing, /history, /unlink, /help.")
            return
        if command == "/link":
            ok = bool(arg.strip()) and self.store.link(uid,arg.strip())
            await self.send(client,cid,"Connected! Your Telegram conversation will appear on the web dashboard." if ok else "Invalid, expired, or already connected code. Generate a new code on the website.")
            return
        user = self.store.telegram_user(uid)
        if not user:
            await self.send(client,cid,"Please link your web account first. Use /help for setup.")
            return
        if command == "/unlink":
            self.store.unlink(user)
            await self.send(client,cid,"Telegram disconnected. Existing chats remain in your web account.")
            return
        if command == "/new":
            self.store.create_chat(user,origin="telegram",title="Telegram conversation")
            await self.send(client,cid,"Started a new conversation.")
            return
        chat_id = self.store.telegram_chat(user)
        if command == "/mode":
            if arg.strip() not in MODES:
                await self.send(client,cid,"Available modes: general, study, coding, writing. Example: /mode study")
            else:
                self.store.update_chat(user,chat_id,mode=arg.strip())
                await self.send(client,cid,"Mode set to "+arg.strip()+".")
            return
        if command == "/history":
            rows = self.store.history(chat_id,6)
            await self.send(client,cid,"Recent messages:\n\n"+"\n\n".join(f"{r['role'].title()}: {r['content'][:300]}" for r in rows) if rows else "No messages yet.")
            return
        if command.startswith("/"):
            await self.send(client,cid,"Unknown command. Use /help.")
            return
        try:
            try:
                await self.api(client,"sendChatAction",{"chat_id":cid,"action":"typing"})
            except Exception:
                pass
            answer = await self.assistant.respond(user,chat_id,text)
        except AssistantError as exc:
            answer = str(exc)
        await self.send(client,cid,answer)

    async def run(self):
        offset = None
        async with httpx.AsyncClient(timeout=40) as client:
            while True:
                try:
                    payload = {"timeout":25,"allowed_updates":["message"]}
                    if offset is not None:
                        payload["offset"] = offset
                    for update in await self.api(client,"getUpdates",payload):
                        try:
                            await self.handle(client,update)
                        except Exception as exc:
                            log.warning("Telegram update failed (%s)",type(exc).__name__)
                        offset = update["update_id"] + 1
                except asyncio.CancelledError:
                    raise
                except RuntimeError as exc:
                    log.warning("%s",str(exc))
                    await asyncio.sleep(10)
                except Exception as exc:
                    log.warning("Telegram connection failed (%s); retrying.",type(exc).__name__)
                    await asyncio.sleep(5)
