package com.example.social_assistant.ime

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

data class ProfileMeta(
    val id: String,
    val displayName: String,
    val relationshipStage: String?,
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
    private val root: File = File(context.filesDir, "social_shared")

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
            id = j.getString("id"),
            displayName = j.getString("display_name"),
            relationshipStage = j.optString("relationship_stage")
                .takeIf { it.isNotEmpty() && it != "null" },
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
                url = "https://love-train.vercel.app/api/chat",
                apiKey = "",
                model = "claude-haiku-4-5-20251001",
            )
        }
        val j = JSONObject(f.readText())
        return LlmSettings(
            url = j.optString("llm_url", "https://love-train.vercel.app/api/chat"),
            apiKey = j.optString("llm_key", ""),
            model = j.optString("llm_model", "claude-haiku-4-5-20251001"),
        )
    }
}
