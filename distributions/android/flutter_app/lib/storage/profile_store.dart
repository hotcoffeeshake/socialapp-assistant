import 'dart:convert';
import 'dart:io';

import '../models/profile.dart';
import 'paths.dart';

class ProfileStore {
  ProfileStore({required this.paths});

  final SharedPaths paths;

  Future<Profile> create({
    required String displayName,
    String? relationshipStage,
    DateTime? now,
  }) async {
    final ts = now ?? DateTime.now().toUtc();
    final id = _genId(displayName, ts);
    final p = Profile(
      id: id,
      displayName: displayName,
      relationshipStage: relationshipStage,
      tags: const [],
      createdAt: ts,
      lastActiveAt: ts,
    );
    final dir = Directory(paths.profileDir(id));
    await dir.create(recursive: true);
    await File(paths.metaFile(id)).writeAsString(jsonEncode(p.toJson()));
    await File(paths.dossierFile(id)).writeAsString('# $displayName\n');
    await File(paths.messagesFile(id)).writeAsString('');
    return p;
  }

  Future<Profile?> get(String id) async {
    final f = File(paths.metaFile(id));
    if (!await f.exists()) {
      return null;
    }
    return Profile.fromJson(
      jsonDecode(await f.readAsString()) as Map<String, dynamic>,
    );
  }

  Future<List<Profile>> list() async {
    final dir = Directory(paths.profilesDir);
    if (!await dir.exists()) {
      return const [];
    }
    final out = <Profile>[];
    await for (final e in dir.list()) {
      if (e is Directory) {
        final id = e.uri.pathSegments.where((s) => s.isNotEmpty).last;
        final p = await get(id);
        if (p != null) {
          out.add(p);
        }
      }
    }
    return out;
  }

  Future<void> update(Profile p) async {
    final f = File(paths.metaFile(p.id));
    await f.writeAsString(jsonEncode(p.toJson()));
  }

  Future<void> delete(String id) async {
    final dir = Directory(paths.profileDir(id));
    if (await dir.exists()) {
      await dir.delete(recursive: true);
    }
  }

  String _genId(String displayName, DateTime ts) {
    final slug = displayName
        .replaceAll(RegExp(r'[^a-zA-Z0-9\u4e00-\u9fa5]'), '_')
        .toLowerCase();
    final stamp = ts.millisecondsSinceEpoch.toRadixString(36);
    return '${slug}_$stamp';
  }
}
