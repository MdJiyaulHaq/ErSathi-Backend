#!/usr/bin/env bash
# Django pre-commit checks — runs inside the compose `web` service.
#
# Skips cleanly when the container isn't running so commits still work
# offline; CI (linting-and-testing.yml) is the hard gate.
set -euo pipefail
cd "$(dirname "$0")/.."

if ! docker compose ps --status running -q web 2>/dev/null | grep -q .; then
  echo "pre-commit: 'web' container not running — skipping Django checks"
  exit 0
fi

docker compose exec -T web python manage.py check
docker compose exec -T web python manage.py makemigrations --check --dry-run
