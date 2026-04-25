# Android 键盘版功能补齐实施计划（Plan A + Plan B）

> **执行者：** Codex（由 Claude Code 通过 PostToolUse hook 自动派发）
> **基线：** 本计划基于 `docs/handoff/2026-04-25-android-feature-restoration-handoff.md`，请你**先完整阅读那份 handoff**再开工。
> **当前分支：** `2026404`，HEAD `c503893b`
> **目标：** 补齐 Plan A（F1-F4 核心护城河）+ Plan B（F5/F6/F7/F9/F10 品质功能）

---

## 0. 前置约束（必须遵守）

1. **不要恢复 P3 功能**（通知监听 / Watch 轮询 / 审批工作台 / Python 后端 / ADB Keyboard / RAG / DuckDB）—— 见 handoff §2 P3 表。
2. **不要改 V0 已稳定的部分**：
   - `applicationId = com.example.social_assistant`
   - 存储路径 `<files>/social_shared/`
   - Kotlin IME 7 个文件的对外接口（`LocalStore.profileMeta()` 字段可以扩，签名可以加但不破坏现有调用）
3. **必须兼容旧 meta.json**：用户真机已建过档案，新增字段缺失时给默认值（空数组 / 空串），读不崩。
4. **后端只用 love-train**（`https://love-train.vercel.app/api/chat`）。所有上传截图都走 base64 data URL 多模态 messages（OpenAI 兼容 schema）。
5. **Self-profile 的入口策略：** 不做强制首启 onboarding。在「设置页」加「编辑我的画像」入口；主页加一张未填提示卡（点进去同一个页面）。这样老用户不被挡。
6. **真机测试不要求你在 CI 跑通**——只要 `flutter test` 全绿、`flutter build apk --debug` 编译通过、`./gradlew assembleDebug` 不报错即可。真机验证由用户后续做。
7. **Git 提交：** 实现完成后做一次性 commit，message 用 `feat(android): restore P0/P1 features (Plan A+B)`，不要 push。

---

## 1. Plan A：找回护城河（F1-F4）

### A1. 数据模型升级 `lib/models/profile.dart`

**文件：** `distributions/android/flutter_app/lib/models/profile.dart`

参考旧版：`git show 6217ee5:distributions/android/flutter_app/lib/models/profile.dart`

新增字段（全部带默认值）：
- `List<String> personalityTags`（默认 `[]`）
- `List<String> interestTags`（默认 `[]`）
- `String commStyle`（默认 `''`）
- `String riskNotes`（默认 `''`）
- `String suggestedStrategy`（默认 `''`，候选值：`reflective_probe` / `humor` / `direct` / `gentle` 等）
- `List<Icebreaker> icebreakers`（默认 `[]`）

新建嵌套类 `Icebreaker { String draft; String reason; String style; }`，提供 `toJson` / `fromJson`。

`Profile.fromJson` 必须容忍旧 meta.json 缺这些字段。

### A2. ProfileStore 兼容 + 扩展

**文件：** `distributions/android/flutter_app/lib/storage/profile_store.dart`

- 读 meta.json 时如果字段缺失，按 A1 默认值填充。
- 新增方法：
  - `Future<void> updateDossier(String id, { List<String>? personalityTags, List<String>? interestTags, String? commStyle, String? riskNotes, String? suggestedStrategy })`
  - `Future<void> updateIcebreakers(String id, List<Icebreaker> icebreakers)`
  - `Future<void> renameProfile(String id, String newDisplayName)`（仅改 display_name + last_active_at；不动 id 和目录）
- 单测：
  - 加 1 个测试：旧 meta.json（无新字段）能正常加载
  - 加 1 个测试：updateDossier 后再读，字段持久化
  - 加 1 个测试：renameProfile 不破坏 id

### A3. 新建 Dart 端 LLM Client

**文件：** `distributions/android/flutter_app/lib/api/llm_client.dart`（新建）

参考但不照搬：`distributions/android/flutter_app/mobile/lib/api/api_client.dart`（旧版调 Python 后端，**端点要换成 love-train**）。

职责：
- 读 `lib/storage/settings_store.dart` 拿 `llmUrl` / `llmKey` / `llmModel`
- 暴露两个核心方法：
  - `Future<Map<String, dynamic>> chat({ required String systemPrompt, required List<Map<String, dynamic>> userMessages })`
    - `userMessages` 是 OpenAI 兼容 messages（支持 text + image_url 多模态）
  - `Future<List<int>> imageToBytes(File f)` 工具函数（也可以用 `dart:io`）
- 解析双 envelope：`{content: "..."}` 或 `{choices:[{message:{content}}]}`
- 抽取 LLM 输出的 JSON 字符串（要容忍前后包代码块 ```json ...```）
- 错误处理：网络 / 鉴权 / JSON 解析失败给清晰异常 message
- 不依赖 OkHttp（那是 Kotlin 用），用 Dart 内置 `http` 包（pubspec 加依赖）

### A4. Self-Profile 页面（F1）

**新文件：** `lib/screens/self_profile_screen.dart`

UI：
- AppBar 标题「我的画像」
- 顶部说明卡：「上传你自己的微信/微博/小红书截图 + 简介，AI 会提炼你的语言风格，让回复像你说的话」
- `image_picker` 多选截图（最多 5 张）—— 缩略图横向滚动 + 可删除
- 文本框：「自我简介（可选）」多行
- 「提炼我的画像」按钮 → 调 `LlmClient.chat`
  - System prompt 参考 `docs/skills/profile_analysis_skill/skill.md`，要求 LLM 输出 JSON：
    ```json
    {
      "self_summary": "...",
      "tone_traits": ["..."],
      "vocab_examples": ["..."],
      "avoid_patterns": ["..."]
    }
    ```
- 加载中显示 `CircularProgressIndicator` + 文字「正在提炼…」
- 完成后显示结构化结果，「保存」按钮写到 `social_shared/self_profile.json`
- 已有 `self_profile.json` 时，进页面预填

**入口：**
- 设置页加一项「编辑我的画像」
- 主页（`home_screen.dart`）：检测 `self_profile.json` 不存在时，在欢迎卡下面加一张提示卡「未填我的画像，点击设置 →」

**依赖：** `pubspec.yaml` 加 `image_picker: ^1.0.0`（如未加）。

### A5. 多截图建档页（F2 + F8）

**新文件：** `lib/screens/profile_create_screen.dart`

UI：
- 名字（必填 TextField）
- 关系阶段（DropdownButton：刚认识 / 暧昧期 / 在一起 / 老朋友 / 其他）
- Tab 切换 / 单页双区：
  - 「上传截图」`image_picker` 多选（最多 10 张）+ 缩略图 + 可删除
  - 「粘贴聊天文字」多行 TextField（截图不便时用）
- 至少传一张图或一段文字才能点「AI 建档」
- 点「AI 建档」→ 调 `LlmClient.chat`，system prompt 直接用 `docs/skills/profile_analysis_skill/skill.md` 的 `task_instruction`，加上 `docs/skills/icebreaker_3x_skill/skill.md` 的破冰要求，要求 LLM 一次返回：
  ```json
  {
    "transcript": [{ "from": "them|me", "text": "...", "ts": null }],
    "dossier": {
      "personality_tags": ["..."],
      "interest_tags": ["..."],
      "comm_style": "...",
      "risk_notes": "...",
      "suggested_strategy": "..."
    },
    "icebreakers": [
      {"draft":"...","reason":"...","style":"..."}, ...3 条
    ]
  }
  ```
- 写入：
  - `ProfileStore.create(...)` 建档（拿到 id）
  - `ProfileStore.updateDossier(...)` 写结构化字段
  - `ProfileStore.updateIcebreakers(...)` 写 3 条
  - `MessageStore.appendMany(profileId, transcript)`（如 `MessageStore` 没有 batch 接口就循环调）
- 完成 → pop 回 profiles_screen

**入口：** `profiles_screen.dart` 的 + 按钮改成跳到这个新页面（不再跳 `profile_edit_screen.dart`）。

**保留：** `profile_edit_screen.dart`（手填名字+阶段）作为「编辑现有档案」入口，从档案详情进。

### A6. 补充截图（F4）

**修改：** `lib/screens/profiles_screen.dart`

每张档案卡（ListTile）右侧加 `PopupMenuButton`，菜单项：
- 「补充截图」→ `image_picker` 多选 → 调 `LlmClient.chat`：把「当前 dossier 序列化成 JSON + 新截图」喂给 LLM，要求输出「合并后的新 dossier」（同 A5 的 dossier schema）→ `updateDossier`
- 「重命名」（F7，见 B5）
- 「删除」（保留现有长按删的逻辑）

完成后给 `SnackBar` 提示「档案已更新」。

### A7. 升级 Kotlin PromptBuilder

**文件：** `android/app/src/main/kotlin/com/example/social_assistant/ime/PromptBuilder.kt`

- 读 `social_shared/self_profile.json`（如存在）→ 把 `self_summary` / `tone_traits` / `avoid_patterns` 注入 system prompt 头部
- 读结构化 dossier 字段（personality_tags / interest_tags / comm_style / risk_notes / suggested_strategy）→ 注入 system prompt 「对方画像」段
- 让 LLM 在生成 3 候选时遵循 `suggested_strategy` 倾斜（在 prompt 里写明）
- 老 free-form `dossier.md` 已无意义，可不再读取（但不要删文件，避免损坏老数据）

### A8. 升级 Kotlin LocalStore

**文件：** `android/app/src/main/kotlin/com/example/social_assistant/ime/LocalStore.kt`

- 扩展 `profileMeta()` 返回的数据结构，加新字段（personality_tags 等 + icebreakers 数组）
- 缺失字段给空默认值
- 加 `selfProfile()` 方法读 `social_shared/self_profile.json`，返回 nullable

---

## 2. Plan B：找回品质（F5/F6/F7/F9/F10）

### B1. 主题（F9）

**新文件：** `lib/theme.dart`

来源：磁盘上 `distributions/android/flutter_app/mobile/lib/main.dart` 第 7-95 行（C 类常量 + buildTheme()）。直接搬过来，独立成 `theme.dart`。

- `class C` 暴露：`gold = 0xFFE8A050`、`rose = 0xFFD06585`、`bg = 0xFF09090F`、`surface`、`border` 等
- `buildTheme()` 返回 `ThemeData`，暗底 + 渐变 accent + blur 边框

**修改 `lib/main.dart`：** `MaterialApp(theme: buildTheme(), ...)`

**各 screen：** 把现有用到的 `Theme.of(context).colorScheme.primary` / 默认 Material 色，替换成 `C.gold` / `C.rose`。允许保留必要 Material 组件，但视觉主调要切换。

**字体：** `pubspec.yaml` 加 `google_fonts: ^6.2.1`，AppBar 标题改用 serif（如 `GoogleFonts.notoSerifSc`）展示「灵」字 logo 风格。如取字体网络受限，可用本地 `fontFamily: 'serif'` 兜底（不要因字体加载失败而崩）。

### B2. Shell + 底部 3 标签（F10）

**修改：** `lib/main.dart`

- 拷 `mobile/lib/main.dart` 里 `Shell` + `_BottomNav` 类（自定义渐变指示条 + badge）
- 标签：**档案 / 历史 / 设置**（主页内容融入「档案」标签的顶部，启用键盘按钮和当前对象卡片放在档案 tab）
- `MaterialApp.home: Shell()`

### B3. 历史页（F5）

**新文件：** `lib/screens/history_screen.dart`

- 数据源：所有 `profiles/<id>/messages.jsonl`
- UI：
  - 按 profile 分组（每组一张大卡，显示头像/首字 + display_name + 最近 1 条 + 时间）
  - 时间倒序
  - 点开 → 详情页（也可以 inline 展开）显示完整对话流（气泡左右分布：from=them 左，from=me 右）
- 详情页里每条 `from: me` 的消息加 👍/👎/⭐ 三按钮（连接 B4）

新建 `lib/storage/feedback_store.dart`：
- `Future<void> append(String profileId, { required int messageTs, required String score })`
- 写到 `profiles/<id>/feedback.jsonl`

### B4. 打分（F6）

见 B3 详情页 + `feedback_store.dart`。

按下按钮 → 调 `FeedbackStore.append` → 给 `SnackBar` 「已记录」。

不做学习权重，纯记录，未来分析用。

### B5. 重命名（F7）

见 A6 PopupMenuButton「重命名」项：
- AlertDialog with TextField 预填当前名字
- 确认 → `ProfileStore.renameProfile(id, newName)`
- `SnackBar` 提示

### B6. 档案卡 dossier 摘要 + icebreaker chips（F13 顺手做）

**修改：** `lib/screens/profiles_screen.dart` 的档案卡

- ListTile 改成自定义 Card，显示：
  - 第一行：display_name + 关系阶段 chip + last_active_at（相对时间）
  - 第二行（如有）：comm_style 一句话摘要（最多 2 行）
  - 第三行（如 icebreakers 非空）：3 个 icebreaker chip 横向 Wrap，超出可滚

参考：`git show 6217ee5:distributions/android/flutter_app/lib/screens/profiles_screen.dart` `_ProfileTile` 第 290-322 行。

---

## 3. 测试与构建

### 3.1 单测

确保 `flutter test` 全绿。新增覆盖：
- `test/profile_store_test.dart`：旧 meta.json 兼容 + updateDossier + updateIcebreakers + renameProfile
- `test/feedback_store_test.dart`：append + 读
- `test/llm_client_test.dart`：双 envelope 解析 + JSON 代码块剥离（用 mock http，不真调网络）

### 3.2 编译

```bash
cd distributions/android/flutter_app
flutter pub get
flutter test                       # 必须全绿
flutter build apk --debug          # 必须成功
```

如 Kotlin 端有改动：
```bash
cd distributions/android/flutter_app/android
./gradlew :app:assembleDebug       # 必须成功
```

### 3.3 不做的

- 真机推送 / IME 启用 / 真机验收 —— 留给用户。

---

## 4. 提交

实现 + 测试通过后：
```bash
cd /Users/qichenxie/Desktop/social
git add -A distributions/android/flutter_app/lib distributions/android/flutter_app/android distributions/android/flutter_app/test distributions/android/flutter_app/pubspec.yaml docs/handoff
git commit -m "feat(android): restore P0/P1 features (Plan A+B)

- Plan A: structured dossier model, multi-image profile creation,
  self-profile, supplement screenshots, Kotlin prompt upgrade
- Plan B: Apple-style dark theme, bottom-nav shell, history screen,
  feedback scoring, rename, dossier summary on profile cards

Co-Authored-By: Codex <noreply@openai.com>"
```

不要 push，不要 amend 之前的 commit。

---

## 5. 复盘 + 交接文档（必须写）

**新文件：** `docs/handoff/2026-04-25-android-feature-restoration-recap.md`

内容必须包含：

1. **执行摘要**（3-5 句）：做了什么、跳过了什么、当前 git 状态
2. **逐项对照表**：F1-F10 + F13 每个功能 → 对应文件 → 完成度（完成 / 部分 / 跳过 + 原因）
3. **关键设计决策**（每条 1-2 句即可）：
   - 数据模型如何兼容旧 meta.json
   - LLM 多模态 prompt 的拼装方式
   - self-profile 入口为何不做首启强制
   - 主题如何从 mobile/lib/main.dart 抽出
4. **测试结果**：`flutter test` 输出 + `flutter build apk --debug` 结果（关键日志贴最后 10 行即可）
5. **真机验收清单**（照搬 handoff §7，加序号方便用户勾）
6. **后续工作（V0.3 候选）**：
   - F11/F12/F14/F15（P2 列表里没做的）
   - 截图分享流（Share Extension）
   - 24h 截图清理 + 60 天 compact
7. **风险与已知问题**：
   - 哪些功能没真机验证
   - LLM 返回 JSON 不规范时的兜底策略
   - 老用户首次升级的兼容性

写完这份文档后再做 `git add` 和 commit（包含到上面那次 commit 里）。

---

## 6. 收尾（自动触发审查）

完成上述全部步骤后执行：

```bash
PLAN_PATH="$(pwd)/docs/superpowers/plans/2026-04-25-android-feature-restoration.md"
claude -p "$(sed "s|PLAN_PATH_PLACEHOLDER|${PLAN_PATH}|g" /Users/qichenxie/Desktop/商业分析/xhs-insight-studio/.claude/prompts/review-trigger.md)"
```
