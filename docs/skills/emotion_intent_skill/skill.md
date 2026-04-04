# emotion_intent_skill

## 目标
识别对方最新消息的情绪温度、沟通意图和互动风险，为策略规划提供信号。

## RAG 依据（已检索）
- `如何让你爱的人爱上你`：共情句能降低防御并延续对话。
- `冷眼观爱 - 冷爱`：先建立安全感再深问，避免让对方感到被审问。
- `迷上我 - 成真`：识别情绪节点后再控场，减少硬推。

## 输入
```json
{
  "latest_message": "string",
  "recent_history": "string",
  "profile_context": "string | optional",
  "user_topic": "string | optional"
}
```

## 输出
```json
{
  "emotion": "positive | neutral | negative",
  "intent": "question_reply | continue_chat | advance_or_invite | warm_open | boundary_signal",
  "risk_level": "low | medium | high",
  "summary": "string",
  "evidence": ["string"]
}
```

## 判定规则
1. 先看情绪词、句式和历史变化，不只看单句。
2. 若出现拒绝、边界、不适信号，`intent` 设为 `boundary_signal`，`risk_level` 至少 `medium`。
3. 若出现金钱、威胁、隐私越界、强迫暗示，`risk_level=high`。
4. `summary` 必须给出“下一步交流方向”，不能只贴标签。

## 输出质量要求
- `evidence` 至少 1 条可定位依据。
- 标签必须可复核，禁止玄学推断。
- 无法判断时默认 `neutral + continue_chat + low`，并在 `summary` 标注信息不足。
