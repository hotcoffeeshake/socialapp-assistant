# rewrite_after_reject_skill

## 目标
当草稿被拒绝后，基于失败原因重写新回复，并串联：
`emotion_intent_skill -> strategy_planner_skill -> reply_generator_skill -> safety_filter_skill`。

## RAG 依据（已检索）
- `冷眼观爱 - 冷爱`：被拒后应回到尊重和自然沟通，不硬顶。
- `如何让你爱的人爱上你`：先共情和理解，再推进。
- `完美约会计划 - Brad P`：根据现场反馈快速调整提问与节奏。

## 输入
```json
{
  "incoming_text": "string",
  "rejected_reply": "string",
  "reject_reason": "string | optional",
  "recent_history": "string",
  "user_topic": "string | optional"
}
```

## 输出
```json
{
  "reply": "string",
  "reason": "string",
  "suggestion_items": [
    {"reply": "string", "reason": "string"}
  ],
  "diagnosis": {
    "failed_type": "tone_mismatch | overpush | low_information | unsafe | unknown",
    "fix_plan": "string"
  }
}
```

## 重写流程
1. 失败归因：判断拒绝是语气不对、推进过快、信息太空、风险越界中的哪类。
2. 信号重跑：重新执行 `emotion_intent_skill`。
3. 策略降级：若不确定，默认从激进策略降到 `reflective_probe/gentle_supportive`。
4. 生成 3 条新候选，硬性避开 `rejected_reply` 同构表达。
5. 通过 `safety_filter_skill` 后再返回。

## 硬约束
- 新回复与被拒回复不能近似复读。
- 若连续 2 次被拒，强制输出“低推进 + 高共情”版本。
- 禁止任何羞辱、施压、操控、越界表达。
