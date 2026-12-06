#!/usr/bin/env bash
# Start Snipt på Hugging Face Spaces: Redis og SQLite inne i containeren,
# deretter samme oppstart som på Railway (migrering, worker, API).
set -euo pipefail

mkdir -p /data
redis-server --daemonize yes --save "" --appendonly no --dir /data --port 6379 --bind 127.0.0.1

export REDIS_URL="${REDIS_URL:-redis://127.0.0.1:6379/0}"
export DATABASE_URL="${DATABASE_URL:-sqlite:////data/snipt.db}"
export PORT="${PORT:-7860}"
# Spaces oppgir adressen (f.eks. olanar-snipt.hf.space) og viser appen i en ramme
# på huggingface.co.
if [ -z "${PUBLIC_BASE_URL:-}" ] && [ -n "${SPACE_HOST:-}" ]; then
  export PUBLIC_BASE_URL="https://${SPACE_HOST}"
fi
export FRAME_ANCESTORS="${FRAME_ANCESTORS:-https://huggingface.co}"
# To CPU-kjerner: én jobb av gangen gir raskest svar.
export CELERY_CONCURRENCY="${CELERY_CONCURRENCY:-1}"
export RENDER_CONCURRENCY="${RENDER_CONCURRENCY:-2}"

exec bash scripts/railway-start.sh
