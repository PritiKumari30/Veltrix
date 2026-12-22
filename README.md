# Veltrix — Telegram + Web AI Assistant

An internship-ready prototype based on an original Python Telegram/Groq chatbot. Veltrix adds a web application, accounts, persistent conversation context, document Q&A, selectable assistant modes and a linked Telegram bot using one shared backend.

## Features

- **Web dashboard:** responsive chat interface, conversation sidebar, rename/delete, copy answer, text export.
- **AI assistant:** Groq Chat Completions API with recent message context and general, study, coding and writing modes.
- **Document Q&A:** text extraction from readable PDFs, TXT, MD and CSV. Up to 3 MB, 20 PDF pages and 12,000 extracted characters. No OCR.
- **Telegram sync:** link a Telegram account with a short-lived one-time code. Telegram messages use the same database and assistant as the website. The Telegram conversation is visible in the web dashboard.
- **Accounts:** salted scrypt password hashes, HTTP-only session cookies, separate chat histories, invitation code for live AI.
- **Operational controls:** bounded context, user/global API request limits, health endpoint and local no-key demo mode.

## Architecture

```text
Browser dashboard ---- HTTP / JSON -----+
                                       |
Telegram client ----- Telegram API ----+--> FastAPI / common assistant
                                              |             |
                                          SQLite DB      Groq API
                                        users, sessions   AI replies
                                        chats, messages
```

The original code passed only the latest message to Groq and ran Telegram polling by itself. This project uses one asynchronous FastAPI server and a background Telegram poller. The website and bot both call the same assistant module. Instead of requiring both Groq and Telegram SDKs, HTTPX calls their documented APIs directly. The model is configurable: Groq announced that the original `llama-3.1-8b-instant` model would shut down for free/developer accounts on August 16, 2026; the recommended replacement is `openai/gpt-oss-20b`.

## Local setup — Windows 11 / VS Code

1. Extract the zip, open the **veltrix** folder in VS Code and open a terminal.
2. Use Python 3.12 (Docker also uses 3.12).

PowerShell:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Open **http://127.0.0.1:8000**. Choose **Create account** (minimum 8-character password) and start a conversation. The example configuration runs in demo mode and produces explicitly simulated replies, allowing navigation and storage to be demonstrated without service credentials.

On macOS/Linux, use `python3 -m venv .venv`, `.venv/bin/python -m pip install -r requirements.txt`, `cp .env.example .env` and `.venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 8000`.

## Enable live Groq AI and Telegram

Edit your local `.env` (not `.env.example`). Never publish it or paste your real secrets into chats.

```dotenv
DEMO_MODE=false
GROQ_API_KEY=your_actual_groq_key
GROQ_MODEL=openai/gpt-oss-20b
APP_ACCESS_CODE=choose_a_long_random_private_code
TELEGRAM_MODE=polling
TELEGRAM_TOKEN=your_existing_botfather_token
SECURE_COOKIE=false
DATABASE_PATH=./data/veltrix.db
MAX_REQUESTS_PER_MINUTE=8
MAX_REQUESTS_PER_DAY=150
```

- Create a key in your own Groq account; check model availability and account quotas.
- Use the same Telegram token from your original bot. Stop your previous `bot.py` before launching Veltrix. Only one poller can use a token, and an active Telegram webhook must be removed before polling.
- Restart the server after modifying configuration. Existing accounts created in demo mode remain active; start with a fresh database for a real public deployment (back up any needed chats first).
- Sign in to the dashboard, click **Telegram**, generate a link code and send the provided `/link CODE` command in a private chat with your bot.
- Telegram messages now appear in a dedicated conversation in the dashboard. Click refresh to fetch new messages. Messages sent from the website to that conversation are stored for shared context, not automatically forwarded to Telegram.
- Use `/new` to start a new Telegram conversation, `/mode study`, `/mode coding`, `/mode writing` or `/mode general` to select a mode; `/history`, `/unlink` and `/help` are available.

Website document upload extracts text and sends it along with the question. Attached text and the responses are stored in your account and may be transmitted to Groq. Avoid uploading confidential documents. Export includes attachment text; deletion removes the corresponding stored messages.

## Deploy the website and bot together

This application is **deployment-ready source code**, not a pre-published service. You need an external host, a Groq account and Telegram token. Use an always-running host or VM that supports a Docker container, HTTPS and a persistent writable disk. Free hosting that sleeps is unsuitable for an always-online long-polling bot. Check hosting pricing and plan limits.

### Docker (local demonstration or remote container)

```bash
docker build -t veltrix .
docker run --rm -p 8000:8000 --env-file .env -v veltrix-data:/app/data veltrix
```

In Docker, set `DATABASE_PATH=/app/data/veltrix.db`. A named persistent volume keeps chat history across container replacements. The container runs as a non-root user; when using a bind mount, ensure it is writable by that user.

### Cloud deployment checklist

1. Create a new GitHub repo or add the new project into your existing repo. Push all source files except ignored files. Do not push `.env`, virtual environments or databases.
2. Create a **Docker web service** on your hosting provider from that repository. Set its project root to the folder containing the Dockerfile. The command uses the environment's `PORT` (default 8000).
3. Configure the environment variables from the live setup in the host's secret settings. Set `SECURE_COOKIE=true` for the public HTTPS URL.
4. Mount persistent disk at `/app/data` and set `DATABASE_PATH=/app/data/veltrix.db`. Without persistent storage, history can disappear on restart.
5. Run **one instance and one worker**. The background poller requires exactly one process per Telegram token. Use persistent SQLite storage on a single instance, not shared across multiple replicas.
6. Use `/health` as the HTTP health check. Confirm HTTPS and sign-in.
7. Connect your Telegram bot and verify a question from each interface. Confirm that restart preserves history. Stop local polling before production polling.
8. Before sharing your live URL with your evaluator, create a fresh guest account via the access code, demonstrate PDF Q&A and Telegram, and verify the host/API quota.

For non-Docker hosts: build command `pip install -r requirements.txt`; start command `uvicorn main:app --host 0.0.0.0 --port $PORT --workers 1` (Linux). Set equivalent secrets, persistent storage and HTTPS.

## Structure

```text
veltrix/
  main.py             FastAPI endpoints and startup
  config.py           environment configuration
  assistant.py        AI context, model calls, document parsing
  store.py            SQLite schema and account/chat operations
  telegram_bot.py     Telegram polling and commands
  static/             HTML, CSS and JavaScript dashboard
  tests/test_app.py   offline functional tests
  .env.example        safe example settings
  requirements.txt    Python dependencies
  Dockerfile          one-process container deployment
  README.md           setup and deployment
```

## Tests

From the project directory, after installing dependencies:

```bash
python -m unittest discover -s tests -v
```

Tests cover authentication, memory, persistent messages, isolated accounts, origin checks, documents, a simulated Telegram link/sync, invitation and request limits. The live Groq and Telegram services require your own credentials. Browser-based visual verification and actual external hosting are not part of the offline test suite.

## Known limitations and future upgrades

- Designed as a small single-instance internship prototype, not for large-scale public use. Before opening broadly, add more comprehensive request-size limits, abuse monitoring, account recovery/deletion, stronger session management and security review.
- SQLite and limited in-process locking work for small deployments. Migrate to PostgreSQL, a distributed queue/cache and webhook-based workers for scaling.
- Telegram polling uses text messages only. It does not automatically push website replies into Telegram and may take time to process multiple users, because updates are handled sequentially.
- Conversation memory is bounded to recent messages. PDFs are extracted as plain text with size limits; no OCR, semantic retrieval, citations or long-document indexing.
- AI outputs can be incorrect. No tools run on the user's computer, and no external actions are taken by the assistant.
- The global daily request cap can be adjusted; it is a basic safeguard, not a guarantee of spending limits. Consult Groq account usage and limit settings.

Potential Phase 2: voice messages using speech-to-text, retrieval-augmented generation (RAG) with source citations, multilingual voice, reminders with durable scheduling, admin usage analytics and PostgreSQL.

## Internship demo flow

1. Explain the problem: a simple chatbot forgets context and has no web interface.
2. Show the original one-message pattern and new common assistant architecture.
3. Ask a question, then a follow-up referring to the first.
4. Select coding or study mode and upload a short readable PDF.
5. Link the Telegram account; send a message in Telegram and refresh the dashboard to show it.
6. Export the conversation and show the database-backed history.
7. Explain why secrets stay server-side, why request limits exist, and how one Docker service deploys both interfaces.

Suggested project title: **Veltrix — Cross-platform AI Assistant with Telegram Integration and Contextual Memory**.

## References

- Groq OpenAI-compatible API: https://console.groq.com/docs/openai
- Groq model updates: https://console.groq.com/docs/changelog
- Telegram Bot API: https://core.telegram.org/bots/api
