# Android 键盘版 → 旧版功能补齐 · Handoff 文档

> **写给：** 在新窗口里接手"补齐丢失功能"工作的 Claude/工程师
> **当前日期：** 2026-04-25
> **当前分支：** `2026404`
> **当前 HEAD：** `c503893b`（"feat(android): implement MVP keyboard app per plan"）

---

## 0. 一分钟背景

产品做了一次重大 pivot：从**"通知监听 + 后端轮询 + 审批工作台"**（旧版）改成**"输入法键盘作为主输出口 + App 退化为档案管家"**（V0 键盘版）。Pivot 期间砍代码砍多了——除了 pivot 该砍的（监听服务、审批管线、Python 后端），**还误伤了一批和 pivot 无关的核心档案功能**（self-profile、截图自动建档、结构化 dossier、Apple 主题 UI 等）。

本文档目的：让接手者**不用再读一遍历史**就能开工补齐。

---

## 1. 当前 V0（键盘版）做了什么

### 已实现的功能

| 功能 | 位置 | 备注 |
|---|---|---|
| 本地档案 CRUD（手填名字 + 关系阶段） | `distributions/android/flutter_app/lib/storage/profile_store.dart` | 11 单测全过 |
| 本地消息日志 `messages.jsonl` | `lib/storage/message_store.dart` | append-only |
| 当前对象 + 最近 3 切换 | `lib/storage/shared_state.dart` | 文件存于 `social_shared/` |
| 设置（LLM URL/key/model） | `lib/storage/settings_store.dart` | 写到 `social_shared/settings.json`，Kotlin 直接读 |
| 主页（当前对象 + 启用键盘按钮） | `lib/screens/home_screen.dart` | Material 3 默认主题 |
| 档案列表 + 选择 + 长按删 | `lib/screens/profiles_screen.dart` | |
| 档案编辑（名字 + 阶段） | `lib/screens/profile_edit_screen.dart` | |
| 设置页 | `lib/screens/settings_screen.dart` | |
| 键盘 IME | `android/app/src/main/kotlin/com/example/social_assistant/ime/` 7 个文件 | 见下 |
| MethodChannel 跳系统键盘设置 | `android/app/src/main/kotlin/com/example/social_assistant/MainActivity.kt` | |
| 应用图标 | `android/app/src/main/res/mipmap-{mdpi,hdpi,xhdpi,xxhdpi,xxxhdpi}/ic_launcher.png` | 用户提供的蓝紫渐变机器人 logo |

### Kotlin IME 七大文件

```
android/app/src/main/kotlin/com/example/social_assistant/ime/
├── SocialImeService.kt    # InputMethodService 入口 + 流程编排
├── KeyboardView.kt        # UI（顶栏 + 3 候选卡 + 工具栏）
├── LocalStore.kt          # 读 social_shared/ 下的 profile/message/settings
├── ClipboardDetector.kt   # 剪贴板 hash + 5 分钟节流
├── PromptBuilder.kt       # 组装 system + history + 当前上下文
├── LlmClient.kt           # OkHttp + 解析 LLM JSON 返回 3 候选
└── CandidateModel.kt      # 数据类（Candidate / LlmResult）
```

### 键盘工作流（已跑通）

1. 用户在外部 app 复制对方消息
2. 切到我们键盘
3. `ClipboardDetector` 检测新内容（hash 去重 + 5 分钟节流）
4. `PromptBuilder` 拼好 messages（system + dossier + 历史 + 当前上下文）
5. `LlmClient` 调远程 LLM API
6. 解析返回 → 显示 3 张策略卡
7. 用户点卡片 → `InputConnection.commitText` 插入宿主 app 输入框（**不自动发送**）
8. "换一批" / "帮润色 + 自定义意图" 也已实现

### 数据存储位置

**所有跨进程共享数据**统一在：
```
<App private files dir>/social_shared/
├── current_profile_id        # 文本：当前对象 id
├── recent_profile_ids         # JSON 数组：最近 3 个 id
├── settings.json              # { llm_url, llm_key, llm_model }
└── profiles/
    └── <id>/
        ├── meta.json          # { id, display_name, relationship_stage, tags, created_at, last_active_at }
        ├── dossier.md         # 当前是 free-form 文本，旧版是结构化（这是丢失功能 #3）
        └── messages.jsonl     # { ts, from: them|me, text, source, screenshot_ref? }
```

Flutter 通过 `path_provider.getApplicationDocumentsDirectory() + "/social_shared"` 访问。
Kotlin 通过 `context.filesDir.resolve("social_shared")` 访问。**同一个 applicationId 下的同一目录**。

### Manifest / Gradle 关键

- `android/app/src/main/AndroidManifest.xml` 已注册 IME service `.ime.SocialImeService`，meta-data 指向 `@xml/method`
- `android/app/src/main/res/xml/method.xml` 是 IME 元数据（zh_CN locale）
- `android/app/build.gradle.kts` 已加 `okhttp:4.12.0` 和 `androidx.preference:preference-ktx:1.2.1`
- `applicationId = "com.example.social_assistant"`

### 已知 V0 跑通过的真机情况

- 设备：Redmi 24117RK2CC（小米 MIUI）
- ADB 设备 ID：`570bbaff`
- IME 已注册（`adb shell ime list -a` 能查到）
- IME 已启用（用 `adb shell ime enable com.example.social_assistant/.ime.SocialImeService` 启用，因为 MIUI 默认隐藏第三方 IME）

### 构建/安装命令

```bash
cd /Users/qichenxie/Desktop/social/distributions/android/flutter_app

# 构建
flutter pub get
flutter test            # 应该 11/11 通过
flutter build apk --debug

# 安装到 Redmi（绕过 MIUI 用户确认弹窗）
~/Library/Android/sdk/platform-tools/adb -s 570bbaff push \
  build/app/outputs/flutter-apk/app-debug.apk /data/local/tmp/sa.apk
~/Library/Android/sdk/platform-tools/adb -s 570bbaff shell pm install -r /data/local/tmp/sa.apk

# 启用 IME（MIUI 默认隐藏第三方 IME，必须手动启用一次）
~/Library/Android/sdk/platform-tools/adb -s 570bbaff shell \
  ime enable com.example.social_assistant/.ime.SocialImeService

# 启动主 App
~/Library/Android/sdk/platform-tools/adb -s 570bbaff shell \
  am start -n com.example.social_assistant/.MainActivity
```

### V0 没做的（设计意图主动延后）

- **截图分享流（Share Extension）** — 计划里的 Plan 2，没动
- **iOS 全部** — 计划里的 Plan 3
- **24h 截图清理 + 60 天 compact** — 计划里的 Plan 4
- 后端性能优化（流式、Edge runtime、并行 3 prompt）

---

## 2. 丢失功能完整清单（按价值分级）

### 🔴 P0 — 核心价值丢失，必须补回

#### F1. 用户本人画像（self-profile）

**功能：** 用户上传自己的微信/微博/小红书截图 + 简介，AI 提炼出"你是什么样的人"作为生成约束。

| 项 | 详情 |
|---|---|
| 价值 | ⭐⭐⭐⭐⭐ 决定 AI 生成的回复"像不像你说的话"。没有它，3 条候选可能完全脱离你的语气和身份 |
| 旧代码位置 | **Web 版有，Android 旧版没有移植。**<br>Web 端：`src/social_assistant/ui/approvals.html`（搜 `selfProfileModal` / `self-profile-banner` / `selfProfileSourceText`）<br>后端：`src/social_assistant/api/server.py`（处理上传） |
| 可复用程度 | **30%。** Web 的 HTML/JS 不能直接搬到 Flutter；交互流程和 prompt 设计可以参考 |
| 推荐路径 | 在 Flutter 里新建 `screens/self_profile_screen.dart` 作为首启 onboarding 必经；调 `love-train /api/chat` 多模态接口让 LLM 直接看图 + 文字输出结构化 self-profile JSON；存到 `social_shared/self_profile.json` |

#### F2. 多张截图上传 → AI 自动建 dossier

**功能：** image_picker 选 N 张聊天截图，后端 OCR + 结构化提炼 + 生成 3 条破冰话术。

| 项 | 详情 |
|---|---|
| 价值 | ⭐⭐⭐⭐⭐ 核心差异化。没这个用户得自己手写 dossier，95% 的人不会写 |
| 旧 Flutter UI | `distributions/android/flutter_app/mobile/lib/main.dart`（4305 行版） + 旧 `distributions/android/flutter_app/lib/screens/profiles_screen.dart` 在 git commit `6217ee5`（搜 `_AddProfileSheet` / `_pickImages` / `_uploadMoreImages`）<br>取旧版方法：`git show 6217ee5:distributions/android/flutter_app/lib/screens/profiles_screen.dart` |
| 旧 API client | `git show 6217ee5:distributions/android/flutter_app/lib/api/client.dart`（已删）→ 找 `uploadDossierImage` / `saveDossierText`<br>注意：旧版还有更完整的 `mobile/lib/api/api_client.dart`（340 行，仍在磁盘）<br>路径：`distributions/android/flutter_app/mobile/lib/api/api_client.dart` |
| 后端 endpoint（旧） | `src/social_assistant/api/server.py` 的 `POST /profiles/dossier/image` 等 |
| Skill 规范 | `docs/skills/profile_analysis_skill/skill.md`（输入/输出 schema 完整） |
| 可复用程度 | **UI: 75%**（沿用 `image_picker` 包 + `_AddProfileSheet` 弹窗结构，重写 onSubmit 只调 love-train 不调旧 Python）。**API client: 0%**（旧的 client 调 127.0.0.1:8010，新的要直接调 love-train `/api/chat` 多模态）。**Prompt: 95%**（profile_analysis_skill 的 task_instruction 几乎可以直接当 system prompt） |
| 关键技术点 | love-train `/api/chat` 已支持 OpenAI 风格的多模态 messages（`{type:"image_url", image_url:{url: "data:image/..."}}`）。Flutter 端可以本地把图转 base64 data URL 发上去，无需自建 OCR |

#### F3. 结构化 dossier + 3 条破冰话术持久化

**功能：** dossier 不是 free-form markdown，而是 5 个结构化字段：`personality_tags / interest_tags / comm_style / risk_notes / suggested_strategy`，外加 `icebreakers: [{draft, reason, style}, ×3]`。

| 项 | 详情 |
|---|---|
| 价值 | ⭐⭐⭐⭐ 让键盘的 prompt 能精准注入；旧版 7 个 skill 文档全是基于这套结构设计的。当前 V0 的 PromptBuilder 把 dossier 当一坨文本塞进去，浪费了 RAG 知识库的设计 |
| 旧 Profile 模型 | `git show 6217ee5:distributions/android/flutter_app/lib/models/profile.dart` — 有 `dossierText` 和 `icebreakers: List<String>` 字段 |
| 旧 UI 展示 | 旧 profiles_screen.dart 第 304-322 行（破冰话术 Wrap chips） |
| Skill 规范 | `docs/skills/profile_analysis_skill/skill.md` 和 `docs/skills/icebreaker_3x_skill/skill.md`（输入/输出 JSON schema 完整可用） |
| 可复用程度 | **数据模型 90%**（新 `lib/models/profile.dart` 升级加 5 字段 + icebreakers 数组即可）。**Skill 规范 95%**（直接当 prompt 模板用）。**UI 展示 80%**（chip Wrap 那段几乎可以照抄） |
| 关键技术点 | 升级 `lib/storage/profile_store.dart` 序列化兼容（旧档案 meta.json 没有新字段，加默认值兜底）；同时升级 Kotlin 的 `LocalStore.profileMeta()` 和 `PromptBuilder.build()` 让键盘端用上结构化字段 |

#### F4. 补充截图增量更新 dossier

**功能：** 长按档案卡 → 补充截图 → AI 把新内容合并到 dossier。

| 项 | 详情 |
|---|---|
| 价值 | ⭐⭐⭐⭐ 关系演进的核心入口。没这个 dossier 永远停留在建档时刻 |
| 旧代码 | `git show 6217ee5:distributions/android/flutter_app/lib/screens/profiles_screen.dart` 搜 `_uploadMoreImages` |
| 可复用程度 | **UI: 80%**（PopupMenuButton "补充截图" 项 + image_picker 多选可照搬）。**LLM 合并逻辑: 30%**（旧版后端做 RAG-style 合并，新版要走 prompt：把当前 dossier + 新截图给 LLM，要它产出新版 dossier） |

---

### 🟠 P1 — 重要功能，应该补

#### F5. 历史记录页

| 项 | 详情 |
|---|---|
| 价值 | ⭐⭐⭐ 用户要回看"上次和小 A 聊到哪了" |
| 数据 | 已经在 `messages.jsonl` 里 |
| 旧 UI 参考 | `mobile/lib/main.dart` 4305 行版里有完整历史 tab（旧版整个 tab 在 main.dart 里，没拆出去）|
| 可复用程度 | **数据层 100%**（已存）。**UI 40%**（旧版用后端 `/history` 端点的 schema，新版要改读本地 jsonl） |
| 推荐路径 | 新建 `lib/screens/history_screen.dart`，按 profile 分组，时间倒序，点开看完整对话流（从 messages.jsonl 渲染） |

#### F6. 用户手动打分（👍/👎/⭐） + 效果记录

| 项 | 详情 |
|---|---|
| 价值 | ⭐⭐⭐ 反馈闭环。即使不做学习权重，光记录也是宝贵语料 |
| 旧代码 | API client `submitFeedback`；后端 `POST /feedback/{turnId}` |
| 可复用程度 | **数据模型: 50%**（要在 messages.jsonl 里加 `user_score` 字段或单独建 `feedback.jsonl`）。**UI: 重新设计**（要决定打分入口在哪——历史详情页？键盘候选卡上长按？） |
| 推荐路径 | 历史详情页里每条 `from: me` 的消息加 👍/👎/⭐ 三按钮；写到 `profiles/<id>/feedback.jsonl` |

#### F7. 重命名档案

| 项 | 详情 |
|---|---|
| 价值 | ⭐⭐⭐ 高频需求 |
| 旧代码 | `git show 6217ee5:distributions/android/flutter_app/lib/screens/profiles_screen.dart` 搜 `_renameProfile` |
| 可复用程度 | **UI: 90%**（PopupMenuButton + AlertDialog with TextField 直接照搬）。**逻辑: 80%**（接到 `ProfileStore.update`，但要小心 id 不变，只改 display_name；如果要改 id 需要把 profiles/<old_id>/ 目录改名） |

#### F8. 粘贴文字建档

| 项 | 详情 |
|---|---|
| 价值 | ⭐⭐⭐ 截图不方便时的 fallback |
| 旧代码 | `_AddProfileSheet` 里有 `_textCtrl` 输入框（旧 profiles_screen.dart 第 332-340 行附近） |
| 可复用程度 | **UI: 80%**。**逻辑: 40%**（旧版调 `saveDossierText` 后端端点，新版要改成调 love-train `/api/chat` 让 LLM 把文本提炼成结构化 dossier） |

#### F9. Apple 风格暗色主题

**功能：** 金色 #E8A050 + 玫瑰红 #D06585 渐变、暗底（bg=#09090F）、blur 边框、PulseDot 脉冲动画。

| 项 | 详情 |
|---|---|
| 价值 | ⭐⭐⭐ 视觉品质差距巨大。当前 V0 看着像 Material demo |
| 旧代码 | 1. `git show 6217ee5:distributions/android/flutter_app/lib/theme.dart`（已删 ~70 行）<br>2. `distributions/android/flutter_app/mobile/lib/main.dart` 第 7-95 行（C 类的颜色 + buildTheme()）<br>3. PulseDot：`mobile/lib/main.dart` 搜 `_PulseDot` |
| 可复用程度 | **95%**。把旧 theme.dart + buildTheme() 直接拷到 `lib/theme.dart`，在 `main.dart` 里 `theme: buildTheme()` 即可。各 screen 把 `Theme.of(context).colorScheme.primary` 改成 `C.gold` 等常量 |
| 备选包 | 旧版用 `google_fonts: ^6.2.1`（serif 字体 "灵" 字 logo），可保留可去掉 |

#### F10. 底部 3 标签导航

| 项 | 详情 |
|---|---|
| 价值 | ⭐⭐ 信息架构 |
| 旧代码 | `mobile/lib/main.dart` `Shell` 类 + `_BottomNav` 类（自定义渐变指示条 + badge 实现，比 BottomNavigationBar 好看） |
| 可复用程度 | **90%**（直接拷 Shell 和 _BottomNav；标签从"对话/档案/设置"改成"档案/历史/设置"，因为审批工作台没了） |

---

### 🟡 P2 — 次要功能，可选

| # | 功能 | 旧代码位置 | 复用度 | 价值 |
|---|---|---|---|---|
| F11 | 待审批 badge | `mobile/lib/main.dart` `_BottomNav` 的 badge 参数 | 80%（要改语义） | ⭐⭐ |
| F12 | 今日统计卡（AI 草稿 / 已使用回复 / 监控） | `mobile/lib/main.dart` 第 269-280 行 `_StatCard` | 70%（统计源换成本地） | ⭐⭐ |
| F13 | 档案卡 dossier 摘要 + icebreaker chips | 旧 `profiles_screen.dart` 第 290-322 行 `_ProfileTile` | 85%（拼到新 ProfilesScreen 的 ListTile 里） | ⭐⭐⭐ |
| F14 | 档案更新时间显示 | 旧 `profiles_screen.dart` `_formatDate` | 95%（数据里有 `last_active_at`） | ⭐⭐ |
| F15 | Pull-to-refresh | `RefreshIndicator` 包裹 ListView | trivial | ⭐ |

---

### ⚫ P3 — 旧版有但 pivot 后不该回来

明确**不要补**（避免接手者误补）：

| 旧功能 | 旧代码位置 | 为什么不补 |
|---|---|---|
| 通知监听服务 + 自动截屏 | `android/app/src/main/kotlin/.../NotificationService.kt` | pivot 后键盘是主流程 |
| Watch 轮询 + 模式 A 自动填入 | `mobile/lib/main.dart` 搜 `_toggleWatch` | 同上 |
| 审批工作台 + 待审批列表 | `mobile/lib/main.dart` 搜 `_ConvItem` `_AiPanel` | 键盘直接出候选 |
| ADB Keyboard 集成 | `src/social_assistant/adapters/...` | 键盘自己就是输入法 |
| 30 分钟自动情绪评估 | `src/social_assistant/core/effect_tracker.py` | 复杂度 vs 价值不划算 |
| 策略路由权重学习 | `src/social_assistant/core/strategy.py` | 用户量小时收益不明显 |
| RAG / DuckDB | `src/social_assistant/rag/` `storage/duckdb_store.py` | love-train 替代 |
| Python 后端 (/api_8010) | `src/social_assistant/api/server.py` | love-train 替代 |
| Server URL 设置项 | 旧 `settings_screen.dart` | 同上，settings 里只留 LLM URL/key/model |

---

## 3. 后端 / API 参考

### 当前 V0 调用的 endpoint

唯一一个：**`POST /api/chat`** at `https://love-train.vercel.app/api/chat`（默认值，可在设置页改）

请求体：OpenAI 兼容
```json
{
  "model": "claude-haiku-4-5-20251001",
  "messages": [
    { "role": "system", "content": "..." },
    { "role": "user", "content": "..." }
    // 或多模态：
    // { "role": "user", "content": [
    //   {"type":"text","text":"..."},
    //   {"type":"image_url","image_url":{"url":"data:image/jpeg;base64,..."}}
    // ]}
  ]
}
```

返回兼容两种 envelope（看 `LlmClient.parseCards`）：
- `{ "content": "..." }`
- `{ "choices": [{"message":{"content":"..."}}] }`

content 内是 LLM 输出的 JSON 字符串，约定形如：
```json
{ "cards": [
  {"strategy":"顺接","text":"..."},
  {"strategy":"反问","text":"..."},
  {"strategy":"幽默","text":"..."}
]}
```

love-train repo：`https://github.com/hotcoffeeshake/love-train`（Next.js + Vercel + Postgres + Redis；已有 auth/usage 限额；MAX_USES=10/day per guest）

### 补 F1/F2/F4 时新增的调用模式

让 LLM 同时返回多个结构化字段：

```json
// system prompt 让它返回：
{
  "transcript": [{ "from": "them", "text": "..." }],         // 用于 messages.jsonl
  "dossier": {                                                 // 用于 profile meta
    "personality_tags": ["..."],
    "interest_tags": ["..."],
    "comm_style": "...",
    "risk_notes": "...",
    "suggested_strategy": "reflective_probe"
  },
  "icebreakers": [
    {"draft":"...","reason":"...","style":"细节好奇型"},
    ...
  ]
}
```

可以一次调用同时拿到 transcript（写 messages.jsonl）+ dossier（更新 meta.json）+ icebreakers（存到 profile）。

---

## 4. 设计 / 计划文档参考

| 文档 | 路径 | 用途 |
|---|---|---|
| 旧版 PRD | `docs/PRD.md` | 产品定位（V0 时代）、目标用户、流程 |
| 旧版架构 | `docs/ARCHITECTURE.md` | Web + Python 后端架构 |
| 旧版 Android MVP 设计 | `docs/superpowers/specs/2026-04-01-android-mvp-design.md` | 通知监听版的 Android 设计 |
| **键盘 pivot 设计** | `docs/superpowers/specs/2026-04-25-keyboard-product-pivot-design.md` | 当前 V0 的产品定位 + 架构 |
| **键盘版实施计划** | `docs/superpowers/plans/2026-04-25-android-mvp-keyboard.md` | 26 个任务的细节，已 100% 实现 |
| Skill 规范 7 个 | `docs/skills/{profile_analysis,icebreaker_3x,strategy_planner,reply_generator,rewrite_after_reject,emotion_intent,safety_filter}_skill/skill.md` | **重要**：补 F1/F2/F3 时的 prompt 蓝本 |

---

## 5. 推荐补齐路径

按价值/工作量优化的顺序：

### Plan A — 找回护城河（含 F1/F2/F3/F4）

1. 升级数据模型：`lib/models/profile.dart` 加结构化字段（personality_tags / interest_tags / comm_style / risk_notes / suggested_strategy / icebreakers）
2. 升级 `lib/storage/profile_store.dart` 兼容旧 meta.json 读取
3. 新建 `lib/api/llm_client.dart`（Dart 端的 love-train 调用器，专门处理多模态 + 结构化 JSON 解析）
4. 新建 `lib/screens/self_profile_screen.dart`（首启 onboarding，**F1**）
5. 新建 `lib/screens/profile_create_screen.dart`（多截图 + 文字建档，**F2 + F8**）
6. 升级 `lib/screens/profile_edit_screen.dart` 加"补充截图"动作（**F4**）
7. 升级 Kotlin `PromptBuilder.kt` 利用结构化 dossier
8. 升级 Kotlin `LocalStore.profileMeta()` 解析新字段

**预估：** 1-1.5 天。

### Plan B — 找回品质（F5/F6/F7/F9/F10）

1. 复刻 `lib/theme.dart`（C 类 + buildTheme）（**F9**）
2. 改 `main.dart` 使用 buildTheme + 加 Shell + _BottomNav 3 标签（**F10**）
3. 新建 `lib/screens/history_screen.dart`（**F5**）
4. 加打分 UI + `feedback.jsonl` 存储（**F6**）
5. profiles_screen 加重命名 + 长按菜单（**F7**）

**预估：** 1 天。

### Plan C — 体验细节（F11-F15）

按需做，不阻塞主功能。

---

## 6. 切忌

- **不要补 P3 那一栏**（通知监听、Watch 轮询、审批工作台等）。pivot 已经主动放弃这些。
- **不要恢复 Python 后端**（`src/social_assistant/api/server.py` 等）。后端用 love-train 即可。
- **不要拆 `applicationId`**（保持 `com.example.social_assistant`）。Kotlin IME 和 Flutter App 必须同 ID 才能共享 `social_shared/` 目录。
- **不要改 V0 的存储路径**（`<files>/social_shared/`）。Kotlin 端硬编码读这个目录，改路径会断键盘。
- **加新字段时必须兼容旧 meta.json**（用户已经在真机上建过档案）。

---

## 7. 真机测试 checklist（Plan A 完成后跑一遍）

**装新版 + 启用键盘**：

```bash
cd /Users/qichenxie/Desktop/social/distributions/android/flutter_app
flutter build apk --debug
~/Library/Android/sdk/platform-tools/adb -s 570bbaff push \
  build/app/outputs/flutter-apk/app-debug.apk /data/local/tmp/sa.apk
~/Library/Android/sdk/platform-tools/adb -s 570bbaff shell pm install -r /data/local/tmp/sa.apk
~/Library/Android/sdk/platform-tools/adb -s 570bbaff shell ime enable com.example.social_assistant/.ime.SocialImeService
```

**Plan A 验收**：
1. [ ] 首启进 self-profile 页，传 1-2 张自己的微信截图，AI 输出 self-profile JSON 并保存
2. [ ] 进档案列表 → + → 多截图建档，AI 输出结构化 dossier + 3 破冰话术
3. [ ] 档案卡上能看到 dossier 摘要 + 3 个 icebreaker chips
4. [ ] 长按档案 → 补充截图 → dossier 更新（meta.json 字段变化）
5. [ ] 切到键盘 → 复制对方消息 → 候选回复明显比 V0 更"像我说的话"（self-profile 注入起作用）

---

## 8. 起手命令

接手者打开新窗口后第一件事：

```bash
cd /Users/qichenxie/Desktop/social
git status                              # 应在 2026404 分支，HEAD c503893b
git log --oneline -10
flutter --version                       # 应该 3.3.0+
~/Library/Android/sdk/platform-tools/adb devices
```

读这一份 + 读 `docs/superpowers/specs/2026-04-25-keyboard-product-pivot-design.md`（10 分钟看完），就能开干。
