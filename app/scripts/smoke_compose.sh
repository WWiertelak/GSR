#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
APP_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
COMPOSE_FILE="${APP_DIR}/docker-compose.yml"

cleanup() {
  docker compose -f "${COMPOSE_FILE}" down --remove-orphans
}
trap cleanup EXIT

wait_http() {
  local url="$1"
  local label="$2"
  local retries="${3:-60}"
  local delay_seconds="${4:-2}"

  for _ in $(seq 1 "${retries}"); do
    if curl -fsS "${url}" >/dev/null; then
      return 0
    fi
    sleep "${delay_seconds}"
  done

  echo "Timed out waiting for ${label}: ${url}" >&2
  return 1
}

docker compose -f "${COMPOSE_FILE}" up -d --build

echo "Waiting for API health endpoint..."
wait_http "http://localhost:8000/health" "API health endpoint"

echo "Waiting for frontend endpoint..."
wait_http "http://localhost:5173" "frontend endpoint"

echo "Docker smoke test passed."
