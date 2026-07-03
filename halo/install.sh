#!/usr/bin/env bash
# Halo installer: venv + dependencies + .env bootstrap.
set -e
cd "$(dirname "$0")"

if ! command -v python3 >/dev/null 2>&1; then
  echo "ERROR: python3 not found. Install Python 3.10+ first." >&2
  exit 1
fi

PYVER=$(python3 -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')
echo "Using Python $PYVER"

if [ ! -d ".venv" ]; then
  echo "Creating virtual environment .venv ..."
  python3 -m venv .venv
fi

echo "Installing dependencies ..."
.venv/bin/pip install --upgrade pip >/dev/null
.venv/bin/pip install -r requirements.txt

if [ ! -f ".env" ]; then
  cp .env.example .env
  echo "Created .env from .env.example (mock mode — no keys required)."
fi

echo
echo "Halo installed. Next steps:"
echo "  ./run.sh"
echo "  then open http://localhost:8002"
echo
echo "Optional: put an OPENAI_API_KEY in .env to enable real LLM classification."
