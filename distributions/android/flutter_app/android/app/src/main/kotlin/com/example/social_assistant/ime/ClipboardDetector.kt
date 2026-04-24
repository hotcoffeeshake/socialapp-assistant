package com.example.social_assistant.ime

import android.content.ClipboardManager
import android.content.Context
import java.security.MessageDigest

class ClipboardDetector(context: Context) {
    private val cm = context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
    private var lastHash: String? = null
    private var lastTs: Long = 0

    fun consumeNew(): String? {
        val item = cm.primaryClip?.getItemAt(0) ?: return null
        val text = item.text?.toString()?.trim().orEmpty()
        if (text.length < 2) {
            return null
        }
        val hash = sha256(text)
        val now = System.currentTimeMillis()
        if (hash == lastHash && now - lastTs < 5 * 60_000) {
            return null
        }
        lastHash = hash
        lastTs = now
        return text
    }

    private fun sha256(s: String): String {
        val md = MessageDigest.getInstance("SHA-256")
        return md.digest(s.toByteArray()).joinToString("") { "%02x".format(it) }
    }
}
