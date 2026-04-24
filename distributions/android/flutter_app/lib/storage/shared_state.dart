import 'dart:convert';
import 'dart:io';

import 'paths.dart';

class SharedState {
  SharedState({required this.paths});

  final SharedPaths paths;

  Future<String?> currentProfileId() async {
    final f = File(paths.currentProfileFile);
    if (!await f.exists()) {
      return null;
    }
    final s = (await f.readAsString()).trim();
    return s.isEmpty ? null : s;
  }

  Future<void> setCurrentProfileId(String? id) async {
    final f = File(paths.currentProfileFile);
    await f.parent.create(recursive: true);
    await f.writeAsString(id ?? '');
  }

  Future<List<String>> recentProfileIds() async {
    final f = File(paths.recentProfilesFile);
    if (!await f.exists()) {
      return const [];
    }
    final j = jsonDecode(await f.readAsString()) as List;
    return j.cast<String>();
  }

  Future<void> pushRecentProfile(String id) async {
    final current = await recentProfileIds();
    final next = [id, ...current.where((x) => x != id)].take(3).toList();
    final f = File(paths.recentProfilesFile);
    await f.parent.create(recursive: true);
    await f.writeAsString(jsonEncode(next));
  }
}
