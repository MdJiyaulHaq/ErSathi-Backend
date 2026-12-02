#!/bin/bash
set -e

cd ~/ersathi-backend || { echo "[ERROR] Cannot find project directory"; exit 1; }

echo "[INFO] Pulling latest code..."
git pull origin main || { echo "[ERROR] Git pull failed"; exit 1; }

# Explicit file list: the auto-loaded docker-compose.override.yml (local dev)
# must never reach production.
COMPOSE="docker compose -f docker-compose.yml -f docker-compose.prod.yml"

echo "[INFO] Pulling published image (falls back to building locally)..."
$COMPOSE pull web || true
$COMPOSE build web

echo "[INFO] Applying database migrations..."
$COMPOSE run --rm --no-deps web python manage.py migrate --noinput || { echo "[ERROR] Migrations failed — aborting deploy"; exit 1; }

echo "[INFO] Starting containers..."
$COMPOSE up -d || { echo "[ERROR] Docker compose up failed"; exit 1; }

echo "[INFO] Pruning old images..."
docker image prune -f

echo "[SUCCESS] Deployment complete."
