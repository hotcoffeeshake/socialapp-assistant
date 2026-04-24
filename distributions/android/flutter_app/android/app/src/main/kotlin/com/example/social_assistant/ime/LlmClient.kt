package com.example.social_assistant.ime

import org.json.JSONArray
import org.json.JSONObject
import java.io.OutputStreamWriter
import java.net.HttpURLConnection
import java.net.URL

class LlmClient(
    private val endpoint: String,
    private val apiKey: String,
    private val model: String,
) {
    fun generate(messages: List<Map<String, Any>>): LlmResult {
        val conn = (URL(endpoint).openConnection() as HttpURLConnection).apply {
            requestMethod = "POST"
            connectTimeout = 20_000
            readTimeout = 20_000
            doOutput = true
            setRequestProperty("Content-Type", "application/json; charset=utf-8")
            if (apiKey.isNotBlank()) {
                setRequestProperty("Authorization", "Bearer $apiKey")
            }
        }

        return try {
            val payload = JSONObject().apply {
                put("model", model)
                put(
                    "messages",
                    JSONArray(messages.map { message ->
                        JSONObject().apply {
                            put("role", message["role"])
                            put("content", message["content"])
                        }
                    }),
                )
            }.toString()

            OutputStreamWriter(conn.outputStream, Charsets.UTF_8).use { writer ->
                writer.write(payload)
            }

            val code = conn.responseCode
            val body = readAll(if (code in 200..299) conn.inputStream else conn.errorStream)
            if (code !in 200..299) {
                return LlmResult.Err("HTTP $code")
            }
            parseCards(body)
        } catch (e: Exception) {
            LlmResult.Err(e.message ?: "network error")
        } finally {
            conn.disconnect()
        }
    }

    private fun parseCards(raw: String): LlmResult {
        val root = JSONObject(raw)
        val content = when {
            root.has("content") -> root.getString("content")
            root.has("choices") -> {
                val choice = root.getJSONArray("choices").getJSONObject(0)
                choice.getJSONObject("message").getString("content")
            }

            else -> return LlmResult.Err("unknown response shape")
        }

        val start = content.indexOf('{')
        val end = content.lastIndexOf('}')
        if (start < 0 || end <= start) {
            return LlmResult.Err("no json in content")
        }

        val inner = JSONObject(content.substring(start, end + 1))
        val arr = inner.getJSONArray("cards")
        val cards = (0 until arr.length()).map {
            val o = arr.getJSONObject(it)
            Candidate(
                strategy = o.getString("strategy"),
                text = o.getString("text"),
            )
        }
        if (cards.size < 3) {
            return LlmResult.Err("expected 3 cards, got ${cards.size}")
        }
        return LlmResult.Ok(cards.take(3))
    }

    private fun readAll(stream: java.io.InputStream?): String {
        if (stream == null) {
            return ""
        }
        return stream.bufferedReader().use { it.readText() }
    }
}
