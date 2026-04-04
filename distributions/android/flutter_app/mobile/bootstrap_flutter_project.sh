#!/usr/bin/env bash
set -euo pipefail

if ! command -v flutter >/dev/null 2>&1; then
  echo "flutter not found. Please install Flutter SDK first."
  exit 1
fi

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
TARGET_DIR="${1:-$ROOT_DIR/generated_social_assistant_android}"

flutter create "$TARGET_DIR"

rsync -a "$ROOT_DIR/lib/" "$TARGET_DIR/lib/"
mkdir -p "$TARGET_DIR/android/app/src/main/kotlin/com/socialassistant"
cp "$ROOT_DIR/android/app/src/main/AndroidManifest.xml" "$TARGET_DIR/android/app/src/main/AndroidManifest.xml"
cp "$ROOT_DIR/android/app/src/main/kotlin/com/socialassistant/MainActivity.kt" "$TARGET_DIR/android/app/src/main/kotlin/com/socialassistant/MainActivity.kt"
cp "$ROOT_DIR/android/app/src/main/kotlin/com/socialassistant/NotificationService.kt" "$TARGET_DIR/android/app/src/main/kotlin/com/socialassistant/NotificationService.kt"
cp "$ROOT_DIR/pubspec.yaml" "$TARGET_DIR/pubspec.yaml"

cat <<EOF
Bootstrap completed:
  $TARGET_DIR

Next:
  cd "$TARGET_DIR"
  flutter pub get
  flutter run
EOF
