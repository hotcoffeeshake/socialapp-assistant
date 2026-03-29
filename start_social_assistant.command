#!/bin/zsh
set -e

PROJECT_DIR="/Users/qichenxie/Desktop/social"
PYTHONPATH_DIR="/Users/qichenxie/Desktop/social/src"
HOST="127.0.0.1"
PORT="8010"

cd "$PROJECT_DIR"

echo "Starting Social Assistant..."
echo "Project: $PROJECT_DIR"
echo "Server:  http://$HOST:$PORT"
echo "Console: http://$HOST:$PORT/console"
echo ""

python3 - <<'PY'
import importlib
missing = []
for m in ("fastapi", "uvicorn"):
    try:
        importlib.import_module(m)
    except Exception:
        missing.append(m)
if missing:
    print("Missing Python packages:", ", ".join(missing))
    print("Install with:")
    print("python3 -m pip install -U fastapi uvicorn python-multipart certifi")
    raise SystemExit(1)
print("Dependency check: OK")
PY

open "http://$HOST:$PORT/console" >/dev/null 2>&1 || true

PYTHONPATH="$PYTHONPATH_DIR" \
PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK=True \
HOME=/tmp \
SOCIAL_STORAGE_BACKEND=duckdb \
SOCIAL_DB_PATH="$PROJECT_DIR/data/social_assistant.duckdb" \
python3 -m uvicorn social_assistant.api.server:app --host "$HOST" --port "$PORT"
