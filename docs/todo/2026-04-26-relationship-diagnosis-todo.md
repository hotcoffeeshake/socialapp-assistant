# TODO：关系诊断（Relationship Diagnosis）功能

> **状态：** 暂缓，未排期
> **创建日期：** 2026-04-26
> **优先级：** P1（核心 3 大场景之一，与 decode / review 并列）

## 背景

当前 App 已具备的诊断/解码能力：

| 场景 | 入口 | 状态 |
|---|---|---|
| 目标解码 (decode) | 多截图建档 / 补充截图 | ✅ 已实现，输出 dossier + interaction_guide |
| 聊天复盘 (review) | 历史页「复盘这段」按钮 + 建档时长 transcript 自动复盘 | ✅ 已实现 |
| **关系诊断 (diagnosis)** | （无） | ❌ **未实现** |

`PromptCatalog.moduleReviewPrompt` / 战术库参考 `~/.claude/skills/love-train-diagnosis/SKILL.md`。

## 用户场景

> "她这两天回得明显变冷了，是真没兴趣还是在测试我？"
>
> "约了三次都没成，是再追一下还是放弃？"

—— 用户带着**具体困惑**来，需要 AI 帮他**消解伪问题**并给出行动建议。

不同于 review（复盘过去）和 decode（侧写对方），diagnosis 关注**当下决策**。

## 设计要点

1. **入口位置**：App 主界面（不是历史页，因为不依赖既有档案）—— 可能放在底部导航第 4 个 tab 或主页一个独立 CTA
2. **输入方式**：
   - 选择目标对象（可选，没有也能用）
   - 多模态：粘贴聊天文字 + 上传截图（最近一段）+ 文字描述困惑
3. **输出结构**：
   - 局势判断（一句话定性）
   - 真问题 vs 伪问题（消解她说"不想太快"是什么意思之类的伪困惑）
   - 行动建议（推进 / 观望 / 撤退三选一 + 具体怎么做）
   - 若发现「目标不值得」直接说，不绕弯
4. **Prompt 结构**：
   - `globalPrompt` + 新建 `moduleDiagnosisPrompt`
   - 注入 self-profile + 该 dossier（如选了对象）+ 用户描述
5. **联动**：
   - 输出里若涉及"该回什么" → 引导用户去键盘
   - 若涉及"她是什么人" → 引导去补充截图建档
   - 若涉及"我自己心态有问题" → 加一段心态自检建议

## 实施估算

- 新增 screen：`lib/screens/diagnosis_screen.dart`
- 新增 prompt 常量：`PromptCatalog.moduleDiagnosisPrompt`（参考 love-train-diagnosis SKILL.md）
- 入口接入：底部导航或主页加按钮
- 工作量：约 1 天

## 触发条件

什么时候做：
- L1.2（战术案例库）落地后再做（diagnosis 强依赖战术库判断）
- 或用户在键盘场景反馈"光看回复候选不够，想直接问 AI 这段关系怎么办"

## 相关文件

- 参考 prompt：`~/.claude/skills/love-train-diagnosis/SKILL.md`
- 参考 prompt：`~/.claude/skills/love-train-mindset/SKILL.md`（心态部分）
- 现有 prompt 文件：`distributions/android/flutter_app/lib/prompts.dart`
- 现有键盘接入点：`distributions/android/flutter_app/android/app/src/main/kotlin/com/example/social_assistant/ime/PromptBuilder.kt`
