.PHONY: backend-check frontend-check check dev-api

backend-check:
	cd backend && uv run ruff check . && uv run ruff format --check . && uv run mypy saan && uv run pytest -q

frontend-check:
	cd frontend && npm run check && npm run lint && npm test && npm run build

check: backend-check frontend-check

dev-api:
	cd backend && uv run uvicorn saan.main:app --reload
