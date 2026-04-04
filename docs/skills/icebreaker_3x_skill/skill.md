# icebreaker_3x_skill

## 目标
基于 `profile_analysis_skill` 的输出生成 3 条不同风格的破冰话术，并提供每条推荐理由，方便人工选择。

## RAG 依据（已检索）
- `冷眼观爱 - 冷爱`：避免“Hi/你好”式低信息量开场，优先具体切入。
- `如何让你爱的人爱上你`：通过共情和具体回应建立初始连接。
- `完美约会计划 - Brad P`：问题应具体、轻量、可回答，不制造压力。
- `中国把妹达人 - 浪迹`：从可见细节开场，比硬聊更自然。

## 输入
```json
{
  "profile_id": "string",
  "analysis_text": "string",
  "personality_tags": ["string"],
  "interest_tags": ["string"],
  "user_hint": "string | optional"
}
```

## 输出
```json
{
  "icebreakers": [
    {"draft": "string", "reason": "string", "style": "细节好奇型"},
    {"draft": "string", "reason": "string", "style": "幽默调侃型"},
    {"draft": "string", "reason": "string", "style": "共鸣陈述型"}
  ]
}
```

## 生成规则
1. 固定 3 条，不重复。
2. 每条 `draft` 建议 12~35 字。
3. 禁止夸张油腻、审讯式追问、越界私密问题。
4. 每条都要“能自然接下一句”，不是一次性炫技文案。
5. `reason` 必须说明这句如何降低回复门槛。

## 质量检查
- 可回答性：对方 1 句话可接。
- 非模板感：避免三句同构。
- 语气一致：与画像沟通风格一致。
- 风险控制：不触发攻击、羞辱、催促、性暗示。

## 失败兜底
当画像信息极少时输出：
1. 细节好奇型：围绕“最近在忙什么”。
2. 幽默调侃型：轻松自嘲一句 + 小问题。
3. 共鸣陈述型：先认同再问开放题。
