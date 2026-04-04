import 'dart:convert';

import 'package:http/http.dart' as http;

class ApiClient {
  ApiClient({String? baseUrl}) : baseUrl = baseUrl ?? 'http://127.0.0.1:8010';

  String baseUrl;

  Uri _u(String path, [Map<String, String>? query]) =>
      Uri.parse('$baseUrl$path').replace(queryParameters: query);

  Future<bool> ping() async {
    final resp = await http.get(_u('/healthz'));
    return resp.statusCode >= 200 && resp.statusCode < 300;
  }

  Future<Map<String, dynamic>> getSettings() async {
    final resp = await http.get(_u('/settings'));
    _ensureOk(resp);
    return jsonDecode(resp.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> putSettings(Map<String, dynamic> payload) async {
    final resp = await http.put(
      _u('/settings'),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode(payload),
    );
    _ensureOk(resp);
    return jsonDecode(resp.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> getCurrentDraft() async {
    final resp = await http.get(_u('/drafts/current'));
    _ensureOk(resp);
    return jsonDecode(resp.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> listApprovals({
    String? profileId,
    int limit = 20,
    bool cleanupStale = true,
  }) async {
    final q = <String, String>{
      'limit': '$limit',
      'cleanup_stale': cleanupStale ? 'true' : 'false',
    };
    if ((profileId ?? '').trim().isNotEmpty) {
      q['profile_id'] = profileId!.trim();
    }
    final resp = await http.get(_u('/approvals', q));
    _ensureOk(resp);
    return jsonDecode(resp.body) as Map<String, dynamic>;
  }

  Future<List<Map<String, dynamic>>> getApprovals() async {
    final r = await listApprovals();
    final raw = ((r['items'] as List?) ?? <dynamic>[])
        .whereType<Map>()
        .map((e) => e.cast<String, dynamic>())
        .toList();
    return raw
        .map((item) => {
              ...item,
              'approval_status':
                  (item['approval_status'] ?? item['status'] ?? 'pending')
                      .toString(),
              'status':
                  (item['status'] ?? item['approval_status'] ?? 'pending')
                      .toString(),
            })
        .toList();
  }

  Future<Map<String, dynamic>> cleanupApprovals({String? profileId}) async {
    final q = <String, String>{};
    if ((profileId ?? '').trim().isNotEmpty) {
      q['profile_id'] = profileId!.trim();
    }
    final resp = await http.post(_u('/approvals/cleanup', q));
    _ensureOk(resp);
    return jsonDecode(resp.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> fillDraft({
    required int turnId,
    String? finalReply,
  }) async {
    final payload = <String, dynamic>{'turn_id': turnId};
    if ((finalReply ?? '').trim().isNotEmpty) {
      payload['final_reply'] = finalReply!.trim();
    }
    final resp = await http.post(
      _u('/drafts/fill'),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode(payload),
    );
    _ensureOk(resp);
    return jsonDecode(resp.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> regenerateDraft({
    required int turnId,
    String? profileId,
  }) async {
    final payload = <String, dynamic>{'turn_id': turnId};
    if ((profileId ?? '').trim().isNotEmpty) {
      payload['profile_id'] = profileId!.trim();
    }
    final resp = await http.post(
      _u('/drafts/regenerate'),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode(payload),
    );
    _ensureOk(resp);
    return jsonDecode(resp.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> approveTurn({
    required int turnId,
    required String profileId,
    required String finalReply,
    String? aiDraft,
  }) async {
    final payload = <String, dynamic>{
      'profile_id': profileId.trim(),
      'final_reply': finalReply.trim(),
    };
    if ((aiDraft ?? '').trim().isNotEmpty) {
      payload['ai_draft'] = aiDraft!.trim();
    }
    final resp = await http.post(
      _u('/approvals/$turnId/approve'),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode(payload),
    );
    _ensureOk(resp);
    return jsonDecode(resp.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> rejectTurn({
    required int turnId,
    required String profileId,
  }) async {
    final resp = await http.post(
      _u('/approvals/$turnId/reject'),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({'profile_id': profileId.trim()}),
    );
    _ensureOk(resp);
    return jsonDecode(resp.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> rejectAndRegenerate({
    required int turnId,
    required String profileId,
  }) async {
    final resp = await http.post(
      _u('/approvals/$turnId/reject-regenerate'),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({'profile_id': profileId.trim()}),
    );
    _ensureOk(resp);
    return jsonDecode(resp.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> coachReview({
    required String profileId,
    int? turnId,
    String? userTopic,
  }) async {
    final payload = <String, dynamic>{'profile_id': profileId.trim()};
    if (turnId != null && turnId > 0) {
      payload['turn_id'] = turnId;
    }
    if ((userTopic ?? '').trim().isNotEmpty) {
      payload['user_topic'] = userTopic!.trim();
    }
    final resp = await http.post(
      _u('/coach/review'),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode(payload),
    );
    _ensureOk(resp);
    return jsonDecode(resp.body) as Map<String, dynamic>;
  }

  Future<List<Map<String, dynamic>>> getHistory({int limit = 50}) async {
    final resp = await http.get(_u('/history', {'limit': '$limit'}));
    _ensureOk(resp);
    final body = jsonDecode(resp.body) as Map<String, dynamic>;
    final raw = (body['items'] as List?) ?? <dynamic>[];
    return raw.whereType<Map>().map((e) => e.cast<String, dynamic>()).toList();
  }

  Future<Map<String, dynamic>> getHistoryDetail(int turnId) async {
    final resp = await http.get(_u('/history/$turnId'));
    _ensureOk(resp);
    return jsonDecode(resp.body) as Map<String, dynamic>;
  }

  Future<List<Map<String, dynamic>>> getProfiles({
    int limit = 200,
    bool readyOnly = false,
  }) async {
    final resp = await http.get(
      _u('/profiles', {
        'limit': '$limit',
        'ready_only': readyOnly ? 'true' : 'false',
      }),
    );
    _ensureOk(resp);
    final body = jsonDecode(resp.body) as Map<String, dynamic>;
    final raw = (body['items'] as List?) ?? <dynamic>[];
    return raw.whereType<Map>().map((e) => e.cast<String, dynamic>()).toList();
  }

  Future<Map<String, dynamic>> getProfileDetail(
    String profileId, {
    int limit = 100,
  }) async {
    final resp = await http.get(
      _u('/profiles/$profileId/detail', {'limit': '$limit'}),
    );
    _ensureOk(resp);
    return jsonDecode(resp.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> saveProfile({
    required String profileId,
    String? displayName,
  }) async {
    final payload = <String, dynamic>{
      'profile_id': profileId.trim(),
      'display_name': (displayName ?? '').trim().isEmpty
          ? profileId.trim()
          : displayName!.trim(),
    };
    final resp = await http.post(
      _u('/profiles/save'),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode(payload),
    );
    _ensureOk(resp);
    return jsonDecode(resp.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> deleteProfile(String profileId) async {
    final resp = await http.delete(
      _u('/profiles/${Uri.encodeComponent(profileId.trim())}'),
    );
    _ensureOk(resp);
    return jsonDecode(resp.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> uploadProfileDossier({
    required String profileId,
    String? displayName,
    String? sourceText,
    List<String> imagePaths = const [],
  }) async {
    final req = http.MultipartRequest('POST', _u('/profiles/dossier/upload'));
    req.fields['profile_id'] = profileId.trim();
    final dn = (displayName ?? '').trim();
    if (dn.isNotEmpty) {
      req.fields['display_name'] = dn;
    }
    final src = (sourceText ?? '').trim();
    if (src.isNotEmpty) {
      req.fields['source_text'] = src;
    }
    for (final p in imagePaths) {
      final path = p.trim();
      if (path.isEmpty) continue;
      req.files.add(await http.MultipartFile.fromPath('images', path));
    }
    final streamed = await req.send();
    final text = await streamed.stream.bytesToString();
    if (streamed.statusCode < 200 || streamed.statusCode >= 300) {
      throw Exception('HTTP ${streamed.statusCode}: $text');
    }
    final body = jsonDecode(text);
    if (body is Map<String, dynamic>) {
      return body;
    }
    throw Exception('invalid response: $body');
  }

  Future<Map<String, dynamic>> regenerateProfileIcebreaker({
    required String profileId,
    required int index,
    required List<Map<String, String>> items,
    String? userHint,
  }) async {
    final payload = <String, dynamic>{
      'profile_id': profileId.trim(),
      'index': index,
      'items': items,
    };
    final hint = (userHint ?? '').trim();
    if (hint.isNotEmpty) {
      payload['user_hint'] = hint;
    }
    final resp = await http.post(
      _u('/profiles/dossier/icebreakers/regenerate'),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode(payload),
    );
    _ensureOk(resp);
    return jsonDecode(resp.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> saveProfileIcebreakers({
    required String profileId,
    required List<Map<String, String>> items,
    required int selectedIndex,
  }) async {
    final payload = <String, dynamic>{
      'profile_id': profileId.trim(),
      'items': items,
      'selected_index': selectedIndex,
    };
    final resp = await http.post(
      _u('/profiles/dossier/icebreakers'),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode(payload),
    );
    _ensureOk(resp);
    return jsonDecode(resp.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> submitFeedback({
    required int turnId,
    int? userScore,
    int? autoScore,
    String? note,
  }) async {
    final payload = <String, dynamic>{};
    if (userScore != null) payload['user_score'] = userScore;
    if (autoScore != null) payload['auto_score'] = autoScore;
    if ((note ?? '').trim().isNotEmpty) payload['note'] = note!.trim();
    final resp = await http.post(
      _u('/feedback/$turnId'),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode(payload),
    );
    _ensureOk(resp);
    return jsonDecode(resp.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> triggerWatch({
    required String packageName,
    required String profileId,
    required String message,
  }) async {
    final payload = {
      'package_name': packageName,
      'profile_id': profileId,
      'debug_visible_messages': ['[对方] $message'],
      'debug_raw_text': '[对方] $message',
      'debug_latest_message': message,
      'debug_latest_speaker': 'other',
    };
    final resp = await http.post(
      _u('/watch/trigger'),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode(payload),
    );
    _ensureOk(resp);
    return jsonDecode(resp.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> watchStatus() async {
    final resp = await http.get(_u('/watch/status'));
    _ensureOk(resp);
    return jsonDecode(resp.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> watchStart({
    String? pkg,
    String? profileId,
  }) async {
    final payload = <String, dynamic>{};
    if ((pkg ?? '').trim().isNotEmpty) payload['package_name'] = pkg!.trim();
    if ((profileId ?? '').trim().isNotEmpty) {
      payload['profile_id'] = profileId!.trim();
    }
    final resp = await http.post(
      _u('/watch/start'),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode(payload),
    );
    _ensureOk(resp);
    return jsonDecode(resp.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> watchStop() async {
    final resp = await http.post(
      _u('/watch/stop'),
      headers: {'Content-Type': 'application/json'},
      body: jsonEncode({}),
    );
    _ensureOk(resp);
    return jsonDecode(resp.body) as Map<String, dynamic>;
  }

  void _ensureOk(http.Response resp) {
    if (resp.statusCode >= 200 && resp.statusCode < 300) {
      return;
    }
    throw Exception('HTTP ${resp.statusCode}: ${resp.body}');
  }
}
