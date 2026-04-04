# Android MVP (Flutter + Kotlin)

本目录是安卓 MVP 外壳，复用现有后端 API（电脑本地或云端）。

推荐：后端跑在电脑（局域网），手机只做前端交互。

## 页面

- 审批：读取 `GET /drafts/current`，支持 `POST /drafts/fill` / `POST /drafts/regenerate`
- 历史：读取 `GET /history`，点击看 `GET /history/{id}`
- 打分：提交 `POST /feedback/{id}`
- 设置：读取/保存 `GET/PUT /settings`

## 通知触发

`android/app/src/main/kotlin/com/socialassistant/NotificationService.kt` 提供通知监听骨架：

- 过滤包名白名单
- 调用 `POST /watch/trigger`

`android/app/src/main/kotlin/com/socialassistant/MainActivity.kt` 提供 Flutter MethodChannel：

- `syncSettings`：把 Base URL / 白名单同步到 SharedPreferences（供通知监听读取）
- `isNotificationAccessEnabled`：读取通知监听权限状态
- `openNotificationAccessSettings`：打开系统通知监听设置页

## 接入说明

1. 先确保后端可访问（电脑本地或云端）
2. 执行 `./bootstrap_flutter_project.sh` 自动生成完整 Flutter 工程并注入本目录代码
3. 在系统设置中开启通知读取权限（Notification Listener）
4. 在 App 设置页配置：
   - 本地后端 URL（电脑局域网地址）
   - 云端后端 URL（后续可切换）
   - 当前生效目标（本地/云）

## 当前状态

- 已接通 API 调用逻辑
- NotificationListenerService 为可编译骨架，细节（权限引导页、后台保活）留到 P2
