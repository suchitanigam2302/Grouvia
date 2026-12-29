# One image with the API and the built React app.

FROM node:22-slim AS frontend
WORKDIR /frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /bin/uv
WORKDIR /srv/backend
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1 PATH="/srv/backend/.venv/bin:$PATH"
# Dependencies first, so Docker reuses this layer when only our code changes.
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev
COPY backend/alembic.ini ./
COPY backend/migrations ./migrations
COPY backend/app ./app
COPY --from=frontend /frontend/dist ./static

RUN useradd --system app
USER app
EXPOSE 8000
# Exactly one process: a restart marks all running negotiations as failed (see Phase 9).
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.web:create_default_site --factory --host 0.0.0.0 --port ${PORT:-8000}"]
