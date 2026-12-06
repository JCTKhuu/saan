.PHONY: dev-db dev-migrate dev-worker test-db backend-check frontend-check check dev-api

backend-check:
	cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy saan && uv run pytest -q

frontend-check:
	cd frontend && npm run check && npm run lint && npm test && npm run build

check: backend-check frontend-check

dev-db:
	docker compose --env-file .env -f deploy/compose.yml -f deploy/compose.dev.yml up -d --wait postgres

dev-migrate:
	cd backend && uv run alembic upgrade head

dev-api:
	cd backend && uv run uvicorn saan.main:app --reload

dev-worker:
	cd backend && uv run procrastinate --app=saan.jobs.app.app worker

# Needs the dev compose postgres up (deploy/compose.dev.yml publishes 127.0.0.1:5432).
test-db:
	set -a; . ./.env; set +a; \
	docker compose --env-file .env -f deploy/compose.yml -f deploy/compose.dev.yml exec -T postgres createdb -U $$POSTGRES_USER saan_test 2>&1 | grep -v "already exists" || true; \
	U=$$(python3 -c 'import urllib.parse,os;print(urllib.parse.quote(os.environ["POSTGRES_USER"],safe=""))'); \
	P=$$(python3 -c 'import urllib.parse,os;print(urllib.parse.quote(os.environ["POSTGRES_PASSWORD"],safe=""))'); \
	cd backend && SAAN_TEST_DATABASE_URL="postgresql+asyncpg://$$U:$$P@127.0.0.1:5432/saan_test" uv run pytest -q tests/test_db_flow.py
