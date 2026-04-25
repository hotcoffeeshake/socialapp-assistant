# Social Assistant

> 一款本地优先的 Android 输入法（IME），帮你在社交场景生成"像你说的话"的回复候选；档案管理、聊天复盘、互动指引在 App 内完成。

---

## 产品形态

### 核心价值

**键盘**作为主要交互界面：
- 复制对方一句话 → 切到本键盘 → 出 3 条 AI 候选回复（**推拉 / 真诚延展 / 模糊邀约** 三策略，按 Humanizer 约束去 AI 化）
- 点候选 → 直接插入宿主 App 输入框（不自动发送）
- 「换一批」/「帮润色」二次生成
- 没聊过的新对象 + 没剪贴板新内容时 → 自动展示建档时生成的 3 条破冰话术（**细节好奇型 / 幽默调侃型 / 共鸣陈述型**）

**App** 作为档案管家：
- 多截图 AI 建档：传聊天截图/对方主页 → 自动结构化档案（personality / interest / comm_style / risk_notes / suggested_strategy）+ 3 破冰话术 + 互动指引 + 自动复盘（transcript ≥ 6 条时）
- 我的画像（self-profile）：传你自己的微信/微博/小红书截图 + 简介 → AI 提炼语言风格作为生成约束
- 历史页：按对象分组查看完整对话流，每段聊天一键复盘
- 互动指引：每张档案卡显示"如何与她互动"的具体行为建议
- 关系阶段：5 档（刚认识 / 暧昧期 / 在一起 / 老朋友 / 其他），不同阶段触发不同语气基调

### 数据存储

**全本地、无后端**：
```
<App private files>/app_flutter/social_shared/
├── current_profile_id        # 当前对象 id
├── recent_profile_ids         # JSON 数组
├── settings.json              # { llm_url, llm_key, llm_model }
├── self_profile.json          # 用户自己的画像
└── profiles/<id>/
    ├── meta.json              # 结构化档案
    ├── messages.jsonl         # 消息 append-only
    └── feedback.jsonl         # 用户打分（👍/👎/⭐）
```

LLM 调用从键盘和 App 直接发到 OpenAI 兼容端点（默认 Xenodia）。

### Prompt 体系

源自 `config/llm_runtime.json` 的 4 段产品级 prompt：
- **globalPrompt**：「AI 恋爱战术中控台」人设 + Humanizer 去 AI 化约束（拒绝书面语 / 碎片化 / 情绪先行 / 推拉态度）
- **moduleProfilePrompt**：主页侧写与破冰（视觉冷读 → 人格推写 → 3 风格破冰）
- **moduleReplyPrompt**：回复生成（局势评估 → 推拉/真诚延展/模糊邀约 3 策略）
- **moduleReviewPrompt**：深度复盘（权力动态 → 失误诊断 → 修正方案）

### 当前 LLM 调用矩阵

| 场景 | 入口 | system prompt 拼装 |
|---|---|---|
| 提炼我的画像 | App 设置 → 编辑我的画像 | global + 自定义本人画像任务 |
| AI 建档 | App 档案 + 多截图 | global + moduleProfile + 3 风格破冰 + 长 transcript 自动 review |
| 补充截图 | 档案卡 ⋯ → 补充截图 | global + moduleProfile + 增量合并指令 |
| 聊天复盘 | 历史页详情 → 📖 复盘这段 | global + moduleReview |
| 键盘 3 候选 | 复制对方文字 → 切键盘 | global + moduleReply + 关系阶段语气基调 + self/dossier 注入 |
| 键盘润色 | 键盘工具栏「帮润色」 | global + 润色任务 + 不做的事 |

---

## 状态：MVP（V0.2）

- ✅ Android 键盘 + App（本地档案 + LLM 调用）
- ✅ Xenodia (GPT-5.4) 接入跑通
- ⏳ iOS：未启动
- ⏳ 截图分享流（Share Extension）：暂缓
- ⏳ 24h 截图清理 + 60 天 history compaction：暂缓

---

## TODO（按优先级）

### 🔴 P0 — 决策待定

- [ ] **战术库 + 案例库内嵌 vs RAG 检索**：现在 prompt 是"抽象指令"（推拉/真诚/邀约），缺具体战术菜单（17 战术 + 6 案例参考 love-train-reply skill）。两条路：
  - **A. 内嵌**：把战术表+案例直接进 prompts.dart/Prompts.kt，每次调用走完整 prompt（约 +2-3K token）
  - **B. RAG**：bundle 知识库 JSON，关键字检索 top-3 chunk 注入 user prompt（轻量 RAG，不用 embedding）
  - 决策依据：观察一周键盘候选实际质量 → 看是知识不够还是 prompt 不够明确

### 🟠 P1 — 已立项未做

- [ ] **关系诊断模块**（[详细 TODO](docs/todo/2026-04-26-relationship-diagnosis-todo.md)）：用户带具体困惑（"她回得变冷了，是没兴趣还是测试我？"）+ 聊天上下文 → AI 给当下决策建议（推进/观望/撤退）。需要新 screen + 新 module prompt。
- [ ] **知识库 ingest**：`config/knowledge/manifest.json` 一直为空。需要决定走 A 路线（内嵌）还是 B 路线（RAG）。

### 🟡 P2 — 体验改进

- [ ] **截图直接进键盘**：键盘加 📷 按钮 → 选最近一张截图 → vision API 解析对方最新一句 + 情绪温度 → 再生成候选（替代手动复制粘贴）
- [ ] **关系阶段感知**：`relationshipStage` 已注入语气基调，但还没做"暧昧期 vs 在一起" 的差异化案例
- [ ] **打分闭环**：现在打分写 `feedback.jsonl` 但不进 prompt。可以把高赞回复模式作为风格指引注入 prompt
- [ ] **iOS 版**：Share Extension 截图流（旧版设计已有）

### 🟢 P3 — 长期

- [ ] **多模型 fallback**：当前单 LLM endpoint，可加备份 endpoint
- [ ] **导出/迁移**：用户换设备时档案数据备份
- [ ] **数据保留策略**：24h 截图清理 + 60 天对话 compact

---

## 不会做（pivot 主动放弃）

| 旧功能 | 砍掉原因 |
|---|---|
| 通知监听 + 自动截屏 | 键盘是主流程，不需要后台监听 |
| Watch 轮询 + 模式 A 自动填入 | 同上 |
| 审批工作台 + 待审批列表 | 键盘直接出候选 |
| ADB Keyboard 集成 | 键盘自己就是输入法 |
| 30 分钟自动情绪评估 | 复杂度 vs 价值不划算 |
| 策略路由权重学习 | 用户量小时收益不明显 |
| RAG / DuckDB（旧 Python 实现） | 后端整体砍掉，未来用 Android 端轻量方案 |
| Python 后端 (api_8010) | 直接调云端 LLM，无中间层 |

---

## 构建 / 安装

```bash
cd distributions/android/flutter_app
flutter pub get
flutter build apk --debug

# 推到设备
ADB=~/Library/Android/sdk/platform-tools/adb
$ADB push build/app/outputs/flutter-apk/app-debug.apk /data/local/tmp/sa.apk
$ADB shell pm install -r /data/local/tmp/sa.apk

# 启用 IME（MIUI 默认隐藏第三方 IME，必须 adb 启用一次）
$ADB shell ime enable com.example.social_assistant/.ime.SocialImeService
$ADB shell ime set com.example.social_assistant/.ime.SocialImeService

# 启动 App
$ADB shell am start -n com.example.social_assistant/.MainActivity
```

详见 [distributions/android/flutter_app/README.md](distributions/android/flutter_app/README.md)。

---

## 配置

App 里设置页填：
- LLM URL（默认 `https://www.xenodia.xyz/v1/chat/completions`）
- API Key（必填）
- Model（默认 `gpt-5.4`）

或本地开发时通过 adb 直接推送：
```bash
$ADB shell "run-as com.example.social_assistant cp /data/local/tmp/settings.json app_flutter/social_shared/settings.json"
```

---

## 文档导航

- 产品 pivot 设计：[docs/superpowers/specs/2026-04-25-keyboard-product-pivot-design.md](docs/superpowers/specs/2026-04-25-keyboard-product-pivot-design.md)
- 键盘版实施计划：[docs/superpowers/plans/2026-04-25-android-mvp-keyboard.md](docs/superpowers/plans/2026-04-25-android-mvp-keyboard.md)
- 功能补齐计划（Plan A+B）：[docs/superpowers/plans/2026-04-25-android-feature-restoration.md](docs/superpowers/plans/2026-04-25-android-feature-restoration.md)
- 复盘 + 交接：[docs/handoff/2026-04-25-android-feature-restoration-recap.md](docs/handoff/2026-04-25-android-feature-restoration-recap.md)
- 4-26 更新总结：[docs/changelog/2026-04-26.md](docs/changelog/2026-04-26.md)
- 待办（关系诊断）：[docs/todo/2026-04-26-relationship-diagnosis-todo.md](docs/todo/2026-04-26-relationship-diagnosis-todo.md)
- Skill 蓝本（Prompt 来源）：`docs/skills/{profile_analysis,icebreaker_3x,strategy_planner,reply_generator,rewrite_after_reject,emotion_intent,safety_filter}_skill/skill.md`

---

## 协作

本仓库为 monorepo，包含：
- `src/` — 旧版 Python 后端（已 pivot 砍掉，仅供参考）
- `distributions/web/` — Web 版（旧）
- `distributions/android/` — **当前主战场**：Flutter App + Kotlin IME
- `config/` — 旧 Python 后端配置（`llm_runtime.json` 仍是 prompt 蓝本来源）
- `docs/` — 设计/计划/skill/handoff/changelog/todo
