# Android MVP 设计文档

**日期：** 2026-04-01
**版本：** v1.0
**状态：** 待实现

---

## 背景

Social Assistant Web 版（V0）已完成核心功能（截图审批、profile 建档、DuckDB 存储、学习闭环）。Android 版 MVP 目标：将完整功能搬到安卓手机端独立运行，不依赖 Mac，复用 Web 版全部回复生成管道。

---

## 需求决策记录

| 问题 | 决策 |
|------|------|
| 运行环境 | Termux 手动启动（MVP），后续迭代自启动 |
| AutoGLM 职责 | 只负责读屏（理解对话），填写用 ADB Keyboard |
| 差异检测 | `imagehash` 本地图像对比，不消耗 API |
| 通知监听 | 原生 Android `NotificationListenerService`（Kotlin），过滤包名白名单 |
| 触发后行为 | 直接跳转到聊天 app，截图分析（不询问用户）|
| UI 技术 | Flutter（Dart）完整原生 App |
| UI 页面范围 | 完整版：草稿审批 + 历史记录 + 效果打分 + 设置 |
| 历史记录 | 列表简版 + 点击展开详版 |
| 审批模式 A | MVP 完整实现（填入输入框，用户手动发送）|
| 审批模式 B | UI 入口保留，标"即将上线" |
| 效果评估 | 完整版：30分钟后截图 + LLM 情绪判断；48h 无回复直接 -1 |
| 用户打分 | 任意时机手动打分（👍/👎/⭐）|
| 数据预置 | APK 内置 `data/` 和 `config/`，首次启动自动解压初始化 |

---

## 整体架构

```
┌─────────────────────────────────────────┐
│           Flutter App（APK）             │
│  ┌──────────────────────────────────┐   │
│  │         Flutter UI (Dart)         │   │
│  │  草稿审批 │ 历史记录 │ 打分 │ 设置 │   │
│  └──────────────┬───────────────────┘   │
│                 │ HTTP API              │
│  ┌──────────────┴───────────────────┐   │
│  │  Android 原生层                   │   │
│  │  NotificationListenerService.kt  │   │
│  │  （监听通知 → POST /watch/trigger）│   │
│  └──────────────┬───────────────────┘   │
└─────────────────┼───────────────────────┘
                  │
┌─────────────────┼───────────────────────┐
│  Termux Python  │                       │
│  ┌──────────────▼───────────────────┐   │
│  │   FastAPI :8010                   │   │
│  └──────────────┬───────────────────┘   │
│                 ▼                       │
│  android_watcher → autoglm_controller  │
│       ↓                                │
│  orchestrator（不变）                   │
│  strategy / LLM / RAG / DuckDB（不变） │
│       ↓                                │
│  effect_tracker（30分钟后评估）         │
└─────────────────────────────────────────┘
```

---

## 触发与执行流程

```
1. Bumble/Tinder 推通知
        ↓
2. NotificationListenerService 过滤包名白名单
        ↓
3. POST /watch/trigger → FastAPI
        ↓
4. ADB 跳转聊天 app + 等待 UI 稳定（1-2s）
        ↓
5. ADB screencap → AutoGLM 读屏 → UIState
        ↓
6. Orchestrator → Strategy → LLM → 草稿
        ↓
7. [模式A] ADB Keyboard 填入输入框
        ↓
8. 推通知："回复已准备好，请手动发送"
        ↓
9. 用户手动发送
        ↓
10. 30分钟后：截图 → LLM 情绪评估 → feedback_events
        ↓
11. 更新策略权重
```

---

## Flutter 页面结构

### 草稿审批页（首页）
- 显示当前待审批草稿
- "填入"按钮 → 调用 `POST /drafts/fill`
- "重新生成"按钮 → 调用 `POST /drafts/regenerate`
- 模式 B 入口保留，标注"即将上线"

### 历史记录页
- 列表：时间 / 对方名字 / 草稿摘要 / 效果分（👍/👎/⭐）
- 点击展开：策略标签 / RAG 引用片段 / LLM 情绪评估详情

### 效果打分页
- 对历史记录手动打分：👍 有效 / 👎 没用 / ⭐ 很棒
- 任意时机可操作

### 设置页
- 监控 app 白名单勾选（Tinder / Bumble / 探探 / Soul）
- 审批模式切换（A/B）
- 轮询间隔配置
- API 配置（LLM / Vision 提供商）

---

## FastAPI 接口契约

| 方法 | 路径 | 说明 |
|------|------|------|
| `POST` | `/watch/trigger` | 通知触发，启动分析流程 |
| `GET` | `/drafts/current` | 获取当前待审批草稿 |
| `POST` | `/drafts/fill` | 确认填入输入框 |
| `POST` | `/drafts/regenerate` | 重新生成草稿 |
| `GET` | `/history` | 获取历史记录列表 |
| `GET` | `/history/{id}` | 获取单条详情（展开） |
| `POST` | `/feedback/{id}` | 提交用户打分 |
| `GET` | `/settings` | 获取当前配置 |
| `PUT` | `/settings` | 更新配置 |

---

## 效果评估逻辑

**信号1：LLM 自动评估（被动）**

- 发送后 30 分钟触发截图
- 无回复且超 48 小时 → 直接标记 `-1`，不调用 LLM
- 有新回复 → LLM 分析情绪（积极/中立/消极）→ `auto_score: -1/0/1`

**信号2：用户手动打分（主动）**

- 👍 = +1 / 👎 = -1 / ⭐ = +2
- 写入 `feedback_events.user_score`

**合并公式：**
```
effect_score = 0.4 × auto_score + 0.6 × user_score
```
无 user_score 时纯依赖 auto_score。effect_score 更新策略路由权重。

---

## 文件改动计划

### 新增文件

| 文件 | 语言 | 职责 |
|------|------|------|
| `android_app/lib/` | Dart | Flutter 4 页面 + API client |
| `android_app/android/app/src/main/kotlin/.../NotificationService.kt` | Kotlin | 通知监听，过滤白名单 |
| `src/social_assistant/adapters/autoglm_controller.py` | Python | AutoGLM 读屏封装 |
| `src/social_assistant/adapters/android_watcher.py` | Python | ADB 跳转、截图、触发链路 |
| `src/social_assistant/core/effect_tracker.py` | Python | 30分钟情绪评估 |
| `config/android_watch.json` | JSON | 白名单、模式、间隔配置 |

### 改动文件

| 文件 | 改动内容 |
|------|---------|
| `src/social_assistant/api/server.py` | 新增 9 个 API 端点 |
| `src/social_assistant/storage/duckdb_store.py` | `feedback_events` 加 `effect_score` 字段 |
| `src/social_assistant/core/strategy.py` | 路由加入 `effect_score` 权重 |

### 完全不动

`orchestrator.py` / `llm.py` / `learning.py` / `rag/` / `storage/` 其余部分

---

## 监控 App 白名单（默认）

```json
[
  "com.tinder",
  "com.bumble.app",
  "com.soul.android",
  "io.tandem.app"
]
```

---

## 验收标准

1. Termux 手动启动服务，无需 Mac
2. Bumble/Tinder 收到通知 → NotificationListenerService 触发 → 自动跳转聊天界面截图
3. AutoGLM 读取对话内容 → LLM 生成草稿 → ADB Keyboard 填入输入框
4. Flutter App 收到通知提示"回复已准备好"
5. 用户手动点发送
6. 30 分钟后 feedback_events 有自动评估记录
7. Flutter 历史记录页可查看该条记录，展开看详情
8. 用户可在 App 内手动打分

---

## 依赖

- **手机端：** Termux（F-Droid 版）、ADB Keyboard app、开发者选项开启
- **Python 新增：** `imagehash`、`plyer`（可选通知）
- **Kotlin/Flutter：** Flutter SDK、Android Studio
- **API：** Z.AI API key（已有）、LLM API key（已有）
