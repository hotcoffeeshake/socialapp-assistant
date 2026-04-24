import 'package:flutter_test/flutter_test.dart';
import 'package:social_assistant/main.dart';

void main() {
  testWidgets('app boots to home screen', (tester) async {
    await tester.pumpWidget(const SocialAssistantApp());
    expect(find.text('Social Assistant'), findsOneWidget);
  });
}
