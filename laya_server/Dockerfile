FROM python:3.11-slim

WORKDIR /app

# Install curl for container health checks and install LAYA with FastAPI HTTP server
RUN apt-get update && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/* \
    && pip install --no-cache-dir "laya[serve]>=0.4.15"

# Writable cache directory for Hugging Face model downloads (required on HF Spaces non-root UID 1000)
ENV HF_HOME=/app/.cache/huggingface
RUN mkdir -p /app/.cache/huggingface && chmod -R 777 /app/.cache

# Hugging Face Spaces uses port 7860 by default; Render/Railway/Fly respect $PORT
ENV LAYA_HOST=0.0.0.0
ENV LAYA_PORT=7860
ENV LAYA_MODELS=english
ENV LAYA_DEFAULT_MODEL=english
ENV LAYA_PRELOAD=1
ENV LAYA_THREADS=2

EXPOSE 7860

HEALTHCHECK --interval=30s --timeout=10s --start-period=120s --retries=3 \
    CMD curl -fsS "http://127.0.0.1:${PORT:-7860}/health" || exit 1

CMD ["sh", "-c", "LAYA_PORT=${PORT:-7860} laya-serve"]
