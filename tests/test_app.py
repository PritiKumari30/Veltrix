"""Offline, repeatable tests. No service tokens or network required."""
import asyncio
import json
import httpx
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch
from fastapi.testclient import TestClient
import main
from assistant import extract_document, AssistantError
from telegram_bot import TelegramBot

class AppTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.original=(main.settings.db,main.settings.demo,main.settings.invite,main.settings.telegram_mode,main.settings.secure_cookie)
        main.settings.db=Path(self.temp.name)/"test.db"
        main.settings.demo=True
        main.settings.invite=""
        main.settings.telegram_mode="off"
        main.settings.secure_cookie=False
        main.auth_attempts.clear()
        self.client=TestClient(main.app)
        self.client.__enter__()
    def tearDown(self):
        self.client.__exit__(None,None,None)
        main.settings.db,main.settings.demo,main.settings.invite,main.settings.telegram_mode,main.settings.secure_cookie=self.original
        self.temp.cleanup()
    def register(self,username="ansh"):
        r=self.client.post("/api/register",json={"username":username,"password":"StrongPass123"})
        self.assertEqual(r.status_code,200,r.text)
    def make_chat(self,mode="general"):
        r=self.client.post("/api/chats",json={"mode":mode})
        self.assertEqual(r.status_code,200)
        return r.json()["id"]
    def test_auth_memory_modes_and_persistence(self):
        self.assertEqual(self.client.get("/api/chats").status_code,401)
        self.register()
        cid=self.make_chat("coding")
        r=self.client.post(f"/api/chats/{cid}/ask",json={"text":"My name is Ansh"})
        self.assertEqual(r.status_code,200,r.text)
        r=self.client.post(f"/api/chats/{cid}/ask",json={"text":"What did I say before?"})
        self.assertIn("My name is Ansh",r.json()["reply"])
        self.assertEqual(len(self.client.get(f"/api/chats/{cid}").json()["messages"]),4)
        self.client.patch(f"/api/chats/{cid}",json={"mode":"study","title":"My notes"})
        self.assertEqual(self.client.get(f"/api/chats/{cid}").json()["chat"]["title"],"My notes")
        self.client.post("/api/logout")
        self.assertEqual(self.client.get("/api/me").status_code,401)
        self.assertEqual(self.client.post("/api/login",json={"username":"ansh","password":"StrongPass123"}).status_code,200)
        self.assertEqual(len(self.client.get(f"/api/chats/{cid}").json()["messages"]),4)
        self.assertEqual(self.client.delete(f"/api/chats/{cid}").status_code,200)
        self.assertEqual(self.client.get(f"/api/chats/{cid}").status_code,404)
    def test_account_isolation_and_origin(self):
        self.register()
        cid=self.make_chat()
        self.client.post("/api/logout")
        self.register("other")
        self.assertEqual(self.client.get(f"/api/chats/{cid}").status_code,404)
        self.assertEqual(self.client.post(f"/api/chats/{cid}/ask",json={"text":"test"}).status_code,404)
        self.assertEqual(self.client.delete(f"/api/chats/{cid}").status_code,404)
        self.assertEqual(self.client.post("/api/chats",json={},headers={"origin":"https://untrusted.example"}).status_code,403)
    def test_document(self):
        self.register()
        cid=self.make_chat()
        r=self.client.post("/api/document",content=b"Python is a programming language.",headers={"X-Filename":"notes.txt"})
        self.assertEqual(r.status_code,200,r.text)
        r=self.client.post(f"/api/chats/{cid}/ask",json={"text":"Summarize this","attachment":r.json()["text"]})
        self.assertIn("Document loaded",r.json()["reply"])
        self.assertEqual(self.client.post("/api/document",content=b"bad",headers={"X-Filename":"malware.exe"}).status_code,400)
        with self.assertRaises(AssistantError):
            extract_document("a.pdf",b"not a PDF")
    def test_telegram_link_shared_conversation(self):
        self.register()
        user=main.store().account(self.client.cookies.get(main.COOKIE))
        code=main.store().new_link_code(user["id"])
        bot=TelegramBot(main.settings,main.store(),main.app.state.assistant)
        bot.send=AsyncMock()
        bot.api=AsyncMock()
        async def process():
            def update(text):
                return {"message":{"chat":{"id":123,"type":"private"},"from":{"id":123},"text":text}}
            await bot.handle(None,update("/link "+code))
            await bot.handle(None,update("Hello from Telegram"))
        asyncio.run(process())
        self.assertTrue(self.client.get("/api/me").json()["telegram_linked"])
        chats=self.client.get("/api/chats").json()
        self.assertEqual(chats[0]["origin"],"telegram")
        self.assertEqual(self.client.get("/api/chats/"+str(chats[0]["id"])).json()["messages"][0]["content"],"Hello from Telegram")
        self.assertFalse(main.store().link("999",code))
        self.client.post("/api/telegram/unlink")
        self.assertFalse(self.client.get("/api/me").json()["telegram_linked"])
    def test_live_provider_payload_mocked(self):
        self.register()
        cid=self.make_chat("coding")
        self.client.post(f"/api/chats/{cid}/ask",json={"text":"remember this"})
        requests=[]
        actual_client=httpx.AsyncClient
        def handler(req):
            requests.append(json.loads(req.content))
            return httpx.Response(200,json={"choices":[{"message":{"content":"Mocked live answer"}}]})
        def factory(*args,**kwargs):
            return actual_client(*args,transport=httpx.MockTransport(handler),**kwargs)
        with patch.object(main.settings,"demo",False),patch.object(main.settings,"key","test-key"),patch("assistant.httpx.AsyncClient",side_effect=factory):
            result=self.client.post(f"/api/chats/{cid}/ask",json={"text":"follow up"})
        self.assertEqual(result.status_code,200,result.text)
        self.assertEqual(result.json()["reply"],"Mocked live answer")
        self.assertEqual(requests[0]["model"],main.settings.model)
        self.assertTrue(any(m["content"]=="remember this" for m in requests[0]["messages"]))
        self.assertEqual(requests[0]["messages"][-1]["content"],"follow up")

    def test_invite_and_limits(self):
        main.settings.invite="secret"
        self.assertEqual(self.client.post("/api/register",json={"username":"user","password":"StrongPass123"}).status_code,403)
        self.assertEqual(self.client.post("/api/register",json={"username":"user","password":"StrongPass123","access_code":"secret"}).status_code,200)
        cid=self.make_chat()
        with patch.object(main.settings,"max_per_minute",1):
            self.assertEqual(self.client.post(f"/api/chats/{cid}/ask",json={"text":"first"}).status_code,200)
            self.assertEqual(self.client.post(f"/api/chats/{cid}/ask",json={"text":"second"}).status_code,400)

if __name__=="__main__":
    unittest.main()
