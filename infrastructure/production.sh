#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
compose() {
  docker compose --env-file .env -f infrastructure/docker-compose.yml -f infrastructure/compose.production.yml --profile backups "$@"
}
if [ "$#" -gt 0 ]; then
  compose "$@"
  exit 0
fi
compose config --quiet
compose build
compose run --rm --no-deps api python -m scripts.preflight
# Keep the old containers serving until the images and settings pass checks.
compose stop web beat
compose stop -t 180 worker
compose stop api
compose up -d --wait --wait-timeout 300 --scale worker="${WORKERS:-2}"
compose ps
