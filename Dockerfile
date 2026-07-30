# DropVault — container image for Kubernetes / local demo
# Python 3.9 keeps PyJWT 2.3.0 / urllib3 1.26.4 / Pillow 8.3.0 / wheel 0.37.1 installable.

FROM python:3.9-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DROPVAULT_DATA=/data \
    DROPVAULT_SECRET=dropvault-k8s-change-me

WORKDIR /app

# System libs for Pillow 8.x
RUN apt-get update && apt-get install -y --no-install-recommends \
        libjpeg62-turbo \
        zlib1g \
        libpng16-16 \
        curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY seed.py .
COPY entrypoint.sh .
RUN chmod +x entrypoint.sh

RUN mkdir -p /data/uploads /data/shares /data/workspaces /data/thumbnails

VOLUME ["/data"]
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8000/health || exit 1

ENTRYPOINT ["./entrypoint.sh"]
