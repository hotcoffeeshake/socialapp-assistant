import 'dart:io';

import 'package:social_assistant/storage/paths.dart';
import 'package:social_assistant/storage/shared_state.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  late Directory tmp;
  late SharedState state;

  setUp(() async {
    tmp = await Directory.systemTemp.createTemp('sstate');
    state = SharedState(paths: SharedPaths(root: tmp.path));
  });

  tearDown(() async => tmp.delete(recursive: true));

  test('current profile set/get', () async {
    expect(await state.currentProfileId(), null);
    await state.setCurrentProfileId('abc');
    expect(await state.currentProfileId(), 'abc');
  });

  test('recent list dedups and caps at 3', () async {
    await state.pushRecentProfile('a');
    await state.pushRecentProfile('b');
    await state.pushRecentProfile('c');
    await state.pushRecentProfile('d');
    expect(await state.recentProfileIds(), ['d', 'c', 'b']);
    await state.pushRecentProfile('b');
    expect(await state.recentProfileIds(), ['b', 'd', 'c']);
  });
}
