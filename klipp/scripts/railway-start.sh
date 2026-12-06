#!/usr/bin/env bash
# Start Snipt som én tjeneste (API + worker + planlegger) på Railway og lignende
# plattformer. Postgres og Redis kommer fra plattformen; /data er et volum.
set -euo pipefail

mkdir -p /data/storage /data/models

# Hemmelig nøkkel: bruk SECRET_KEY hvis den er satt, ellers lag én og ta vare på den
# i volumet, så innlogginger og nedlastingslenker overlever omstart.
if [ -z "${SECRET_KEY:-}" ]; then
  if [ ! -s /data/secret_key ]; then
    python -c "import secrets; print(secrets.token_urlsafe(48))" > /data/secret_key
    chmod 600 /data/secret_key
  fi
  SECRET_KEY="$(cat /data/secret_key)"
  export SECRET_KEY
fi

# Railway oppgir domenet selv; bruk det som offentlig adresse hvis ikke annet er satt.
if [ -z "${PUBLIC_BASE_URL:-}" ] && [ -n "${RAILWAY_PUBLIC_DOMAIN:-}" ]; then
  export PUBLIC_BASE_URL="https://${RAILWAY_PUBLIC_DOMAIN}"
fi

export ENVIRONMENT="${ENVIRONMENT:-production}"
export STORAGE_ROOT="${STORAGE_ROOT:-/data/storage}"
# HF_HOME settes i Dockerfile (modellen er bygget inn i bildet).

alembic upgrade head

celery -A worker.celery_app worker --beat --schedule=/data/celerybeat-schedule \
  --loglevel=INFO --concurrency="${CELERY_CONCURRENCY:-2}" --max-tasks-per-child=20 &

uvicorn api.main:create_app --factory --host 0.0.0.0 --port "${PORT:-8000}" \
  --proxy-headers --forwarded-allow-ips '*' --workers 1 &

# Stopper én av dem, stopper vi alt, så plattformen starter tjenesten på nytt.
wait -n
exit 1
