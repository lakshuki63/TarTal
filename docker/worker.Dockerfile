# Worker: runs Listen (Demucs, Beat This!, RMVPE, Basic Pitch, chords) from the Huey queue.
#   docker build -f docker/worker.Dockerfile -t tartal-worker .
# EXTRA=models gives CUDA torch (the wheels bring their own CUDA libraries); see compose.gpu.yaml.
# Weights are not in the image: start-worker.sh downloads them into the /weights volume once.
FROM python:3.11-slim-bookworm AS build
ARG EXTRA=models-cpu
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.11.29 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock README.md LICENSE ./
RUN uv sync --frozen --no-dev --extra $EXTRA --no-install-project --no-cache
COPY src src
COPY configs configs
RUN uv sync --frozen --no-dev --extra $EXTRA --no-cache

FROM python:3.11-slim-bookworm
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
RUN useradd --uid 10001 --create-home tartal && mkdir /data /weights && chown tartal /data /weights
WORKDIR /app
COPY --from=build /app /app
COPY THIRD_PARTY_NOTICES.md docker/start-worker.sh ./
COPY scripts scripts
ENV PATH=/app/.venv/bin:$PATH PYTHONUNBUFFERED=1 NUMBA_CACHE_DIR=/tmp/numba \
    TARTAL_DATA_DIR=/data TARTAL_CACHE_DIR=/weights TORCH_HOME=/weights/torch TARTAL_USE_LM=false
USER tartal
VOLUME ["/data", "/weights"]
CMD ["sh", "/app/start-worker.sh"]
