#!/bin/bash
cd "$(dirname "$0")"
export PYTHONPATH="src"
export PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK=True
export HOME=/tmp
export SOCIAL_STORAGE_BACKEND=duckdb
export SOCIAL_DB_PATH="data/social_assistant.duckdb"
python3 -m uvicorn social_assistant.api.server:app --host 127.0.0.1 --port 8010 > /tmp/social_restart.log 2>&1 &
echo "Service started with PID $!"
echo "Log: /tmp/social_restart.log"
