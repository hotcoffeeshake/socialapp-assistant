import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:social_assistant/models/profile.dart';
import 'package:social_assistant/storage/paths.dart';
import 'package:social_assistant/storage/profile_store.dart';

void main() {
  late Directory tmp;
  late SharedPaths paths;
  late ProfileStore store;

  setUp(() async {
    tmp = await Directory.systemTemp.createTemp('pstore');
    paths = SharedPaths(root: tmp.path);
    store = ProfileStore(paths: paths);
  });

  tearDown(() async => tmp.delete(recursive: true));

  test('create + get roundtrip', () async {
    final now = DateTime.utc(2026, 4, 25, 12);
    final profile = await store.create(displayName: '小 A', now: now);

    final back = await store.get(profile.id);

    expect(back?.displayName, '小 A');
    expect(back?.createdAt, now);
    expect(back?.personalityTags, isEmpty);
  });

  test('loads legacy meta json without new fields', () async {
    final profileDir = Directory(paths.profileDir('legacy'));
    await profileDir.create(recursive: true);
    await File(paths.metaFile('legacy')).writeAsString(
      jsonEncode({
        'id': 'legacy',
        'display_name': '老用户',
        'relationship_stage': '刚认识',
        'created_at': '2026-04-01T00:00:00Z',
        'last_active_at': '2026-04-02T00:00:00Z',
      }),
    );

    final profile = await store.get('legacy');

    expect(profile, isNotNull);
    expect(profile!.personalityTags, isEmpty);
    expect(profile.interestTags, isEmpty);
    expect(profile.commStyle, isEmpty);
    expect(profile.riskNotes, isEmpty);
    expect(profile.suggestedStrategy, isEmpty);
    expect(profile.icebreakers, isEmpty);
  });

  test('updateDossier persists fields', () async {
    final profile = await store.create(displayName: '小 B');

    await store.updateDossier(
      profile.id,
      personalityTags: const ['慢热'],
      interestTags: const ['电影'],
      commStyle: '偏观察型，先接再问',
      riskNotes: '避免连环追问',
      suggestedStrategy: 'reflective_probe',
    );

    final back = await store.get(profile.id);
    expect(back?.personalityTags, const ['慢热']);
    expect(back?.interestTags, const ['电影']);
    expect(back?.commStyle, '偏观察型，先接再问');
    expect(back?.riskNotes, '避免连环追问');
    expect(back?.suggestedStrategy, 'reflective_probe');
  });

  test('updateIcebreakers persists list', () async {
    final profile = await store.create(displayName: '小 C');

    await store.updateIcebreakers(
      profile.id,
      const [
        Icebreaker(
          draft: '你这个周末安排得像旅行博主',
          reason: '从可见细节切入',
          style: '幽默调侃型',
        ),
      ],
    );

    final back = await store.get(profile.id);
    expect(back?.icebreakers.length, 1);
    expect(back?.icebreakers.single.style, '幽默调侃型');
  });

  test('renameProfile keeps id unchanged', () async {
    final profile = await store.create(displayName: '旧名字');

    await store.renameProfile(profile.id, '新名字');

    final back = await store.get(profile.id);
    expect(back?.id, profile.id);
    expect(back?.displayName, '新名字');
  });
}
