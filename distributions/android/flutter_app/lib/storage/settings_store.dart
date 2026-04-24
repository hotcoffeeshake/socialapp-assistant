import 'dart:convert';
import 'dart:io';

import 'paths.dart';

class LlmSettings {
  const LlmSettings({
    required this.url,
    required this.apiKey,
    required this.model,
  });

  final String url;
  final String apiKey;
  final String model;

  Map<String, dynamic> toJson() => {
        'llm_url': url,
        'llm_key': apiKey,
        'llm_model': model,
      };

  factory LlmSettings.fromJson(Map<String, dynamic> json) => LlmSettings(
        url: json['llm_url'] as String? ??
            'https://love-train.vercel.app/api/chat',
        apiKey: json['llm_key'] as String? ?? '',
        model: json['llm_model'] as String? ?? 'claude-haiku-4-5-20251001',
      );
}

class SettingsStore {
  SettingsStore({required this.paths});

  final SharedPaths paths;

  String get _settingsFile => '${paths.root}/settings.json';

  Future<LlmSettings> read() async {
    final file = File(_settingsFile);
    if (!await file.exists()) {
      return const LlmSettings(
        url: 'https://love-train.vercel.app/api/chat',
        apiKey: '',
        model: 'claude-haiku-4-5-20251001',
      );
    }
    return LlmSettings.fromJson(
      jsonDecode(await file.readAsString()) as Map<String, dynamic>,
    );
  }

  Future<void> write(LlmSettings settings) async {
    final file = File(_settingsFile);
    await file.parent.create(recursive: true);
    await file.writeAsString(jsonEncode(settings.toJson()));
  }
}
