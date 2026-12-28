FROM python:3.14-slim AS dependencies
COPY --from=ghcr.io/astral-sh/uv:0.13.6 /uv /usr/local/bin/uv
ENV UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never UV_COMPILE_BYTECODE=1
WORKDIR /app/ai-service
COPY ai-service/pyproject.toml ai-service/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
FROM python:3.14-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYDANTIC_AI_NO_BANNER=1
RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/*
RUN groupadd --system --gid 10001 appuser && useradd --system --uid 10001 --gid appuser --no-create-home appuser && mkdir -p /app/data && chown appuser:appuser /app/data
COPY --from=dependencies /app /app
COPY backend/app /app/backend/app
COPY ai-service/app /app/ai-service/app
COPY deploy/web/gateway.py deploy/web/start.py /app/deploy/web/
RUN python -m compileall -q /app
USER appuser
WORKDIR /app
EXPOSE 10000
HEALTHCHECK --interval=30s --timeout=3s --start-period=600s CMD curl --fail --silent --max-time 2 "http://127.0.0.1:${PORT:-10000}/healthz" || exit 1
CMD ["python", "/app/deploy/web/start.py"]
