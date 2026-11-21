FROM python:3.15-slim
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg libgomp1 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY compact/requirements.txt ./
RUN pip install --no-cache-dir --no-compile -r requirements.txt && useradd --create-home app
COPY compact/rhythm_compact ./rhythm_compact
USER app
ENV PORT=8080 PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 NUMBA_CACHE_DIR=/tmp/numba
EXPOSE 8080
CMD ["sh", "-c", "exec uvicorn rhythm_compact.main:app --host 0.0.0.0 --port ${PORT:-8080}"]
