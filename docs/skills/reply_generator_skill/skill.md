# reply_generator_skill

## 目标
按 `strategy_planner_skill` 结果生成 3 条可审批候选回复，每条都包含可解释的推荐理由。

## RAG 依据（已检索）
- `如何让你爱的人爱上你`：共情 + 具体回应 + 轻问题的连贯结构。
- `冷眼观爱 - 冷爱`：避免模板寒暄，优先“对对方内容有回应”。
- `完美约会计划 - Brad P`：问题从具体到自然，不压迫。

## 输入
```json
{
  "latest_message": "string",
  "strategy_plan": {
    "strategy_tag": "string",
    "goal": "string",
    "tone": "string",
    "constraints": ["string"]
  },
  "user_topic": "string | optional",
  "avoid_replies": ["string"]
}
```

## 输出
```json
{
  "suggestion_items": [
    {"reply": "string", "reason": "string"},
    {"reply": "string", "reason": "string"},
    {"reply": "string", "reason": "string"}
  ]
}
```

## 生成规则
1. 固定 3 条，语气有区分但目标一致。
2. 每条 `reply` 建议 8~60 字。
3. 不能复读 `latest_message`，必须有“承接 + 推进”。
4. 必须避开 `avoid_replies`。
5. `reason` 写成“为什么这句在此时有效”，不是空话。

## 文本风格
- 口语自然，短句优先。
- 尽量单问号，避免连环追问。
- 不使用羞辱、PUA 打压、过度性暗示。

## 失败兜底
至少输出 1 条“承接句 + 轻问题”的基础版本，再扩展为 3 条。
