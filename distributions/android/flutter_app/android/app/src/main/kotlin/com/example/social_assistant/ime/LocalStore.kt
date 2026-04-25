package com.example.social_assistant.ime

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

data class ProfileMeta(
    val id: String,
    val displayName: String,
    val relationshipStage: String?,
    val personalityTags: List<String>,
    val interestTags: List<String>,
    val commStyle: String,
    val riskNotes: String,
    val suggestedStrategy: String,
    val icebreakers: List<IcebreakerEntry>,
)

data class IcebreakerEntry(
    val draft: String,
    val reason: String,
    val style: String,
)

data class SelfProfile(
    val selfSummary: String,
    val toneTraits: List<String>,
    val avoidPatterns: List<String>,
)

data class MessageEntry(
    val ts: String,
    val from: String,
    val text: String,
    val source: String,
)

data class LlmSettings(
    val url: String,
    val apiKey: String,
    val model: String,
)

class LocalStore(context: Context) {
    // Flutter path_provider.getApplicationDocumentsDirectory() 在 Android 上是
    // <dataDir>/app_flutter（注意：是 dataDir 不是 filesDir，filesDir 是 dataDir 的子目录）。
    // 用 filesDir.parentFile 兼容老 API。
    private val root: File =
        File(context.filesDir.parentFile, "app_flutter/social_shared")

    fun currentProfileId(): String? {
        val f = File(root, "current_profile_id")
        if (!f.exists()) return null
        val s = f.readText().trim()
        return if (s.isEmpty()) null else s
    }

    fun recentProfileIds(): List<String> {
        val f = File(root, "recent_profile_ids")
        if (!f.exists()) return emptyList()
        val arr = JSONArray(f.readText())
        return (0 until arr.length()).map { arr.getString(it) }
    }

    fun profileMeta(id: String): ProfileMeta? {
        val f = File(root, "profiles/$id/meta.json")
        if (!f.exists()) return null
        val j = JSONObject(f.readText())
        return ProfileMeta(
            id = j.optString("id", id),
            displayName = j.optString("display_name", id),
            relationshipStage = j.optString("relationship_stage")
                .takeIf { it.isNotEmpty() && it != "null" },
            personalityTags = j.optStringList("personality_tags"),
            interestTags = j.optStringList("interest_tags"),
            commStyle = j.optString("comm_style", ""),
            riskNotes = j.optString("risk_notes", ""),
            suggestedStrategy = j.optString("suggested_strategy", ""),
            icebreakers = j.optJsonArray("icebreakers")?.let { arr ->
                (0 until arr.length()).mapNotNull { index ->
                    val item = arr.opt(index)
                    when (item) {
                        is JSONObject -> IcebreakerEntry(
                            draft = item.optString("draft", item.optString("text", "")),
                            reason = item.optString("reason", ""),
                            style = item.optString("style", ""),
                        )

                        is String -> IcebreakerEntry(
                            draft = item,
                            reason = "",
                            style = "",
                        )

                        else -> null
                    }
                }
            } ?: emptyList(),
        )
    }

    fun dossier(id: String): String {
        val f = File(root, "profiles/$id/dossier.md")
        return if (f.exists()) f.readText() else ""
    }

    fun recentMessages(id: String, limit: Int = 20): List<MessageEntry> {
        val f = File(root, "profiles/$id/messages.jsonl")
        if (!f.exists()) return emptyList()
        val lines = f.readLines().filter { it.isNotBlank() }
        val tail = if (lines.size > limit) lines.subList(lines.size - limit, lines.size) else lines
        return tail.map {
            val j = JSONObject(it)
            MessageEntry(
                ts = j.getString("ts"),
                from = j.getString("from"),
                text = j.getString("text"),
                source = j.getString("source"),
            )
        }
    }

    fun appendMessage(id: String, entry: MessageEntry) {
        val dir = File(root, "profiles/$id")
        dir.mkdirs()
        val f = File(dir, "messages.jsonl")
        val obj = JSONObject().apply {
            put("ts", entry.ts)
            put("from", entry.from)
            put("text", entry.text)
            put("source", entry.source)
        }
        f.appendText(obj.toString() + "\n")
    }

    fun setCurrentProfileId(id: String?) {
        root.mkdirs()
        File(root, "current_profile_id").writeText(id.orEmpty())
    }

    fun pushRecentProfile(id: String) {
        root.mkdirs()
        val current = recentProfileIds().toMutableList()
        current.remove(id)
        current.add(0, id)
        while (current.size > 3) {
            current.removeAt(current.size - 1)
        }
        val arr = JSONArray()
        current.forEach { arr.put(it) }
        File(root, "recent_profile_ids").writeText(arr.toString())
    }

    fun settings(): LlmSettings {
        val f = File(root, "settings.json")
        if (!f.exists()) {
            return LlmSettings(
                url = "https://www.xenodia.xyz/v1/chat/completions",
                apiKey = "",
                model = "gpt-5.4",
            )
        }
        val j = JSONObject(f.readText())
        return LlmSettings(
            url = j.optString("llm_url", "https://www.xenodia.xyz/v1/chat/completions"),
            apiKey = j.optString("llm_key", ""),
            model = j.optString("llm_model", "gpt-5.4"),
        )
    }

    fun selfProfile(): SelfProfile? {
        val f = File(root, "self_profile.json")
        if (!f.exists()) return null
        val j = JSONObject(f.readText())
        return SelfProfile(
            selfSummary = j.optString("self_summary", ""),
            toneTraits = j.optStringList("tone_traits"),
            avoidPatterns = j.optStringList("avoid_patterns"),
        )
    }
}

private fun JSONObject.optStringList(key: String): List<String> {
    val arr = optJsonArray(key) ?: return emptyList()
    return (0 until arr.length()).mapNotNull { index ->
        arr.opt(index)?.toString()?.trim()?.takeIf { it.isNotEmpty() }
    }
}

private fun JSONObject.optJsonArray(key: String): JSONArray? {
    val value = opt(key)
    return if (value is JSONArray) value else null
}
