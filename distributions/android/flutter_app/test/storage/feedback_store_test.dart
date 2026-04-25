import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:social_assistant/storage/feedback_store.dart';
import 'package:social_assistant/storage/paths.dart';

void main() {
  late Directory tmp;
  late FeedbackStore store;

  setUp(() async {
    tmp = await Directory.systemTemp.createTemp('feedback');
    store = FeedbackStore(paths: SharedPaths(root: tmp.path));
  });

  tearDown(() async => tmp.delete(recursive: true));

  test('append + read all', () async {
    await store.append(
      'p1',
      messageTs: 123456,
      score: 'star',
      now: DateTime.utc(2026, 4, 25, 12),
    );

    final entries = await store.readAll('p1');

    expect(entries, hasLength(1));
    expect(entries.single.messageTs, 123456);
    expect(entries.single.score, 'star');
  });
}
