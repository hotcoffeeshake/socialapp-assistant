import 'package:social_assistant/models/message.dart';
import 'package:flutter_test/flutter_test.dart';

void main() {
  test('serializes jsonl-compatible single line', () {
    final m = Message(
      ts: DateTime.utc(2026, 4, 25, 12, 59, 3),
      from: MessageSender.them,
      text: '拉你',
      source: MessageSource.clipboard,
    );
    final line = m.toJsonLine();
    expect(line.contains('\n'), false);
    final back = Message.fromJsonLine(line);
    expect(back.text, '拉你');
    expect(back.from, MessageSender.them);
    expect(back.source, MessageSource.clipboard);
  });
}
