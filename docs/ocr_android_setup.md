# OCR + Android Screen Setup

## 1) Prepare adb and device
- Enable Android developer options and USB debugging.
- Connect device (USB or same-LAN adb).
- Verify connectivity:
  - `adb devices`

If multiple devices are connected, note your serial id for `--adb-serial`.

## 2) Install Python deps
From project root:
- `python3 -m pip install -e '.[ocr]'`

If `paddlepaddle` install fails due platform/arch, install the wheel that matches your OS first, then rerun the command.

## Strategy Routing by ID
- `profile_id` equals `--profile-name` in current phase.
- Strategy route config file: `config/strategy_routes.json`.
- You can override path with `--strategy-routes /absolute/path/routes.json`.
- Available strategies:
  - `reflective_probe` (default)
  - `playful_light`
  - `concise_direct`
  - `gentle_supportive`

## LLM Generation (optional)
- LLM is off by default. Rule template generation remains as fallback.
- Enable LLM with:
  - `--llm-enabled`
- Configure from args or env:
  - `--llm-model` or `LLM_MODEL`
  - `--llm-base-url` or `LLM_BASE_URL` (default `https://api.openai.com/v1`)
  - `--llm-api-key` or `LLM_API_KEY`
- Provider label is metadata only in current version:
  - `--llm-provider openai_compatible`

Example:
- `PYTHONPATH=src LLM_API_KEY=<KEY> LLM_MODEL=gpt-4.1-mini python3 -m social_assistant.api.cli --source file --image /tmp/chat.png --ocr-lang ch --profile-name Alice --llm-enabled`

## 3) Run with real adb screen capture
- `PYTHONPATH=src python3 -m social_assistant.api.cli --source adb --ocr-lang ch --profile-name <PROFILE_NAME>`
- Optional with specific device:
  - `PYTHONPATH=src python3 -m social_assistant.api.cli --source adb --adb-serial <SERIAL> --ocr-lang ch --profile-name <PROFILE_NAME>`

## 4) Run with a local test image
- `PYTHONPATH=src python3 -m social_assistant.api.cli --source file --image /absolute/path/chat.png --ocr-lang ch --profile-name <PROFILE_NAME>`

## 4.1) Restrict OCR to chat area (manual ROI)
- Use `--roi x,y,w,h` to crop and OCR only chat panel.
- Optional debug image:
  - `--dump-roi-image /tmp/roi.png`
- Example:
  - `PYTHONPATH=src python3 -m social_assistant.api.cli --source file --image /tmp/desktop_now.png --ocr-lang ch --profile-name Alice --roi 320,80,860,560 --dump-roi-image /tmp/roi.png --show-ocr`

Tip:
- Start with a large box that covers only one chat window.
- Adjust x/y/w/h by checking `/tmp/roi.png` until the crop excludes sidebars and system panels.

### ROI Auto-load by Profile
- If `--roi` is not provided, CLI auto-loads ROI by `--profile-name` from:
  - `config/roi_profiles.json`
- You can override this path:
  - `--roi-config /absolute/path/roi_profiles.json`
- Priority:
  - manual `--roi` > saved ROI config > full image.

## 5) Manual-approval and auto-send flags
- Default is manual-only (no send):
  - no extra flags
- To allow send in experiments (both required):
  - `--approved --auto-send`

## 6) ADB output actions (fill + send)
- Output is disabled by default.
- Enable output with:
  - `--enable-output`
- Configure tap points:
  - `--input-box x,y`
  - `--send-button x,y`
- Safe verification mode:
  - `--output-dry-run` (prints adb commands, does not execute)

Example dry-run:
- `PYTHONPATH=src python3 -m social_assistant.api.cli --source adb --ocr-lang ch --profile-name Alice --enable-output --output-dry-run --input-box 540,2140 --send-button 1010,2140 --approved --auto-send`

Example execute:
- `PYTHONPATH=src python3 -m social_assistant.api.cli --source adb --ocr-lang ch --profile-name Alice --enable-output --input-box 540,2140 --send-button 1010,2140 --approved --auto-send`

## Notes
- Current adapter performs OCR and draft generation only.
- Current adb text input uses `adb shell input text`; unicode/special symbols may need later enhancement (for example clipboard-based paste).
- Runs are persisted to SQLite (default: `data/social_assistant.db`). You can override with `--db-path /absolute/path/social.db`.
- Contact/profile identity is manual-only in this phase via `--profile-name`.
- Conversation turns now include strategy/LLM metadata (`strategy_tag`, `generation_source`, `llm_fallback_used`, `llm_error`) for evaluation.

## Feedback Labels
- Record feedback while running:
  - add `--feedback-label 有效` (or `无效` / `推进成功`)
- Record feedback only (no OCR run):
- `PYTHONPATH=src python3 -m social_assistant.api.cli --profile-name Alice --feedback-label 推进成功 --feedback-only`

## Approval-Learning Loop (optmonster-like)
- Core rule: only learn from human-approved replies (especially edited ones).
- List pending drafts waiting for approval:
  - `PYTHONPATH=src python3 -m social_assistant.api.cli --db-path data/social_assistant.db --approval-queue`
- List pending drafts for one profile:
  - `PYTHONPATH=src python3 -m social_assistant.api.cli --db-path data/social_assistant.db --approval-queue --profile-name Alice`
- Record an approved final reply:
  - `PYTHONPATH=src python3 -m social_assistant.api.cli --profile-name Alice --approve-reply \"这个周末你更想喝咖啡还是散步？\" --approve-only`
- Approve a specific queue item:
  - `PYTHONPATH=src python3 -m social_assistant.api.cli --profile-name Alice --approval-turn-id 123 --approve-reply \"这个周末你更想喝咖啡还是散步？\" --approve-only`
- If you want to explicitly pass AI draft:
  - add `--ai-draft \"原始AI草稿\"`
- If `--ai-draft` is omitted, the system consumes the latest pending draft for this profile.
- Learning output guide:
  - `config/learning_guides/<profile>.md`
- LLM generation will include this guide in system prompt when available.

## Report
- Full report (all profiles):
  - `PYTHONPATH=src python3 -m social_assistant.api.cli --db-path data/social_assistant.db --report`
- Report for one profile id/name:
  - `PYTHONPATH=src python3 -m social_assistant.api.cli --db-path data/social_assistant.db --report --report-profile Alice`

## Approval API (FastAPI)
- Start server:
  - `PYTHONPATH=src uvicorn social_assistant.api.server:app --host 127.0.0.1 --port 8010`
- Open console:
  - `http://127.0.0.1:8010/console`
- In console, you can upload screenshot + mouse-select ROI + click `读取截图并生成草稿`.
- List pending approvals:
  - `GET /approvals?profile_id=Alice&limit=20`
- Approve by turn id:
  - `POST /approvals/{turn_id}/approve`
  - Body: `{\"profile_id\":\"Alice\",\"final_reply\":\"这个周末你更想喝咖啡还是散步？\"}`
- Reject by turn id:
  - `POST /approvals/{turn_id}/reject`
  - Body: `{\"profile_id\":\"Alice\"}`
