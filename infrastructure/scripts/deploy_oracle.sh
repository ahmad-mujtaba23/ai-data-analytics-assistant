#!/bin/bash
set -euo pipefail

# Bootstrap / redeploy on Oracle Cloud Always-Free VM.
# Prerequisites: Docker, Docker Compose, /data/duckdb mounted on block volume.

APP_DIR="${APP_DIR:-/opt/ai-analytics}"
COMPOSE_FILE="${APP_DIR}/infrastructure/docker-compose.prod.yml"

echo "==> Pulling latest code..."
cd "$APP_DIR"
git pull origin main

echo "==> Building containers..."
docker compose -f "$COMPOSE_FILE" build

echo "==> Running database migrations..."
docker compose -f "$COMPOSE_FILE" run --rm backend alembic upgrade head

echo "==> Restarting services..."
docker compose -f "$COMPOSE_FILE" up -d

echo "==> Health check..."
bash "${APP_DIR}/infrastructure/scripts/healthcheck.sh"

echo "Deploy complete."