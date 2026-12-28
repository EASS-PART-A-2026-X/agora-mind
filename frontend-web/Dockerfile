FROM node:22-alpine AS web
WORKDIR /web
COPY frontend-web/package*.json ./
RUN npm ci
COPY frontend-web/ ./
RUN npm run build
FROM python:3.14-slim AS dependencies
COPY --from=ghcr.io/astral-sh/uv:0.13.6 /uv /usr/local/bin/uv
ENV UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never UV_COMPILE_BYTECODE=1
WORKDIR /app
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
FROM python:3.14-slim
COPY --from=dependencies /app/.venv /app/.venv
COPY --from=web /web/dist /app/web
COPY deploy/web/gateway.py /app/gateway.py
WORKDIR /app
USER 10001:10001
EXPOSE 8080
ENV PYTHONDONTWRITEBYTECODE=1
CMD ["/app/.venv/bin/python", "-m", "uvicorn", "gateway:create_app", "--factory", "--host", "0.0.0.0", "--port", "8080", "--no-access-log"]
