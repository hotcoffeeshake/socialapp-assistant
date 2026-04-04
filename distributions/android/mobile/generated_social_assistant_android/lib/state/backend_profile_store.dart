import 'package:shared_preferences/shared_preferences.dart';

enum BackendTarget { local, cloud }

class BackendProfile {
  BackendProfile({
    required this.localBaseUrl,
    required this.cloudBaseUrl,
    required this.activeTarget,
  });

  final String localBaseUrl;
  final String cloudBaseUrl;
  final BackendTarget activeTarget;

  String get activeBaseUrl => activeTarget == BackendTarget.cloud ? cloudBaseUrl : localBaseUrl;
}

class BackendProfileStore {
  static const String _keyLocalUrl = 'backend_local_url';
  static const String _keyCloudUrl = 'backend_cloud_url';
  static const String _keyActiveTarget = 'backend_active_target';

  static const String defaultLocalUrl = 'http://127.0.0.1:8010';
  static const String defaultCloudUrl = '';

  Future<BackendProfile> load() async {
    final prefs = await SharedPreferences.getInstance();
    final local = (prefs.getString(_keyLocalUrl) ?? defaultLocalUrl).trim();
    final cloud = (prefs.getString(_keyCloudUrl) ?? defaultCloudUrl).trim();
    final activeRaw = (prefs.getString(_keyActiveTarget) ?? 'local').trim().toLowerCase();
    final active = activeRaw == 'cloud' ? BackendTarget.cloud : BackendTarget.local;
    return BackendProfile(
      localBaseUrl: local.isEmpty ? defaultLocalUrl : local,
      cloudBaseUrl: cloud,
      activeTarget: active,
    );
  }

  Future<void> save({
    required String localBaseUrl,
    required String cloudBaseUrl,
    required BackendTarget activeTarget,
  }) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_keyLocalUrl, localBaseUrl.trim());
    await prefs.setString(_keyCloudUrl, cloudBaseUrl.trim());
    await prefs.setString(_keyActiveTarget, activeTarget == BackendTarget.cloud ? 'cloud' : 'local');
  }
}
