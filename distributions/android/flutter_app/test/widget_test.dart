import 'package:flutter_test/flutter_test.dart';
import 'package:path_provider_platform_interface/path_provider_platform_interface.dart';
import 'package:social_assistant/main.dart';

class _FakePathProviderPlatform extends PathProviderPlatform {
  @override
  Future<String?> getApplicationDocumentsPath() async =>
      '/tmp/social_assistant_test';
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  PathProviderPlatform.instance = _FakePathProviderPlatform();

  testWidgets('app boots with bottom tabs', (tester) async {
    await tester.pumpWidget(const SocialAssistantApp());
    await tester.pumpAndSettle();

    expect(find.text('档案'), findsNWidgets(2));
    expect(find.text('历史'), findsNWidgets(2));
    expect(find.text('设置'), findsNWidgets(2));
  });
}
