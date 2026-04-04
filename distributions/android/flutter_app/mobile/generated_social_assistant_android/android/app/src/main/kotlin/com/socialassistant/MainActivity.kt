package com.socialassistant

import android.content.ComponentName
import android.content.Intent
import android.provider.Settings
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

class MainActivity : FlutterActivity() {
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

                        val prefs = getSharedPreferences("social_assistant", MODE_PRIVATE)
                        prefs.edit()
                            .putString("backend_base_url", if (baseUrl.isNotEmpty()) baseUrl else "http://127.0.0.1:8010")
                            .putString("watch_packages", watchPackages)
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
                else -> result.notImplemented()
            }
        }
    }

    private fun isNotificationAccessEnabled(): Boolean {
        val cn = ComponentName(this, NotificationService::class.java)
        val enabled = Settings.Secure.getString(contentResolver, "enabled_notification_listeners") ?: return false
        return enabled.contains(cn.flattenToString())
    }
}
