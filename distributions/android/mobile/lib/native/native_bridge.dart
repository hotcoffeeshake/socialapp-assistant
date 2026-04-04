import 'package:flutter/services.dart';

class NativeBridge {
  static const MethodChannel _channel = MethodChannel('social_assistant/settings');

  static Future<void> syncSettings({
    required String backendBaseUrl,
    required List<String> watchPackages,
  }) async {
    await _channel.invokeMethod<void>('syncSettings', {
      'backend_base_url': backendBaseUrl,
      'watch_packages': watchPackages,
    });
  }

  static Future<bool> isNotificationAccessEnabled() async {
    final value = await _channel.invokeMethod<bool>('isNotificationAccessEnabled');
    return value == true;
  }

  static Future<void> openNotificationAccessSettings() async {
    await _channel.invokeMethod<void>('openNotificationAccessSettings');
  }
}
