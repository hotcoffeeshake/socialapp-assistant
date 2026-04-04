package com.socialassistant

import android.content.ComponentName
import android.content.Intent
import android.os.Bundle
import android.provider.Settings
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

class MainActivity : FlutterActivity() {
    private var pendingApprovalJumpTarget: Map<String, Any>? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        captureApprovalJumpTarget(intent)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        captureApprovalJumpTarget(intent)
    }

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)

        MethodChannel(
            flutterEngine.dartExecutor.binaryMessenger,
            "social_assistant/settings"
        ).setMethodCallHandler { call, result ->
            when (call.method) {
                "syncSettings" -> {
                    try {
                        val args = call.arguments as? Map<*, *> ?: emptyMap<String, Any>()
                        val baseUrl = (args["backend_base_url"] as? String)?.trim().orEmpty()
                        val watchPackagesRaw = args["watch_packages"] as? List<*>
                        val watchPackages = (watchPackagesRaw ?: emptyList<Any>())
                            .mapNotNull { it as? String }
                            .map { it.trim() }
                            .filter { it.isNotEmpty() }
                            .joinToString(",")
                        val pollIntervalRaw = args["poll_interval_seconds"]
                        val pollIntervalSeconds = when (pollIntervalRaw) {
                            is Number -> pollIntervalRaw.toInt()
                            is String -> pollIntervalRaw.toIntOrNull() ?: 60
                            else -> 60
                        }.coerceIn(1, 3600)
                        val approvalModeRaw = (args["approval_mode"] as? String)?.trim().orEmpty()
                        val approvalMode = when {
                            approvalModeRaw.equals("A", ignoreCase = true) ||
                                approvalModeRaw.equals("MODE_A", ignoreCase = true) -> "A"
                            approvalModeRaw.equals("B", ignoreCase = true) ||
                                approvalModeRaw.equals("MODE_B", ignoreCase = true) -> "B"
                            else -> "B"
                        }

                        val prefs = getSharedPreferences("social_assistant", MODE_PRIVATE)
                        prefs.edit()
                            .putString("backend_base_url", if (baseUrl.isNotEmpty()) baseUrl else "http://127.0.0.1:8010")
                            .putString("watch_packages", watchPackages)
                            .putInt("poll_interval_seconds", pollIntervalSeconds)
                            .putString("approval_mode", approvalMode)
                            .apply()
                        result.success(true)
                    } catch (e: Exception) {
                        result.error("sync_failed", e.message, null)
                    }
                }
                "isNotificationAccessEnabled" -> {
                    result.success(isNotificationAccessEnabled())
                }
                "openNotificationAccessSettings" -> {
                    try {
                        val intent = Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS)
                        intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                        startActivity(intent)
                        result.success(true)
                    } catch (e: Exception) {
                        result.error("open_settings_failed", e.message, null)
                    }
                }
                "consumePendingApprovalJumpTarget" -> {
                    val out = pendingApprovalJumpTarget
                    pendingApprovalJumpTarget = null
                    result.success(out)
                }
                else -> result.notImplemented()
            }
        }
    }

    private fun captureApprovalJumpTarget(intent: Intent?) {
        val i = intent ?: return
        val profileId = i.getStringExtra("approval_profile_id")?.trim().orEmpty()
        if (profileId.isEmpty()) return
        val turnIdRaw = i.getIntExtra("approval_turn_id", -1)
        pendingApprovalJumpTarget = mutableMapOf<String, Any>(
            "profile_id" to profileId
        ).apply {
            if (turnIdRaw > 0) {
                put("turn_id", turnIdRaw)
            }
        }
    }

    private fun isNotificationAccessEnabled(): Boolean {
        val cn = ComponentName(this, NotificationService::class.java)
        val enabled = Settings.Secure.getString(contentResolver, "enabled_notification_listeners") ?: return false
        return enabled.contains(cn.flattenToString())
    }
}
