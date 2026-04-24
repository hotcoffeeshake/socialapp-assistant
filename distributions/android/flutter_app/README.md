# Social Assistant — Android MVP

## Overview

Local-first Android keyboard (IME) that generates AI reply candidates for social chat apps. All profile data and chat history are stored on-device. LLM calls are made from the keyboard directly to a configured OpenAI-compatible chat endpoint.

## Build & install

```bash
cd distributions/android/flutter_app
flutter pub get
flutter build apk --debug
flutter install
```

## First-time setup

1. Open the app -> Settings -> fill in:
   - LLM API URL (default: `https://love-train.vercel.app/api/chat`)
   - API key (optional, depends on endpoint)
   - Model (default: `claude-haiku-4-5-20251001`)
2. Home -> tap the profile card -> `+` to create a profile -> tap to select it as current
3. Home -> `启用我们的键盘（系统设置）` -> enable Social Assistant 键盘 in Android keyboard settings
4. In any chat app, switch to our keyboard (long-press space or use keyboard switcher)

## Usage

- Reply to an incoming message: copy the opponent's message -> switch to our keyboard -> tap a card to insert
- Refresh suggestions: `换一批`
- Compose from your own intent: type in the intent box -> `帮润色`
- Switch profile: tap a chip in the top bar; or for new profiles, return to the app

## Deferred (not in this build)

- Screenshot share flow (Plan 2)
- iOS version (Plan 3)
- 24-hour screenshot purge + 60-day history compaction (Plan 4)
