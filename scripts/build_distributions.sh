#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"
OUT_DIR="$ROOT_DIR/distributions"

rm -rf "$OUT_DIR"
mkdir -p "$OUT_DIR/web" "$OUT_DIR/android"

# Web package
rsync -a --exclude '__pycache__' --exclude '*.pyc' --exclude '.DS_Store' "$ROOT_DIR/src" "$OUT_DIR/web/"
cp "$ROOT_DIR/pyproject.toml" "$OUT_DIR/web/"
mkdir -p "$OUT_DIR/web/config/knowledge" "$OUT_DIR/web/config/learning_guides" "$OUT_DIR/web/data"
cp "$ROOT_DIR/config/llm_runtime.json" "$OUT_DIR/web/config/"
cp "$ROOT_DIR/config/vision_runtime.json" "$OUT_DIR/web/config/"
cp "$ROOT_DIR/config/strategy_routes.json" "$OUT_DIR/web/config/"
cp "$ROOT_DIR/config/android_watch.json" "$OUT_DIR/web/config/"
printf '{}\n' > "$OUT_DIR/web/config/roi_profiles.json"
printf '[]\n' > "$OUT_DIR/web/config/knowledge/manifest.json"
printf '# upload txt knowledge files here\n' > "$OUT_DIR/web/config/knowledge/README.md"
printf '# learning guides generated at runtime\n' > "$OUT_DIR/web/config/learning_guides/README.md"
touch "$OUT_DIR/web/data/.gitkeep"

cat > "$OUT_DIR/web/requirements.txt" <<'TXT'
fastapi>=0.115.0
uvicorn>=0.30.0
python-multipart>=0.0.9
certifi>=2024.0.0
duckdb>=1.0.0
Pillow>=10.0.0
numpy>=1.26.0
TXT

cat > "$OUT_DIR/web/config/secret.local.example.json" <<'JSON'
{
  "base_url": "https://www.xenodia.xyz/v1",
  "model": "gpt-5.4",
  "api_key": "REPLACE_WITH_YOUR_KEY"
}
JSON

cat > "$OUT_DIR/web/config/secret.zai.example.json" <<'JSON'
{
  "base_url": "https://api.z.ai/api/paas/v4",
  "model": "glm-4.6v",
  "api_key": "REPLACE_WITH_YOUR_KEY"
}
JSON

cat > "$OUT_DIR/web/config/secret.openai.example.json" <<'JSON'
{
  "base_url": "https://api.openai.com/v1",
  "model": "gpt-5.4",
  "api_key": "REPLACE_WITH_YOUR_KEY"
}
JSON

cat > "$OUT_DIR/web/start_web.sh" <<'SH2'
#!/usr/bin/env bash
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT_DIR"
python3 -m pip install -r requirements.txt
PYTHONPATH="$ROOT_DIR/src" \
PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK=True \
HOME=/tmp \
SOCIAL_STORAGE_BACKEND=duckdb \
SOCIAL_DB_PATH="$ROOT_DIR/data/social_assistant.duckdb" \
python3 -m uvicorn social_assistant.api.server:app --host 127.0.0.1 --port 8010
SH2
chmod +x "$OUT_DIR/web/start_web.sh"

cat > "$OUT_DIR/web/start_web.command" <<'SH2'
#!/bin/zsh
set -e
ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
open "http://127.0.0.1:8010/console" >/dev/null 2>&1 || true
exec "$ROOT_DIR/start_web.sh"
SH2
chmod +x "$OUT_DIR/web/start_web.command"

cat > "$OUT_DIR/web/README.md" <<'MD'
# Social Assistant - Web Version

1. 安装依赖: `python3 -m pip install -r requirements.txt`
2. 按需创建 API key 文件（`config/*.example.json`）
3. 启动: `./start_web.sh` 或双击 `start_web.command`
4. 打开 `http://127.0.0.1:8010/console`
MD

# Android package
mkdir -p "$OUT_DIR/android/backend" "$OUT_DIR/android/mobile"
rsync -a "$OUT_DIR/web/" "$OUT_DIR/android/backend/"
rsync -a --exclude '__pycache__' --exclude '.DS_Store' "$ROOT_DIR/android_app/" "$OUT_DIR/android/mobile/"

cat > "$OUT_DIR/android/backend/start_backend_termux.sh" <<'SH2'
#!/usr/bin/env bash
set -euo pipefail
echo "[DEPRECATED] 手机 Termux 本机后端已废弃。"
echo "请改用："
echo "1) 电脑本地后端（推荐）"
echo "2) 云端后端"
echo
echo "Android App 在「设置 -> 服务器地址」切换 Local / Cloud 即可。"
exit 1
SH2
chmod +x "$OUT_DIR/android/backend/start_backend_termux.sh"

cat > "$OUT_DIR/android/README.md" <<'MD'
# Social Assistant - Android Version

- `backend/`: 历史遗留（已废弃）
- `mobile/`: Flutter + Android 原生代码（通知监听）
MD

echo "Built distributions at: $OUT_DIR"
