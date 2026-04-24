import 'dart:io';

import 'package:social_assistant/storage/paths.dart';
import 'package:social_assistant/storage/profile_store.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  late Directory tmp;
  late ProfileStore store;

  setUp(() async {
    tmp = await Directory.systemTemp.createTemp('pstore');
    final paths = SharedPaths(root: tmp.path);
    store = ProfileStore(paths: paths);
  });

  tearDown(() async => tmp.delete(recursive: true));

  test('create + get roundtrip', () async {
    final now = DateTime.utc(2026, 4, 25, 12);
    final p = await store.create(displayName: '小 A', now: now);
    expect(p.id.isNotEmpty, true);
    final back = await store.get(p.id);
    expect(back?.displayName, '小 A');
    expect(back?.createdAt, now);
  });

  test('list returns empty initially', () async {
    expect(await store.list(), isEmpty);
  });

  test('list returns created', () async {
    await store.create(displayName: 'A');
    await store.create(displayName: 'B');
    final list = await store.list();
    expect(list.length, 2);
    expect(list.map((p) => p.displayName).toSet(), {'A', 'B'});
  });
}
