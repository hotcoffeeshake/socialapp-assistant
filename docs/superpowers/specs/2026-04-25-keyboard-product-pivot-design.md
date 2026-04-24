# Keyboard-First Product Pivot — Design Spec

- **Date**: 2026-04-25
- **Status**: Draft for review
- **Scope**: Front-end interaction design only. Backend optimization and deployment are out of scope for this spec.

## 1. Product Direction Change

**Before**: A Flutter app where the user picks a screenshot inside the app, waits for OCR + LLM, and reads the suggested reply as a notification/preview. The app is the output surface.

**After**: The **custom keyboard (IME)** is the product's primary output surface. It lives inside every social app (WeChat, 小红书, 探探, etc.) as a third-party input method. The user never leaves the conversation to "go use our app" — suggestions appear in the keyboard area itself. The companion app is demoted to a data hub: profile management, chat-history ingestion, settings.

**Why**: Reduces time-to-reply from "switch app → open screenshot → copy reply back → paste" to "switch keyboard → tap a card → inserted." The keyboard is where typing happens, so that is where AI-assisted replies belong.

**Platforms**: Android and iOS, in parallel. Design must satisfy both platforms' extension constraints from day one.

## 2. System Architecture

### 2.1 Components

Three independent components share data through a platform-specific shared container:

```
┌──────────────────────────────────────────────┐
│  Main App                                     │
│  - Profile CRUD (create, edit, switch)        │
│  - Chat history viewer                        │
│  - Dossier viewer/editor                      │
│  - Settings (tone preferences, account)       │
│  - Receives screenshots from Share Extension  │
│  - Runs LLM analysis, writes candidates       │
└──────┬──────────────────────────────┬─────────┘
       │ writes                        │ reads
       ▼                               ▼
┌──────────────────┐           ┌───────────────────────┐
│ Shared Container │◄──────────┤ Keyboard Extension    │
│ (App Group / FS) │           │ - Reads latest_context│
│                  │           │ - Reads current profile│
│ - profiles/      │           │ - Renders 3 candidates│
│ - current_profile│           │ - Handles insert/polish│
│ - latest_context │           └───────────────────────┘
│ - candidates     │
└──────────────────┘
       ▲
       │ writes
┌──────────────────┐
│ Share Extension  │
│ (iOS / Android)  │
│ - Receives       │
│   screenshot(s)  │
│ - Forwards to    │
│   Main App       │
└──────────────────┘
```

### 2.2 iOS Structure

- **Main App**: Flutter (existing), augmented with a small native Swift module for App Group access.
- **Share Extension**: Native Swift. Minimal UI: "分析中…" → "已收到，切回聊天". Writes image to App Group then pings the Main App (via URL scheme or background task) to process.
- **Keyboard Extension**: Native Swift (`UIInputViewController`). Must keep memory under ~48 MB. Does not call LLM directly. Reads from App Group.
- **Shared container**: App Group (e.g., `group.com.example.social.shared`).

### 2.3 Android Structure

- **Main App**: Flutter (existing), augmented with Kotlin modules for `InputMethodService` and share-receiver `Activity`.
- **Share receiver**: A transparent `Activity` registered for `ACTION_SEND` image/* intents. Forwards to the Main App process.
- **Keyboard (IME)**: Native Kotlin, extends `InputMethodService`. Reads from app-internal shared storage.
- **Shared container**: App-internal storage (all three components run under the same application ID, so they already share a sandbox).

### 2.4 Division of Responsibilities

- **LLM calls are made from the Main App process only**, triggered by Share Extension or by the Keyboard requesting a polish/regenerate. The Keyboard extension itself does NOT call the LLM. Reasons:
  - iOS keyboard extensions have tight memory limits (~48 MB) and reduced networking privileges without "allow full access"
  - Centralizing LLM calls in the Main App lets us reuse the HTTP client, auth, and caching layer
  - Main App can analyze the screenshot while the user is still switching apps — by the time the keyboard is opened, candidates are often already waiting
- **Keyboard reads the shared container, renders UI, and writes user-tap events back** (inserted candidate, requested regenerate, polish input). When a polish/regenerate is requested, the keyboard writes a "request" file; the Main App watches for it (background worker) and writes back new candidates.

## 3. Keyboard UI Specification

### 3.1 Layout

```
┌────────────────────────────────────────────────────┐
│ [🦄]  小 A ▼   |  最近: 小 B · 小 C  |  🧠 ⚙️ 40% │ ← Top bar (44px)
├────────────────────────────────────────────────────┤
│                                                    │
│  [策略·顺接]                              [插入]   │ ← Candidate card 1
│  拉谁啊我都想不到你说的是哪个 Dan 😂       [编辑]   │
│                                                    │
│  [策略·反问]                              [插入]   │ ← Candidate card 2
│  即刻是指现在吗？我这边刚好有空            [编辑]   │
│                                                    │
│  [策略·幽默]                              [插入]   │ ← Candidate card 3
│  拉我我就去（搞清楚去哪之前先狂点头）      [编辑]   │
│                                                    │
├────────────────────────────────────────────────────┤
│  🔄 换一批  ✏️ 告诉 AI 我想说啥…  [帮润色]         │ ← Tool bar
├────────────────────────────────────────────────────┤
│  🌐                [空格]                       ⌨️ │ ← System strip
└────────────────────────────────────────────────────┘
```

### 3.2 Top Bar

- **Current profile name** on the left, with dropdown chevron. Tapping opens an inline row of the **three most recent profiles** for one-tap switch.
- **"+ 新建"** at the end of the recent list routes the user to the Main App for profile creation (the keyboard does not create profiles).
- **🧠 tone preference** toggle — quick modal to bias generation (e.g., 更矜持 / 更主动 / 更幽默).
- **⚙️** opens the Main App's settings page.
- **Usage indicator** (e.g., "40%") shows remaining quota for today.

### 3.3 Candidate Cards

- Exactly **three cards** stacked vertically. No pagination. To see alternatives, use 🔄 换一批.
- Each card has:
  - **Strategy label** (small, uppercase/brackets): dynamically chosen by the LLM for this turn (examples: 顺接, 反问, 推拉, 共情, 幽默, 拒绝, 模糊, 转移). Not a fixed 3-category taxonomy.
  - **Reply text**: one to three lines, Chinese punctuation preserved.
  - **[插入] button**: inserts the reply into the host app's text field via `InputConnection` (Android) or `textDocumentProxy.insertText` (iOS). Does NOT auto-send.
  - **[编辑] button**: expands the card into inline edit mode so the user can tweak the text before inserting. Editing one card does not affect the other two.
- Cards area is vertically scrollable if any single card is very long, but the three-card count is fixed.

### 3.4 Bottom Tool Bar

- **🔄 换一批**: resubmits the same context to the LLM, completely replaces the three cards with a fresh batch. Consumes quota.
- **✏️ Intent input**: free-text field. User types what they want to say in their own words (e.g., "我其实挺想见他，但不想太主动").
- **[帮润色] button**: triggers a polish request. Replaces all three cards with three tone variants of the user's intent. Consumes quota.

### 3.5 System Strip

- **🌐 globe**: switches back to the system keyboard (for typing). This keyboard is AI-only; it deliberately has no letter keys.
- **Space**: inserts a space in the host field. Useful after inserting a candidate if the user wants to append a trailing note.
- **⌨️ dismiss**: hides the keyboard.

## 4. User Journeys

### 4.1 First-run onboarding

1. Install app → register/login
2. Create first profile: name, relationship stage, optional starter screenshots. Profile becomes "current."
3. Enable our keyboard in system settings:
   - iOS: 设置 → 通用 → 键盘 → 添加新键盘 → Social Assistant → 允许完全访问
   - Android: 设置 → 系统 → 语言和输入法 → 启用 Social Assistant 键盘 → 设为默认或加入切换列表
4. In-app tutorial: demo the screenshot-share flow and the copy flow using a sample conversation.

### 4.2 Daily A — Screenshot reply flow (primary)

1. User is in WeChat chatting with 小 A. Opponent sends a message.
2. User takes a screenshot.
3. User taps the screenshot preview (iOS) or notification (Android) → Share → Social Assistant.
4. Share Extension shows a brief "已收到，正在分析" → closes. In the background, the Main App receives the image, calls LLM, writes three candidates to `latest_context`.
5. (Optional improvement) Share Extension posts a local notification/toast: "候选已就绪，切回聊天即可使用".
6. User returns to WeChat, taps the text field, switches to our keyboard (globe button on system keyboard).
7. Keyboard opens; candidates are already there (or skeleton-loading if the Main App hasn't finished).
8. User taps a card → reply is inserted into WeChat's text field → user taps WeChat's send button.
9. Keyboard appends a `from: me` entry to 小 A's `messages.jsonl`.

### 4.3 Daily B — Clipboard reply flow (fastest)

1. In WeChat, user long-presses the opponent's message → Copy.
2. User switches to our keyboard.
3. Keyboard reads clipboard on activation. If content is new (not the same hash as last request, not something our keyboard itself output), it writes a request to the shared container; Main App picks it up, calls LLM, writes three candidates back.
4. Keyboard renders candidates (skeleton → filled).
5. Same as 4.2 steps 8–9.

### 4.4 Daily C — User-led + polish flow

1. User types their raw intent into the keyboard's intent input: "我其实挺想见他，但不想显得太主动".
2. User taps [帮润色].
3. Three cards are replaced with three tone variants of that intent (e.g., 直接, 矜持, 半开玩笑).
4. Same as 4.2 steps 8–9.

### 4.5 Daily D — Switch to a different profile

1. User needs to reply to 小 B while current profile is 小 A.
2. User taps the profile name in the keyboard top bar.
3. Row of recent profiles appears inline (小 B, 小 C).
4. User taps 小 B → keyboard's current profile updates → regenerates candidates using the same latest context (if the context makes sense for 小 B) or shows "无新上下文" state.
5. New profile? User taps [+ 新建] → routed to Main App → creates profile → returns. This path is intentionally slower to keep new-profile creation deliberate.

## 5. Keyboard States

The keyboard must handle each of these without going blank:

| State | Trigger | Display |
|-------|---------|---------|
| A. No current profile | First launch before profile setup; or only profile deleted | Big prompt: "请在 App 里选择聊天对象" + [打开 App]. Empty card area. |
| B. Has profile, no fresh context | Just switched to keyboard, no new screenshot or clipboard since last session | "最近没有新消息上下文" + tips (copy opponent message, or screenshot + share) + [用上次的候选] button as fallback |
| C. Analyzing | Context just pushed, LLM in flight | Three skeleton cards with shimmer, strategy-label slot shows "AI 思考中…", top progress bar |
| D. Ready | Candidates written to shared container | Normal render |
| E. Network failure | LLM timeout or no network | Error banner in card area + [重试] + "检查网络" hint. Last successful candidates remain below as fallback. |
| F. Quota exhausted | Usage limit reached | "今日额度用完" + upgrade link. Last successful candidates remain usable. |
| G. Invalid clipboard content | Clipboard holds an image, a URL, or text identical to a recent keyboard output | Silent: no request, current cards unchanged |

Cross-cutting rules:
- **Never blank the card area on failure** — always fall back to the most recent known-good set.
- **Clipboard trigger throttle**: identical text within 5 minutes does not re-trigger a request. Prevents double-charging when the user toggles keyboards.
- **First-open cold state**: if the user has never used the keyboard before, show state A with an onboarding tooltip, not state B.

## 6. Local Data Model

All persistence is on-device. No cloud sync in this spec.

### 6.1 Filesystem layout (conceptual)

```
profiles/
  <profile_id>/
    meta.json               -- name, avatar_ref, relationship_stage, tags, created_at, last_active_at
    dossier.md              -- long-form AI-maintained "who this person is"
    messages.jsonl          -- append-only conversation log (see 6.2)
    screenshots/            -- original images, auto-purged after 24h (see 6.4)
      <sha256>.jpg

current_profile_id          -- pointer string
recent_profile_ids          -- JSON array, length 3, most-recent first

latest_context/
  request.json              -- { type, content, profile_id, requested_at, request_id }
  candidates.json           -- { request_id, ready_at, cards: [{strategy, text}, ...] }

cache/
  <context_hash>.json       -- cached candidates keyed by (profile_id + context_hash)
```

### 6.2 `messages.jsonl` entry

```json
{
  "ts": "2026-04-25T12:59:03+08:00",
  "from": "them" | "me",
  "text": "拉你",
  "source": "screenshot" | "clipboard" | "manual" | "keyboard_insert",
  "screenshot_ref": "<sha256 or null>"
}
```

- `from: them` entries come from screenshot transcripts or copied messages.
- `from: me` entries are appended by the keyboard when the user taps [插入]. The text stored is the card text as inserted; the user may edit before sending in the host app, but we do not see that final edit.

### 6.3 Shared container contract

- **Writer**: Main App writes `latest_context/candidates.json` after an LLM call.
- **Reader**: Keyboard polls `candidates.json` on open + when clipboard changes.
- **Ping mechanism**: on platforms that support it (iOS Darwin notifications, Android `FileObserver`), the keyboard also subscribes to file-change events for faster reveal.

### 6.4 Data lifecycle

- **Screenshots (raw images)**: kept for **24 hours** after ingestion, then deleted. Purpose of retention: allow "重新分析" if the first LLM transcription was poor.
- **Transcripts**: kept as text in `messages.jsonl` for **60 days**.
- **Compaction at 60 days**: a background job (runs when the Main App is foregrounded, once per day at most) finds messages older than 60 days, sends them to the LLM to produce a summary, appends the summary to the profile's `dossier.md` (under a dated section), and deletes the summarized `messages.jsonl` entries. Result: dossier grows richer over time, while recent-history storage stays bounded.
- **Dossier**: never auto-deleted. User can edit or clear it in the Main App.

### 6.5 Screenshot-to-text conversion

- When the Share Extension hands a screenshot to the Main App, the Main App sends the image to the LLM with a prompt that returns **both** the structured transcript AND the three reply candidates in one call. Shape:
  ```json
  {
    "transcript": [
      { "from": "them", "text": "拉你" },
      { "from": "them", "text": "Dan：即刻" }
    ],
    "cards": [
      { "strategy": "顺接", "text": "..." },
      { "strategy": "反问", "text": "..." },
      { "strategy": "幽默", "text": "..." }
    ]
  }
  ```
- The `transcript` entries are appended to `messages.jsonl` as `from: them, source: screenshot`. The `cards` go to `candidates.json`.
- **We do not run local OCR.** LLM vision handles screenshots directly and produces higher-quality transcripts for chat-UI screenshots than general-purpose OCR.

## 7. Platform Differences & Non-goals

### 7.1 Android vs iOS differences

| Capability | Android | iOS |
|------------|---------|-----|
| Share target | Any `ACTION_SEND` receiver | Share Extension |
| "Screenshot → app" automatic hook | Not available (user must share) | Not available (user must share) |
| Keyboard reads clipboard | Yes, when keyboard is focused (Android 10+) | Yes, but requires "allow full access" + may show paste banner on iOS 14+ |
| Keyboard calls network | Allowed | Requires "allow full access" |
| Keyboard memory ceiling | Generous | ~48 MB hard limit |
| Profile switching UI in keyboard | Works normally | Works normally |
| Background LLM call while user in host app | Unrestricted | Limited; app must be foregrounded or share-extension active to run work reliably |

### 7.2 Non-goals for this spec

- Global screenshot capture without user involvement. Neither platform permits this for third-party apps; we do not attempt workarounds.
- On-device LLM inference. All generation is via the remote backend.
- Cross-device profile sync.
- Voice input. Users can use the system keyboard's voice input + our [帮润色] flow.
- A "浮球" / floating button over other apps. MIUI/EMUI permission friction makes this unreliable.

## 8. Open Items (Deferred)

The following are explicitly out of scope for this spec and handled separately:

- Backend performance (streaming, model selection, edge runtime, parallel-3 generation)
- Backend deployment and hosting
- Auth integration with existing love-train account system
- Quota/billing strategy for paid tiers
- Crash reporting, telemetry, analytics
- App Store / Play Store review preparation

## 9. Acceptance Criteria

The design is complete enough to build against when:

- A developer can identify exactly which process (Main App / Share Extension / Keyboard) owns each action in §4.
- Every state in §5 has a defined visual and input behavior.
- The shared-container schema in §6.3 is unambiguous enough that the two processes can be built in parallel by different people.
- The iOS and Android platform-capability table in §7.1 makes it clear why design choices are what they are.
