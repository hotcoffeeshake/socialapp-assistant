package com.socialassistant

import android.app.Notification
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import android.util.Log
import org.json.JSONObject
import java.io.OutputStreamWriter
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.Executors

class NotificationService : NotificationListenerService() {
    private val executor = Executors.newSingleThreadExecutor()

    override fun onNotificationPosted(sbn: StatusBarNotification?) {
        if (sbn == null) return

        val packageName = sbn.packageName ?: return
        val prefs = getSharedPreferences("social_assistant", MODE_PRIVATE)
        val watchCsv = prefs.getString(
            "watch_packages",
            "com.tinder,com.bumble.app,com.soul.android,io.tandem.app"
        ) ?: ""
        val watchSet = watchCsv.split(",").map { it.trim() }.filter { it.isNotEmpty() }.toSet()
        if (watchSet.isNotEmpty() && !watchSet.contains(packageName)) {
            return
        }

        val extras = sbn.notification.extras
        val title = extras?.getCharSequence(Notification.EXTRA_TITLE)?.toString() ?: ""
        val text = extras?.getCharSequence(Notification.EXTRA_TEXT)?.toString() ?: ""

        val baseUrl = prefs.getString("backend_base_url", "http://127.0.0.1:8010") ?: "http://127.0.0.1:8010"
        val profileId = if (title.isNotBlank()) title else "android_unknown"

        val payload = JSONObject().apply {
            put("package_name", packageName)
            put("profile_id", profileId)
            put("notification_title", title)
            put("notification_text", text)
        }

        executor.execute {
            try {
                val conn = URL("$baseUrl/watch/trigger").openConnection() as HttpURLConnection
                conn.requestMethod = "POST"
                conn.setRequestProperty("Content-Type", "application/json")
                conn.connectTimeout = 5000
                conn.readTimeout = 10000
                conn.doOutput = true
                OutputStreamWriter(conn.outputStream).use { writer ->
                    writer.write(payload.toString())
                }
                val code = conn.responseCode
                Log.i("NotificationService", "watch/trigger code=$code pkg=$packageName")
                conn.disconnect()
            } catch (e: Exception) {
                Log.e("NotificationService", "watch/trigger failed", e)
            }
        }
    }

    override fun onDestroy() {
        super.onDestroy()
        executor.shutdown()
    }
}
