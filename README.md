# Veltrix — Cross-Platform Generative AI Assistant

Veltrix is a full-stack AI assistant that integrates a Telegram bot with a web-based chat dashboard. It uses a shared FastAPI backend, Groq-powered LLM inference, and SQLite to deliver context-aware responses and synchronized conversation history.

**[Web Demo](https://veltrix-production-eb619068.up.railway.app) | [Telegram Bot](https://t.me/VeltrixConnect30Bot)**

*Demo availability depends on hosting and API quotas; live access may require an invitation code.*

## Features

- AI-powered conversations with recent message context.
- Telegram and web integration through one-time account linking.
- Four assistant modes: General AI, Study Tutor, Coding Mentor, and Writing Partner.
- Document Q&A using readable PDF, TXT, Markdown, and CSV files.
- Persistent chat history, Markdown rendering, code highlighting, and chat export.
- Account authentication, password hashing, and request limits.

## Tech Stack

| Layer | Technology |
| --- | --- |
| Backend | Python, FastAPI, Uvicorn, HTTPX |
| Frontend | HTML, CSS, JavaScript |
| AI | Groq API, configurable LLM |
| Database | SQLite |
| Integration | Telegram Bot API |
| Deployment | Docker, Railway |

## Architecture

```mermaid
flowchart LR
    W[Web Dashboard] <--> A[FastAPI Backend]
    T[Telegram Bot] <--> A
    A <--> G[Groq LLM]
    A <--> D[(SQLite)]
```

Both interfaces use the same assistant logic and database. The LLM generates responses using a task-specific prompt and bounded conversation history; the application does not train its own model.

## Run Locally

Use Python 3.12 in a virtual environment. Copy `.env.example` to `.env` if it does not already exist.

```bash
pip install -r requirements.txt
python -m uvicorn main:app --port 8000
```

Open [localhost:8000](http://127.0.0.1:8000). Configure `.env` for live AI and Telegram; never commit credentials.

## Testing & Deployment

Six offline functional tests cover key backend workflows. Run them with:

```bash
python -m unittest discover -s tests -v
```

Deployed on Railway using Docker and a writable persistent SQLite volume. Live AI depends on external API availability; this is a single-instance prototype.

## Project Context

Developed as a four-member team project during the Generative AI internship at EEGRAB, Haldia Institute of Technology.


