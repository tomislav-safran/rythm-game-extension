FROM python:3.15-slim AS base
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg libgomp1 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY pyproject.toml ./
COPY rhythm_backend ./rhythm_backend
RUN pip install --no-cache-dir . && useradd --create-home app
USER app
ENV PORT=8080 PYTHONUNBUFFERED=1 NUMBA_CACHE_DIR=/tmp/numba
EXPOSE 8080
CMD ["sh", "-c", "exec uvicorn rhythm_backend.main:app --host 0.0.0.0 --port ${PORT:-8080}"]

FROM base AS test
USER root
RUN pip install --no-cache-dir '.[dev]'
COPY tests ./tests
USER app
CMD ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider"]

FROM base AS production
