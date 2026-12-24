# API: uploads, job status and arranging. CPU only, no torch and no model weights.
#   docker build -f docker/api.Dockerfile -t tartal-api .
FROM python:3.11-slim-bookworm AS build
COPY --from=ghcr.io/astral-sh/uv:0.11.29 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock README.md LICENSE ./
RUN uv sync --frozen --no-dev --no-install-project --no-cache
# Editable install on purpose: tartal finds configs/ next to src/.
COPY src src
COPY configs configs
RUN uv sync --frozen --no-dev --no-cache

FROM python:3.11-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
RUN useradd --uid 10001 --create-home tartal && mkdir /data && chown tartal /data
WORKDIR /app
COPY --from=build /app /app
COPY THIRD_PARTY_NOTICES.md ./
COPY scripts scripts
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1 NUMBA_CACHE_DIR=/tmp/numba \
    TARTAL_DATA_DIR=/data TARTAL_USE_LM=false
USER tartal
VOLUME /data
EXPOSE 8000
CMD ["uvicorn", "tartal.api.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
