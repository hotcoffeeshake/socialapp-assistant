import 'package:social_assistant/storage/paths.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('profileDir returns expected subpath', () {
    final p = SharedPaths(root: '/tmp/social_shared');
    expect(p.profileDir('abc'), '/tmp/social_shared/profiles/abc');
    expect(
      p.messagesFile('abc'),
      '/tmp/social_shared/profiles/abc/messages.jsonl',
    );
    expect(p.currentProfileFile, '/tmp/social_shared/current_profile_id');
    expect(p.recentProfilesFile, '/tmp/social_shared/recent_profile_ids');
  });
}
