#!/bin/zsh
set -e
ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
open "http://127.0.0.1:8010/console" >/dev/null 2>&1 || true
exec "$ROOT_DIR/start_web_lan.sh"
