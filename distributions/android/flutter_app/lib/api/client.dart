import 'dart:convert';
import 'package:http/http.dart' as http;

class ApiClient {
  ApiClient({String? baseUrl}) : baseUrl = baseUrl ?? 'http://127.0.0.1:8010';

  String baseUrl;

  Uri _u(String path, [Map<String, String>? q]) =>
      Uri.parse('$baseUrl$path').replace(queryParameters: q);

  Future<Map<String, dynamic>> _get(String path, [Map<String, String>? q]) async {
    final r = await http.get(_u(path, q));
    _ok(r); return jsonDecode(r.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> _post(String path, [Map<String, dynamic>? body]) async {
    final r = await http.post(_u(path),
        headers: {'Content-Type': 'application/json'},
        body: jsonEncode(body ?? {}));
    _ok(r); return jsonDecode(r.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> _put(String path, Map<String, dynamic> body) async {
    final r = await http.put(_u(path),
        headers: {'Content-Type': 'application/json'},
        body: jsonEncode(body));
    _ok(r); return jsonDecode(r.body) as Map<String, dynamic>;
  }

  Future<Map<String, dynamic>> _delete(String path) async {
    final r = await http.delete(_u(path)); _ok(r);
    return jsonDecode(r.body) as Map<String, dynamic>;
  }

  void _ok(http.Response r) {
    if (r.statusCode < 200 || r.statusCode >= 300) {
      throw Exception('HTTP ${r.statusCode}: ${r.body}');
    }
  }

  // ── Settings ──────────────────────────────────────────────
  Future<Map<String, dynamic>> getSettings() => _get('/settings');
  Future<Map<String, dynamic>> putSettings(Map<String, dynamic> p) => _put('/settings', p);

  // ── Watch ─────────────────────────────────────────────────
  Future<Map<String, dynamic>> watchStatus() => _get('/watch/status');
  Future<Map<String, dynamic>> watchStart({String? pkg, String? profileId}) =>
      _post('/watch/start', {if (pkg != null) 'package_name': pkg, if (profileId != null) 'profile_id': profileId});
  Future<Map<String, dynamic>> watchStop() => _post('/watch/stop');

  // ── Approvals ─────────────────────────────────────────────
  Future<List<Map<String, dynamic>>> getApprovals() async {
    final r = await _get('/approvals');
    return ((r['items'] as List?) ?? []).cast<Map<String, dynamic>>();
  }

  Future<Map<String, dynamic>> approve(int turnId, {required String profileId, required String finalReply}) =>
      _post('/approvals/$turnId/approve', {'profile_id': profileId, 'final_reply': finalReply});

  Future<Map<String, dynamic>> reject(int turnId, {required String profileId}) =>
      _post('/approvals/$turnId/reject', {'profile_id': profileId});

  Future<Map<String, dynamic>> rejectRegen(int turnId, {required String profileId}) =>
      _post('/approvals/$turnId/reject-regenerate', {'profile_id': profileId});

  // ── Drafts ────────────────────────────────────────────────
  Future<Map<String, dynamic>> getCurrentDraft() => _get('/drafts/current');

  Future<Map<String, dynamic>> fillDraft({required int turnId, required String finalReply, required String profileId}) =>
      _post('/drafts/fill', {'turn_id': turnId, 'final_reply': finalReply, 'profile_id': profileId});

  Future<Map<String, dynamic>> regenerateDraft({required int turnId, required String profileId}) =>
      _post('/drafts/regenerate', {'turn_id': turnId, 'profile_id': profileId, 'force_generate': true});

  // ── Profiles ──────────────────────────────────────────────
  Future<List<Map<String, dynamic>>> getDossiers() async {
    final r = await _get('/profiles/dossiers', {'limit': '200'});
    return ((r['items'] as List?) ?? []).cast<Map<String, dynamic>>();
  }

  Future<Map<String, dynamic>> deleteProfile(String profileId) =>
      _delete('/profiles/${Uri.encodeComponent(profileId)}');

  Future<Map<String, dynamic>> renameProfile(String oldId, String newId) =>
      _post('/profiles/rename', {'old_profile_id': oldId, 'new_profile_id': newId});

  Future<Map<String, dynamic>> saveDossierText({required String profileId, required String displayName, required String text}) =>
      _post('/profiles/dossier/text', {'profile_id': profileId, 'display_name': displayName, 'source_text': text});

  // ── History ───────────────────────────────────────────────
  Future<List<Map<String, dynamic>>> getHistory({int limit = 50}) async {
    final r = await _get('/history', {'limit': '$limit'});
    return ((r['items'] as List?) ?? []).cast<Map<String, dynamic>>();
  }

  Future<Map<String, dynamic>> getHistoryDetail(int turnId) => _get('/history/$turnId');

  Future<Map<String, dynamic>> submitFeedback({required int turnId, int? userScore, String? note}) =>
      _post('/feedback/$turnId', {if (userScore != null) 'user_score': userScore, if (note != null && note.isNotEmpty) 'note': note});

  // ── Native bridge fallback trigger ───────────────────────
  Future<Map<String, dynamic>> triggerWatch({required String packageName, required String profileId, required String message}) =>
      _post('/watch/trigger', {
        'package_name': packageName,
        'profile_id': profileId,
        'debug_visible_messages': ['[对方] $message'],
        'debug_raw_text': '[对方] $message',
        'debug_latest_message': message,
        'debug_latest_speaker': 'other',
      });
}
