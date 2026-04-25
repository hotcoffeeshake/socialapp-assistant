import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:http/http.dart' as http;

import '../storage/settings_store.dart';

class LlmClient {
  LlmClient({
    required this.settingsStore,
    http.Client? httpClient,
    this.timeout = const Duration(seconds: 90),
  }) : _httpClient = httpClient ?? http.Client();

  final SettingsStore settingsStore;
  final http.Client _httpClient;
  final Duration timeout;

  Future<Map<String, dynamic>> chat({
    required String systemPrompt,
    required List<Map<String, dynamic>> userMessages,
  }) async {
    final settings = await settingsStore.read();
    final uri = Uri.parse(settings.url);
    final headers = <String, String>{
      'Content-Type': 'application/json; charset=utf-8',
    };
    if (settings.apiKey.isNotEmpty) {
      headers['Authorization'] = 'Bearer ${settings.apiKey}';
    }

    http.Response response;
    try {
      response = await _httpClient
          .post(
            uri,
            headers: headers,
            body: jsonEncode({
              'model': settings.model,
              'messages': [
                {'role': 'system', 'content': systemPrompt},
                ...userMessages,
              ],
            }),
          )
          .timeout(timeout);
    } on TimeoutException {
      throw Exception('LLM 请求超时，请稍后重试');
    } on SocketException catch (error) {
      throw Exception('LLM 网络错误: ${error.message}');
    } catch (error) {
      throw Exception('LLM 请求失败: $error');
    }

    Map<String, dynamic>? envelope;
    try {
      final decoded = jsonDecode(response.body);
      if (decoded is Map<String, dynamic>) {
        envelope = decoded;
      } else if (decoded is Map) {
        envelope = Map<String, dynamic>.from(decoded);
      }
    } catch (_) {
      if (response.statusCode >= 200 && response.statusCode < 300) {
        throw Exception('LLM 返回了不可解析的 JSON');
      }
    }

    if (response.statusCode < 200 || response.statusCode >= 300) {
      throw Exception(_buildHttpError(response, envelope));
    }
    if (envelope == null) {
      throw Exception('LLM 返回为空');
    }

    final content = extractContent(envelope);
    try {
      return parseJsonObject(content);
    } on FormatException catch (error) {
      throw Exception('LLM JSON 解析失败: ${error.message}');
    }
  }

  Future<List<int>> imageToBytes(File file) => file.readAsBytes();

  void dispose() => _httpClient.close();

  static String extractContent(Map<String, dynamic> envelope) {
    if (envelope.containsKey('content')) {
      return _contentToString(envelope['content']);
    }
    final choices = envelope['choices'];
    if (choices is List && choices.isNotEmpty) {
      final first = choices.first;
      if (first is Map<String, dynamic>) {
        final message = first['message'];
        if (message is Map<String, dynamic>) {
          return _contentToString(message['content']);
        }
        if (message is Map) {
          return _contentToString(
              Map<String, dynamic>.from(message)['content']);
        }
      } else if (first is Map) {
        final message = Map<String, dynamic>.from(first)['message'];
        if (message is Map) {
          return _contentToString(
              Map<String, dynamic>.from(message)['content']);
        }
      }
    }
    throw const FormatException('未识别的 LLM 响应 envelope');
  }

  static Map<String, dynamic> parseJsonObject(String raw) {
    final normalized = normalizeJsonPayload(raw);
    final decoded = jsonDecode(normalized);
    if (decoded is Map<String, dynamic>) {
      return decoded;
    }
    if (decoded is Map) {
      return Map<String, dynamic>.from(decoded);
    }
    throw const FormatException('LLM 输出不是 JSON 对象');
  }

  static String normalizeJsonPayload(String raw) {
    final trimmed = raw.trim();
    if (trimmed.isEmpty) {
      throw const FormatException('LLM 输出为空');
    }

    final fenced = RegExp(
      r'```(?:json)?\s*([\s\S]*?)\s*```',
      caseSensitive: false,
    ).firstMatch(trimmed);
    final candidate = fenced?.group(1)?.trim() ?? trimmed;
    if (_looksLikeJson(candidate)) {
      return candidate;
    }

    final start = candidate.indexOf('{');
    final end = candidate.lastIndexOf('}');
    if (start >= 0 && end > start) {
      final sliced = candidate.substring(start, end + 1).trim();
      if (_looksLikeJson(sliced)) {
        return sliced;
      }
    }
    throw const FormatException('未找到可解析的 JSON 代码块');
  }

  static String _contentToString(dynamic content) {
    if (content is String) {
      return content;
    }
    if (content is List) {
      return content.map((part) {
        if (part is Map<String, dynamic>) {
          return (part['text'] ?? '').toString();
        }
        if (part is Map) {
          return (Map<String, dynamic>.from(part)['text'] ?? '').toString();
        }
        return part?.toString() ?? '';
      }).join('\n');
    }
    return content?.toString() ?? '';
  }

  static bool _looksLikeJson(String value) {
    final trimmed = value.trim();
    return trimmed.startsWith('{') && trimmed.endsWith('}');
  }

  String _buildHttpError(
    http.Response response,
    Map<String, dynamic>? envelope,
  ) {
    final error = envelope?['error'];
    if (error is Map) {
      final message = error['message']?.toString().trim();
      if (message != null && message.isNotEmpty) {
        return 'LLM 鉴权/请求失败 (${response.statusCode}): $message';
      }
    }
    final body = response.body.trim();
    if (body.isNotEmpty) {
      return 'LLM 请求失败 (${response.statusCode}): $body';
    }
    return 'LLM 请求失败 (${response.statusCode})';
  }
}
