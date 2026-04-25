# Social Assistant — Android（键盘 + App）

> 见根目录 [README.md](../../../README.md) 了解整体产品形态、TODO 清单和 pivot 决策。本文档专注于本子目录的安装运行。

## 模块结构

```
distributions/android/flutter_app/
├── lib/                              # Flutter App（档案管家）
│   ├── api/llm_client.dart           # OpenAI 兼容 chat 调用
│   ├── prompts.dart                  # 4 段产品 prompt 常量（与 Kotlin Prompts.kt 镜像）
│   ├── models/profile.dart           # Profile + Icebreaker + interactionGuide + latestReview
│   ├── storage/                      # 本地存储（profile/message/feedback/settings）
│   ├── screens/                      # home/profiles/profile_create/profile_edit/self_profile/history/settings
│   └── theme.dart                    # 暗色主题 + 金/玫瑰渐变
└── android/app/src/main/kotlin/com/example/social_assistant/
    ├── MainActivity.kt               # Flutter 容器
    └── ime/                          # 输入法（IME）核心
        ├── SocialImeService.kt       # InputMethodService 入口
        ├── KeyboardView.kt           # UI（顶栏 + 候选卡 + 工具栏 + 切键盘按钮）
        ├── PromptBuilder.kt          # system prompt 拼装（接 GLOBAL/MODULE_REPLY/关系阶段语气）
        ├── Prompts.kt                # 4 段 prompt 常量
        ├── LocalStore.kt             # 读 app_flutter/social_shared/ 共享数据
        ├── LlmClient.kt              # OkHttp 调远程 LLM
        ├── ClipboardDetector.kt      # 剪贴板新内容检测（hash + 5 分钟节流）
        └── CandidateModel.kt         # Candidate / LlmResult / SelfProfile 等数据类
```

## 构建与安装

### 一次构建 + 推机

```bash
cd distributions/android/flutter_app
flutter pub get
flutter build apk --debug

ADB=~/Library/Android/sdk/platform-tools/adb
$ADB push build/app/outputs/flutter-apk/app-debug.apk /data/local/tmp/sa.apk
$ADB shell pm install -r /data/local/tmp/sa.apk
```

### 启用 IME（MIUI 必须 adb 操作一次）

```bash
$ADB shell ime enable com.example.social_assistant/.ime.SocialImeService
$ADB shell ime set com.example.social_assistant/.ime.SocialImeService    # 设为默认
```

切回豆包/搜狗：
```bash
$ADB shell ime set com.bytedance.android.doubaoime/.ImeService
```

### IME 服务热重载

修改 Kotlin IME 代码后**重装 APK 不会重启 IME 服务**。强制重载：
```bash
$ADB shell ime set com.bytedance.android.doubaoime/.ImeService && sleep 1 && \
$ADB shell ime set com.example.social_assistant/.ime.SocialImeService
```

## 首次配置

1. App → 设置 → LLM 三件套：
   - URL（默认 `https://www.xenodia.xyz/v1/chat/completions`）
   - API Key（必填）
   - Model（默认 `gpt-5.4`）
2. App → 档案 tab → `+` → 多截图 AI 建档 → 自动写入 dossier + 3 破冰 + 互动指引
3. App → 设置 → "编辑我的画像" → 传 1-2 张你自己的截图 + 简介 → 提炼语言风格
4. 进任意社交 App → 我们的键盘已是默认 → 复制对方消息 → 切回 → 出 3 候选

## 用法

**键盘端：**
- 复制对方一句 → 切回键盘 → 自动出 3 候选 → 点卡片插入输入框
- 顶栏：当前对象名 + 最近切过的对象 chip + ⌨️ 切键盘按钮（弹系统输入法选择器）
- 工具栏：「换一批」/「告诉 AI 我想说啥...」+「帮润色」
- 新档案没聊过时：直接展示 3 条破冰话术作为初始候选

**App 端：**
- 档案 tab：每张卡显示对象、关系阶段、沟通风格、互动指引（金色框）、3 个 icebreaker chip、"查看最近复盘"链接
- 历史 tab：按对象分组的对话流，详情页右上角 📖 按钮一键复盘
- 设置 tab：LLM 配置、编辑我的画像

## 数据路径

```
/data/data/com.example.social_assistant/app_flutter/social_shared/
├── settings.json
├── self_profile.json
├── current_profile_id
├── recent_profile_ids
└── profiles/<id>/{meta.json, messages.jsonl, feedback.jsonl}
```

⚠️ **重要：** Flutter 的 `path_provider.getApplicationDocumentsDirectory()` 在 Android 上返回 `<dataDir>/app_flutter`（不是 `<filesDir>`）。Kotlin IME 用 `context.filesDir.parentFile.resolve("app_flutter/social_shared")` 访问同一份数据。

## 测试

```bash
flutter test                       # 14 通过 + 1 跳过（widget_test，google_fonts 测试无网）+ 2 LlmClient envelope 失败（pre-existing）
flutter analyze lib test           # 仅 info 级 deprecation 警告
```

## 当前未做（见根 README TODO）

- 战术库/RAG 知识库
- 关系诊断模块
- 截图直接进键盘
- iOS 版
