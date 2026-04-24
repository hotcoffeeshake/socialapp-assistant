package com.example.social_assistant.ime

object PromptBuilder {
    fun build(
        meta: ProfileMeta?,
        dossier: String,
        history: List<MessageEntry>,
        newContext: String,
    ): List<Map<String, Any>> {
        val name = meta?.displayName ?: "对方"
        val stage = meta?.relationshipStage ?: "不明"
        val historyStr = history.joinToString("\n") {
            val role = if (it.from == "them") name else "我"
            "$role: ${it.text}"
        }
        val system = """
            你是一个中文社交回复助手。用户在和"$name"（关系阶段：$stage）聊天。
            关于对方的档案：
            $dossier

            最近的聊天（已按时间顺序）：
            $historyStr

            用户刚刚收到对方的新消息，你需要生成 3 条风格不同的候选回复。
            必须严格返回以下 JSON 格式（不要任何其他说明文字）：
            {"cards":[
              {"strategy":"<8字以内策略标签，如 顺接/反问/推拉/共情/幽默>", "text":"<回复文本>"},
              {"strategy":"...", "text":"..."},
              {"strategy":"...", "text":"..."}
            ]}
            每条回复 20-60 字，中文，自然口语，不要标点堆砌。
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
    ): List<Map<String, Any>> {
        val name = meta?.displayName ?: "对方"
        val historyStr = history.joinToString("\n") {
            val role = if (it.from == "them") name else "我"
            "$role: ${it.text}"
        }
        val system = """
            用户在和"$name"聊天。关于对方：$dossier

            最近对话：
            $historyStr

            用户告诉你他想表达的意思，你要把它润色成 3 种不同语气的中文回复。
            返回 JSON（不要其他文字）：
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
}
