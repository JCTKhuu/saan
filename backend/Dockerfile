FROM python:3.14-slim AS base
COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PATH="/app/.venv/bin:$PATH"
WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY . .
RUN uv sync --frozen --no-dev

FROM base AS worker
RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr ghostscript ocrmypdf \
    && rm -rf /var/lib/apt/lists/*
CMD ["procrastinate", "--app=saan.jobs.app.app", "worker"]

FROM base AS api
EXPOSE 8000
CMD ["uvicorn", "saan.main:app", "--host", "0.0.0.0", "--port", "8000"]
