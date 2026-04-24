import 'dart:convert';

enum MessageSender { them, me }

enum MessageSource { screenshot, clipboard, manual, keyboardInsert }

class Message {
  final DateTime ts;
  final MessageSender from;
  final String text;
  final MessageSource source;
  final String? screenshotRef;

  const Message({
    required this.ts,
    required this.from,
    required this.text,
    required this.source,
    this.screenshotRef,
  });

  String toJsonLine() => jsonEncode({
        'ts': ts.toIso8601String(),
        'from': from.name,
        'text': text,
        'source': _srcToJson(source),
        if (screenshotRef != null) 'screenshot_ref': screenshotRef,
      });

  static String _srcToJson(MessageSource s) => switch (s) {
        MessageSource.screenshot => 'screenshot',
        MessageSource.clipboard => 'clipboard',
        MessageSource.manual => 'manual',
        MessageSource.keyboardInsert => 'keyboard_insert',
      };

  static MessageSource _srcFromJson(String s) => switch (s) {
        'screenshot' => MessageSource.screenshot,
        'clipboard' => MessageSource.clipboard,
        'manual' => MessageSource.manual,
        'keyboard_insert' => MessageSource.keyboardInsert,
        _ => MessageSource.manual,
      };

  factory Message.fromJsonLine(String line) {
    final j = jsonDecode(line) as Map<String, dynamic>;
    return Message(
      ts: DateTime.parse(j['ts'] as String),
      from: j['from'] == 'them' ? MessageSender.them : MessageSender.me,
      text: j['text'] as String,
      source: _srcFromJson(j['source'] as String),
      screenshotRef: j['screenshot_ref'] as String?,
    );
  }
}
