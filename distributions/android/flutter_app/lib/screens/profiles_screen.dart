import 'dart:convert';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:image_picker/image_picker.dart';

import '../api/llm_client.dart';
import '../models/profile.dart';
import '../prompts.dart';
import '../storage/paths.dart';
import '../storage/profile_store.dart';
import '../storage/settings_store.dart';
import '../storage/shared_state.dart';
import '../theme.dart';
import 'profile_create_screen.dart';
import 'profile_edit_screen.dart';
import 'self_profile_screen.dart';

class ProfilesScreen extends StatefulWidget {
  const ProfilesScreen({
    super.key,
    this.showDashboardHeader = false,
  });

  final bool showDashboardHeader;

  @override
  State<ProfilesScreen> createState() => _ProfilesScreenState();
}

class _ProfilesScreenState extends State<ProfilesScreen> {
  final _picker = ImagePicker();
  List<Profile> _profiles = const [];
  String? _currentId;
  bool _loading = true;
  bool _selfProfileExists = false;
  String? _busyProfileId;
  late SharedPaths _paths;
  late ProfileStore _store;
  late SharedState _state;
  late SettingsStore _settingsStore;

  @override
  void initState() {
    super.initState();
    _init();
  }

  Future<void> _init() async {
    _paths = await SharedPaths.resolve();
    _store = ProfileStore(paths: _paths);
    _state = SharedState(paths: _paths);
    _settingsStore = SettingsStore(paths: _paths);
    await _reload();
  }

  Future<void> _reload() async {
    final list = await _store.list();
    final currentId = await _state.currentProfileId();
    final selfProfileExists = await File(_paths.selfProfileFile).exists();
    if (!mounted) {
      return;
    }
    setState(() {
      _profiles = list;
      _currentId = currentId;
      _selfProfileExists = selfProfileExists;
      _loading = false;
    });
  }

  Future<void> _select(Profile profile) async {
    await _state.setCurrentProfileId(profile.id);
    await _state.pushRecentProfile(profile.id);
    if (!mounted) {
      return;
    }
    setState(() => _currentId = profile.id);
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text('已切换到 ${profile.displayName}')),
    );
  }

  Future<void> _openKeyboardSettings() async {
    const channel = MethodChannel('social_assistant/ime');
    try {
      await channel.invokeMethod('openKeyboardSettings');
    } catch (_) {}
  }

  Future<void> _createProfile() async {
    final created = await Navigator.push<bool>(
      context,
      MaterialPageRoute(builder: (_) => const ProfileCreateScreen()),
    );
    if (created == true) {
      await _reload();
    }
  }

  Future<void> _editSelfProfile() async {
    final changed = await Navigator.push<bool>(
      context,
      MaterialPageRoute(builder: (_) => const SelfProfileScreen()),
    );
    if (changed == true) {
      await _reload();
    }
  }

  Future<void> _editProfile(Profile profile) async {
    final changed = await Navigator.push<bool>(
      context,
      MaterialPageRoute(
        builder: (_) => ProfileEditScreen(existing: profile),
      ),
    );
    if (changed == true) {
      await _reload();
    }
  }

  Future<void> _renameProfile(Profile profile) async {
    final controller = TextEditingController(text: profile.displayName);
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('重命名'),
        content: TextField(controller: controller),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('取消'),
          ),
          TextButton(
            onPressed: () => Navigator.pop(context, true),
            child: const Text('确定'),
          ),
        ],
      ),
    );
    final newName = controller.text.trim();
    if (confirmed != true ||
        newName.isEmpty ||
        newName == profile.displayName) {
      return;
    }
    await _store.renameProfile(profile.id, newName);
    await _reload();
    if (!mounted) {
      return;
    }
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(content: Text('已重命名')),
    );
  }

  Future<void> _deleteProfile(Profile profile) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text('删除 ${profile.displayName}?'),
        content: const Text('此操作不可撤销。'),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('取消'),
          ),
          TextButton(
            onPressed: () => Navigator.pop(context, true),
            child: const Text('删除'),
          ),
        ],
      ),
    );
    if (confirmed != true) {
      return;
    }
    await _store.delete(profile.id);
    if (_currentId == profile.id) {
      await _state.setCurrentProfileId(null);
    }
    await _reload();
  }

  Future<void> _supplementImages(Profile profile) async {
    final picked = await _picker.pickMultiImage();
    if (picked.isEmpty) {
      return;
    }
    final accepted = picked.take(10).toList();
    if (picked.length > accepted.length && mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('单次最多补充 10 张截图')),
      );
    }
    setState(() => _busyProfileId = profile.id);
    final client = LlmClient(settingsStore: _settingsStore);
    try {
      final dossierJson = jsonEncode({
        'personality_tags': profile.personalityTags,
        'interest_tags': profile.interestTags,
        'comm_style': profile.commStyle,
        'risk_notes': profile.riskNotes,
        'suggested_strategy': profile.suggestedStrategy,
      });
      final content = <Map<String, dynamic>>[
        {
          'type': 'text',
          'text': '''
请基于当前档案和新增截图，输出合并后的新 dossier 和更新后的互动指引。
只返回 JSON：
{
  "dossier": {
    "personality_tags": ["..."],
    "interest_tags": ["..."],
    "comm_style": "...",
    "risk_notes": "...",
    "suggested_strategy": "reflective_probe|playful_light|concise_direct|gentle_supportive"
  },
  "interaction_guide": "如何与她互动的具体行为指引，120-200 字，结合新截图带来的新线索"
}

合并原则：保留稳定事实，新线索叠加进去；不要无依据扩写；矛盾时以新截图为准。

对象名字：${profile.displayName}
关系阶段：${profile.relationshipStage ?? '未填写'}
当前 dossier：
$dossierJson
当前互动指引：${profile.interactionGuide.isEmpty ? '（无）' : profile.interactionGuide}
''',
        },
      ];
      for (final image in accepted) {
        content.add({
          'type': 'image_url',
          'image_url': {'url': await _toDataUrl(client, image)},
        });
      }
      final result = await client.chat(
        systemPrompt:
            '${PromptCatalog.globalPrompt}\n\n${PromptCatalog.moduleProfilePrompt}\n\n# 当前任务：基于新截图增量更新档案\n\n保留稳定事实，把新线索合并进 dossier 和 interaction_guide。',
        userMessages: [
          {'role': 'user', 'content': content},
        ],
      );
      final dossier = _mapValue(result['dossier']);
      final guide = (result['interaction_guide'] ?? '').toString().trim();
      await _store.updateDossier(
        profile.id,
        personalityTags: _stringList(dossier['personality_tags']),
        interestTags: _stringList(dossier['interest_tags']),
        commStyle: (dossier['comm_style'] ?? '').toString(),
        riskNotes: (dossier['risk_notes'] ?? '').toString(),
        suggestedStrategy: (dossier['suggested_strategy'] ?? '').toString(),
        interactionGuide: guide.isEmpty ? null : guide,
      );
      await _reload();
      if (!mounted) {
        return;
      }
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('档案已更新')),
      );
    } catch (error) {
      if (!mounted) {
        return;
      }
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('补充截图失败: $error')),
      );
    } finally {
      client.dispose();
      if (mounted) {
        setState(() => _busyProfileId = null);
      }
    }
  }

  Profile? get _currentProfile {
    for (final profile in _profiles) {
      if (profile.id == _currentId) {
        return profile;
      }
    }
    return null;
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('档案')),
        floatingActionButton: FloatingActionButton.extended(
          onPressed: _createProfile,
          icon: const Icon(Icons.person_add_alt_1_rounded),
          label: const Text('AI 建档'),
        ),
        body: _loading
            ? const Center(child: CircularProgressIndicator())
            : RefreshIndicator(
                onRefresh: _reload,
                child: ListView(
                  padding: const EdgeInsets.fromLTRB(16, 16, 16, 96),
                  children: [
                    if (widget.showDashboardHeader) ...[
                      _CurrentProfileCard(
                        current: _currentProfile,
                        onOpenKeyboardSettings: _openKeyboardSettings,
                      ),
                      const SizedBox(height: 12),
                      if (!_selfProfileExists) ...[
                        _SelfProfilePromptCard(onTap: _editSelfProfile),
                        const SizedBox(height: 12),
                      ],
                    ],
                    if (_profiles.isEmpty)
                      const Padding(
                        padding: EdgeInsets.only(top: 48),
                        child: Center(child: Text('还没有档案，点击右下角开始 AI 建档')),
                      )
                    else
                      ..._profiles.map(
                        (profile) => Padding(
                          padding: const EdgeInsets.only(bottom: 12),
                          child: _ProfileCard(
                            profile: profile,
                            isCurrent: profile.id == _currentId,
                            isBusy: profile.id == _busyProfileId,
                            onTap: () => _select(profile),
                            onEdit: () => _editProfile(profile),
                            onUpload: () => _supplementImages(profile),
                            onRename: () => _renameProfile(profile),
                            onDelete: () => _deleteProfile(profile),
                          ),
                        ),
                      ),
                  ],
                ),
              ),
      );

  Future<String> _toDataUrl(LlmClient client, XFile file) async {
    final bytes = await client.imageToBytes(File(file.path));
    final ext = file.name.toLowerCase();
    final mime = ext.endsWith('.png') ? 'image/png' : 'image/jpeg';
    return 'data:$mime;base64,${base64Encode(bytes)}';
  }
}

class _CurrentProfileCard extends StatelessWidget {
  const _CurrentProfileCard({
    required this.current,
    required this.onOpenKeyboardSettings,
  });

  final Profile? current;
  final VoidCallback onOpenKeyboardSettings;

  @override
  Widget build(BuildContext context) => Card(
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                '当前对象',
                style: Theme.of(context)
                    .textTheme
                    .labelLarge
                    ?.copyWith(color: C.gold),
              ),
              const SizedBox(height: 8),
              Text(
                current?.displayName ?? '未选择对象',
                style: Theme.of(context).textTheme.titleLarge,
              ),
              const SizedBox(height: 6),
              Text(
                current == null ? '先从下面的档案里选一个聊天对象' : '当前键盘默认会围绕这个对象生成候选回复',
                style: const TextStyle(color: C.text2),
              ),
              const SizedBox(height: 14),
              OutlinedButton.icon(
                onPressed: onOpenKeyboardSettings,
                icon: const Icon(Icons.keyboard_rounded),
                label: const Text('启用我们的键盘（系统设置）'),
              ),
            ],
          ),
        ),
      );
}

class _SelfProfilePromptCard extends StatelessWidget {
  const _SelfProfilePromptCard({required this.onTap});

  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) => Card(
        child: ListTile(
          contentPadding: const EdgeInsets.all(16),
          leading: const Icon(Icons.auto_awesome, color: C.rose),
          title: const Text('未填我的画像'),
          subtitle: const Padding(
            padding: EdgeInsets.only(top: 6),
            child: Text('点击设置或直接进入填写，让候选回复更像你的语气'),
          ),
          trailing: const Icon(Icons.chevron_right),
          onTap: onTap,
        ),
      );
}

class _ProfileCard extends StatelessWidget {
  const _ProfileCard({
    required this.profile,
    required this.isCurrent,
    required this.isBusy,
    required this.onTap,
    required this.onEdit,
    required this.onUpload,
    required this.onRename,
    required this.onDelete,
  });

  final Profile profile;
  final bool isCurrent;
  final bool isBusy;
  final VoidCallback onTap;
  final VoidCallback onEdit;
  final VoidCallback onUpload;
  final VoidCallback onRename;
  final VoidCallback onDelete;

  @override
  Widget build(BuildContext context) => Card(
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(18),
          side: BorderSide(
            color: isCurrent ? C.gold.withOpacity(0.45) : C.border,
          ),
        ),
        child: InkWell(
          borderRadius: BorderRadius.circular(18),
          onTap: onTap,
          child: Padding(
            padding: const EdgeInsets.all(16),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    CircleAvatar(
                      radius: 24,
                      backgroundColor: C.rose.withOpacity(0.18),
                      child: Text(profile.initials),
                    ),
                    const SizedBox(width: 12),
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Row(
                            children: [
                              Expanded(
                                child: Text(
                                  profile.displayName,
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis,
                                  style:
                                      Theme.of(context).textTheme.titleMedium,
                                ),
                              ),
                              if (isCurrent)
                                Container(
                                  padding: const EdgeInsets.symmetric(
                                    horizontal: 8,
                                    vertical: 4,
                                  ),
                                  decoration: BoxDecoration(
                                    color: C.gold.withOpacity(0.18),
                                    borderRadius: BorderRadius.circular(999),
                                  ),
                                  child: const Text(
                                    '当前',
                                    style: TextStyle(
                                      color: C.gold,
                                      fontSize: 11,
                                      fontWeight: FontWeight.w600,
                                    ),
                                  ),
                                ),
                            ],
                          ),
                          const SizedBox(height: 6),
                          Wrap(
                            spacing: 8,
                            runSpacing: 8,
                            crossAxisAlignment: WrapCrossAlignment.center,
                            children: [
                              if ((profile.relationshipStage ?? '').isNotEmpty)
                                Chip(label: Text(profile.relationshipStage!)),
                              Text(
                                _formatRelativeTime(profile.lastActiveAt),
                                style: const TextStyle(color: C.text3),
                              ),
                            ],
                          ),
                        ],
                      ),
                    ),
                    IconButton(
                      onPressed: onEdit,
                      icon: const Icon(Icons.edit_outlined),
                    ),
                    PopupMenuButton<String>(
                      onSelected: (value) {
                        if (value == 'upload') {
                          onUpload();
                        } else if (value == 'rename') {
                          onRename();
                        } else if (value == 'delete') {
                          onDelete();
                        }
                      },
                      itemBuilder: (context) => const [
                        PopupMenuItem(
                          value: 'upload',
                          child: Text('补充截图'),
                        ),
                        PopupMenuItem(
                          value: 'rename',
                          child: Text('重命名'),
                        ),
                        PopupMenuItem(
                          value: 'delete',
                          child: Text('删除'),
                        ),
                      ],
                    ),
                  ],
                ),
                if (profile.commStyle.isNotEmpty) ...[
                  const SizedBox(height: 12),
                  Text(
                    profile.commStyle,
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                    style: const TextStyle(color: C.text2, height: 1.5),
                  ),
                ],
                if (profile.interactionGuide.isNotEmpty) ...[
                  const SizedBox(height: 10),
                  Container(
                    padding: const EdgeInsets.fromLTRB(12, 10, 12, 10),
                    decoration: BoxDecoration(
                      color: C.gold.withOpacity(0.08),
                      borderRadius: BorderRadius.circular(10),
                      border: Border.all(color: C.gold.withOpacity(0.2)),
                    ),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          '互动指引',
                          style: TextStyle(
                            color: C.gold,
                            fontSize: 11,
                            fontWeight: FontWeight.w600,
                          ),
                        ),
                        const SizedBox(height: 4),
                        Text(
                          profile.interactionGuide,
                          maxLines: 4,
                          overflow: TextOverflow.ellipsis,
                          style: const TextStyle(
                            color: C.text2,
                            height: 1.45,
                            fontSize: 12,
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
                if (profile.latestReview.isNotEmpty) ...[
                  const SizedBox(height: 8),
                  GestureDetector(
                    onTap: () => _showReviewDialog(context, profile),
                    child: Row(
                      children: [
                        Icon(Icons.history_edu, size: 14, color: C.rose),
                        const SizedBox(width: 4),
                        Text(
                          '查看最近复盘',
                          style: TextStyle(
                            color: C.rose,
                            fontSize: 12,
                            fontWeight: FontWeight.w500,
                          ),
                        ),
                      ],
                    ),
                  ),
                ],
                if (profile.icebreakers.isNotEmpty) ...[
                  const SizedBox(height: 14),
                  SizedBox(
                    height: 36,
                    child: ListView.separated(
                      scrollDirection: Axis.horizontal,
                      itemCount: profile.icebreakers.take(3).length,
                      separatorBuilder: (_, __) => const SizedBox(width: 8),
                      itemBuilder: (context, index) {
                        final item = profile.icebreakers[index];
                        return Container(
                          padding: const EdgeInsets.symmetric(horizontal: 12),
                          decoration: BoxDecoration(
                            color: C.rose.withOpacity(0.12),
                            borderRadius: BorderRadius.circular(999),
                            border: Border.all(color: C.rose.withOpacity(0.25)),
                          ),
                          alignment: Alignment.center,
                          child: Text(
                            item.draft,
                            overflow: TextOverflow.ellipsis,
                            style: const TextStyle(
                              color: C.rose,
                              fontSize: 12,
                            ),
                          ),
                        );
                      },
                    ),
                  ),
                ],
                if (isBusy) ...[
                  const SizedBox(height: 12),
                  const LinearProgressIndicator(minHeight: 2),
                ],
              ],
            ),
          ),
        ),
      );
}

Future<void> _showReviewDialog(BuildContext context, Profile profile) async {
  await showDialog<void>(
    context: context,
    builder: (ctx) => AlertDialog(
      title: Text('${profile.displayName} · 最近复盘'),
      content: SingleChildScrollView(
        child: Text(
          profile.latestReview.isEmpty
              ? '尚无复盘内容。'
              : profile.latestReview,
          style: const TextStyle(height: 1.55),
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(ctx),
          child: const Text('关闭'),
        ),
      ],
    ),
  );
}

Map<String, dynamic> _mapValue(dynamic raw) {
  if (raw is Map<String, dynamic>) {
    return raw;
  }
  if (raw is Map) {
    return Map<String, dynamic>.from(raw);
  }
  return <String, dynamic>{};
}

List<String> _stringList(dynamic raw) {
  if (raw is! List) {
    return const [];
  }
  return raw
      .map((item) => item?.toString().trim() ?? '')
      .where((item) => item.isNotEmpty)
      .toList();
}

String _formatRelativeTime(DateTime dt) {
  final diff = DateTime.now().difference(dt.toLocal());
  if (diff.inMinutes < 1) {
    return '刚刚';
  }
  if (diff.inMinutes < 60) {
    return '${diff.inMinutes} 分钟前';
  }
  if (diff.inHours < 24) {
    return '${diff.inHours} 小时前';
  }
  return '${diff.inDays} 天前';
}
