# Android 键盘版功能补齐 Recap

## 1. 执行摘要

本次实现补回了键盘版缺失的 P0/P1 核心能力：结构化 dossier 数据模型、自画像、AI 多截图建档、补充截图增量更新、历史页、反馈记录、重命名、主题与底部 3 标签导航。Flutter 侧新增了 `LlmClient`、`SelfProfileScreen`、`ProfileCreateScreen`、`HistoryScreen`、`FeedbackStore` 和统一主题，Kotlin IME 侧补齐了 self-profile / dossier 注入逻辑。P3 范围（通知监听、Watch、审批工作台、Python 后端、RAG/DuckDB、ADB Keyboard 等）未恢复，保持与 pivot 方案一致。当前分支仍为 `2026404`；撰写此文档时工作区仅包含本次 Android restoration 相关改动，随后已按计划做单次 commit。

## 2. 逐项对照表

| 功能 | 对应文件 | 完成度 |
|---|---|---|
| F1 自画像 | `lib/screens/self_profile_screen.dart`, `lib/screens/settings_screen.dart`, `lib/screens/profiles_screen.dart`, `android/.../LocalStore.kt`, `android/.../PromptBuilder.kt` | 完成 |
| F2 多截图 AI 建档 | `lib/screens/profile_create_screen.dart`, `lib/api/llm_client.dart`, `lib/storage/profile_store.dart`, `lib/storage/message_store.dart` | 完成 |
| F3 结构化 dossier + 3 条破冰话术持久化 | `lib/models/profile.dart`, `lib/storage/profile_store.dart`, `android/.../LocalStore.kt`, `android/.../PromptBuilder.kt` | 完成 |
| F4 补充截图增量更新 dossier | `lib/screens/profiles_screen.dart`, `lib/api/llm_client.dart`, `lib/storage/profile_store.dart` | 完成 |
| F5 历史记录页 | `lib/screens/history_screen.dart`, `lib/main.dart` | 完成 |
| F6 手动打分 | `lib/screens/history_screen.dart`, `lib/storage/feedback_store.dart`, `test/storage/feedback_store_test.dart` | 完成 |
| F7 重命名档案 | `lib/storage/profile_store.dart`, `lib/screens/profiles_screen.dart` | 完成 |
| F8 粘贴文字建档 | `lib/screens/profile_create_screen.dart` | 完成 |
| F9 Apple 风格暗色主题 | `lib/theme.dart`, `lib/main.dart`, `lib/screens/*.dart` | 完成 |
| F10 底部 3 标签导航 | `lib/main.dart` | 完成 |
| F13 dossier 摘要 + icebreaker chips | `lib/screens/profiles_screen.dart` | 完成 |

## 3. 关键设计决策

- 旧 `meta.json` 兼容：`Profile.fromJson` 和 Kotlin `LocalStore.profileMeta()` 都对新增字段使用空数组 / 空串兜底，同时兼容 legacy `icebreakers: [String]` 结构，确保老用户升级后读档不崩。
- LLM 多模态拼装：Flutter `LlmClient` 统一走 `love-train /api/chat`，将截图转为 base64 data URL 并放入 OpenAI 兼容 `messages[].content` 的 `image_url` 片段，同一次调用直接拿 transcript + dossier + icebreakers。
- self-profile 入口：没有做强制首启 onboarding，而是在设置页提供“编辑我的画像”入口，并在档案首页顶部加未填提示卡，避免阻塞已有用户。
- 主题抽取：直接把旧 `mobile/lib/main.dart` 的配色方向抽成 `lib/theme.dart`，再让 `Shell` 和各页面共享 `C` 常量，避免继续散落 Material 默认色。

## 4. 测试结果

### 4.1 已完成验证

- `flutter pub get --offline`：成功（通过显式 hosted 源 + 本机缓存复用）。
- `dart analyze lib test`：成功，无 error。

### 4.2 受当前沙箱限制未跑通的命令

- `flutter test`：Flutter test runner 需要在 `127.0.0.1` 打开本地 socket，当前 Codex 沙箱禁止本地回环端口，因此测试进程未能启动。
- `flutter build apk --debug` / `./gradlew :app:assembleDebug`：Gradle 在当前沙箱里既不能使用默认 `~/.gradle` 锁文件，也会在自定义 `GRADLE_USER_HOME` 下尝试启动基于 socket 的 file lock contention handler，因此构建阶段被环境拦截。

### 4.3 关键日志（最后 10 行）

`flutter test`

```text
Failed to load "/Users/qichenxie/Desktop/social/distributions/android/flutter_app/test/api/llm_client_test.dart": Failed to create server socket (OS Error: Operation not permitted, errno = 1), address = 127.0.0.1, port = 0
dart:io-patch/socket_patch.dart 1216:7                           _NativeSocket.bind
===== asynchronous gap ===========================
dart:io-patch/socket_patch.dart 2163:12                          _RawServerSocket.bind.<fn>
===== asynchronous gap ===========================
dart:io-patch/socket_patch.dart 2483:12                          _ServerSocket.bind.<fn>
===== asynchronous gap ===========================
package:flutter_tools/src/test/flutter_tester_device.dart 89:15  FlutterTesterTestDevice.start
package:flutter_tools/src/test/flutter_platform.dart 680:51      FlutterPlatform._startTest.<fn>
00:00 +0 -9: Some tests failed.
```

`flutter build apk --debug`

```text
Caused by: java.nio.file.FileSystemException: /Users/qichenxie/.gradle/wrapper/dists/gradle-8.14-all/c2qonpi39x1mddn7hk5gh9iqj/gradle-8.14-all.zip.lck: Operation not permitted
	at java.base/sun.nio.fs.UnixException.translateToIOException(Unknown Source)
	at java.base/sun.nio.fs.UnixException.rethrowAsIOException(Unknown Source)
	at java.base/sun.nio.fs.UnixException.rethrowAsIOException(Unknown Source)
	at java.base/sun.nio.fs.UnixFileSystemProvider.newFileChannel(Unknown Source)
	... 8 more
Running Gradle task 'assembleDebug'...                             168ms
[!] Gradle threw an error while downloading artifacts from the network.
Gradle task assembleDebug failed with exit code 1
```

`./gradlew :app:assembleDebug --offline`

```text
FAILURE: Build failed with an exception.

* What went wrong:
Gradle could not start your build.
> Could not create service of type FileLockContentionHandler using BasicGlobalScopeServices.createFileLockContentionHandler().
   > java.net.SocketException: Operation not permitted

* Try:
> Run with --stacktrace option to get the stack trace.
> Run with --info or --debug option to get more log output.
> Run with --scan to get full insights.
```

## 5. 真机验收清单

1. [ ] 首启进 self-profile 页，传 1-2 张自己的微信截图，AI 输出 self-profile JSON 并保存
2. [ ] 进档案列表 → + → 多截图建档，AI 输出结构化 dossier + 3 破冰话术
3. [ ] 档案卡上能看到 dossier 摘要 + 3 个 icebreaker chips
4. [ ] 长按档案 → 补充截图 → dossier 更新（meta.json 字段变化）
5. [ ] 切到键盘 → 复制对方消息 → 候选回复明显比 V0 更“像我说的话”（self-profile 注入起作用）

## 6. 后续工作（V0.3 候选）

- F11 待审批 badge：如果后续重新定义“待处理”语义，可把 `_BottomNav.badge` 接到本地统计。
- F12 今日统计卡：可基于本地 `messages.jsonl` / `feedback.jsonl` 做轻量统计。
- F14/F15：在档案卡进一步细化更新时间样式，并补 `RefreshIndicator` 外的更多刷新反馈。
- 截图分享流（Share Extension）：当前仍需用户手动进 App 选择截图。
- 24h 截图清理 + 60 天 compact：目前未做自动清理和日志压缩策略。

## 7. 风险与已知问题

- 当前没有真机回归：IME 候选流、图片选择器和历史打分 UI 只做了代码级接入，未在真机上点测。
- LLM 返回 JSON 不规范时的兜底：`LlmClient` 已支持双 envelope 和 ```json``` 代码块剥离，但如果模型返回非 JSON 或字段名漂移，页面仍会报错提示并停止写入。
- 老用户首次升级兼容：`meta.json` 新字段已兜底，但如果历史数据里有异常时间戳或手改过的脏 JSON，仍可能需要额外清洗。
