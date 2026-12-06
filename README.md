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
cp .env.example .env   # keep SAAN_DATABASE_URL in sync with POSTGRES_USER/PASSWORD/DB; change them together
cd backend && uv sync && cd ..
make dev-db        # 1. Postgres on 127.0.0.1:5432 (compose dev override)
make dev-migrate   # 2. apply migrations (re-run after pulling)
make dev-api       # 3. API on :8000
make dev-worker    # 4. job worker (parses uploads; needs tesseract/ghostscript for OCR)
cd frontend && npm install && npm run dev   # 5. frontend (proxies /api to :8000)
```

Run each in its own terminal. `GET /api/health` reports `degraded` with per-service details when the database or worker is down; uploads return 503 if the database is unreachable.

Checks: `make check` (or `backend-check` / `frontend-check`).

## DB tests

DB integration tests are skipped unless `SAAN_TEST_DATABASE_URL` points at a database whose name ends in `_test` (the schema is dropped and rebuilt via Alembic, so never use a real DB). With the dev compose override running (`docker compose --env-file .env -f deploy/compose.yml -f deploy/compose.dev.yml up -d postgres`, which publishes `127.0.0.1:5432`), `make test-db` creates `saan_test` and runs them.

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

## Licences

- OCR uses `ocrmypdf`, which calls Ghostscript (AGPL) as a separate system binary installed only in the worker image; Saan does not link it.
- HEIC support uses `pillow-heif`, whose wheels bundle the LGPL libheif and libde265.
