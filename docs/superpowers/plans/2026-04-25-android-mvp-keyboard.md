# Android MVP — Keyboard-First Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship a working Android build where a user can (1) manage profiles in the Flutter app, (2) copy an opponent's message in any chat app, (3) switch to our custom keyboard, and see three AI-generated reply candidates that can be inserted into the host app's text field with one tap. Also supports "帮润色" flow.

**Architecture:** Flutter app owns the UI for profile CRUD and writes all data to local filesystem (`getApplicationDocumentsDirectory()`). A native Kotlin `InputMethodService` reads the same filesystem (same app package → same sandbox), calls a remote LLM endpoint, and renders the AI candidates in a custom keyboard view. No Python backend, no sync, no Share Extension in this plan (deferred to Plan 2).

**Tech Stack:** Flutter 3.x (existing), Dart, Kotlin (new IME), OkHttp for Kotlin-side HTTP, platform-agnostic JSON/JSONL files on local disk.

**Scope boundaries:**
- **IN:** Clipboard-based input flow, profile CRUD, candidate generation, keyboard UI, insert-into-host, "换一批", "帮润色", basic states (A/B/C/D/E), 3 recent-profiles quick switch in keyboard.
- **OUT (deferred to later plans):** Share Extension (screenshot flow), iOS, 24h screenshot purge, 60-day compaction, dossier auto-updates from transcripts, telemetry.

**Repository paths:**
- Flutter app: `distributions/android/flutter_app/`
- Native Android: `distributions/android/flutter_app/android/app/src/main/kotlin/com/example/social_assistant/`
- Shared data dir on device: `<app files dir>/social_shared/` (Flutter: `${getApplicationDocumentsDirectory().path}/social_shared`; Kotlin: `context.filesDir.resolve("social_shared")` — **same directory because same app package**).

**Backend assumption:** LLM endpoint is OpenAI-compatible chat completions, configured at runtime. Default placeholder `https://love-train.vercel.app/api/chat` — real URL set by user in settings before first use.

---

## File Structure

### Flutter side (Dart) — under `distributions/android/flutter_app/`

| File | Purpose |
|------|---------|
| `lib/storage/paths.dart` | Single source of truth for filesystem paths under `social_shared/` |
| `lib/storage/profile_store.dart` | Profile CRUD (create/list/get/update/delete) + current/recent tracking |
| `lib/storage/message_store.dart` | Append + read `messages.jsonl` per profile |
| `lib/storage/shared_state.dart` | Read/write `current_profile_id` and `recent_profile_ids` used by IME |
| `lib/models/profile.dart` | (REWRITE) local-first Profile model |
| `lib/models/message.dart` | (NEW) Message entry model |
| `lib/screens/profiles_screen.dart` | (REWRITE) profile list, uses ProfileStore not backend |
| `lib/screens/profile_edit_screen.dart` | (NEW) create/edit one profile |
| `lib/screens/home_screen.dart` | (REWRITE) current profile + keyboard-enable guidance |
| `lib/screens/settings_screen.dart` | (TRIM) keep only: LLM endpoint URL, API key, model name |
| `lib/main.dart` | (TRIM) remove Python-backend startup, simplify navigation |
| `lib/api/client.dart` | (DELETE) replaced by direct LLM calls inside IME |

### Kotlin side — under `android/app/src/main/kotlin/com/example/social_assistant/`

| File | Purpose |
|------|---------|
| `ime/SocialImeService.kt` | Main `InputMethodService`; lifecycle, view creation, clipboard listen |
| `ime/KeyboardView.kt` | Programmatic UI: top bar + 3 cards + tool bar + system strip |
| `ime/CandidateModel.kt` | Data class for Candidate and state enum |
| `ime/ClipboardDetector.kt` | Reads `ClipboardManager`, applies hash + 5-minute throttle |
| `ime/LocalStore.kt` | Reads `social_shared/` files (current profile, recent 3, dossier, messages) |
| `ime/LlmClient.kt` | OkHttp-backed caller; streams or blocks; returns 3 `Candidate`s or error |
| `ime/PromptBuilder.kt` | Assembles system prompt + history + clipboard context into `messages[]` |
| `MainActivity.kt` | (MODIFY) existing file; no IME-invoke logic here |

### Manifest & gradle

| File | Change |
|------|--------|
| `android/app/src/main/AndroidManifest.xml` | Add `<service>` for IME; `BIND_INPUT_METHOD` permission |
| `android/app/src/main/res/xml/method.xml` | (NEW) IME metadata (label, settings activity) |
| `android/app/build.gradle` | Add OkHttp + kotlinx-serialization-json dependencies |

---

## Milestone 1 — Local storage foundation

### Task 1: Define filesystem paths module

**Files:**
- Create: `distributions/android/flutter_app/lib/storage/paths.dart`
- Test: `distributions/android/flutter_app/test/storage/paths_test.dart`

- [ ] **Step 1: Write failing test**

```dart
// test/storage/paths_test.dart
import 'package:flutter_test/flutter_test.dart';
import 'package:social_assistant/storage/paths.dart';

void main() {
  test('profileDir returns expected subpath', () {
    final p = SharedPaths(root: '/tmp/social_shared');
    expect(p.profileDir('abc'), '/tmp/social_shared/profiles/abc');
    expect(p.messagesFile('abc'), '/tmp/social_shared/profiles/abc/messages.jsonl');
    expect(p.currentProfileFile, '/tmp/social_shared/current_profile_id');
    expect(p.recentProfilesFile, '/tmp/social_shared/recent_profile_ids');
  });
}
```

- [ ] **Step 2: Run to confirm it fails**

```bash
cd distributions/android/flutter_app && flutter test test/storage/paths_test.dart
```
Expected: FAIL — `SharedPaths` not found.

- [ ] **Step 3: Implement**

```dart
// lib/storage/paths.dart
import 'package:path_provider/path_provider.dart';

class SharedPaths {
  SharedPaths({required this.root});
  final String root;

  static Future<SharedPaths> resolve() async {
    final docs = await getApplicationDocumentsDirectory();
    return SharedPaths(root: '${docs.path}/social_shared');
  }

  String get profilesDir => '$root/profiles';
  String profileDir(String id) => '$profilesDir/$id';
  String messagesFile(String id) => '${profileDir(id)}/messages.jsonl';
  String metaFile(String id) => '${profileDir(id)}/meta.json';
  String dossierFile(String id) => '${profileDir(id)}/dossier.md';
  String get currentProfileFile => '$root/current_profile_id';
  String get recentProfilesFile => '$root/recent_profile_ids';
  String get latestContextDir => '$root/latest_context';
  String get candidatesFile => '$latestContextDir/candidates.json';
}
```

Add to `pubspec.yaml` under dependencies:
```yaml
  path_provider: ^2.1.3
```

- [ ] **Step 4: Run test, confirm pass**

```bash
flutter test test/storage/paths_test.dart
```
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add lib/storage/paths.dart test/storage/paths_test.dart pubspec.yaml
git commit -m "feat(storage): add SharedPaths module for local filesystem layout"
```

---

### Task 2: Profile model

**Files:**
- Modify: `distributions/android/flutter_app/lib/models/profile.dart`
- Test: `distributions/android/flutter_app/test/models/profile_test.dart`

- [ ] **Step 1: Write failing test**

```dart
// test/models/profile_test.dart
import 'package:flutter_test/flutter_test.dart';
import 'package:social_assistant/models/profile.dart';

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
```

- [ ] **Step 2: Run, confirm fails** (existing Profile doesn't match this shape).

- [ ] **Step 3: Implement (REWRITE the existing file)**

```dart
// lib/models/profile.dart
class Profile {
  final String id;
  final String displayName;
  final String? relationshipStage;
  final List<String> tags;
  final DateTime createdAt;
  final DateTime lastActiveAt;

  const Profile({
    required this.id,
    required this.displayName,
    this.relationshipStage,
    this.tags = const [],
    required this.createdAt,
    required this.lastActiveAt,
  });

  Map<String, dynamic> toJson() => {
        'id': id,
        'display_name': displayName,
        'relationship_stage': relationshipStage,
        'tags': tags,
        'created_at': createdAt.toIso8601String(),
        'last_active_at': lastActiveAt.toIso8601String(),
      };

  factory Profile.fromJson(Map<String, dynamic> j) => Profile(
        id: j['id'] as String,
        displayName: j['display_name'] as String,
        relationshipStage: j['relationship_stage'] as String?,
        tags: (j['tags'] as List?)?.cast<String>() ?? const [],
        createdAt: DateTime.parse(j['created_at'] as String),
        lastActiveAt: DateTime.parse(j['last_active_at'] as String),
      );

  Profile copyWith({String? displayName, String? relationshipStage, List<String>? tags, DateTime? lastActiveAt}) =>
      Profile(
        id: id,
        displayName: displayName ?? this.displayName,
        relationshipStage: relationshipStage ?? this.relationshipStage,
        tags: tags ?? this.tags,
        createdAt: createdAt,
        lastActiveAt: lastActiveAt ?? this.lastActiveAt,
      );

  String get initials {
    final t = displayName.trim();
    return t.isEmpty ? '?' : t.characters.first.toUpperCase();
  }
}
```

Note: `characters` import — add `import 'package:characters/characters.dart';` at top. `characters` is a transitive Flutter dep, no pubspec change.

- [ ] **Step 4: Run tests, confirm pass.**

- [ ] **Step 5: Commit**

```bash
git add lib/models/profile.dart test/models/profile_test.dart
git commit -m "feat(models): rewrite Profile as local-first model"
```

---

### Task 3: Message model

**Files:**
- Create: `distributions/android/flutter_app/lib/models/message.dart`
- Test: `distributions/android/flutter_app/test/models/message_test.dart`

- [ ] **Step 1: Write failing test**

```dart
// test/models/message_test.dart
import 'package:flutter_test/flutter_test.dart';
import 'package:social_assistant/models/message.dart';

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
```

- [ ] **Step 2: Run, confirm fails.**

- [ ] **Step 3: Implement**

```dart
// lib/models/message.dart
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
```

- [ ] **Step 4: Run, confirm pass.**

- [ ] **Step 5: Commit**

```bash
git add lib/models/message.dart test/models/message_test.dart
git commit -m "feat(models): add Message model with JSONL serialization"
```

---

### Task 4: ProfileStore — create + read

**Files:**
- Create: `distributions/android/flutter_app/lib/storage/profile_store.dart`
- Test: `distributions/android/flutter_app/test/storage/profile_store_test.dart`

- [ ] **Step 1: Write failing test**

```dart
// test/storage/profile_store_test.dart
import 'dart:io';
import 'package:flutter_test/flutter_test.dart';
import 'package:social_assistant/storage/paths.dart';
import 'package:social_assistant/storage/profile_store.dart';
import 'package:social_assistant/models/profile.dart';

void main() {
  late Directory tmp;
  late ProfileStore store;

  setUp(() async {
    tmp = await Directory.systemTemp.createTemp('pstore');
    final paths = SharedPaths(root: tmp.path);
    store = ProfileStore(paths: paths);
  });
  tearDown(() async => tmp.delete(recursive: true));

  test('create + get roundtrip', () async {
    final now = DateTime.utc(2026, 4, 25, 12);
    final p = await store.create(displayName: '小 A', now: now);
    expect(p.id.isNotEmpty, true);
    final back = await store.get(p.id);
    expect(back?.displayName, '小 A');
    expect(back?.createdAt, now);
  });

  test('list returns empty initially', () async {
    expect(await store.list(), isEmpty);
  });

  test('list returns created', () async {
    await store.create(displayName: 'A');
    await store.create(displayName: 'B');
    final list = await store.list();
    expect(list.length, 2);
    expect(list.map((p) => p.displayName).toSet(), {'A', 'B'});
  });
}
```

- [ ] **Step 2: Run, confirm fails.**

- [ ] **Step 3: Implement**

```dart
// lib/storage/profile_store.dart
import 'dart:convert';
import 'dart:io';
import '../models/profile.dart';
import 'paths.dart';

class ProfileStore {
  ProfileStore({required this.paths});
  final SharedPaths paths;

  Future<Profile> create({required String displayName, String? relationshipStage, DateTime? now}) async {
    final ts = now ?? DateTime.now().toUtc();
    final id = _genId(displayName, ts);
    final p = Profile(
      id: id,
      displayName: displayName,
      relationshipStage: relationshipStage,
      tags: const [],
      createdAt: ts,
      lastActiveAt: ts,
    );
    final dir = Directory(paths.profileDir(id));
    await dir.create(recursive: true);
    await File(paths.metaFile(id)).writeAsString(jsonEncode(p.toJson()));
    await File(paths.dossierFile(id)).writeAsString('# $displayName\n');
    await File(paths.messagesFile(id)).writeAsString('');
    return p;
  }

  Future<Profile?> get(String id) async {
    final f = File(paths.metaFile(id));
    if (!await f.exists()) return null;
    return Profile.fromJson(jsonDecode(await f.readAsString()) as Map<String, dynamic>);
  }

  Future<List<Profile>> list() async {
    final dir = Directory(paths.profilesDir);
    if (!await dir.exists()) return const [];
    final out = <Profile>[];
    await for (final e in dir.list()) {
      if (e is Directory) {
        final id = e.uri.pathSegments.where((s) => s.isNotEmpty).last;
        final p = await get(id);
        if (p != null) out.add(p);
      }
    }
    return out;
  }

  Future<void> update(Profile p) async {
    final f = File(paths.metaFile(p.id));
    await f.writeAsString(jsonEncode(p.toJson()));
  }

  Future<void> delete(String id) async {
    final dir = Directory(paths.profileDir(id));
    if (await dir.exists()) await dir.delete(recursive: true);
  }

  String _genId(String displayName, DateTime ts) {
    final slug = displayName.replaceAll(RegExp(r'[^a-zA-Z0-9\u4e00-\u9fa5]'), '_').toLowerCase();
    final stamp = ts.millisecondsSinceEpoch.toRadixString(36);
    return '${slug}_$stamp';
  }
}
```

- [ ] **Step 4: Run, confirm pass.**

- [ ] **Step 5: Commit**

```bash
git add lib/storage/profile_store.dart test/storage/profile_store_test.dart
git commit -m "feat(storage): add ProfileStore with create/get/list/update/delete"
```

---

### Task 5: SharedState — current profile + recent 3

**Files:**
- Create: `distributions/android/flutter_app/lib/storage/shared_state.dart`
- Test: `distributions/android/flutter_app/test/storage/shared_state_test.dart`

- [ ] **Step 1: Write failing test**

```dart
// test/storage/shared_state_test.dart
import 'dart:io';
import 'package:flutter_test/flutter_test.dart';
import 'package:social_assistant/storage/paths.dart';
import 'package:social_assistant/storage/shared_state.dart';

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
```

- [ ] **Step 2: Run, confirm fails.**

- [ ] **Step 3: Implement**

```dart
// lib/storage/shared_state.dart
import 'dart:convert';
import 'dart:io';
import 'paths.dart';

class SharedState {
  SharedState({required this.paths});
  final SharedPaths paths;

  Future<String?> currentProfileId() async {
    final f = File(paths.currentProfileFile);
    if (!await f.exists()) return null;
    final s = (await f.readAsString()).trim();
    return s.isEmpty ? null : s;
  }

  Future<void> setCurrentProfileId(String? id) async {
    final f = File(paths.currentProfileFile);
    await f.parent.create(recursive: true);
    await f.writeAsString(id ?? '');
  }

  Future<List<String>> recentProfileIds() async {
    final f = File(paths.recentProfilesFile);
    if (!await f.exists()) return const [];
    final j = jsonDecode(await f.readAsString()) as List;
    return j.cast<String>();
  }

  Future<void> pushRecentProfile(String id) async {
    final current = await recentProfileIds();
    final next = [id, ...current.where((x) => x != id)].take(3).toList();
    final f = File(paths.recentProfilesFile);
    await f.parent.create(recursive: true);
    await f.writeAsString(jsonEncode(next));
  }
}
```

- [ ] **Step 4: Run, confirm pass.**

- [ ] **Step 5: Commit**

```bash
git add lib/storage/shared_state.dart test/storage/shared_state_test.dart
git commit -m "feat(storage): add SharedState for current + recent profiles"
```

---

### Task 6: MessageStore — append + read

**Files:**
- Create: `distributions/android/flutter_app/lib/storage/message_store.dart`
- Test: `distributions/android/flutter_app/test/storage/message_store_test.dart`

- [ ] **Step 1: Write failing test**

```dart
// test/storage/message_store_test.dart
import 'dart:io';
import 'package:flutter_test/flutter_test.dart';
import 'package:social_assistant/models/message.dart';
import 'package:social_assistant/storage/message_store.dart';
import 'package:social_assistant/storage/paths.dart';
import 'package:social_assistant/storage/profile_store.dart';

void main() {
  late Directory tmp;
  late MessageStore ms;
  late String pid;

  setUp(() async {
    tmp = await Directory.systemTemp.createTemp('mstore');
    final paths = SharedPaths(root: tmp.path);
    final ps = ProfileStore(paths: paths);
    final p = await ps.create(displayName: '小 A');
    pid = p.id;
    ms = MessageStore(paths: paths);
  });
  tearDown(() async => tmp.delete(recursive: true));

  test('append + read', () async {
    await ms.append(pid, Message(
      ts: DateTime.utc(2026, 4, 25, 12), from: MessageSender.them,
      text: '你好', source: MessageSource.clipboard,
    ));
    await ms.append(pid, Message(
      ts: DateTime.utc(2026, 4, 25, 12, 1), from: MessageSender.me,
      text: '你也好', source: MessageSource.keyboardInsert,
    ));
    final all = await ms.readAll(pid);
    expect(all.length, 2);
    expect(all.first.text, '你好');
    expect(all.last.from, MessageSender.me);
  });

  test('readRecent limits', () async {
    for (var i = 0; i < 5; i++) {
      await ms.append(pid, Message(
        ts: DateTime.utc(2026, 4, 25, 12, i),
        from: MessageSender.them, text: 'm$i', source: MessageSource.clipboard,
      ));
    }
    final last3 = await ms.readRecent(pid, limit: 3);
    expect(last3.map((m) => m.text).toList(), ['m2', 'm3', 'm4']);
  });
}
```

- [ ] **Step 2: Run, confirm fails.**

- [ ] **Step 3: Implement**

```dart
// lib/storage/message_store.dart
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

  Future<List<Message>> readAll(String profileId) async {
    final f = File(paths.messagesFile(profileId));
    if (!await f.exists()) return const [];
    final lines = await f.readAsLines();
    return [for (final l in lines) if (l.trim().isNotEmpty) Message.fromJsonLine(l)];
  }

  Future<List<Message>> readRecent(String profileId, {int limit = 20}) async {
    final all = await readAll(profileId);
    return all.length <= limit ? all : all.sublist(all.length - limit);
  }
}
```

- [ ] **Step 4: Run, confirm pass.**

- [ ] **Step 5: Commit**

```bash
git add lib/storage/message_store.dart test/storage/message_store_test.dart
git commit -m "feat(storage): add MessageStore with append + recent reads"
```

---

## Milestone 2 — Flutter UI: profile management (local-first)

### Task 7: Strip backend dependencies from main.dart

**Files:**
- Modify: `distributions/android/flutter_app/lib/main.dart`
- Delete: `distributions/android/flutter_app/lib/api/client.dart`
- Delete: `distributions/android/flutter_app/lib/models/approval.dart`
- Delete: `distributions/android/flutter_app/lib/screens/draft_screen.dart`

- [ ] **Step 1: Create a backup branch-point commit, then delete files**

```bash
cd distributions/android/flutter_app
git rm lib/api/client.dart lib/models/approval.dart lib/screens/draft_screen.dart
```

- [ ] **Step 2: Rewrite `main.dart` minimally**

Replace entire file with:

```dart
// lib/main.dart
import 'package:flutter/material.dart';
import 'screens/home_screen.dart';

void main() => runApp(const SocialAssistantApp());

class SocialAssistantApp extends StatelessWidget {
  const SocialAssistantApp({super.key});
  @override
  Widget build(BuildContext context) => MaterialApp(
        title: 'Social Assistant',
        theme: ThemeData(
          colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xFFFF7EB3)),
          useMaterial3: true,
        ),
        home: const HomeScreen(),
      );
}
```

- [ ] **Step 3: Ensure the app still builds**

```bash
cd distributions/android/flutter_app && flutter analyze
```
Expected: analyzer complains about missing screens/widgets that reference deleted files. Expected failures will be fixed in Tasks 8-10.

- [ ] **Step 4: Commit**

```bash
git add -A
git commit -m "chore: remove backend-dependent files, slim main.dart"
```

---

### Task 8: HomeScreen — current profile + keyboard-enable guidance

**Files:**
- Modify: `distributions/android/flutter_app/lib/screens/home_screen.dart`

- [ ] **Step 1: Replace with this implementation**

```dart
// lib/screens/home_screen.dart
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import '../models/profile.dart';
import '../storage/paths.dart';
import '../storage/profile_store.dart';
import '../storage/shared_state.dart';
import 'profiles_screen.dart';
import 'settings_screen.dart';

class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key});
  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  Profile? _current;

  @override
  void initState() { super.initState(); _load(); }

  Future<void> _load() async {
    final paths = await SharedPaths.resolve();
    final state = SharedState(paths: paths);
    final store = ProfileStore(paths: paths);
    final id = await state.currentProfileId();
    if (id != null) {
      final p = await store.get(id);
      if (mounted) setState(() => _current = p);
    }
  }

  Future<void> _openKeyboardSettings() async {
    const ch = MethodChannel('social_assistant/ime');
    try { await ch.invokeMethod('openKeyboardSettings'); }
    catch (_) {}
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(
          title: const Text('Social Assistant'),
          actions: [
            IconButton(icon: const Icon(Icons.settings),
                onPressed: () => Navigator.push(context,
                    MaterialPageRoute(builder: (_) => const SettingsScreen()))),
          ],
        ),
        body: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Card(child: ListTile(
                leading: const CircleAvatar(child: Icon(Icons.person)),
                title: Text(_current?.displayName ?? '未选择对象'),
                subtitle: Text(_current == null ? '去档案列表里选一个' : '当前对象'),
                trailing: const Icon(Icons.chevron_right),
                onTap: () async {
                  await Navigator.push(context, MaterialPageRoute(builder: (_) => const ProfilesScreen()));
                  _load();
                },
              )),
              const SizedBox(height: 16),
              OutlinedButton.icon(
                icon: const Icon(Icons.keyboard),
                label: const Text('启用我们的键盘（系统设置）'),
                onPressed: _openKeyboardSettings,
              ),
            ],
          ),
        ),
      );
}
```

- [ ] **Step 2: Commit**

```bash
git add lib/screens/home_screen.dart
git commit -m "feat(ui): rewrite HomeScreen with local profile binding"
```

---

### Task 9: ProfilesScreen — list + select + new

**Files:**
- Modify: `distributions/android/flutter_app/lib/screens/profiles_screen.dart`

- [ ] **Step 1: Replace file**

```dart
// lib/screens/profiles_screen.dart
import 'package:flutter/material.dart';
import '../models/profile.dart';
import '../storage/paths.dart';
import '../storage/profile_store.dart';
import '../storage/shared_state.dart';
import 'profile_edit_screen.dart';

class ProfilesScreen extends StatefulWidget {
  const ProfilesScreen({super.key});
  @override
  State<ProfilesScreen> createState() => _ProfilesScreenState();
}

class _ProfilesScreenState extends State<ProfilesScreen> {
  List<Profile> _profiles = const [];
  String? _currentId;
  late SharedPaths _paths;
  late ProfileStore _store;
  late SharedState _state;

  @override
  void initState() { super.initState(); _init(); }

  Future<void> _init() async {
    _paths = await SharedPaths.resolve();
    _store = ProfileStore(paths: _paths);
    _state = SharedState(paths: _paths);
    await _reload();
  }

  Future<void> _reload() async {
    final list = await _store.list();
    final id = await _state.currentProfileId();
    if (mounted) setState(() { _profiles = list; _currentId = id; });
  }

  Future<void> _select(Profile p) async {
    await _state.setCurrentProfileId(p.id);
    await _state.pushRecentProfile(p.id);
    if (mounted) Navigator.pop(context);
  }

  Future<void> _delete(Profile p) async {
    await _store.delete(p.id);
    if (_currentId == p.id) await _state.setCurrentProfileId(null);
    await _reload();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('档案')),
        floatingActionButton: FloatingActionButton(
          onPressed: () async {
            await Navigator.push(context,
                MaterialPageRoute(builder: (_) => const ProfileEditScreen()));
            _reload();
          },
          child: const Icon(Icons.add),
        ),
        body: _profiles.isEmpty
            ? const Center(child: Text('还没有档案，点 + 新建'))
            : ListView.separated(
                itemCount: _profiles.length,
                separatorBuilder: (_, __) => const Divider(height: 1),
                itemBuilder: (_, i) {
                  final p = _profiles[i];
                  final isCurrent = p.id == _currentId;
                  return ListTile(
                    leading: CircleAvatar(child: Text(p.initials)),
                    title: Text(p.displayName),
                    subtitle: Text(p.relationshipStage ?? ''),
                    trailing: isCurrent
                        ? const Icon(Icons.check, color: Colors.green)
                        : null,
                    onTap: () => _select(p),
                    onLongPress: () async {
                      final ok = await showDialog<bool>(context: context,
                        builder: (_) => AlertDialog(
                          title: Text('删除 ${p.displayName}?'),
                          actions: [
                            TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('取消')),
                            TextButton(onPressed: () => Navigator.pop(context, true), child: const Text('删除')),
                          ],
                        ));
                      if (ok == true) _delete(p);
                    },
                  );
                },
              ),
      );
}
```

- [ ] **Step 2: Commit**

```bash
git add lib/screens/profiles_screen.dart
git commit -m "feat(ui): rewrite ProfilesScreen on local storage"
```

---

### Task 10: ProfileEditScreen — create + edit

**Files:**
- Create: `distributions/android/flutter_app/lib/screens/profile_edit_screen.dart`

- [ ] **Step 1: Create file**

```dart
// lib/screens/profile_edit_screen.dart
import 'package:flutter/material.dart';
import '../models/profile.dart';
import '../storage/paths.dart';
import '../storage/profile_store.dart';

class ProfileEditScreen extends StatefulWidget {
  const ProfileEditScreen({super.key, this.existing});
  final Profile? existing;
  @override
  State<ProfileEditScreen> createState() => _ProfileEditScreenState();
}

class _ProfileEditScreenState extends State<ProfileEditScreen> {
  late TextEditingController _name;
  late TextEditingController _stage;

  @override
  void initState() {
    super.initState();
    _name = TextEditingController(text: widget.existing?.displayName ?? '');
    _stage = TextEditingController(text: widget.existing?.relationshipStage ?? '');
  }

  @override
  void dispose() { _name.dispose(); _stage.dispose(); super.dispose(); }

  Future<void> _save() async {
    final paths = await SharedPaths.resolve();
    final store = ProfileStore(paths: paths);
    if (widget.existing == null) {
      await store.create(displayName: _name.text.trim(), relationshipStage: _stage.text.trim());
    } else {
      await store.update(widget.existing!.copyWith(
        displayName: _name.text.trim(),
        relationshipStage: _stage.text.trim(),
        lastActiveAt: DateTime.now().toUtc(),
      ));
    }
    if (mounted) Navigator.pop(context);
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(
          title: Text(widget.existing == null ? '新建档案' : '编辑档案'),
          actions: [TextButton(onPressed: _save, child: const Text('保存'))],
        ),
        body: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(
            children: [
              TextField(controller: _name, decoration: const InputDecoration(labelText: '称呼 *')),
              const SizedBox(height: 12),
              TextField(controller: _stage, decoration: const InputDecoration(labelText: '关系阶段（可选，如"暧昧期"）')),
            ],
          ),
        ),
      );
}
```

- [ ] **Step 2: Verify build**

```bash
flutter analyze
```
Expected: no errors.

- [ ] **Step 3: Commit**

```bash
git add lib/screens/profile_edit_screen.dart
git commit -m "feat(ui): add ProfileEditScreen"
```

---

### Task 11: SettingsScreen — LLM endpoint config

**Files:**
- Modify: `distributions/android/flutter_app/lib/screens/settings_screen.dart`

- [ ] **Step 1: Replace file**

```dart
// lib/screens/settings_screen.dart
import 'package:flutter/material.dart';
import 'package:shared_preferences/shared_preferences.dart';

class SettingsScreen extends StatefulWidget {
  const SettingsScreen({super.key});
  @override
  State<SettingsScreen> createState() => _SettingsScreenState();
}

class _SettingsScreenState extends State<SettingsScreen> {
  final _url = TextEditingController();
  final _key = TextEditingController();
  final _model = TextEditingController();

  @override
  void initState() { super.initState(); _load(); }

  Future<void> _load() async {
    final sp = await SharedPreferences.getInstance();
    _url.text = sp.getString('llm_url') ?? 'https://love-train.vercel.app/api/chat';
    _key.text = sp.getString('llm_key') ?? '';
    _model.text = sp.getString('llm_model') ?? 'claude-haiku-4-5-20251001';
    setState(() {});
  }

  Future<void> _save() async {
    final sp = await SharedPreferences.getInstance();
    await sp.setString('llm_url', _url.text.trim());
    await sp.setString('llm_key', _key.text.trim());
    await sp.setString('llm_model', _model.text.trim());
    if (mounted) Navigator.pop(context);
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('设置'),
          actions: [TextButton(onPressed: _save, child: const Text('保存'))]),
        body: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(children: [
            TextField(controller: _url, decoration: const InputDecoration(labelText: 'LLM API URL')),
            const SizedBox(height: 12),
            TextField(controller: _key, decoration: const InputDecoration(labelText: 'API Key (可留空，走 guest 模式)')),
            const SizedBox(height: 12),
            TextField(controller: _model, decoration: const InputDecoration(labelText: 'Model')),
          ]),
        ),
      );
}
```

- [ ] **Step 2: Commit**

```bash
git add lib/screens/settings_screen.dart
git commit -m "feat(ui): slim SettingsScreen to LLM config only"
```

---

### Task 12: Flutter build check

- [ ] **Step 1: Build debug APK to verify Flutter side compiles**

```bash
cd distributions/android/flutter_app && flutter build apk --debug
```
Expected: BUILD SUCCESSFUL.

- [ ] **Step 2: No commit (verification only).**

---

## Milestone 3 — Kotlin IME scaffolding

### Task 13: Register the IME in manifest

**Files:**
- Modify: `distributions/android/flutter_app/android/app/src/main/AndroidManifest.xml`
- Create: `distributions/android/flutter_app/android/app/src/main/res/xml/method.xml`

- [ ] **Step 1: Add service block to AndroidManifest**

In `<application>` section, after the existing `<activity>`, insert:

```xml
        <service
            android:name=".ime.SocialImeService"
            android:label="Social Assistant 键盘"
            android:permission="android.permission.BIND_INPUT_METHOD"
            android:exported="true">
            <intent-filter>
                <action android:name="android.view.InputMethod" />
            </intent-filter>
            <meta-data
                android:name="android.view.im"
                android:resource="@xml/method" />
        </service>
```

- [ ] **Step 2: Create `res/xml/method.xml`**

```xml
<?xml version="1.0" encoding="utf-8"?>
<input-method xmlns:android="http://schemas.android.com/apk/res/android"
    android:supportsSwitchingToNextInputMethod="true">
    <subtype
        android:label="Social Assistant 键盘"
        android:imeSubtypeLocale="zh_CN"
        android:imeSubtypeMode="keyboard" />
</input-method>
```

- [ ] **Step 3: Commit (the service class doesn't exist yet; that's next task)**

```bash
git add android/app/src/main/AndroidManifest.xml android/app/src/main/res/xml/method.xml
git commit -m "feat(ime): register SocialImeService in manifest"
```

---

### Task 14: SocialImeService skeleton (renders static "hello")

**Files:**
- Create: `distributions/android/flutter_app/android/app/src/main/kotlin/com/example/social_assistant/ime/SocialImeService.kt`

First, confirm the existing package name:

```bash
grep -r "package " distributions/android/flutter_app/android/app/src/main/kotlin/ | head -1
```

Use whatever the existing `MainActivity.kt` package is. If absent or different, adapt the path below. For this plan we assume `com.example.social_assistant`.

- [ ] **Step 1: Create the kotlin dir and file**

```bash
mkdir -p distributions/android/flutter_app/android/app/src/main/kotlin/com/example/social_assistant/ime
```

```kotlin
// android/app/src/main/kotlin/com/example/social_assistant/ime/SocialImeService.kt
package com.example.social_assistant.ime

import android.inputmethodservice.InputMethodService
import android.view.View
import android.widget.FrameLayout
import android.widget.TextView
import android.graphics.Color
import android.view.Gravity
import android.view.ViewGroup.LayoutParams.MATCH_PARENT
import android.view.ViewGroup.LayoutParams.WRAP_CONTENT

class SocialImeService : InputMethodService() {
    override fun onCreateInputView(): View {
        val root = FrameLayout(this).apply {
            setBackgroundColor(Color.parseColor("#111111"))
            layoutParams = android.view.ViewGroup.LayoutParams(MATCH_PARENT, 600)
        }
        val hello = TextView(this).apply {
            text = "Social Assistant 键盘（占位）"
            setTextColor(Color.WHITE)
            gravity = Gravity.CENTER
            layoutParams = FrameLayout.LayoutParams(MATCH_PARENT, WRAP_CONTENT).apply {
                gravity = Gravity.CENTER
            }
        }
        root.addView(hello)
        return root
    }
}
```

- [ ] **Step 2: Rebuild**

```bash
cd distributions/android/flutter_app && flutter build apk --debug
```
Expected: BUILD SUCCESSFUL.

- [ ] **Step 3: Install on device/emulator and verify**

```bash
flutter install
```

Manual verification:
1. On device: Settings → System → Languages & input → On-screen keyboard → Manage keyboards → enable "Social Assistant 键盘".
2. Open any text field (e.g., messages app), long-press space or tap keyboard selector, pick "Social Assistant 键盘".
3. Black bar appears with "Social Assistant 键盘（占位）" text.

- [ ] **Step 4: Commit**

```bash
git add android/app/src/main/kotlin/com/example/social_assistant/ime/SocialImeService.kt
git commit -m "feat(ime): add minimal SocialImeService with placeholder view"
```

---

### Task 15: MethodChannel — open keyboard settings from Flutter

**Files:**
- Modify: `distributions/android/flutter_app/android/app/src/main/kotlin/com/example/social_assistant/MainActivity.kt`

- [ ] **Step 1: Read current MainActivity.kt** (to preserve what's there)

```bash
cat distributions/android/flutter_app/android/app/src/main/kotlin/com/example/social_assistant/MainActivity.kt
```

- [ ] **Step 2: Add MethodChannel handler. Replace file contents with:**

```kotlin
package com.example.social_assistant

import android.content.Intent
import android.provider.Settings
import io.flutter.embedding.android.FlutterActivity
import io.flutter.embedding.engine.FlutterEngine
import io.flutter.plugin.common.MethodChannel

class MainActivity : FlutterActivity() {
    private val CHANNEL = "social_assistant/ime"

    override fun configureFlutterEngine(flutterEngine: FlutterEngine) {
        super.configureFlutterEngine(flutterEngine)
        MethodChannel(flutterEngine.dartExecutor.binaryMessenger, CHANNEL)
            .setMethodCallHandler { call, result ->
                when (call.method) {
                    "openKeyboardSettings" -> {
                        startActivity(Intent(Settings.ACTION_INPUT_METHOD_SETTINGS)
                            .setFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
                        result.success(null)
                    }
                    else -> result.notImplemented()
                }
            }
    }
}
```

If your existing MainActivity has a different package (e.g. contains `com.social_assistant` instead of `com.example.social_assistant`), update the `package` line AND update the Kotlin source dir for Task 14 to match.

- [ ] **Step 3: Rebuild, install, tap "启用我们的键盘"** — verify the system keyboard-settings screen opens.

- [ ] **Step 4: Commit**

```bash
git add android/app/src/main/kotlin/com/example/social_assistant/MainActivity.kt
git commit -m "feat(ime): add MethodChannel to open keyboard settings"
```

---

## Milestone 4 — Keyboard reads shared state

### Task 16: LocalStore (Kotlin) — read current profile + recent + messages

**Files:**
- Create: `distributions/android/flutter_app/android/app/src/main/kotlin/com/example/social_assistant/ime/LocalStore.kt`

- [ ] **Step 1: Create file**

```kotlin
// ime/LocalStore.kt
package com.example.social_assistant.ime

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

data class ProfileMeta(
    val id: String,
    val displayName: String,
    val relationshipStage: String?,
)

data class MessageEntry(
    val ts: String,
    val from: String,     // "them" | "me"
    val text: String,
    val source: String,
)

class LocalStore(context: Context) {
    private val root: File = File(context.filesDir, "social_shared")

    fun currentProfileId(): String? {
        val f = File(root, "current_profile_id")
        if (!f.exists()) return null
        val s = f.readText().trim()
        return if (s.isEmpty()) null else s
    }

    fun recentProfileIds(): List<String> {
        val f = File(root, "recent_profile_ids")
        if (!f.exists()) return emptyList()
        val arr = JSONArray(f.readText())
        return (0 until arr.length()).map { arr.getString(it) }
    }

    fun profileMeta(id: String): ProfileMeta? {
        val f = File(root, "profiles/$id/meta.json")
        if (!f.exists()) return null
        val j = JSONObject(f.readText())
        return ProfileMeta(
            id = j.getString("id"),
            displayName = j.getString("display_name"),
            relationshipStage = j.optString("relationship_stage").takeIf { it.isNotEmpty() && it != "null" }
        )
    }

    fun dossier(id: String): String {
        val f = File(root, "profiles/$id/dossier.md")
        return if (f.exists()) f.readText() else ""
    }

    fun recentMessages(id: String, limit: Int = 20): List<MessageEntry> {
        val f = File(root, "profiles/$id/messages.jsonl")
        if (!f.exists()) return emptyList()
        val lines = f.readLines().filter { it.isNotBlank() }
        val tail = if (lines.size > limit) lines.subList(lines.size - limit, lines.size) else lines
        return tail.map {
            val j = JSONObject(it)
            MessageEntry(
                ts = j.getString("ts"),
                from = j.getString("from"),
                text = j.getString("text"),
                source = j.getString("source"),
            )
        }
    }

    fun appendMessage(id: String, entry: MessageEntry) {
        val dir = File(root, "profiles/$id")
        dir.mkdirs()
        val f = File(dir, "messages.jsonl")
        val obj = JSONObject().apply {
            put("ts", entry.ts)
            put("from", entry.from)
            put("text", entry.text)
            put("source", entry.source)
        }
        f.appendText(obj.toString() + "\n")
    }

    fun setCurrentProfileId(id: String) {
        root.mkdirs()
        File(root, "current_profile_id").writeText(id)
    }

    fun pushRecentProfile(id: String) {
        val current = recentProfileIds().toMutableList()
        current.remove(id)
        current.add(0, id)
        while (current.size > 3) current.removeAt(current.size - 1)
        val arr = JSONArray()
        current.forEach { arr.put(it) }
        File(root, "recent_profile_ids").writeText(arr.toString())
    }
}
```

- [ ] **Step 2: Build to confirm compiles**

```bash
cd distributions/android/flutter_app && flutter build apk --debug
```

- [ ] **Step 3: Commit**

```bash
git add android/app/src/main/kotlin/com/example/social_assistant/ime/LocalStore.kt
git commit -m "feat(ime): add LocalStore for reading shared profile data"
```

---

### Task 17: Show current profile in keyboard top bar

**Files:**
- Create: `distributions/android/flutter_app/android/app/src/main/kotlin/com/example/social_assistant/ime/KeyboardView.kt`
- Modify: `ime/SocialImeService.kt`

- [ ] **Step 1: Create KeyboardView.kt**

```kotlin
// ime/KeyboardView.kt
package com.example.social_assistant.ime

import android.content.Context
import android.graphics.Color
import android.view.Gravity
import android.view.View
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.FrameLayout

class KeyboardView(context: Context) : LinearLayout(context) {
    private val topBar: TextView
    val cardHost: LinearLayout
    private val toolBar: LinearLayout

    init {
        orientation = VERTICAL
        setBackgroundColor(Color.parseColor("#1A1A1A"))

        topBar = TextView(context).apply {
            text = "未选择档案"
            setTextColor(Color.WHITE)
            textSize = 14f
            setPadding(24, 20, 24, 20)
            gravity = Gravity.CENTER_VERTICAL
        }
        addView(topBar, LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT))

        cardHost = LinearLayout(context).apply {
            orientation = VERTICAL
            setPadding(12, 8, 12, 8)
        }
        addView(cardHost, LayoutParams(LayoutParams.MATCH_PARENT, 540))

        toolBar = LinearLayout(context).apply {
            orientation = HORIZONTAL
            setPadding(12, 12, 12, 12)
            setBackgroundColor(Color.parseColor("#101010"))
        }
        toolBar.addView(TextView(context).apply {
            text = "🔄 换一批"
            setTextColor(Color.WHITE)
            setPadding(16, 8, 16, 8)
        })
        addView(toolBar, LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT))
    }

    fun setTopBarText(text: String) { topBar.text = text }

    fun setCards(cards: List<Pair<String, String>>) {
        cardHost.removeAllViews()
        for ((strategy, content) in cards) {
            val card = LinearLayout(context).apply {
                orientation = VERTICAL
                setBackgroundColor(Color.parseColor("#2A2A2A"))
                setPadding(20, 16, 20, 16)
            }
            card.addView(TextView(context).apply {
                text = "[$strategy]"; setTextColor(Color.parseColor("#FF9FC4")); textSize = 12f
            })
            card.addView(TextView(context).apply {
                text = content; setTextColor(Color.WHITE); textSize = 16f
                setPadding(0, 8, 0, 0)
            })
            val lp = LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT).apply {
                topMargin = 8; bottomMargin = 8
            }
            cardHost.addView(card, lp)
        }
    }

    fun setEmpty(msg: String) {
        cardHost.removeAllViews()
        cardHost.addView(TextView(context).apply {
            text = msg; setTextColor(Color.parseColor("#AAAAAA"))
            gravity = Gravity.CENTER; setPadding(24, 96, 24, 96)
        }, LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.MATCH_PARENT))
    }
}
```

- [ ] **Step 2: Update SocialImeService to use it**

Replace the file:

```kotlin
// ime/SocialImeService.kt
package com.example.social_assistant.ime

import android.inputmethodservice.InputMethodService
import android.view.View

class SocialImeService : InputMethodService() {
    private var view: KeyboardView? = null
    private val store by lazy { LocalStore(this) }

    override fun onCreateInputView(): View {
        val v = KeyboardView(this)
        view = v
        return v
    }

    override fun onStartInputView(info: android.view.inputmethod.EditorInfo?, restarting: Boolean) {
        super.onStartInputView(info, restarting)
        refresh()
    }

    private fun refresh() {
        val v = view ?: return
        val pid = store.currentProfileId()
        if (pid == null) {
            v.setTopBarText("未选择档案")
            v.setEmpty("请在 App 里选择聊天对象")
            return
        }
        val meta = store.profileMeta(pid)
        v.setTopBarText("当前：${meta?.displayName ?: pid}")
        v.setEmpty("复制对方消息后切回键盘即可")
    }
}
```

- [ ] **Step 3: Rebuild + install + verify**

Manually: create a profile in the Flutter app, select it, switch to any text field, switch to our keyboard. Expected: top bar shows "当前：<profile name>".

- [ ] **Step 4: Commit**

```bash
git add android/app/src/main/kotlin/com/example/social_assistant/ime/KeyboardView.kt
git add android/app/src/main/kotlin/com/example/social_assistant/ime/SocialImeService.kt
git commit -m "feat(ime): render top bar with current profile name"
```

---

## Milestone 5 — Clipboard → LLM → 3 candidates

### Task 18: Add OkHttp dependency

**Files:**
- Modify: `distributions/android/flutter_app/android/app/build.gradle`

- [ ] **Step 1: In the `dependencies { ... }` block, add:**

```gradle
    implementation "com.squareup.okhttp3:okhttp:4.12.0"
```

- [ ] **Step 2: Rebuild**

```bash
cd distributions/android/flutter_app && flutter build apk --debug
```
Expected: BUILD SUCCESSFUL.

- [ ] **Step 3: Commit**

```bash
git add android/app/build.gradle
git commit -m "build(ime): add okhttp dependency"
```

---

### Task 19: LlmClient — call chat API, parse 3 candidates

**Files:**
- Create: `distributions/android/flutter_app/android/app/src/main/kotlin/com/example/social_assistant/ime/LlmClient.kt`

The API contract we target is compatible with love-train's `/api/chat` (OpenAI-style messages in, assistant text out). We expect the LLM to return JSON in its text content that we parse.

- [ ] **Step 1: Create file**

```kotlin
// ime/LlmClient.kt
package com.example.social_assistant.ime

import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.TimeUnit

data class Candidate(val strategy: String, val text: String)

sealed class LlmResult {
    data class Ok(val cards: List<Candidate>) : LlmResult()
    data class Err(val reason: String) : LlmResult()
}

class LlmClient(private val endpoint: String, private val apiKey: String, private val model: String) {
    private val http = OkHttpClient.Builder()
        .callTimeout(20, TimeUnit.SECONDS)
        .build()
    private val JSON = "application/json; charset=utf-8".toMediaType()

    fun generate(messages: List<Map<String, Any>>): LlmResult {
        val body = JSONObject().apply {
            put("model", model)
            put("messages", JSONArray(messages.map { JSONObject(it) }))
        }.toString().toRequestBody(JSON)

        val req = Request.Builder().url(endpoint).post(body).apply {
            if (apiKey.isNotBlank()) header("Authorization", "Bearer $apiKey")
        }.build()

        return try {
            http.newCall(req).execute().use { r ->
                if (!r.isSuccessful) return LlmResult.Err("HTTP ${r.code}")
                val raw = r.body?.string() ?: return LlmResult.Err("empty body")
                parseCards(raw)
            }
        } catch (e: Exception) {
            LlmResult.Err(e.message ?: "network error")
        }
    }

    private fun parseCards(raw: String): LlmResult {
        // Response envelope varies; tolerate both { content: "..." } and OpenAI-style
        val root = JSONObject(raw)
        val content: String = when {
            root.has("content") -> root.getString("content")
            root.has("choices") -> {
                val c = root.getJSONArray("choices").getJSONObject(0)
                c.getJSONObject("message").getString("content")
            }
            else -> return LlmResult.Err("unknown response shape")
        }
        // content is expected to be JSON like {"cards":[{"strategy":"顺接","text":"..."}...]}
        val start = content.indexOf('{')
        val end = content.lastIndexOf('}')
        if (start < 0 || end <= start) return LlmResult.Err("no json in content")
        val inner = JSONObject(content.substring(start, end + 1))
        val arr = inner.getJSONArray("cards")
        val cards = (0 until arr.length()).map {
            val o = arr.getJSONObject(it)
            Candidate(o.getString("strategy"), o.getString("text"))
        }
        if (cards.size < 3) return LlmResult.Err("expected 3 cards, got ${cards.size}")
        return LlmResult.Ok(cards.take(3))
    }
}
```

- [ ] **Step 2: Build to verify compiles**

```bash
cd distributions/android/flutter_app && flutter build apk --debug
```

- [ ] **Step 3: Commit**

```bash
git add android/app/src/main/kotlin/com/example/social_assistant/ime/LlmClient.kt
git commit -m "feat(ime): add LlmClient with OkHttp + JSON parsing"
```

---

### Task 20: PromptBuilder — compose system + history + context

**Files:**
- Create: `distributions/android/flutter_app/android/app/src/main/kotlin/com/example/social_assistant/ime/PromptBuilder.kt`

- [ ] **Step 1: Create file**

```kotlin
// ime/PromptBuilder.kt
package com.example.social_assistant.ime

object PromptBuilder {
    fun build(
        meta: ProfileMeta?,
        dossier: String,
        history: List<MessageEntry>,
        newContext: String,
    ): List<Map<String, Any>> {
        val name = meta?.displayName ?: "对方"
        val stage = meta?.relationshipStage ?: "不明"
        val historyStr = history.joinToString("\n") {
            val role = if (it.from == "them") name else "我"
            "$role: ${it.text}"
        }
        val system = """
            你是一个中文社交回复助手。用户在和"$name"（关系阶段：$stage）聊天。
            关于对方的档案：
            $dossier

            最近的聊天（已按时间顺序）：
            $historyStr

            用户刚刚收到对方的新消息，你需要生成 3 条风格不同的候选回复。
            必须严格返回以下 JSON 格式（不要任何其他说明文字）：
            {"cards":[
              {"strategy":"<8字以内策略标签，如 顺接/反问/推拉/共情/幽默>", "text":"<回复文本>"},
              {"strategy":"...", "text":"..."},
              {"strategy":"...", "text":"..."}
            ]}
            每条回复 20-60 字，中文，自然口语，不要标点堆砌。
        """.trimIndent()

        return listOf(
            mapOf("role" to "system", "content" to system),
            mapOf("role" to "user", "content" to "对方刚发来：\n$newContext"),
        )
    }
}
```

- [ ] **Step 2: Build to verify compiles.**

- [ ] **Step 3: Commit**

```bash
git add android/app/src/main/kotlin/com/example/social_assistant/ime/PromptBuilder.kt
git commit -m "feat(ime): add PromptBuilder for message composition"
```

---

### Task 21: ClipboardDetector with hash + throttle

**Files:**
- Create: `distributions/android/flutter_app/android/app/src/main/kotlin/com/example/social_assistant/ime/ClipboardDetector.kt`

- [ ] **Step 1: Create file**

```kotlin
// ime/ClipboardDetector.kt
package com.example.social_assistant.ime

import android.content.ClipboardManager
import android.content.Context
import java.security.MessageDigest

class ClipboardDetector(context: Context) {
    private val cm = context.getSystemService(Context.CLIPBOARD_SERVICE) as ClipboardManager
    private var lastHash: String? = null
    private var lastTs: Long = 0

    /** Returns current clipboard text if it's new + non-trivial, else null. */
    fun consumeNew(): String? {
        val item = cm.primaryClip?.getItemAt(0) ?: return null
        val text = item.text?.toString()?.trim().orEmpty()
        if (text.length < 2) return null
        val h = sha256(text)
        val now = System.currentTimeMillis()
        if (h == lastHash && now - lastTs < 5 * 60_000) return null
        lastHash = h; lastTs = now
        return text
    }

    private fun sha256(s: String): String {
        val md = MessageDigest.getInstance("SHA-256")
        return md.digest(s.toByteArray()).joinToString("") { "%02x".format(it) }
    }
}
```

- [ ] **Step 2: Commit**

```bash
git add android/app/src/main/kotlin/com/example/social_assistant/ime/ClipboardDetector.kt
git commit -m "feat(ime): add ClipboardDetector with throttling"
```

---

### Task 22: Wire clipboard → LLM → cards in service

**Files:**
- Modify: `ime/SocialImeService.kt`
- Modify: `ime/KeyboardView.kt` (add card click + loading state support)

- [ ] **Step 1: Add loading + click support to KeyboardView**

Add these methods at the bottom of `KeyboardView` class (before the closing `}`):

```kotlin
    var onCardTap: ((String) -> Unit)? = null
    var onRefresh: (() -> Unit)? = null

    fun setLoading() {
        cardHost.removeAllViews()
        val tv = TextView(context).apply {
            text = "AI 思考中…"; setTextColor(Color.parseColor("#BBBBBB"))
            gravity = Gravity.CENTER; setPadding(24, 96, 24, 96)
        }
        cardHost.addView(tv, LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.MATCH_PARENT))
    }

    fun setCardsClickable(cards: List<Pair<String, String>>) {
        cardHost.removeAllViews()
        for ((strategy, content) in cards) {
            val card = LinearLayout(context).apply {
                orientation = VERTICAL
                setBackgroundColor(Color.parseColor("#2A2A2A"))
                setPadding(20, 16, 20, 16)
                isClickable = true
                setOnClickListener { onCardTap?.invoke(content) }
            }
            card.addView(TextView(context).apply {
                text = "[$strategy]"; setTextColor(Color.parseColor("#FF9FC4")); textSize = 12f
            })
            card.addView(TextView(context).apply {
                text = content; setTextColor(Color.WHITE); textSize = 16f
                setPadding(0, 8, 0, 0)
            })
            val lp = LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT).apply {
                topMargin = 8; bottomMargin = 8
            }
            cardHost.addView(card, lp)
        }
    }
```

And make the "换一批" text clickable. Find the line that adds the 换一批 TextView in the `init` block, and replace it with:

```kotlin
        toolBar.addView(TextView(context).apply {
            text = "🔄 换一批"
            setTextColor(Color.WHITE)
            setPadding(16, 8, 16, 8)
            isClickable = true
            setOnClickListener { onRefresh?.invoke() }
        })
```

- [ ] **Step 2: Update SocialImeService**

Replace file contents:

```kotlin
// ime/SocialImeService.kt
package com.example.social_assistant.ime

import android.content.Context
import android.inputmethodservice.InputMethodService
import android.view.View
import android.view.inputmethod.EditorInfo
import androidx.preference.PreferenceManager
import kotlin.concurrent.thread

class SocialImeService : InputMethodService() {
    private var view: KeyboardView? = null
    private val store by lazy { LocalStore(this) }
    private val clip by lazy { ClipboardDetector(this) }
    private var lastContext: String? = null
    private var lastCards: List<Candidate> = emptyList()

    override fun onCreateInputView(): View {
        val v = KeyboardView(this)
        v.onCardTap = { text -> insertAndRecord(text) }
        v.onRefresh = { regenerate() }
        view = v
        return v
    }

    override fun onStartInputView(info: EditorInfo?, restarting: Boolean) {
        super.onStartInputView(info, restarting)
        refreshOnOpen()
    }

    private fun refreshOnOpen() {
        val v = view ?: return
        val pid = store.currentProfileId()
        if (pid == null) {
            v.setTopBarText("未选择档案")
            v.setEmpty("请在 App 里选择聊天对象")
            return
        }
        val meta = store.profileMeta(pid)
        v.setTopBarText("当前：${meta?.displayName ?: pid}")

        val newCtx = clip.consumeNew()
        if (newCtx == null) {
            if (lastCards.isNotEmpty()) {
                v.setCardsClickable(lastCards.map { it.strategy to it.text })
            } else {
                v.setEmpty("复制对方消息后切回键盘即可")
            }
            return
        }
        lastContext = newCtx
        generate(pid, newCtx)
    }

    private fun regenerate() {
        val pid = store.currentProfileId() ?: return
        val ctx = lastContext ?: return
        generate(pid, ctx)
    }

    private fun generate(pid: String, newCtx: String) {
        val v = view ?: return
        v.setLoading()

        val sp = androidx.preference.PreferenceManager.getDefaultSharedPreferences(this)
        val url = sp.getString("flutter.llm_url", "") ?: ""
        val key = sp.getString("flutter.llm_key", "") ?: ""
        val model = sp.getString("flutter.llm_model", "claude-haiku-4-5-20251001") ?: "claude-haiku-4-5-20251001"

        if (url.isBlank()) {
            v.setEmpty("请先在 App 设置里配置 LLM URL")
            return
        }

        val meta = store.profileMeta(pid)
        val dossier = store.dossier(pid)
        val history = store.recentMessages(pid, limit = 20)
        val messages = PromptBuilder.build(meta, dossier, history, newCtx)

        thread {
            val client = LlmClient(url, key, model)
            val res = client.generate(messages)
            view?.post {
                when (res) {
                    is LlmResult.Ok -> {
                        lastCards = res.cards
                        view?.setCardsClickable(res.cards.map { it.strategy to it.text })
                        // Record the opponent message
                        store.appendMessage(pid, MessageEntry(
                            ts = java.time.Instant.now().toString(),
                            from = "them", text = newCtx, source = "clipboard"
                        ))
                    }
                    is LlmResult.Err -> {
                        if (lastCards.isNotEmpty()) {
                            view?.setCardsClickable(lastCards.map { it.strategy to it.text })
                        } else {
                            view?.setEmpty("生成失败：${res.reason}")
                        }
                    }
                }
            }
        }
    }

    private fun insertAndRecord(text: String) {
        currentInputConnection?.commitText(text, 1)
        val pid = store.currentProfileId() ?: return
        store.appendMessage(pid, MessageEntry(
            ts = java.time.Instant.now().toString(),
            from = "me", text = text, source = "keyboard_insert"
        ))
    }
}
```

- [ ] **Step 3: Add androidx.preference to gradle**

In `android/app/build.gradle` dependencies block, add:

```gradle
    implementation "androidx.preference:preference-ktx:1.2.1"
```

**Note:** shared_preferences Flutter plugin stores keys prefixed with `flutter.`, which is why the Kotlin side reads `flutter.llm_url`.

- [ ] **Step 4: Rebuild + install + end-to-end test**

Manual verification:
1. Configure LLM URL/key/model in Flutter Settings.
2. Select a profile.
3. Open any chat app, copy a message from a friend.
4. Switch to Social Assistant keyboard.
5. Expected: loading state, then 3 cards with strategy labels.
6. Tap a card → text is inserted into the chat's input field.
7. Tap "换一批" → loading state → new 3 cards.

- [ ] **Step 5: Commit**

```bash
git add android/app/src/main/kotlin/com/example/social_assistant/ime/SocialImeService.kt
git add android/app/src/main/kotlin/com/example/social_assistant/ime/KeyboardView.kt
git add android/app/build.gradle
git commit -m "feat(ime): clipboard → LLM → 3 candidates + card insert"
```

---

## Milestone 6 — Polish flow + recent-profiles switch

### Task 23: Intent input + "帮润色" in keyboard

**Files:**
- Modify: `ime/KeyboardView.kt`
- Modify: `ime/PromptBuilder.kt`
- Modify: `ime/SocialImeService.kt`

- [ ] **Step 1: Add intent input row to KeyboardView toolbar**

In `KeyboardView.init` block, after the 换一批 TextView is added, add:

```kotlin
        val intentEdit = android.widget.EditText(context).apply {
            hint = "告诉 AI 我想说啥..."
            setTextColor(Color.WHITE)
            setHintTextColor(Color.parseColor("#888888"))
            setBackgroundColor(Color.parseColor("#222222"))
            setPadding(16, 8, 16, 8)
            textSize = 14f
        }
        val polishBtn = TextView(context).apply {
            text = "帮润色"
            setTextColor(Color.parseColor("#FF9FC4"))
            setPadding(16, 8, 16, 8)
            isClickable = true
            setOnClickListener {
                val s = intentEdit.text.toString().trim()
                if (s.isNotEmpty()) onPolish?.invoke(s)
            }
        }
        toolBar.addView(intentEdit, LayoutParams(0, LayoutParams.WRAP_CONTENT, 1f))
        toolBar.addView(polishBtn)
```

Add the field at top of class:

```kotlin
    var onPolish: ((String) -> Unit)? = null
```

- [ ] **Step 2: Add polish prompt builder**

Add to `PromptBuilder`:

```kotlin
    fun buildPolish(
        meta: ProfileMeta?,
        dossier: String,
        history: List<MessageEntry>,
        userIntent: String,
    ): List<Map<String, Any>> {
        val name = meta?.displayName ?: "对方"
        val historyStr = history.joinToString("\n") {
            val role = if (it.from == "them") name else "我"
            "$role: ${it.text}"
        }
        val system = """
            用户在和"$name"聊天。关于对方：$dossier

            最近对话：
            $historyStr

            用户告诉你他想表达的意思，你要把它润色成 3 种不同语气的中文回复。
            返回 JSON（不要其他文字）：
            {"cards":[
              {"strategy":"直接", "text":"..."},
              {"strategy":"矜持", "text":"..."},
              {"strategy":"半开玩笑", "text":"..."}
            ]}
        """.trimIndent()
        return listOf(
            mapOf("role" to "system", "content" to system),
            mapOf("role" to "user", "content" to "我想表达：$userIntent"),
        )
    }
```

- [ ] **Step 3: Wire polish handler in SocialImeService**

Add to `onCreateInputView`:

```kotlin
        v.onPolish = { intent -> polish(intent) }
```

Add method:

```kotlin
    private fun polish(intent: String) {
        val pid = store.currentProfileId() ?: return
        val v = view ?: return
        v.setLoading()
        val sp = androidx.preference.PreferenceManager.getDefaultSharedPreferences(this)
        val url = sp.getString("flutter.llm_url", "") ?: return
        val key = sp.getString("flutter.llm_key", "") ?: ""
        val model = sp.getString("flutter.llm_model", "claude-haiku-4-5-20251001") ?: "claude-haiku-4-5-20251001"
        val meta = store.profileMeta(pid)
        val dossier = store.dossier(pid)
        val history = store.recentMessages(pid, limit = 20)
        val messages = PromptBuilder.buildPolish(meta, dossier, history, intent)
        thread {
            val res = LlmClient(url, key, model).generate(messages)
            view?.post {
                when (res) {
                    is LlmResult.Ok -> {
                        lastCards = res.cards
                        view?.setCardsClickable(res.cards.map { it.strategy to it.text })
                    }
                    is LlmResult.Err -> view?.setEmpty("润色失败：${res.reason}")
                }
            }
        }
    }
```

- [ ] **Step 4: Rebuild + install + test polish**

Manual: type something in the intent box, tap 帮润色, expect 3 polished variants.

- [ ] **Step 5: Commit**

```bash
git add android/app/src/main/kotlin/com/example/social_assistant/ime/KeyboardView.kt
git add android/app/src/main/kotlin/com/example/social_assistant/ime/PromptBuilder.kt
git add android/app/src/main/kotlin/com/example/social_assistant/ime/SocialImeService.kt
git commit -m "feat(ime): add polish flow (intent → 3 tone variants)"
```

---

### Task 24: Recent-3 profile switch in keyboard top bar

**Files:**
- Modify: `ime/KeyboardView.kt`
- Modify: `ime/SocialImeService.kt`

- [ ] **Step 1: Add recent chips row under the top bar**

Modify `KeyboardView`: change `topBar` from `TextView` to a `LinearLayout` with a name label + chips row. Replace the topBar block in `init` with:

```kotlin
        val topContainer = LinearLayout(context).apply {
            orientation = HORIZONTAL
            setPadding(24, 16, 24, 16)
        }
        topBar = TextView(context).apply {
            text = "未选择档案"
            setTextColor(Color.WHITE)
            textSize = 14f
        }
        topContainer.addView(topBar, LayoutParams(LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT).apply {
            rightMargin = 24
        })
        recentChipsRow = LinearLayout(context).apply { orientation = HORIZONTAL }
        topContainer.addView(recentChipsRow, LayoutParams(0, LayoutParams.WRAP_CONTENT, 1f))
        addView(topContainer, LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT))
```

Add fields at top of class:

```kotlin
    private val recentChipsRow: LinearLayout
    var onProfileSwitch: ((String) -> Unit)? = null
```

Add method:

```kotlin
    fun setRecentProfiles(items: List<Pair<String, String>>) { // list of (id, displayName)
        recentChipsRow.removeAllViews()
        for ((id, name) in items) {
            val chip = TextView(context).apply {
                text = name
                setTextColor(Color.WHITE)
                setBackgroundColor(Color.parseColor("#333333"))
                setPadding(16, 6, 16, 6)
                textSize = 12f
                isClickable = true
                setOnClickListener { onProfileSwitch?.invoke(id) }
            }
            val lp = LayoutParams(LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT).apply {
                rightMargin = 12
            }
            recentChipsRow.addView(chip, lp)
        }
    }
```

- [ ] **Step 2: Wire in SocialImeService**

In `onCreateInputView`, add:

```kotlin
        v.onProfileSwitch = { id ->
            store.setCurrentProfileId(id)
            store.pushRecentProfile(id)
            refreshOnOpen()
        }
```

And in `refreshOnOpen`, after setting the top-bar text, populate chips:

```kotlin
        val recents = store.recentProfileIds()
            .filter { it != pid }
            .mapNotNull { rid -> store.profileMeta(rid)?.let { rid to it.displayName } }
        v.setRecentProfiles(recents)
```

- [ ] **Step 3: Rebuild + test**

Manual: create 3 profiles, select one, open keyboard. Top bar shows current name + chips for the other two. Tap a chip → top bar updates, empty state re-rendered.

- [ ] **Step 4: Commit**

```bash
git add android/app/src/main/kotlin/com/example/social_assistant/ime/KeyboardView.kt
git add android/app/src/main/kotlin/com/example/social_assistant/ime/SocialImeService.kt
git commit -m "feat(ime): recent-3 profile switch chips in top bar"
```

---

## Milestone 7 — Verification & docs

### Task 25: End-to-end smoke test checklist

**Files:** — no code, manual verification only.

- [ ] **Step 1: Run the app on a physical device (clipboard reads are unreliable on emulators)**

```bash
cd distributions/android/flutter_app && flutter run
```

- [ ] **Step 2: Execute this checklist**

1. [ ] Launch app → no crash, home screen shows "未选择对象"
2. [ ] Tap the profile card → opens empty profiles list → tap + → create "测试 A" → save → back → home shows "测试 A"
3. [ ] Tap "启用我们的键盘（系统设置）" → system keyboard settings opens
4. [ ] In system settings, enable Social Assistant 键盘, set as active (or add to keyboard switcher)
5. [ ] Open any chat app or notes app, tap the text field
6. [ ] Switch to Social Assistant 键盘 → top bar shows "当前：测试 A"
7. [ ] Copy text ("你今天在干嘛") in another app → switch to our keyboard → loading → 3 cards appear
8. [ ] Tap a card → text is inserted into the host text field
9. [ ] Tap 换一批 → new 3 cards
10. [ ] Type in intent box "想约她周末" → tap 帮润色 → 3 polished variants
11. [ ] Create a 2nd profile in app → back to keyboard → see chip for 2nd profile → tap → top bar switches

- [ ] **Step 3: If any step fails**, debug and add a regression test if the failure is in Dart-testable code. For Kotlin IME issues, manual re-test is sufficient for MVP.

- [ ] **Step 4: Commit once green (no code changes needed if everything passed)**

```bash
git commit --allow-empty -m "test: android MVP end-to-end smoke passed"
```

---

### Task 26: Update README with setup + usage

**Files:**
- Modify: `distributions/android/flutter_app/README.md` (create if missing)

- [ ] **Step 1: Write README covering**

Create/overwrite with:

```markdown
# Social Assistant — Android MVP

## Overview

Local-first Android keyboard (IME) that generates AI reply candidates for social chat apps. All profile data and chat history are stored on-device. LLM calls are made from the keyboard directly to a configured OpenAI-compatible chat endpoint.

## Build & install

```bash
cd distributions/android/flutter_app
flutter pub get
flutter build apk --debug
flutter install
```

## First-time setup

1. Open the app → ⚙️ Settings → fill in:
   - LLM API URL (default: `https://love-train.vercel.app/api/chat`)
   - API key (optional, depends on endpoint)
   - Model (default: `claude-haiku-4-5-20251001`)
2. Home → tap the profile card → + to create a profile → tap to select it as current
3. Home → "启用我们的键盘（系统设置）" → enable Social Assistant 键盘 in Android keyboard settings
4. In any chat app, switch to our keyboard (long-press space or use keyboard switcher)

## Usage

- **Reply to an incoming message**: copy the opponent's message → switch to our keyboard → tap a card to insert
- **Refresh suggestions**: 🔄 换一批
- **Compose from your own intent**: type in the intent box → "帮润色"
- **Switch profile**: tap a chip in the top bar; or for new profiles, return to the app

## Deferred (not in this build)

- Screenshot share flow (Plan 2)
- iOS version (Plan 3)
- 24-hour screenshot purge + 60-day history compaction (Plan 4)
```

- [ ] **Step 2: Commit**

```bash
git add distributions/android/flutter_app/README.md
git commit -m "docs: android MVP setup + usage README"
```

---

## Open items deferred to follow-up plans

- **Plan 2**: Share Extension (screenshot → app → candidates). Requires an `Activity` with `android.intent.action.SEND` + `image/*` filter, LLM vision call, transcript-into-messages.jsonl writer.
- **Plan 3**: iOS port. App Group, Swift Keyboard Extension, Swift Share Extension, Flutter ↔ native bridge.
- **Plan 4**: 24h screenshot purge + 60-day message compaction job in the Main App.
- **Backend optimization** (separate spec): streaming response, Haiku default, Vercel Edge runtime, parallel 3-prompt generation.
