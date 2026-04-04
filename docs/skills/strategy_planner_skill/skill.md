# strategy_planner_skill

## 目标
将 `emotion_intent_skill` 信号映射为可执行回复策略，输出明确“要达成什么 + 用什么语气 + 走哪条路线”。

## RAG 依据（已检索）
- `冷眼观爱 - 冷爱`：沟通应符合对方安全感阈值。
- `完美约会计划 - Brad P`：先确定目标，再决定问题与推进节奏。
- `如何让你爱的人爱上你`：赞同/共情优先于说服。

## 输入
```json
{
  "emotion_intent": {
    "emotion": "positive|neutral|negative",
    "intent": "string",
    "risk_level": "low|medium|high"
  },
  "profile_strategy_hint": "string | optional",
  "user_topic": "string | optional",
  "recent_history": "string"
}
```

## 输出
```json
{
  "strategy_tag": "reflective_probe | playful_light | concise_direct | gentle_supportive",
  "goal": "string",
  "tone": "string",
  "coach_reason": "string",
  "constraints": ["string"]
}
```

## 路由规则
1. `risk_level=high` 或 `intent=boundary_signal`：强制 `gentle_supportive`，只做降压和确认边界。
2. `emotion=negative`：优先 `gentle_supportive` 或 `reflective_probe`，不做强推进。
3. `emotion=positive` 且有明确推进信号：可用 `concise_direct`。
4. 闲聊氛围良好：可用 `playful_light`，但不可冒犯。

## 约束输出
`constraints` 至少包含：
- 避免说教/审问口吻
- 避免连续多问号
- 避免越界承诺或金钱话题
