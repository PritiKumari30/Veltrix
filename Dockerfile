FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DATABASE_PATH=/app/data/veltrix.db

RUN apt-get update && apt-get install -y --no-install-recommends gosu && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN useradd --create-home appuser && mkdir -p /app/data

EXPOSE 8000

CMD ["sh", "-c", "chown -R appuser:appuser /app/data && exec gosu appuser uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]