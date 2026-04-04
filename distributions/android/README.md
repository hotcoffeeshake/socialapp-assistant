# Social Assistant - Android Version

这个目录分为两部分：

- `backend/`：历史遗留（已废弃，不再推荐）
- `mobile/`：Flutter Android 前端（含通知监听服务）

## A. 推荐模式：电脑启动后端，手机连接

```bash
cd ../web
./start_web_lan.sh
```

启动后：

- 电脑访问：`http://127.0.0.1:8010/healthz`
- 手机 App 设置里将“本地后端 URL”改为电脑局域网地址，例如 `http://192.168.1.100:8010`

> 这套方式最稳：提示词、RAG、LLM、视觉模型都在电脑或云后端统一处理。

## B. 已废弃：安卓后端（Termux）

- `backend/start_backend_termux.sh` 仅保留为废弃提示脚本。
- 当前不再支持手机本机后端运行。

## C. 配置 API Key（在后端）

在 `backend/config/` 下创建：

- `secret.local.json`（LLM）
- `secret.zai.json`（视觉）

可参考同目录 `.example.json`。

## D. 运行 Flutter 前端

在 `mobile/` 目录直接执行：

```bash
./bootstrap_flutter_project.sh
```

它会自动创建完整 Flutter 工程并注入本项目代码，然后按脚本提示运行：

```bash
cd generated_social_assistant_android
flutter pub get
flutter run
```

## E. 权限

安装后在 App 设置页：

- 选择后端目标（本地/云）并保存对应 URL
- 保存监听包名
- 点击“打开通知权限设置”并授予通知监听

> 本包不包含你的个人档案、聊天历史和真实 API Key。
