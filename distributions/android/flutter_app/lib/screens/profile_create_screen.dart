import 'dart:convert';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';

import '../api/llm_client.dart';
import '../models/message.dart';
import '../models/profile.dart';
import '../prompts.dart';
import '../storage/message_store.dart';
import '../storage/paths.dart';
import '../storage/profile_store.dart';
import '../storage/settings_store.dart';
import 'profile_edit_screen.dart';

class ProfileCreateScreen extends StatefulWidget {
  const ProfileCreateScreen({super.key});

  @override
  State<ProfileCreateScreen> createState() => _ProfileCreateScreenState();
}

class _ProfileCreateScreenState extends State<ProfileCreateScreen>
    with SingleTickerProviderStateMixin {
  final _picker = ImagePicker();
  final _nameController = TextEditingController();
  final _textController = TextEditingController();
  final List<XFile> _images = [];
  late final TabController _tabController;
  String _relationshipStage = relationshipStages.first;
  bool _submitting = false;

  @override
  void initState() {
    super.initState();
    _tabController = TabController(length: 2, vsync: this);
  }

  @override
  void dispose() {
    _nameController.dispose();
    _textController.dispose();
    _tabController.dispose();
    super.dispose();
  }

  Future<void> _pickImages() async {
    final picked = await _picker.pickMultiImage(
      maxWidth: 1280,
      maxHeight: 1280,
      imageQuality: 75,
    );
    if (picked.isEmpty) {
      return;
    }
    final remaining = 10 - _images.length;
    final accepted = picked.take(remaining).toList();
    if (!mounted) {
      return;
    }
    setState(() => _images.addAll(accepted));
    if (picked.length > accepted.length) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('最多保留 10 张截图')),
      );
    }
  }

  Future<void> _submit() async {
    final name = _nameController.text.trim();
    final pastedText = _textController.text.trim();
    if (name.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('请输入名字')),
      );
      return;
    }
    if (_images.isEmpty && pastedText.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('至少上传一张截图或粘贴一段聊天文字')),
      );
      return;
    }

    setState(() => _submitting = true);
    LlmClient? llmClient;
    try {
      final paths = await SharedPaths.resolve();
      final settingsStore = SettingsStore(paths: paths);
      llmClient = LlmClient(settingsStore: settingsStore);
      final profileStore = ProfileStore(paths: paths);
      final messageStore = MessageStore(paths: paths);

      final content = <Map<String, dynamic>>[
        {
          'type': 'text',
          'text': '''
请根据聊天截图和文本，完成对"聊天对象"的结构化建档，并一次性返回多个字段。
只返回 JSON，不要额外解释。

输出格式：
{
  "transcript": [
    {"from": "them|me", "text": "...", "ts": null}
  ],
  "dossier": {
    "personality_tags": ["..."],
    "interest_tags": ["..."],
    "comm_style": "...",
    "risk_notes": "...",
    "suggested_strategy": "reflective_probe|playful_light|concise_direct|gentle_supportive"
  },
  "icebreakers": [
    {"draft":"...","reason":"...","style":"细节好奇型"},
    {"draft":"...","reason":"...","style":"幽默调侃型"},
    {"draft":"...","reason":"...","style":"共鸣陈述型"}
  ],
  "interaction_guide": "如何与她互动的具体行为指引，120-200 字，直接写'你应该...''你不要...'",
  "review": "若 transcript 长度 < 6 条则填空字符串；≥ 6 条则填一段聊天复盘：当前权力动态/谁在追/失误诊断/温度趋势/下一步建议，120-250 字。"
}

规则：
1. transcript 只保留有价值的聊天内容，按时间顺序输出，可缺省 ts。
2. personality_tags / interest_tags 只写可被截图和文本支持的稳定线索。
3. comm_style 要是后续生成回复时能直接参考的一句话。
4. risk_notes 说明聊天推进时要避免的误区。
5. 破冰话术固定 3 条，12-35 字，不油腻，不审讯，不越界。
6. interaction_guide 要给具体行为，不要空话。
7. review 字段：当 transcript 短（< 6 条）时填空串 ""，避免无依据扩写；只有真正有聊天历史时才输出复盘。

对象名字：$name
关系阶段：$_relationshipStage
补充文字：
${pastedText.isEmpty ? '（无）' : pastedText}
''',
        },
      ];
      for (final image in _images) {
        content.add({
          'type': 'image_url',
          'image_url': {'url': await _toDataUrl(llmClient, image)},
        });
      }

      final result = await llmClient.chat(
        systemPrompt:
            '${PromptCatalog.globalPrompt}\n\n${PromptCatalog.moduleProfilePrompt}\n\n# 当前任务：建档\n\n基于上面的"主页侧写与破冰"模块要求，对用户上传的聊天截图/文本完成结构化档案 + 3 条破冰话术。注意 3 条破冰必须分别采用「细节好奇型 / 幽默调侃型 / 共鸣陈述型」三种风格。',
        userMessages: [
          {'role': 'user', 'content': content},
        ],
      );

      final profile = await profileStore.create(
        displayName: name,
        relationshipStage: _relationshipStage,
      );
      final dossier = _mapValue(result['dossier']);
      final guide = (result['interaction_guide'] ?? '').toString().trim();
      await profileStore.updateDossier(
        profile.id,
        personalityTags: _stringList(dossier['personality_tags']),
        interestTags: _stringList(dossier['interest_tags']),
        commStyle: (dossier['comm_style'] ?? '').toString(),
        riskNotes: (dossier['risk_notes'] ?? '').toString(),
        suggestedStrategy: (dossier['suggested_strategy'] ?? '').toString(),
        interactionGuide: guide,
      );
      await profileStore.updateIcebreakers(
        profile.id,
        _icebreakersFrom(result['icebreakers']),
      );
      await messageStore.appendMany(
        profile.id,
        _messagesFrom(result['transcript'],
            usedScreenshots: _images.isNotEmpty),
      );
      final review = (result['review'] ?? '').toString().trim();
      if (review.isNotEmpty) {
        await profileStore.updateReview(profile.id, review);
      }
      if (!mounted) {
        return;
      }
      Navigator.pop(context, true);
    } catch (error) {
      if (!mounted) {
        return;
      }
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('AI 建档失败: $error')),
      );
    } finally {
      llmClient?.dispose();
      if (mounted) {
        setState(() => _submitting = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('AI 建档')),
        body: ListView(
          padding: const EdgeInsets.fromLTRB(16, 16, 16, 24),
          children: [
            TextField(
              controller: _nameController,
              decoration: const InputDecoration(labelText: '名字 *'),
            ),
            const SizedBox(height: 12),
            DropdownButtonFormField<String>(
              value: _relationshipStage,
              decoration: const InputDecoration(labelText: '关系阶段'),
              items: relationshipStages
                  .map(
                    (item) => DropdownMenuItem(
                      value: item,
                      child: Text(item),
                    ),
                  )
                  .toList(),
              onChanged: (value) => setState(
                () => _relationshipStage = value ?? relationshipStages.first,
              ),
            ),
            const SizedBox(height: 16),
            TabBar(
              controller: _tabController,
              tabs: const [
                Tab(text: '上传截图'),
                Tab(text: '粘贴聊天文字'),
              ],
            ),
            SizedBox(
              height: 340,
              child: TabBarView(
                controller: _tabController,
                children: [
                  Padding(
                    padding: const EdgeInsets.only(top: 16),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        OutlinedButton.icon(
                          onPressed: _submitting ? null : _pickImages,
                          icon: const Icon(Icons.add_photo_alternate_outlined),
                          label: const Text('选择截图（最多 10 张）'),
                        ),
                        const SizedBox(height: 12),
                        Expanded(
                          child: _images.isEmpty
                              ? const Center(child: Text('还没有选择截图'))
                              : GridView.builder(
                                  itemCount: _images.length,
                                  gridDelegate:
                                      const SliverGridDelegateWithFixedCrossAxisCount(
                                    crossAxisCount: 3,
                                    mainAxisSpacing: 10,
                                    crossAxisSpacing: 10,
                                  ),
                                  itemBuilder: (context, index) {
                                    final image = _images[index];
                                    return Stack(
                                      fit: StackFit.expand,
                                      children: [
                                        ClipRRect(
                                          borderRadius:
                                              BorderRadius.circular(14),
                                          child: Image.file(
                                            File(image.path),
                                            fit: BoxFit.cover,
                                          ),
                                        ),
                                        Positioned(
                                          top: 6,
                                          right: 6,
                                          child: GestureDetector(
                                            onTap: () => setState(
                                              () => _images.removeAt(index),
                                            ),
                                            child: Container(
                                              decoration: const BoxDecoration(
                                                color: Colors.black54,
                                                shape: BoxShape.circle,
                                              ),
                                              padding: const EdgeInsets.all(4),
                                              child: const Icon(
                                                Icons.close,
                                                size: 14,
                                                color: Colors.white,
                                              ),
                                            ),
                                          ),
                                        ),
                                      ],
                                    );
                                  },
                                ),
                        ),
                      ],
                    ),
                  ),
                  Padding(
                    padding: const EdgeInsets.only(top: 16),
                    child: TextField(
                      controller: _textController,
                      maxLines: null,
                      minLines: 12,
                      decoration: const InputDecoration(
                        labelText: '聊天文字',
                        hintText: '没有截图时，把聊天记录粘贴到这里',
                        alignLabelWithHint: true,
                      ),
                    ),
                  ),
                ],
              ),
            ),
            const SizedBox(height: 20),
            FilledButton.icon(
              onPressed: _submitting ? null : _submit,
              icon: _submitting
                  ? const SizedBox(
                      width: 18,
                      height: 18,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    )
                  : const Icon(Icons.auto_awesome),
              label: Text(_submitting ? 'AI 建档中…' : 'AI 建档'),
            ),
          ],
        ),
      );

  Future<String> _toDataUrl(LlmClient client, XFile file) async {
    final bytes = await client.imageToBytes(File(file.path));
    // image_picker(maxWidth/Height/imageQuality) 已压缩为 JPEG
    return 'data:image/jpeg;base64,${base64Encode(bytes)}';
  }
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

List<Icebreaker> _icebreakersFrom(dynamic raw) {
  if (raw is! List) {
    return const [];
  }
  return raw
      .map((item) {
        if (item is Map<String, dynamic>) {
          return Icebreaker.fromJson(item);
        }
        if (item is Map) {
          return Icebreaker.fromJson(Map<String, dynamic>.from(item));
        }
        return null;
      })
      .whereType<Icebreaker>()
      .toList();
}

List<Message> _messagesFrom(dynamic raw, {required bool usedScreenshots}) {
  if (raw is! List) {
    return const [];
  }
  final base = DateTime.now().toUtc();
  var offset = 0;
  final source =
      usedScreenshots ? MessageSource.screenshot : MessageSource.manual;
  return raw
      .map((item) {
        if (item is! Map && item is! Map<String, dynamic>) {
          return null;
        }
        final map = item is Map<String, dynamic>
            ? item
            : Map<String, dynamic>.from(item as Map);
        final text = (map['text'] ?? '').toString().trim();
        if (text.isEmpty) {
          return null;
        }
        final tsRaw = map['ts'];
        final ts = tsRaw is String ? DateTime.tryParse(tsRaw)?.toUtc() : null;
        final sender = (map['from'] ?? 'them').toString() == 'me'
            ? MessageSender.me
            : MessageSender.them;
        final resolvedTs = ts ?? base.add(Duration(seconds: offset++));
        return Message(
          ts: resolvedTs,
          from: sender,
          text: text,
          source: source,
        );
      })
      .whereType<Message>()
      .toList();
}
