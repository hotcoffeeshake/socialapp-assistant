#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
HOST="${HOST:-0.0.0.0}"
PORT="${PORT:-8010}"

cd "$ROOT_DIR"

python3 - <<'PY'
import importlib
mods = ["fastapi", "uvicorn", "duckdb", "PIL", "multipart", "certifi"]
missing = []
for m in mods:
    try:
        importlib.import_module(m)
    except Exception:
        missing.append(m)
if missing:
    print("Missing packages:", ", ".join(missing))
    print("Install with: python3 -m pip install -r requirements.txt")
    raise SystemExit(1)
print("Dependency check: OK")
PY

echo "Starting backend for LAN access at ${HOST}:${PORT} ..."

PYTHONPATH="$ROOT_DIR/src" \
PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK=True \
HOME=/tmp \
SOCIAL_STORAGE_BACKEND=duckdb \
SOCIAL_DB_PATH="$ROOT_DIR/data/social_assistant.duckdb" \
python3 -m uvicorn social_assistant.api.server:app --host "$HOST" --port "$PORT" --http h11
