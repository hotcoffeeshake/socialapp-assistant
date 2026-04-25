import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:social_assistant/api/llm_client.dart';
import 'package:social_assistant/storage/paths.dart';
import 'package:social_assistant/storage/settings_store.dart';

void main() {
  late Directory tmp;
  late SharedPaths paths;
  late SettingsStore settingsStore;

  setUp(() async {
    tmp = await Directory.systemTemp.createTemp('llm_client');
    paths = SharedPaths(root: tmp.path);
    settingsStore = SettingsStore(paths: paths);
    await settingsStore.write(
      const LlmSettings(
        url: 'https://example.com/api/chat',
        apiKey: 'test-key',
        model: 'test-model',
      ),
    );
  });

  tearDown(() async => tmp.delete(recursive: true));

  test('parses content envelope with fenced json', () async {
    final client = LlmClient(
      settingsStore: settingsStore,
      httpClient: MockClient((request) async {
        expect(request.headers['Authorization'], 'Bearer test-key');
        return http.Response(
          jsonEncode({
            'content': '''```json
{"self_summary":"像本人","tone_traits":["克制"],"vocab_examples":["哈哈"],"avoid_patterns":["油腻"]}
```''',
          }),
          200,
        );
      }),
    );

    final result = await client.chat(
      systemPrompt: 'system',
      userMessages: const [
        {'role': 'user', 'content': 'hello'},
      ],
    );

    expect(result['self_summary'], '像本人');
    expect(result['tone_traits'], const ['克制']);
    client.dispose();
  });

  test('parses choices envelope', () async {
    final client = LlmClient(
      settingsStore: settingsStore,
      httpClient: MockClient((request) async {
        return http.Response(
          jsonEncode({
            'choices': [
              {
                'message': {
                  'content':
                      '{"dossier":{"personality_tags":["慢热"],"interest_tags":["摄影"],"comm_style":"先接再问","risk_notes":"避免太冲","suggested_strategy":"reflective_probe"}}',
                },
              },
            ],
          }),
          200,
        );
      }),
    );

    final result = await client.chat(
      systemPrompt: 'system',
      userMessages: const [
        {'role': 'user', 'content': 'hello'},
      ],
    );

    final dossier = Map<String, dynamic>.from(result['dossier'] as Map);
    expect(dossier['personality_tags'], const ['慢热']);
    expect(dossier['suggested_strategy'], 'reflective_probe');
    client.dispose();
  });
}
