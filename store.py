"""SQLite persistence, isolated accounts and short-lived Telegram linking codes."""
import contextlib
import hashlib
import hmac
import secrets
import sqlite3
import time
from pathlib import Path

SESSION_TTL = 7 * 24 * 3600
MODES = ("general", "study", "coding", "writing")

class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""
            CREATE TABLE IF NOT EXISTS users(
                id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL, telegram_id TEXT UNIQUE, created INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS sessions(
                token TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                expires INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS chats(
                id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                title TEXT NOT NULL, mode TEXT NOT NULL, origin TEXT NOT NULL DEFAULT 'web',
                updated INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS messages(
                id INTEGER PRIMARY KEY, chat_id INTEGER NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
                role TEXT NOT NULL, content TEXT NOT NULL, attachment TEXT NOT NULL DEFAULT '',
                created INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS link_codes(
                code TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                expires INTEGER NOT NULL);
            CREATE TABLE IF NOT EXISTS requests(
                id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                created INTEGER NOT NULL);
            CREATE INDEX IF NOT EXISTS requests_by_time ON requests(created,user_id);
            CREATE INDEX IF NOT EXISTS messages_by_chat ON messages(chat_id,id);
            """)
    @contextlib.contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def hash_password(password, salt=None):
        salt = salt or secrets.token_hex(16)
        digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=16384, r=8, p=1).hex()
        return salt + ":" + digest

    @staticmethod
    def token_hash(token):
        return hashlib.sha256(token.encode()).hexdigest()

    def register(self, username, password):
        with self.connect() as db:
            cur = db.execute("INSERT INTO users(username,password,created) VALUES(?,?,?)",
                             (username, self.hash_password(password), int(time.time())))
            return cur.lastrowid

    def login(self, username, password):
        with self.connect() as db:
            user = db.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        saved = user["password"] if user else self.hash_password("not-a-real-password", "0"*32)
        computed = self.hash_password(password, saved.split(":")[0])
        return user["id"] if hmac.compare_digest(saved, computed) and user else None

    def session(self, user_id):
        token = secrets.token_urlsafe(32)
        with self.connect() as db:
            db.execute("DELETE FROM sessions WHERE expires <= ?", (int(time.time()),))
            db.execute("INSERT INTO sessions VALUES(?,?,?)", (self.token_hash(token), user_id, int(time.time()) + SESSION_TTL))
        return token

    def account(self, token):
        if not token:
            return None
        with self.connect() as db:
            row = db.execute("""SELECT u.id,u.username,u.telegram_id FROM sessions s JOIN users u ON u.id=s.user_id
                              WHERE s.token=? AND s.expires>?""", (self.token_hash(token), int(time.time()))).fetchone()
            return dict(row) if row else None

    def logout(self, token):
        with self.connect() as db:
            db.execute("DELETE FROM sessions WHERE token=?", (self.token_hash(token),))

    def create_chat(self, user_id, mode="general", origin="web", title="New conversation"):
        with self.connect() as db:
            return db.execute("INSERT INTO chats(user_id,title,mode,origin,updated) VALUES(?,?,?,?,?)",
                              (user_id,title,mode,origin,int(time.time()))).lastrowid

    def chats(self, user_id):
        with self.connect() as db:
            return [dict(r) for r in db.execute("""SELECT c.*, (SELECT count(*) FROM messages m WHERE m.chat_id=c.id) AS message_count
                                                  FROM chats c WHERE user_id=? ORDER BY updated DESC,id DESC""", (user_id,))]

    def chat(self, user_id, chat_id):
        with self.connect() as db:
            row = db.execute("SELECT * FROM chats WHERE id=? AND user_id=?", (chat_id,user_id)).fetchone()
            return dict(row) if row else None

    def messages(self, chat_id):
        with self.connect() as db:
            return [dict(r) for r in db.execute("SELECT * FROM messages WHERE chat_id=? ORDER BY id", (chat_id,))]

    def history(self, chat_id, limit=12):
        with self.connect() as db:
            return [dict(r) for r in reversed(db.execute("SELECT role,content,attachment FROM messages WHERE chat_id=? ORDER BY id DESC LIMIT ?", (chat_id,limit)).fetchall())]

    def update_chat(self, user_id, chat_id, title=None, mode=None):
        with self.connect() as db:
            db.execute("UPDATE chats SET title=COALESCE(?,title), mode=COALESCE(?,mode),updated=? WHERE id=? AND user_id=?",
                       (title,mode,int(time.time()),chat_id,user_id))

    def delete_chat(self, user_id, chat_id):
        with self.connect() as db:
            db.execute("DELETE FROM chats WHERE id=? AND user_id=?", (chat_id,user_id))

    def save_exchange(self, chat_id, user_text, answer, attachment=""):
        now = int(time.time())
        with self.connect() as db:
            db.execute("INSERT INTO messages(chat_id,role,content,attachment,created) VALUES(?,'user',?,?,?)", (chat_id,user_text,attachment,now))
            db.execute("INSERT INTO messages(chat_id,role,content,created) VALUES(?,'assistant',?,?)", (chat_id,answer,now))
            db.execute("UPDATE chats SET title=CASE WHEN title='New conversation' THEN ? ELSE title END,updated=? WHERE id=?",
                       (" ".join(user_text.split())[:55] or "Document analysis",now,chat_id))

    def reserve_request(self, user_id, per_minute, per_day):
        now = int(time.time())
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM requests WHERE created<?", (now-86400,))
            count = db.execute("SELECT count(*) FROM requests WHERE user_id=? AND created>=?", (user_id,now-60)).fetchone()[0]
            total = db.execute("SELECT count(*) FROM requests").fetchone()[0]
            if count >= per_minute or total >= per_day:
                return False
            db.execute("INSERT INTO requests(user_id,created) VALUES(?,?)", (user_id,now))
            return True

    def new_link_code(self, user_id):
        code = secrets.token_urlsafe(10)
        with self.connect() as db:
            db.execute("DELETE FROM link_codes WHERE user_id=? OR expires<=?", (user_id,int(time.time())))
            db.execute("INSERT INTO link_codes VALUES(?,?,?)", (self.token_hash(code),user_id,int(time.time())+600))
        return code

    def link(self, telegram_id, code):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT user_id FROM link_codes WHERE code=? AND expires>?", (self.token_hash(code),int(time.time()))).fetchone()
            if not row:
                return False
            existing = db.execute("SELECT id FROM users WHERE telegram_id=?", (telegram_id,)).fetchone()
            if existing and existing["id"] != row["user_id"]:
                return False
            db.execute("UPDATE users SET telegram_id=? WHERE id=?", (telegram_id,row["user_id"]))
            db.execute("DELETE FROM link_codes WHERE user_id=?", (row["user_id"],))
            return True

    def unlink(self, user_id):
        with self.connect() as db:
            db.execute("UPDATE users SET telegram_id=NULL WHERE id=?", (user_id,))
            db.execute("DELETE FROM link_codes WHERE user_id=?", (user_id,))

    def telegram_user(self, telegram_id):
        with self.connect() as db:
            r = db.execute("SELECT id FROM users WHERE telegram_id=?", (telegram_id,)).fetchone()
            return r["id"] if r else None

    def telegram_chat(self, user_id):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT id FROM chats WHERE user_id=? AND origin='telegram' ORDER BY id DESC LIMIT 1", (user_id,)).fetchone()
            if row:
                return row["id"]
            return db.execute("INSERT INTO chats(user_id,title,mode,origin,updated) VALUES(?,'Telegram conversation','general','telegram',?)", (user_id,int(time.time()))).lastrowid
