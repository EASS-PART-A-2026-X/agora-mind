FROM python:3.14-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.6 /uv /usr/local/bin/uv

# STREAMLIT_SERVER_ADDRESS overrides address = "localhost" in config.toml, so
# the container listens on every interface; local runs keep localhost only.
# BACKEND_URL defaults to the local backend; compose.yaml sets the service name.
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH" \
    STREAMLIT_SERVER_ADDRESS=0.0.0.0 \
    STREAMLIT_SERVER_PORT=8501 \
    BACKEND_URL=http://localhost:8000

WORKDIR /app

RUN groupadd --system --gid 10001 appuser \
    && useradd --system --uid 10001 --gid appuser --no-create-home appuser

# Dependencies first, so code changes don't invalidate this layer.
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project

COPY .streamlit ./.streamlit
COPY static ./static
COPY api.py streamlit_app.py ./

# Static files must be world-readable: the app runs as appuser, and a file
# copied in with mode 0660 (the Athena image, the how-it-works video) would
# otherwise fail to load in the container with a 403 / permission error.
RUN chmod -R a+rX static .streamlit api.py streamlit_app.py

USER appuser

EXPOSE 8501

HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8501/_stcore/health', timeout=2)"]

CMD ["streamlit", "run", "streamlit_app.py"]
