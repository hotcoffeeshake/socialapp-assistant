# Architecture — SocialApp Assistant

## 1. 形态
- 本地 Web 控制台（FastAPI + HTML）
- 本地模型配置页
- 本地数据库（DuckDB，默认）

## 2. 模块
- `api/server.py`
  - 工作台页面、配置页面
  - OCR 预览/草稿生成/审批接口
  - profile 建档与破冰话术接口
- `core/`
  - `llm.py`: LLM 调用、视觉 OCR 调用
  - `strategy.py`: 回复策略路由与生成
  - `orchestrator.py`: 单轮流程编排
- `storage/`
  - `duckdb_store.py`: DuckDB 持久化
  - `sqlite_store.py`: SQLite 兼容实现
  - `store_factory.py`: 后端选择
- `ui/`
  - `approvals.html`: 审批工作台/档案/ROI/OCR
  - `llm_admin.html`: LLM、视觉OCR、知识库配置

## 3. 数据流
1. 投屏读取画面
2. ROI 裁剪
3. OCR 提取文本
4. profile 识别/确认
5. 注入 profile 上下文（画像、历史、知识库）
6. LLM 生成草稿
7. 人工审批并学习

## 4. 存储
- DuckDB 文件：`data/social_assistant.duckdb`
- 主要表：
  - `contacts`
  - `conversation_turns`
  - `profile_dossiers`
  - `approved_reply_edits`
  - `feedback_events`

## 5. 运行配置
- 默认启动脚本会设置：
  - `SOCIAL_STORAGE_BACKEND=duckdb`
  - `SOCIAL_DB_PATH=data/social_assistant.duckdb`

## 6. 安全边界
- API Key 保存在本地 runtime/secret 配置
- 聊天记录与档案本地存储
- `.gitignore` 屏蔽本地数据与密钥文件

