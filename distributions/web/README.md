# Social Assistant - Web Version

## 1) 安装依赖

```bash
python3 -m pip install -r requirements.txt
```

## 2) 配置 API Key（可选）

- LLM: `config/secret.local.example.json` 复制为 `config/secret.local.json`
- Vision: `config/secret.zai.example.json` 复制为 `config/secret.zai.json`

不配置也可以启动，系统会使用规则回复。

## 3) 启动

```bash
./start_web.sh
```

或双击 `start_web.command`（macOS）。

如果要让手机通过同一局域网访问电脑后端，使用：

```bash
./start_web_lan.sh
```

或双击 `start_web_lan.command`（macOS）。

## 4) 访问

- 工作台: [http://127.0.0.1:8010/console](http://127.0.0.1:8010/console)
- 模型配置: [http://127.0.0.1:8010/admin/llm](http://127.0.0.1:8010/admin/llm)

## 目录说明

- `src/`: 后端和前端页面
- `config/`: 运行配置、知识库、提示词
- `data/`: 本地数据库（运行时自动生成）

> 本包不包含你的个人档案、聊天历史和真实 API Key。
