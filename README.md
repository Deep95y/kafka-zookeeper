# Innovator: Secure Video Upload + Kafka Playback

A minimal full-stack example:
- Frontend: React (Vite)
- Backend: FastAPI (Python)
- DB: Postgres
- Streaming: Apache Kafka

Flow:
1) Upload video → backend encrypts (AES-CTR) and stores encrypted bytes on disk; integrity HMAC stored in DB.
2) Playback → backend publishes encrypted chunks to Kafka, consumes them back, verifies HMAC, decrypts, and streams HTTP video to the browser. The file at rest and data in Kafka remain encrypted.

## Prerequisites
- Docker + Docker Compose

## Quick Start

1) Create folders for persistent data (optional on first run):

```bash
mkdir -p data
```

2) Launch the stack:

```bash
docker compose up --build
```

Services:
- Frontend: http://localhost:5173
- Backend API: http://localhost:8000
- Postgres: localhost:5432 (innovator / innovator)
- Kafka: localhost:9092

3) Open the frontend at http://localhost:5173
- Choose a video file and upload
- Click Play next to a video entry

## Environment

Backend supports the following env vars (already set in docker-compose):
- `DATABASE_URL` (SQLAlchemy URL for Postgres)
- `KAFKA_BOOTSTRAP_SERVERS` (e.g. `kafka:9092` in Docker)
- `ENCRYPTION_KEY_BASE64` (Base64 AES-256 key). If not set, a random ephemeral key is used (do NOT use in production).

To set a persistent key, generate one and add it in `docker-compose.yml`:

```bash
python - << 'PY'
import os, base64
print(base64.b64encode(os.urandom(32)).decode())
PY
```

## Notes
- Encryption at rest: AES-CTR with per-file IV and HMAC-SHA256 for integrity.
- Kafka leg carries encrypted bytes; decryption only occurs in the streaming response.
- This is a minimal learning setup, not production-hardened.

## Common Commands

Rebuild after changes:
```bash
docker compose up --build
```

Tail logs for backend:
```bash
docker compose logs -f backend
```

Stop stack:
```bash
docker compose down
```


