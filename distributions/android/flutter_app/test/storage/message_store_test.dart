import 'dart:io';

import 'package:social_assistant/models/message.dart';
import 'package:social_assistant/storage/message_store.dart';
import 'package:social_assistant/storage/paths.dart';
import 'package:social_assistant/storage/profile_store.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  late Directory tmp;
  late MessageStore ms;
  late String pid;

  setUp(() async {
    tmp = await Directory.systemTemp.createTemp('mstore');
    final paths = SharedPaths(root: tmp.path);
    final ps = ProfileStore(paths: paths);
    final p = await ps.create(displayName: '小 A');
    pid = p.id;
    ms = MessageStore(paths: paths);
  });

  tearDown(() async => tmp.delete(recursive: true));

  test('append + read', () async {
    await ms.append(
      pid,
      Message(
        ts: DateTime.utc(2026, 4, 25, 12),
        from: MessageSender.them,
        text: '你好',
        source: MessageSource.clipboard,
      ),
    );
    await ms.append(
      pid,
      Message(
        ts: DateTime.utc(2026, 4, 25, 12, 1),
        from: MessageSender.me,
        text: '你也好',
        source: MessageSource.keyboardInsert,
      ),
    );
    final all = await ms.readAll(pid);
    expect(all.length, 2);
    expect(all.first.text, '你好');
    expect(all.last.from, MessageSender.me);
  });

  test('readRecent limits', () async {
    for (var i = 0; i < 5; i++) {
      await ms.append(
        pid,
        Message(
          ts: DateTime.utc(2026, 4, 25, 12, i),
          from: MessageSender.them,
          text: 'm$i',
          source: MessageSource.clipboard,
        ),
      );
    }
    final last3 = await ms.readRecent(pid, limit: 3);
    expect(last3.map((m) => m.text).toList(), ['m2', 'm3', 'm4']);
  });
}
