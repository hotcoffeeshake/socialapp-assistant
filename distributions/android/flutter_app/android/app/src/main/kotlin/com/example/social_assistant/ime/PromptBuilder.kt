package com.example.social_assistant.ime

object PromptBuilder {
    /**
     * 关系阶段 → 语气基调映射。
     * 来自约定的 5 档：刚认识 / 暧昧期 / 在一起 / 老朋友 / 其他。
     * 注意：每条消息的实时情绪仍由 LLM 根据上下文动态推断，这里只设定整体基调。
     */
    private fun stageTone(stage: String): String = when (stage) {
        "刚认识" ->
            "保持距离感与好奇心，60% 真诚提问 + 30% 轻调侃 + 10% 推拉；不要急着升温，避免显得投资感过重。"
        "暧昧期" ->
            "可以提高推拉密度，主动制造温度波动；该撤的时候敢撤，该靠近时给具体；但不挑明，留朦胧感。"
        "在一起" ->
            "直给可以更多，撒娇/示弱/展示脆弱都可用；少策略感，多情绪流动，适当照顾对方情绪需求。"
        "老朋友" ->
            "去掉策略感，平等闲聊；语气可以更松、更随意，开点对方能 get 的玩笑。"
        else ->
            "默认 reflective_probe：自然提问，跟随对方话题节奏。"
    }

    fun build(
        meta: ProfileMeta?,
        dossier: String,
        history: List<MessageEntry>,
        newContext: String,
        selfProfile: SelfProfile? = null,
    ): List<Map<String, Any>> {
        val name = meta?.displayName ?: "对方"
        val stage = meta?.relationshipStage ?: "不明"
        val historyStr = history.joinToString("\n") {
            val role = if (it.from == "them") name else "我"
            "$role: ${it.text}"
        }
        val selfProfileBlock = if (selfProfile == null) {
            ""
        } else {
            """
            这是用户自己的表达画像，请优先贴合：
            - 自我总结：${selfProfile.selfSummary}
            - 语气特征：${selfProfile.toneTraits.joinToString("、").ifEmpty { "暂无" }}
            - 避免模式：${selfProfile.avoidPatterns.joinToString("、").ifEmpty { "暂无" }}
            """.trimIndent()
        }
        val dossierBlock = buildDossier(meta, dossier)
        val strategyHint = meta?.suggestedStrategy?.takeIf { it.isNotBlank() } ?: "未指定"
        val system = """
            ${Prompts.GLOBAL}

            ${Prompts.MODULE_REPLY}

            # 当前会话上下文

            [目标: $name]（关系阶段：$stage）

            关系阶段语气基调：${stageTone(stage)}
            注意：每条消息的实时情绪温度（升温/平稳/冷淡/防御）需要你根据下面的聊天历史和对方刚发来的话独立判断；阶段基调只是默认底色，不要让它压住实时情绪。

            $selfProfileBlock

            关于"$name"的画像：
            $dossierBlock

            回复策略倾向：优先参考 "$strategyHint"。

            最近的聊天（已按时间顺序）：
            $historyStr

            # 不做的事（绝对禁止）

            - 不输出任何分析、说明、reasoning、思考过程；只返回纯 JSON
            - 不写超过 50 字的回复；超长就重新压缩
            - 不写道歉/解释/求和好的长篇；用户被逼长道歉是输的标志
            - 不写"哈哈哈"超过 3 个字符；多笑 = 跪
            - 不写"亲爱的""宝贝""哥哥/姐姐"等称谓除非历史里对方先用
            - 不在不熟（关系阶段=刚认识）时用过度暧昧用词
            - 不重复对方原话超过 5 个字（鹦鹉学舌 = AI 味）
            - 不输出 emoji 除非历史里双方都用 emoji

            # 输出要求

            严格返回 JSON（不要任何其他说明文字、不要代码块）：
            {"cards":[
              {"strategy":"推拉", "text":"..."},
              {"strategy":"真诚延展", "text":"..."},
              {"strategy":"模糊邀约", "text":"..."}
            ]}
            策略标签 8 字以内，可灵活替换为「反问/共情/幽默」等。
            每条回复严格遵守上面的 Humanizer 约束：碎片化、口语、情绪先行、少标点。
            长度 12-50 字，中文。
        """.trimIndent()

        return listOf(
            mapOf("role" to "system", "content" to system),
            mapOf("role" to "user", "content" to "对方刚发来：\n$newContext"),
        )
    }

    fun buildPolish(
        meta: ProfileMeta?,
        dossier: String,
        history: List<MessageEntry>,
        userIntent: String,
        selfProfile: SelfProfile? = null,
    ): List<Map<String, Any>> {
        val name = meta?.displayName ?: "对方"
        val historyStr = history.joinToString("\n") {
            val role = if (it.from == "them") name else "我"
            "$role: ${it.text}"
        }
        val selfProfileBlock = if (selfProfile == null) {
            ""
        } else {
            """
            请保持用户原本的表达风格：
            - 自我总结：${selfProfile.selfSummary}
            - 语气特征：${selfProfile.toneTraits.joinToString("、").ifEmpty { "暂无" }}
            - 避免模式：${selfProfile.avoidPatterns.joinToString("、").ifEmpty { "暂无" }}
            """.trimIndent()
        }
        val system = """
            ${Prompts.GLOBAL}

            # 当前任务：润色用户已经想好的话

            [目标: $name]

            $selfProfileBlock

            关于对方：${buildDossier(meta, dossier)}

            最近对话：
            $historyStr

            用户告诉你他想表达的意思，你要把它润色成 3 种不同语气的中文回复。
            严格遵守上面的 Humanizer 约束（碎片化、口语、情绪先行、少标点）。

            # 不做的事
            - 不输出分析或说明，只返回 JSON
            - 不超过 50 字
            - 不堆叠"哈哈哈""～"等修饰
            - 不重复用户原句结构

            返回 JSON（不要其他文字、不要代码块）：
            {"cards":[
              {"strategy":"直接", "text":"..."},
              {"strategy":"矜持", "text":"..."},
              {"strategy":"半开玩笑", "text":"..."}
            ]}
        """.trimIndent()
        return listOf(
            mapOf("role" to "system", "content" to system),
            mapOf("role" to "user", "content" to "我想表达：$userIntent"),
        )
    }

    private fun buildDossier(meta: ProfileMeta?, dossier: String): String {
        if (meta == null) {
            return dossier.ifBlank { "暂无档案" }
        }
        val parts = mutableListOf<String>()
        if (meta.personalityTags.isNotEmpty()) {
            parts += "personality_tags: ${meta.personalityTags.joinToString("、")}"
        }
        if (meta.interestTags.isNotEmpty()) {
            parts += "interest_tags: ${meta.interestTags.joinToString("、")}"
        }
        if (meta.commStyle.isNotBlank()) {
            parts += "comm_style: ${meta.commStyle}"
        }
        if (meta.riskNotes.isNotBlank()) {
            parts += "risk_notes: ${meta.riskNotes}"
        }
        if (meta.suggestedStrategy.isNotBlank()) {
            parts += "suggested_strategy: ${meta.suggestedStrategy}"
        }
        if (parts.isEmpty()) {
            return dossier.ifBlank { "暂无结构化画像" }
        }
        return parts.joinToString("\n")
    }
}
