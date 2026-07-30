#!/bin/sh
set -e
cd /app
export DROPVAULT_DATA="${DROPVAULT_DATA:-/data}"
# SQLite path under data volume when not overridden
export DATABASE_URL="${DATABASE_URL:-sqlite:////data/dropvault.db}"

echo "[entrypoint] seeding demo data (idempotent)..."
python seed.py

echo "[entrypoint] starting uvicorn..."
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
