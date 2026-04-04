import 'dart:async';
import 'dart:convert';
import 'package:http/http.dart' as http;

class ApiClient {
  ApiClient({String? baseUrl}) : baseUrl = baseUrl ?? 'http://127.0.0.1:8010';

  static const Duration _requestTimeout = Duration(seconds: 12);
  String baseUrl;

  Uri _u(String path, [Map<String, String>? q]) =>
      Uri.parse('$baseUrl$path').replace(queryParameters: q);

  Future<Map<String, dynamic>> _get(String path,
      [Map<String, String>? q]) async {
    final r = await http.get(_u(path, q)).timeout(_requestTimeout);
    _ok(r);
    return jsonDecode(r.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> _post(String path,
      [Map<String, dynamic>? body]) async {
    final r = await http
        .post(_u(path),
            headers: {'Content-Type': 'application/json'},
            body: jsonEncode(body ?? {}))
        .timeout(_requestTimeout);
    _ok(r);
    return jsonDecode(r.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> _put(
      String path, Map<String, dynamic> body) async {
    final r = await http
        .put(_u(path),
            headers: {'Content-Type': 'application/json'},
            body: jsonEncode(body))
        .timeout(_requestTimeout);
    _ok(r);
    return jsonDecode(r.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> _delete(String path) async {
    final r = await http.delete(_u(path)).timeout(_requestTimeout);
    _ok(r);
    return jsonDecode(r.body) as Map<String, dynamic>;
  }

  void _ok(http.Response r) {
    if (r.statusCode < 200 || r.statusCode >= 300) {
      throw Exception('HTTP ${r.statusCode}: ${r.body}');
    }
  }

  Future<bool> ping() async {
    try {
      final r = await http.get(_u('/healthz')).timeout(_requestTimeout);
      return r.statusCode >= 200 && r.statusCode < 300;
    } catch (_) {
      return false;
    }
  }

  // ── Settings ──────────────────────────────────────────────
  Future<Map<String, dynamic>> getSettings() => _get('/settings');
  Future<Map<String, dynamic>> putSettings(Map<String, dynamic> p) =>
      _put('/settings', p);

  // ── Watch ─────────────────────────────────────────────────
  Future<Map<String, dynamic>> watchStatus() => _get('/watch/status');
  Future<Map<String, dynamic>> watchStart({String? pkg, String? profileId}) =>
      _post('/watch/start', {
        if (pkg != null) 'package_name': pkg,
        if (profileId != null) 'profile_id': profileId
      });
  Future<Map<String, dynamic>> watchStop() => _post('/watch/stop');

  // ── Approvals ─────────────────────────────────────────────
  Future<List<Map<String, dynamic>>> getApprovals() async {
    final r = await _get('/approvals');
    final raw = ((r['items'] as List?) ?? []).cast<Map<String, dynamic>>();
    return raw
        .map((item) => {
              ...item,
              'approval_status':
                  (item['approval_status'] ?? item['status'] ?? 'pending')
                      .toString(),
              'status': (item['status'] ?? item['approval_status'] ?? 'pending')
                  .toString(),
            })
        .toList();
  }

  Future<Map<String, dynamic>> listApprovals({
    String? profileId,
    int limit = 20,
    bool cleanupStale = true,
  }) =>
      _get('/approvals', {
        'limit': '$limit',
        'cleanup_stale': cleanupStale ? 'true' : 'false',
        if ((profileId ?? '').trim().isNotEmpty)
          'profile_id': profileId!.trim(),
      });

  Future<Map<String, dynamic>> approve(int turnId,
          {required String profileId, required String finalReply}) =>
      _post('/approvals/$turnId/approve',
          {'profile_id': profileId, 'final_reply': finalReply});

  Future<Map<String, dynamic>> approveTurn({
    required int turnId,
    required String profileId,
    required String finalReply,
    String? aiDraft,
  }) =>
      _post('/approvals/$turnId/approve', {
        'profile_id': profileId.trim(),
        'final_reply': finalReply.trim(),
        if ((aiDraft ?? '').trim().isNotEmpty) 'ai_draft': aiDraft!.trim(),
      });

  Future<Map<String, dynamic>> reject(int turnId,
          {required String profileId}) =>
      _post('/approvals/$turnId/reject', {'profile_id': profileId});

  Future<Map<String, dynamic>> rejectTurn({
    required int turnId,
    required String profileId,
  }) =>
      _post('/approvals/$turnId/reject', {'profile_id': profileId.trim()});

  Future<Map<String, dynamic>> rejectRegen(int turnId,
          {required String profileId}) =>
      _post('/approvals/$turnId/reject-regenerate', {'profile_id': profileId});

  Future<Map<String, dynamic>> rejectAndRegenerate({
    required int turnId,
    required String profileId,
  }) =>
      _post('/approvals/$turnId/reject-regenerate',
          {'profile_id': profileId.trim()});

  Future<Map<String, dynamic>> coachReview({
    required String profileId,
    int? turnId,
    String? userTopic,
  }) =>
      _post('/coach/review', {
        'profile_id': profileId.trim(),
        if (turnId != null && turnId > 0) 'turn_id': turnId,
        if ((userTopic ?? '').trim().isNotEmpty)
          'user_topic': userTopic!.trim(),
      });

  // ── Drafts ────────────────────────────────────────────────
  Future<Map<String, dynamic>> getCurrentDraft() => _get('/drafts/current');

  Future<Map<String, dynamic>> fillDraft(
          {required int turnId,
          required String finalReply,
          required String profileId}) =>
      _post('/drafts/fill', {
        'turn_id': turnId,
        'final_reply': finalReply,
        'profile_id': profileId
      });

  Future<Map<String, dynamic>> regenerateDraft(
          {required int turnId, required String profileId}) =>
      _post('/drafts/regenerate',
          {'turn_id': turnId, 'profile_id': profileId, 'force_generate': true});

  // ── Profiles ──────────────────────────────────────────────
  Future<List<Map<String, dynamic>>> getDossiers() async {
    final r = await _get('/profiles/dossiers', {'limit': '200'});
    return ((r['items'] as List?) ?? []).cast<Map<String, dynamic>>();
  }

  Future<List<Map<String, dynamic>>> getProfiles({
    int limit = 300,
    bool readyOnly = false,
  }) async {
    final r = await _get('/profiles', {
      'limit': '$limit',
      'ready_only': readyOnly ? 'true' : 'false',
    });
    return ((r['items'] as List?) ?? []).cast<Map<String, dynamic>>();
  }

  Future<Map<String, dynamic>> saveProfile({
    required String profileId,
    String? displayName,
  }) =>
      _post('/profiles/save', {
        'profile_id': profileId.trim(),
        'display_name': (displayName ?? '').trim().isEmpty
            ? profileId.trim()
            : displayName!.trim(),
      });

  Future<Map<String, dynamic>> uploadProfileDossier({
    required String profileId,
    String? displayName,
    String? sourceText,
    List<String> imagePaths = const [],
  }) async {
    final req = http.MultipartRequest('POST', _u('/profiles/dossier/upload'));
    req.fields['profile_id'] = profileId.trim();
    final dn = (displayName ?? '').trim();
    if (dn.isNotEmpty) req.fields['display_name'] = dn;
    final src = (sourceText ?? '').trim();
    if (src.isNotEmpty) req.fields['source_text'] = src;
    for (final p in imagePaths) {
      final path = p.trim();
      if (path.isEmpty) continue;
      req.files.add(await http.MultipartFile.fromPath('images', path));
    }
    final streamed = await req.send().timeout(_requestTimeout);
    final text = await streamed.stream.bytesToString().timeout(_requestTimeout);
    if (streamed.statusCode < 200 || streamed.statusCode >= 300) {
      throw Exception('HTTP ${streamed.statusCode}: $text');
    }
    final body = jsonDecode(text);
    if (body is Map<String, dynamic>) return body;
    throw Exception('invalid response: $body');
  }

  Future<Map<String, dynamic>> deleteProfile(String profileId) =>
      _delete('/profiles/${Uri.encodeComponent(profileId)}');

  Future<Map<String, dynamic>> renameProfile(String oldId, String newId) =>
      _post('/profiles/rename',
          {'old_profile_id': oldId, 'new_profile_id': newId});

  Future<Map<String, dynamic>> saveDossierText(
          {required String profileId,
          required String displayName,
          required String text}) =>
      _post('/profiles/dossier/text', {
        'profile_id': profileId,
        'display_name': displayName,
        'source_text': text
      });

  Future<Map<String, dynamic>> getProfileDetail(String profileId,
          {int limit = 20}) =>
      _get('/profiles/${Uri.encodeComponent(profileId)}/detail',
          {'limit': '$limit'});

  // ── Self profile (用户自身画像) ──────────────────────────
  Future<Map<String, dynamic>> getSelfProfile() => _get('/self-profile');

  Future<Map<String, dynamic>> analyzeSelfProfile({
    String? displayName,
    String? sourceText,
    String? imageBase64,
    String? visionProvider,
    String? visionBaseUrl,
    String? visionModel,
    String? visionApiKey,
  }) =>
      _post('/self-profile/analyze', {
        if ((displayName ?? '').trim().isNotEmpty)
          'display_name': displayName!.trim(),
        if ((sourceText ?? '').trim().isNotEmpty)
          'source_text': sourceText!.trim(),
        if ((imageBase64 ?? '').trim().isNotEmpty)
          'image_base64': imageBase64!.trim(),
        if ((visionProvider ?? '').trim().isNotEmpty)
          'vision_provider': visionProvider!.trim(),
        if ((visionBaseUrl ?? '').trim().isNotEmpty)
          'vision_base_url': visionBaseUrl!.trim(),
        if ((visionModel ?? '').trim().isNotEmpty)
          'vision_model': visionModel!.trim(),
        if ((visionApiKey ?? '').trim().isNotEmpty)
          'vision_api_key': visionApiKey!.trim(),
      });

  Future<Map<String, dynamic>> saveSelfProfile({
    String? displayName,
    required String analysisText,
    String? sourceText,
  }) =>
      _post('/self-profile/save', {
        if ((displayName ?? '').trim().isNotEmpty)
          'display_name': displayName!.trim(),
        'analysis_text': analysisText.trim(),
        if ((sourceText ?? '').trim().isNotEmpty)
          'source_text': sourceText!.trim(),
      });

  // ── History ───────────────────────────────────────────────
  Future<List<Map<String, dynamic>>> getHistory({int limit = 50}) async {
    final r = await _get('/history', {'limit': '$limit'});
    return ((r['items'] as List?) ?? []).cast<Map<String, dynamic>>();
  }

  Future<Map<String, dynamic>> getHistoryDetail(int turnId) =>
      _get('/history/$turnId');

  Future<Map<String, dynamic>> submitFeedback(
          {required int turnId, int? userScore, String? note}) =>
      _post('/feedback/$turnId', {
        if (userScore != null) 'user_score': userScore,
        if (note != null && note.isNotEmpty) 'note': note
      });

  // ── Native bridge fallback trigger ───────────────────────
  Future<Map<String, dynamic>> triggerWatch(
          {required String packageName,
          required String profileId,
          required String message}) =>
      _post('/watch/trigger', {
        'package_name': packageName,
        'profile_id': profileId,
        'debug_visible_messages': ['[对方] $message'],
        'debug_raw_text': '[对方] $message',
        'debug_latest_message': message,
        'debug_latest_speaker': 'other',
      });
}
