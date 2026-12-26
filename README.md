# Veltrix – AI Telegram & Web Assistant

Veltrix is an AI assistant that allows users to ask questions through Telegram and a web application. It uses the Groq API to generate responses and stores conversation history using SQLite.

## Features

- AI-powered conversations with chat history.
- Telegram and web dashboard integration.
- General AI, Study Tutor, Coding Mentor, and Writing modes.
- Document upload and question answering.
- User authentication and account linking.
- Markdown support and chat export.

## Tech Stack

- Frontend: HTML, CSS, JavaScript
- Backend: Python, FastAPI
- Database: SQLite
- AI: Groq API
- Integration: Telegram Bot API
- Deployment: Docker, Railway

## Run Locally

Configure `.env` using `.env.example`, then run:

```bash
pip install -r requirements.txt
python -m uvicorn main:app --port 8000
```

Open http://localhost:8000

## Demo

- [Web Application](https://veltrix-production-eb619068.up.railway.app)
- [Telegram Bot](https://t.me/VeltrixConnect30Bot)

## About

Developed as a team project during the Generative AI internship at EEGRAB, Haldia Institute of Technology.