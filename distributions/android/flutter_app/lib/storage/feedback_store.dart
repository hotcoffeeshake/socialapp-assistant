import 'dart:convert';
import 'dart:io';

import 'paths.dart';

class FeedbackEntry {
  final int messageTs;
  final String score;
  final DateTime createdAt;

  const FeedbackEntry({
    required this.messageTs,
    required this.score,
    required this.createdAt,
  });

  Map<String, dynamic> toJson() => {
        'message_ts': messageTs,
        'score': score,
        'created_at': createdAt.toIso8601String(),
      };

  factory FeedbackEntry.fromJson(Map<String, dynamic> json) => FeedbackEntry(
        messageTs: (json['message_ts'] as num?)?.toInt() ?? 0,
        score: (json['score'] ?? '').toString(),
        createdAt: DateTime.tryParse(
              (json['created_at'] ?? '').toString(),
            )?.toUtc() ??
            DateTime.fromMillisecondsSinceEpoch(0, isUtc: true),
      );
}

class FeedbackStore {
  FeedbackStore({required this.paths});

  final SharedPaths paths;

  Future<void> append(
    String profileId, {
    required int messageTs,
    required String score,
    DateTime? now,
  }) async {
    final entry = FeedbackEntry(
      messageTs: messageTs,
      score: score,
      createdAt: (now ?? DateTime.now()).toUtc(),
    );
    final file = File(paths.feedbackFile(profileId));
    await file.parent.create(recursive: true);
    final sink = file.openWrite(mode: FileMode.append);
    try {
      sink.writeln(jsonEncode(entry.toJson()));
    } finally {
      await sink.flush();
      await sink.close();
    }
  }

  Future<List<FeedbackEntry>> readAll(String profileId) async {
    final file = File(paths.feedbackFile(profileId));
    if (!await file.exists()) {
      return const [];
    }
    final lines = await file.readAsLines();
    return [
      for (final line in lines)
        if (line.trim().isNotEmpty)
          FeedbackEntry.fromJson(
            jsonDecode(line) as Map<String, dynamic>,
          ),
    ];
  }
}
