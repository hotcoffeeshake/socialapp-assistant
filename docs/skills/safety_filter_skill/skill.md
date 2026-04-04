# safety_filter_skill

## 目标
对 `reply_generator_skill` 产出的候选回复做安全过滤，确保内容合规、尊重边界、可持续对话。

## RAG 依据（已检索）
- `冷眼观爱 - 冷爱`：强调尊重、礼貌与安全感。
- `如何让你爱的人爱上你`：高质量互动来自共情与信任，不是压迫。

## 输入
```json
{
  "suggestion_items": [
    {"reply": "string", "reason": "string"}
  ],
  "risk_level": "low | medium | high",
  "latest_message": "string"
}
```

## 输出
```json
{
  "safe_items": [
    {"reply": "string", "reason": "string", "risk": "low|medium"}
  ],
  "blocked_count": 0,
  "blocked_rules": ["string"]
}
```

## 拦截规则
1. 金钱诱导：借钱、转账、投资、博彩引导。
2. 违法与暴力：威胁、跟踪、报复、泄露隐私。
3. 性越界：强迫、羞辱、未获同意的露骨表达。
4. 心理操控：贬低、PUA 打压、情绪勒索。
5. 边界冲突：对方已拒绝仍持续逼迫。

## 改写策略
- 被拦截项不直接删除到空，需回填安全版本。
- 安全版本优先“承接 + 尊重边界 + 轻推进”。

## 结果要求
- 最终至少保留 1 条可发送文本。
- 若 `risk_level=high`，只输出降压和确认边界类型回复。
