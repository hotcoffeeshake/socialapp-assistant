# profile_analysis_skill

## 目标
基于 RAG 知识库现有内容，对聊天对象资料进行结构化画像分析，输出可直接被后续 `icebreaker_3x_skill` 和策略链消费的字段。

## RAG 依据（已检索）
- `冷眼观爱 - 冷爱`：强调倾听、间接提问、边界感与信任建立。
- `如何让你爱的人爱上你`：强调共情、赞同、由浅入深提问。
- `完美约会计划 - Brad P`：强调前置信息收集、问题分层、自然过渡。
- `中国把妹达人 - 浪迹` / `五步陷阱 - 死囚漫步`：可提取“开场需降低压力、从细节切入”的战术信息。

## 输入
```json
{
  "profile_id": "string",
  "source_text": "string",
  "ocr_text": "string | optional",
  "user_hint": "string | optional"
}
```

## 输出
```json
{
  "analysis_text": "string",
  "structured": {
    "personality_tags": ["string"],
    "interest_tags": ["string"],
    "comm_style": "string",
    "risk_notes": "string",
    "suggested_strategy": "reflective_probe | playful_light | concise_direct | gentle_supportive"
  },
  "confidence": "low | medium | high",
  "unknowns": ["string"]
}
```

## 执行步骤
1. 先做信息清洗：去掉无关噪声，保留资料中的稳定线索（兴趣、作息、表达语气、互动风格）。
2. 只做“可证据支持”的推断；无法确认的信息必须进 `unknowns`。
3. 画像结构化输出时，优先写“可用于聊天生成”的标签，不写空泛人格结论。
4. `suggested_strategy` 选择规则：
- 信息少或对方回复保守：`reflective_probe`
- 文本轻松有趣：`playful_light`
- 对方已有推进信号：`concise_direct`
- 对方压力/负面明显：`gentle_supportive`

## 写作约束
- 用中文。
- 不输出侮辱、操控、贬低、胁迫倾向内容。
- 不把“猜测”写成“事实”。

## 失败兜底
当信息不足时输出最小可用结构：
- `personality_tags`: `["信息不足"]`
- `interest_tags`: `["待补充"]`
- `comm_style`: `先轻问轻答`
- `risk_notes`: `避免过度推进，先建立安全感`
- `suggested_strategy`: `reflective_probe`
