import 'package:social_assistant/models/profile.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('roundtrip json', () {
    final p = Profile(
      id: 'xiao_a',
      displayName: '小 A',
      relationshipStage: '暧昧期',
      tags: ['同事', '大学'],
      createdAt: DateTime.utc(2026, 4, 25, 10, 0),
      lastActiveAt: DateTime.utc(2026, 4, 25, 12, 0),
    );
    final j = p.toJson();
    final back = Profile.fromJson(j);
    expect(back.id, p.id);
    expect(back.displayName, p.displayName);
    expect(back.relationshipStage, p.relationshipStage);
    expect(back.tags, p.tags);
    expect(back.createdAt, p.createdAt);
    expect(back.lastActiveAt, p.lastActiveAt);
  });
}
