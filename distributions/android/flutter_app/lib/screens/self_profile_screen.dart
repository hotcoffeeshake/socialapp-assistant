import 'dart:convert';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';

import '../api/llm_client.dart';
import '../prompts.dart';
import '../storage/paths.dart';
import '../storage/settings_store.dart';
import '../theme.dart';

class SelfProfileScreen extends StatefulWidget {
  const SelfProfileScreen({super.key});

  @override
  State<SelfProfileScreen> createState() => _SelfProfileScreenState();
}

class _SelfProfileScreenState extends State<SelfProfileScreen> {
  final _picker = ImagePicker();
  final _introController = TextEditingController();
  final List<XFile> _images = [];
  Map<String, dynamic>? _result;
  SharedPaths? _paths;
  LlmClient? _client;
  bool _loading = false;

  @override
  void initState() {
    super.initState();
    _init();
  }

  @override
  void dispose() {
    _introController.dispose();
    _client?.dispose();
    super.dispose();
  }

  Future<void> _init() async {
    final paths = await SharedPaths.resolve();
    final client = LlmClient(settingsStore: SettingsStore(paths: paths));
    Map<String, dynamic>? existing;
    final file = File(paths.selfProfileFile);
    if (await file.exists()) {
      final decoded = jsonDecode(await file.readAsString());
      if (decoded is Map) {
        existing = Map<String, dynamic>.from(decoded);
      }
    }
    if (!mounted) {
      client.dispose();
      return;
    }
    setState(() {
      _paths = paths;
      _client = client;
      _result = existing;
      _introController.text = (existing?['source_text'] ?? '').toString();
    });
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
    final remaining = 5 - _images.length;
    final accepted = picked.take(remaining).toList();
    if (!mounted) {
      return;
    }
    setState(() => _images.addAll(accepted));
    if (picked.length > accepted.length) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('最多保留 5 张截图')),
      );
    }
  }

  Future<void> _analyze() async {
    if (_images.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('请至少上传 1 张截图')),
      );
      return;
    }
    final client = _client;
    if (client == null) {
      return;
    }
    setState(() => _loading = true);
    try {
      final content = <Map<String, dynamic>>[
        {
          'type': 'text',
          'text': '''
请分析这些属于“我本人”的社交平台截图和自我简介，输出稳定、可用于约束回复语气的结构化 JSON。
只返回以下 JSON，不要额外说明：
{
  "self_summary": "一句话总结我的语言与社交风格",
  "tone_traits": ["3-6 个稳定语气特征"],
  "vocab_examples": ["常见措辞或口头习惯"],
  "avoid_patterns": ["不适合我的表达方式或雷区"]
}
要求：用中文，只写可从截图与简介中支持的结论，不要夸张揣测。

自我简介：
${_introController.text.trim().isEmpty ? '（未填写）' : _introController.text.trim()}
''',
        },
      ];
      for (final image in _images) {
        content.add({
          'type': 'image_url',
          'image_url': {'url': await _toDataUrl(image)},
        });
      }
      final result = await client.chat(
        systemPrompt:
            '${PromptCatalog.globalPrompt}\n\n# 当前任务：用户本人画像提炼\n\n负责从截图与文本中提炼用户自己的语言风格约束，输出后续会注入到所有回复生成的 system prompt，让 AI 候选回复"像用户说的话"。',
        userMessages: [
          {'role': 'user', 'content': content},
        ],
      );
      if (!mounted) {
        return;
      }
      setState(() => _result = result);
    } catch (error) {
      if (!mounted) {
        return;
      }
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('提炼失败: $error')),
      );
    } finally {
      if (mounted) {
        setState(() => _loading = false);
      }
    }
  }

  Future<void> _save() async {
    final paths = _paths;
    if (paths == null || _result == null) {
      return;
    }
    final payload = <String, dynamic>{
      'self_summary': (_result?['self_summary'] ?? '').toString(),
      'tone_traits': _stringList(_result?['tone_traits']),
      'vocab_examples': _stringList(_result?['vocab_examples']),
      'avoid_patterns': _stringList(_result?['avoid_patterns']),
      'source_text': _introController.text.trim(),
      'updated_at': DateTime.now().toUtc().toIso8601String(),
    };
    final file = File(paths.selfProfileFile);
    await file.parent.create(recursive: true);
    await file.writeAsString(
      const JsonEncoder.withIndent('  ').convert(payload),
    );
    if (!mounted) {
      return;
    }
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(content: Text('已保存我的画像')),
    );
    Navigator.pop(context, true);
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(
          title: const Text('我的画像'),
          actions: [
            if (_result != null)
              TextButton(onPressed: _save, child: const Text('保存')),
          ],
        ),
        body: ListView(
          padding: const EdgeInsets.fromLTRB(16, 16, 16, 24),
          children: [
            Card(
              child: Padding(
                padding: const EdgeInsets.all(16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      '上传你自己的微信/微博/小红书截图 + 简介，AI 会提炼你的语言风格，让回复像你说的话',
                      style: Theme.of(context).textTheme.bodyMedium,
                    ),
                    const SizedBox(height: 14),
                    OutlinedButton.icon(
                      onPressed: _loading ? null : _pickImages,
                      icon: const Icon(Icons.photo_library_outlined),
                      label: const Text('选择截图（最多 5 张）'),
                    ),
                    if (_images.isNotEmpty) ...[
                      const SizedBox(height: 12),
                      SizedBox(
                        height: 90,
                        child: ListView.separated(
                          scrollDirection: Axis.horizontal,
                          itemCount: _images.length,
                          separatorBuilder: (_, __) =>
                              const SizedBox(width: 10),
                          itemBuilder: (context, index) {
                            final image = _images[index];
                            return Stack(
                              children: [
                                ClipRRect(
                                  borderRadius: BorderRadius.circular(14),
                                  child: Image.file(
                                    File(image.path),
                                    width: 84,
                                    height: 84,
                                    fit: BoxFit.cover,
                                  ),
                                ),
                                Positioned(
                                  top: 4,
                                  right: 4,
                                  child: GestureDetector(
                                    onTap: () =>
                                        setState(() => _images.removeAt(index)),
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
                    const SizedBox(height: 12),
                    TextField(
                      controller: _introController,
                      maxLines: 5,
                      decoration: const InputDecoration(
                        labelText: '自我简介（可选）',
                        hintText: '补充你的身份、表达习惯、想保留的语气边界',
                      ),
                    ),
                    const SizedBox(height: 16),
                    FilledButton.icon(
                      onPressed: _loading ? null : _analyze,
                      icon: _loading
                          ? const SizedBox(
                              width: 18,
                              height: 18,
                              child: CircularProgressIndicator(strokeWidth: 2),
                            )
                          : const Icon(Icons.auto_awesome),
                      label: Text(_loading ? '正在提炼…' : '提炼我的画像'),
                    ),
                  ],
                ),
              ),
            ),
            if (_result != null) ...[
              const SizedBox(height: 16),
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(16),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        '提炼结果',
                        style: Theme.of(context).textTheme.titleMedium,
                      ),
                      const SizedBox(height: 10),
                      _Section(
                        title: '自我总结',
                        child: Text(
                          (_result?['self_summary'] ?? '').toString(),
                          style: const TextStyle(color: C.text2, height: 1.5),
                        ),
                      ),
                      const SizedBox(height: 12),
                      _Section(
                        title: '语气特征',
                        child: Wrap(
                          spacing: 8,
                          runSpacing: 8,
                          children: _stringList(_result?['tone_traits'])
                              .map((item) => Chip(label: Text(item)))
                              .toList(),
                        ),
                      ),
                      const SizedBox(height: 12),
                      _Section(
                        title: '常见措辞',
                        child: Wrap(
                          spacing: 8,
                          runSpacing: 8,
                          children: _stringList(_result?['vocab_examples'])
                              .map((item) => Chip(label: Text(item)))
                              .toList(),
                        ),
                      ),
                      const SizedBox(height: 12),
                      _Section(
                        title: '避免模式',
                        child: Wrap(
                          spacing: 8,
                          runSpacing: 8,
                          children: _stringList(_result?['avoid_patterns'])
                              .map((item) => Chip(label: Text(item)))
                              .toList(),
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ],
          ],
        ),
      );

  Future<String> _toDataUrl(XFile file) async {
    final bytes = await _client!.imageToBytes(File(file.path));
    // image_picker(maxWidth/Height/imageQuality) 已压缩为 JPEG
    return 'data:image/jpeg;base64,${base64Encode(bytes)}';
  }
}

class _Section extends StatelessWidget {
  const _Section({required this.title, required this.child});

  final String title;
  final Widget child;

  @override
  Widget build(BuildContext context) => Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            title,
            style: Theme.of(context)
                .textTheme
                .labelLarge
                ?.copyWith(color: C.gold, fontWeight: FontWeight.w600),
          ),
          const SizedBox(height: 6),
          child,
        ],
      );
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
