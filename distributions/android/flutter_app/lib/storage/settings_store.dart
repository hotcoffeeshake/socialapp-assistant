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
            'https://www.xenodia.xyz/v1/chat/completions',
        apiKey: json['llm_key'] as String? ?? '',
        model: json['llm_model'] as String? ?? 'gpt-5.4',
      );
}

class SettingsStore {
  SettingsStore({required this.paths});

  final SharedPaths paths;

  Future<LlmSettings> read() async {
    final file = File(paths.settingsFile);
    if (!await file.exists()) {
      return const LlmSettings(
        url: 'https://www.xenodia.xyz/v1/chat/completions',
        apiKey: '',
        model: 'gpt-5.4',
      );
    }
    return LlmSettings.fromJson(
      jsonDecode(await file.readAsString()) as Map<String, dynamic>,
    );
  }

  Future<void> write(LlmSettings settings) async {
    final file = File(paths.settingsFile);
    await file.parent.create(recursive: true);
    await file.writeAsString(jsonEncode(settings.toJson()));
  }
}
