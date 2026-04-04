import 'package:flutter/services.dart';

class NativeBridge {
  static const MethodChannel _channel =
      MethodChannel('social_assistant/settings');

  static Future<void> syncSettings({
    required String backendBaseUrl,
    required List<String> watchPackages,
    required int pollIntervalSeconds,
    required String approvalMode,
  }) async {
    await _channel.invokeMethod<void>('syncSettings', {
      'backend_base_url': backendBaseUrl,
      'watch_packages': watchPackages,
      'poll_interval_seconds': pollIntervalSeconds,
      'approval_mode': approvalMode,
    });
  }

  static Future<bool> isNotificationAccessEnabled() async {
    final value =
        await _channel.invokeMethod<bool>('isNotificationAccessEnabled');
    return value == true;
  }

  static Future<void> openNotificationAccessSettings() async {
    await _channel.invokeMethod<void>('openNotificationAccessSettings');
  }

  static Future<Map<String, dynamic>?>
      consumePendingApprovalJumpTarget() async {
    final raw = await _channel.invokeMethod<Map<dynamic, dynamic>?>(
        'consumePendingApprovalJumpTarget');
    if (raw == null) return null;
    return raw.map((k, v) => MapEntry(k.toString(), v));
  }
}
