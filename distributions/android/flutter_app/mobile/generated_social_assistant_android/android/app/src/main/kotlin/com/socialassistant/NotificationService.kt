package com.socialassistant

import android.Manifest
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Intent
import android.content.pm.PackageManager
import android.os.Build
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import android.util.Log
import androidx.core.app.NotificationCompat
import org.json.JSONArray
import org.json.JSONObject
import java.io.OutputStreamWriter
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.Executors
import java.util.concurrent.ScheduledFuture
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean

class NotificationService : NotificationListenerService() {
    private val executor = Executors.newSingleThreadScheduledExecutor()
    private var approvalPollFuture: ScheduledFuture<*>? = null
    private var currentPollIntervalSeconds: Int = -1
    private val approvalPollInFlight = AtomicBoolean(false)

    companion object {
        private const val TAG = "NotificationService"
        private const val PREFS = "social_assistant"
        private const val DEFAULT_BASE_URL = "http://127.0.0.1:8010"
        private const val DEFAULT_WATCH_PACKAGES = "com.tinder,com.bumble.app,com.soul.android,io.tandem.app"
        private const val PREF_BASE_URL = "backend_base_url"
        private const val PREF_WATCH_PACKAGES = "watch_packages"
        private const val PREF_POLL_INTERVAL = "poll_interval_seconds"
        private const val PREF_APPROVAL_MODE = "approval_mode"
        private const val PREF_NOTIFY_BASELINE_READY = "approval_notify_baseline_ready"
        private const val PREF_NOTIFY_LAST_SEEN_TURN_ID = "approval_notify_last_seen_turn_id"
        private const val APPROVAL_CHANNEL_ID = "approval_drafts_channel"
        private const val APPROVAL_CHANNEL_NAME = "待审批提醒"
        private const val APPROVAL_CHANNEL_DESC = "模式B生成新待审批草稿时提醒"
    }

    override fun onListenerConnected() {
        super.onListenerConnected()
        scheduleOrRefreshApprovalPoller(force = true)
        executor.execute { pollApprovalsAndNotify() }
    }

    override fun onNotificationPosted(sbn: StatusBarNotification?) {
        if (sbn == null) return

        val packageName = sbn.packageName ?: return
        val prefs = getSharedPreferences(PREFS, MODE_PRIVATE)
        val watchCsv = prefs.getString(PREF_WATCH_PACKAGES, DEFAULT_WATCH_PACKAGES) ?: ""
        val watchSet = watchCsv.split(",").map { it.trim() }.filter { it.isNotEmpty() }.toSet()
        if (watchSet.isNotEmpty() && !watchSet.contains(packageName)) {
            return
        }

        val extras = sbn.notification.extras
        val title = extras?.getCharSequence(Notification.EXTRA_TITLE)?.toString() ?: ""
        val text = extras?.getCharSequence(Notification.EXTRA_TEXT)?.toString() ?: ""
        val baseUrl = readBaseUrl()
        val profileId = if (title.isNotBlank()) title else "android_unknown"

        val payload = JSONObject().apply {
            put("package_name", packageName)
            put("profile_id", profileId)
            put("notification_title", title)
            put("notification_text", text)
        }

        executor.execute {
            postWatchTrigger(baseUrl, packageName, payload)
            scheduleOrRefreshApprovalPoller(force = false)
            pollApprovalsAndNotify()
        }
    }

    override fun onListenerDisconnected() {
        super.onListenerDisconnected()
        approvalPollFuture?.cancel(false)
        approvalPollFuture = null
        currentPollIntervalSeconds = -1
    }

    override fun onDestroy() {
        super.onDestroy()
        approvalPollFuture?.cancel(false)
        executor.shutdownNow()
    }

    @Synchronized
    private fun scheduleOrRefreshApprovalPoller(force: Boolean) {
        val intervalSeconds = readPollIntervalSeconds()
        if (!force &&
            intervalSeconds == currentPollIntervalSeconds &&
            approvalPollFuture != null &&
            approvalPollFuture?.isCancelled == false
        ) {
            return
        }
        approvalPollFuture?.cancel(false)
        currentPollIntervalSeconds = intervalSeconds
        approvalPollFuture = executor.scheduleWithFixedDelay(
            {
                try {
                    pollApprovalsAndNotify()
                } catch (e: Exception) {
                    Log.e(TAG, "approval poll failed", e)
                }
            },
            intervalSeconds.toLong(),
            intervalSeconds.toLong(),
            TimeUnit.SECONDS
        )
        Log.i(TAG, "approval poll interval=${intervalSeconds}s")
    }

    private fun postWatchTrigger(baseUrl: String, packageName: String, payload: JSONObject) {
        try {
            val conn = URL("${baseUrl.trimEnd('/')}/watch/trigger").openConnection() as HttpURLConnection
            conn.requestMethod = "POST"
            conn.setRequestProperty("Content-Type", "application/json")
            conn.connectTimeout = 5000
            conn.readTimeout = 10000
            conn.doOutput = true
            OutputStreamWriter(conn.outputStream).use { writer ->
                writer.write(payload.toString())
            }
            val code = conn.responseCode
            Log.i(TAG, "watch/trigger code=$code pkg=$packageName")
            conn.disconnect()
        } catch (e: Exception) {
            Log.e(TAG, "watch/trigger failed", e)
        }
    }

    private fun pollApprovalsAndNotify() {
        if (!approvalPollInFlight.compareAndSet(false, true)) {
            return
        }
        try {
            val baseUrl = readBaseUrl()
            val prefs = getSharedPreferences(PREFS, MODE_PRIVATE)
            val modeRaw = prefs.getString(PREF_APPROVAL_MODE, "B") ?: "B"
            val isModeB = modeRaw.equals("B", ignoreCase = true) ||
                modeRaw.equals("MODE_B", ignoreCase = true)
            if (!isModeB) {
                prefs.edit()
                    .putBoolean(PREF_NOTIFY_BASELINE_READY, false)
                    .putInt(PREF_NOTIFY_LAST_SEEN_TURN_ID, 0)
                    .apply()
                return
            }

            val approvals = httpGetJson(
                "${baseUrl.trimEnd('/')}/approvals?limit=200&cleanup_stale=false"
            ) ?: return
            val items = approvals.optJSONArray("items") ?: JSONArray()
            if (items.length() == 0) {
                prefs.edit()
                    .putBoolean(PREF_NOTIFY_BASELINE_READY, true)
                    .putInt(PREF_NOTIFY_LAST_SEEN_TURN_ID, 0)
                    .apply()
                return
            }

            var latestTurnId = 0
            var latestItem: JSONObject? = null
            for (i in 0 until items.length()) {
                val item = items.optJSONObject(i) ?: continue
                val tid = parseTurnId(item)
                if (tid > latestTurnId) {
                    latestTurnId = tid
                    latestItem = item
                }
            }
            if (latestTurnId <= 0 || latestItem == null) {
                return
            }

            val baselineReady = prefs.getBoolean(PREF_NOTIFY_BASELINE_READY, false)
            val lastSeen = prefs.getInt(PREF_NOTIFY_LAST_SEEN_TURN_ID, 0)
            if (!baselineReady) {
                prefs.edit()
                    .putBoolean(PREF_NOTIFY_BASELINE_READY, true)
                    .putInt(PREF_NOTIFY_LAST_SEEN_TURN_ID, latestTurnId)
                    .apply()
                return
            }
            if (latestTurnId <= lastSeen) {
                return
            }
            prefs.edit().putInt(PREF_NOTIFY_LAST_SEEN_TURN_ID, latestTurnId).apply()
            notifyPendingApproval(latestTurnId, latestItem)
        } finally {
            approvalPollInFlight.set(false)
        }
    }

    private fun notifyPendingApproval(turnId: Int, item: JSONObject) {
        val profileId = item.optString("profile_id", "").trim()
        if (profileId.isEmpty()) return
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            val granted = checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) ==
                PackageManager.PERMISSION_GRANTED
            if (!granted) {
                Log.w(TAG, "POST_NOTIFICATIONS not granted; skip notify")
                return
            }
        }

        val incoming = item.optString("incoming_text", "").trim()
        val preview = buildPreview(incoming)
        val content = "$profileId：$preview"

        val intent = Intent(this, MainActivity::class.java).apply {
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP)
            putExtra("approval_profile_id", profileId)
            putExtra("approval_turn_id", turnId)
        }
        val pendingIntentFlags = PendingIntent.FLAG_UPDATE_CURRENT or
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) PendingIntent.FLAG_IMMUTABLE else 0
        val pendingIntent = PendingIntent.getActivity(
            this,
            turnId,
            intent,
            pendingIntentFlags
        )

        ensureApprovalChannel()
        val nm = getSystemService(NotificationManager::class.java)
        val notification = NotificationCompat.Builder(this, APPROVAL_CHANNEL_ID)
            .setSmallIcon(android.R.drawable.stat_notify_chat)
            .setContentTitle("新待审批回复")
            .setContentText(content)
            .setStyle(NotificationCompat.BigTextStyle().bigText(content))
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .setAutoCancel(true)
            .setOnlyAlertOnce(true)
            .setContentIntent(pendingIntent)
            .build()
        nm.notify(turnId, notification)
        Log.i(TAG, "approval notify turn_id=$turnId profile_id=$profileId")
    }

    private fun ensureApprovalChannel() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.O) return
        val nm = getSystemService(NotificationManager::class.java)
        val channel = NotificationChannel(
            APPROVAL_CHANNEL_ID,
            APPROVAL_CHANNEL_NAME,
            NotificationManager.IMPORTANCE_HIGH
        ).apply {
            description = APPROVAL_CHANNEL_DESC
        }
        nm.createNotificationChannel(channel)
    }

    private fun parseTurnId(item: JSONObject): Int {
        val raw = item.opt("turn_id") ?: return -1
        return when (raw) {
            is Number -> raw.toInt()
            is String -> raw.toIntOrNull() ?: -1
            else -> -1
        }
    }

    private fun buildPreview(rawIncoming: String): String {
        val normalized = rawIncoming
            .replace("\n", " ")
            .replace(Regex("^\\[(对方|other)]\\s*[::：]\\s*", RegexOption.IGNORE_CASE), "")
            .trim()
        if (normalized.isEmpty()) return "你有新的待审批草稿，点击查看"
        return if (normalized.length > 32) "${normalized.substring(0, 32)}…" else normalized
    }

    private fun httpGetJson(url: String): JSONObject? {
        var conn: HttpURLConnection? = null
        return try {
            conn = URL(url).openConnection() as HttpURLConnection
            conn.requestMethod = "GET"
            conn.connectTimeout = 5000
            conn.readTimeout = 10000
            val code = conn.responseCode
            if (code !in 200..299) {
                Log.w(TAG, "GET $url failed code=$code")
                null
            } else {
                val body = conn.inputStream.bufferedReader().use { it.readText() }
                JSONObject(body)
            }
        } catch (e: Exception) {
            Log.w(TAG, "GET $url failed: ${e.message}")
            null
        } finally {
            conn?.disconnect()
        }
    }

    private fun readBaseUrl(): String {
        val prefs = getSharedPreferences(PREFS, MODE_PRIVATE)
        val raw = prefs.getString(PREF_BASE_URL, DEFAULT_BASE_URL)?.trim().orEmpty()
        return if (raw.isNotEmpty()) raw else DEFAULT_BASE_URL
    }

    private fun readPollIntervalSeconds(): Int {
        val prefs = getSharedPreferences(PREFS, MODE_PRIVATE)
        return prefs.getInt(PREF_POLL_INTERVAL, 60).coerceIn(1, 3600)
    }
}
