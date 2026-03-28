#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
COMPOSE_FILE="${APP_DIR}/docker-compose.yml"

cleanup() {
  docker compose -f "${COMPOSE_FILE}" down --remove-orphans
}
trap cleanup EXIT

docker compose -f "${COMPOSE_FILE}" up -d --build

echo "Waiting for API health endpoint..."
for _ in $(seq 1 60); do
  if curl -fsS http://localhost:8000/health >/dev/null; then
    break
  fi
  sleep 2
done

curl -fsS http://localhost:8000/health >/dev/null
curl -fsS http://localhost:5173 >/dev/null

echo "Docker smoke test passed."
