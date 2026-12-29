FROM node:22-bookworm-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.13-slim AS base
COPY --from=ghcr.io/astral-sh/uv:0.13.12 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never PATH=/app/.venv/bin:$PATH \
    PYTHONUNBUFFERED=1 WEB_DIR=/app/web RAW_DIR=/data/raw
WORKDIR /app
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY backend/alembic.ini ./
COPY backend/alembic ./alembic
COPY backend/mapatempo ./mapatempo
COPY puppygraph ./puppygraph
COPY --from=web /web/dist ./web
RUN uv sync --frozen --no-dev --no-editable \
 && useradd --uid 10001 --no-create-home app \
 && mkdir -p /data/raw && chown app /data/raw
EXPOSE 8000
CMD ["uvicorn", "mapatempo.api:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]

FROM base AS dev
RUN uv sync --frozen
COPY backend/tests ./tests
COPY specs/001-inteligencia-climatica-sp/contracts ./contracts
COPY frontend/src/messages.ts ./contracts/messages.ts
ENV CONTRACT_PATH=/app/contracts/openapi.yaml MESSAGES_PATH=/app/contracts/messages.ts PYTHONDONTWRITEBYTECODE=1
USER app

FROM base AS prod
USER app
