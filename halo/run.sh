#!/usr/bin/env bash
# Start the Halo server.
set -e
cd "$(dirname "$0")"

if [ ! -d ".venv" ]; then
  echo "No .venv found — run ./install.sh first." >&2
  exit 1
fi

# shellcheck disable=SC1091
source .venv/bin/activate
PORT="${PORT:-8002}"
exec uvicorn app.main:app --host 0.0.0.0 --port "$PORT"
