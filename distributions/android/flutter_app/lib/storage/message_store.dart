import 'dart:io';

import '../models/message.dart';
import 'paths.dart';

class MessageStore {
  MessageStore({required this.paths});

  final SharedPaths paths;

  Future<void> append(String profileId, Message m) async {
    final f = File(paths.messagesFile(profileId));
    await f.parent.create(recursive: true);
    final sink = f.openWrite(mode: FileMode.append);
    try {
      sink.writeln(m.toJsonLine());
    } finally {
      await sink.flush();
      await sink.close();
    }
  }

  Future<void> appendMany(String profileId, Iterable<Message> messages) async {
    final items = messages.toList();
    if (items.isEmpty) {
      return;
    }
    final f = File(paths.messagesFile(profileId));
    await f.parent.create(recursive: true);
    final sink = f.openWrite(mode: FileMode.append);
    try {
      for (final message in items) {
        sink.writeln(message.toJsonLine());
      }
    } finally {
      await sink.flush();
      await sink.close();
    }
  }

  Future<List<Message>> readAll(String profileId) async {
    final f = File(paths.messagesFile(profileId));
    if (!await f.exists()) {
      return const [];
    }
    final lines = await f.readAsLines();
    return [
      for (final l in lines)
        if (l.trim().isNotEmpty) Message.fromJsonLine(l),
    ];
  }

  Future<List<Message>> readRecent(String profileId, {int limit = 20}) async {
    final all = await readAll(profileId);
    return all.length <= limit ? all : all.sublist(all.length - limit);
  }
}
