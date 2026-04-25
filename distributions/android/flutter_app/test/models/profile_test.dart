import 'package:flutter_test/flutter_test.dart';
import 'package:social_assistant/models/profile.dart';

void main() {
  test('roundtrip json with dossier fields', () {
    final profile = Profile(
      id: 'xiao_a',
      displayName: '小 A',
      relationshipStage: '暧昧期',
      tags: const ['同事', '大学'],
      createdAt: DateTime.utc(2026, 4, 25, 10, 0),
      lastActiveAt: DateTime.utc(2026, 4, 25, 12, 0),
      personalityTags: const ['慢热', '有边界感'],
      interestTags: const ['摄影', '徒步'],
      commStyle: '先轻问轻答，再慢慢展开',
      riskNotes: '不喜欢太快推进',
      suggestedStrategy: 'reflective_probe',
      icebreakers: const [
        Icebreaker(
          draft: '你上次拍的夜景很有氛围',
          reason: '从具体细节切入，回复门槛低',
          style: '细节好奇型',
        ),
      ],
    );

    final back = Profile.fromJson(profile.toJson());

    expect(back.id, profile.id);
    expect(back.displayName, profile.displayName);
    expect(back.relationshipStage, profile.relationshipStage);
    expect(back.tags, profile.tags);
    expect(back.createdAt, profile.createdAt);
    expect(back.lastActiveAt, profile.lastActiveAt);
    expect(back.personalityTags, profile.personalityTags);
    expect(back.interestTags, profile.interestTags);
    expect(back.commStyle, profile.commStyle);
    expect(back.riskNotes, profile.riskNotes);
    expect(back.suggestedStrategy, profile.suggestedStrategy);
    expect(back.icebreakers.single.draft, '你上次拍的夜景很有氛围');
  });

  test('fromJson tolerates legacy icebreaker strings', () {
    final profile = Profile.fromJson({
      'id': 'legacy',
      'display_name': '旧档案',
      'created_at': '2026-04-25T10:00:00Z',
      'last_active_at': '2026-04-25T10:10:00Z',
      'icebreakers': ['最近忙什么呢'],
    });

    expect(profile.icebreakers.single.draft, '最近忙什么呢');
    expect(profile.icebreakers.single.reason, isEmpty);
    expect(profile.personalityTags, isEmpty);
  });
}
