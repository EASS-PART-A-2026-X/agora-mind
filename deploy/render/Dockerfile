FROM python:3.14-slim AS dependencies
COPY --from=ghcr.io/astral-sh/uv:0.13.6 /uv /usr/local/bin/uv
ENV UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app/ai-service
COPY ai-service/pyproject.toml ai-service/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
WORKDIR /app/frontend
COPY frontend/pyproject.toml frontend/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project

FROM python:3.14-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYDANTIC_AI_NO_BANNER=1
RUN groupadd --system --gid 10001 appuser \
    && useradd --system --uid 10001 --gid appuser --no-create-home appuser \
    && mkdir -p /app/data && chown appuser:appuser /app/data
COPY --from=dependencies /app /app
COPY ai-service/app /app/ai-service/app
COPY backend/app /app/backend/app
COPY frontend/.streamlit /app/frontend/.streamlit
COPY frontend/static /app/frontend/static
COPY frontend/api.py frontend/streamlit_app.py /app/frontend/
COPY deploy/render/start.py /app/start.py
RUN chmod -R a+rX /app/ai-service/app /app/backend/app /app/frontend/.streamlit \
    /app/frontend/static /app/frontend/api.py /app/frontend/streamlit_app.py /app/start.py
USER appuser
WORKDIR /app
EXPOSE 10000
HEALTHCHECK --interval=30s --timeout=5s --start-period=120s --retries=3 \
    CMD ["python", "/app/start.py", "--health"]
CMD ["python", "/app/start.py"]
