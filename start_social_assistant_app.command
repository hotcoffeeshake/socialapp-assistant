#!/bin/zsh
set -e

PROJECT_DIR="/Users/qichenxie/Desktop/social"
PYTHONPATH_DIR="/Users/qichenxie/Desktop/social/src"
HOST="127.0.0.1"
PORT="8010"
BASE_URL="http://$HOST:$PORT"
LOG_FILE="$PROJECT_DIR/api_8010.log"

# 关键修复：通过 Terminal 启动后端，确保进程运行在用户会话里（可被浏览器访问）
TERMINAL_CMD="cd '$PROJECT_DIR'; pkill -f 'uvicorn social_assistant.api.server:app' >/dev/null 2>&1 || true; \
PYTHONPATH='$PYTHONPATH_DIR' PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK=True HOME=/tmp \
SOCIAL_STORAGE_BACKEND=duckdb SOCIAL_DB_PATH='$PROJECT_DIR/data/social_assistant.duckdb' \
python3 -m uvicorn social_assistant.api.server:app --host $HOST --port $PORT | tee '$LOG_FILE'"

osascript <<APPLESCRIPT
tell application "Terminal"
  activate
  do script "$TERMINAL_CMD"
end tell
APPLESCRIPT

sleep 2
open "$BASE_URL/console" >/dev/null 2>&1 || true

echo "Social Assistant launched via Terminal session."
echo "Console:  $BASE_URL/console"
echo "If page still fails, check Terminal window for immediate error output."
