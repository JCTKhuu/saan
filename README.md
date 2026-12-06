# Saan (傘)

Self-hosted insurance policy tracker. Upload policy documents (PDF, .eml/.msg, images); a worker parses them into policy fields; you review and edit, then get a dashboard and email renewal reminders (60/30/7 days). Runs on a home server first, designed to become multi-user cloud.

## Architecture

- `backend`: FastAPI (async SQLAlchemy, Postgres) under `/api`; Alembic migrations.
- Worker: Procrastinate job queue on Postgres; OCR (tesseract/ocrmypdf) only in the worker image.
- Blobs: content-addressed local disk store (`BlobStore` protocol, swappable for S3 later).
- Tenancy: every domain row is scoped by `account_id`; auth via OIDC.
- Clients: the PWA, and a planned Android app (Capacitor) that can point at a home or cloud server, or run in local-only mode.
- `frontend`: static web app served by Caddy, which proxies `/api/*` to the API.

## Dev quickstart

```sh
cp .env.example .env
# terminal 1: backend (needs Postgres for anything beyond /api/health)
cd backend && uv sync && uv run uvicorn saan.main:app --reload
# terminal 2: frontend (proxies /api to :8000)
cd frontend && npm install && npm run dev
```

Checks: `make check` (or `backend-check` / `frontend-check`).

## Compose quickstart

```sh
cp .env.example .env   # set POSTGRES_PASSWORD (run compose from the repo root)
docker compose --env-file .env -f deploy/compose.yml up --build            # app at http://localhost:8080
docker compose --env-file .env -f deploy/compose.yml --profile llm up -d   # also start ollama
```

Compose overrides `SAAN_DATABASE_URL` and `SAAN_BLOB_DIR` for the containers. Backups: see `deploy/backup/README.md`.

## Layout

```
backend/   FastAPI app (saan/), migrations/, tests/, Dockerfile
frontend/  web UI + Caddy Dockerfile
deploy/    compose.yml, backup notes
```
