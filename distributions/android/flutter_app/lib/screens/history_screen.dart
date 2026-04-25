import 'package:flutter/material.dart';

import '../api/llm_client.dart';
import '../models/message.dart';
import '../models/profile.dart';
import '../prompts.dart';
import '../storage/feedback_store.dart';
import '../storage/message_store.dart';
import '../storage/paths.dart';
import '../storage/profile_store.dart';
import '../storage/settings_store.dart';
import '../theme.dart';

class HistoryScreen extends StatefulWidget {
  const HistoryScreen({super.key});

  @override
  State<HistoryScreen> createState() => _HistoryScreenState();
}

class _HistoryScreenState extends State<HistoryScreen> {
  bool _loading = true;
  List<_HistoryGroup> _groups = const [];
  SharedPaths? _paths;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final paths = await SharedPaths.resolve();
    final profileStore = ProfileStore(paths: paths);
    final messageStore = MessageStore(paths: paths);
    final profiles = await profileStore.list();
    final groups = <_HistoryGroup>[];
    for (final profile in profiles) {
      final messages = await messageStore.readAll(profile.id);
      if (messages.isEmpty) {
        continue;
      }
      groups.add(
        _HistoryGroup(
          profile: profile,
          messages: messages,
          latestAt: messages.last.ts,
          preview: messages.last.text,
        ),
      );
    }
    groups.sort((a, b) => b.latestAt.compareTo(a.latestAt));
    if (!mounted) {
      return;
    }
    setState(() {
      _paths = paths;
      _groups = groups;
      _loading = false;
    });
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('历史')),
        body: _loading
            ? const Center(child: CircularProgressIndicator())
            : _groups.isEmpty
                ? const Center(child: Text('还没有历史记录'))
                : RefreshIndicator(
                    onRefresh: _load,
                    child: ListView.separated(
                      padding: const EdgeInsets.fromLTRB(16, 16, 16, 24),
                      itemCount: _groups.length,
                      separatorBuilder: (_, __) => const SizedBox(height: 12),
                      itemBuilder: (context, index) {
                        final group = _groups[index];
                        return Card(
                          child: ListTile(
                            contentPadding: const EdgeInsets.all(16),
                            leading: CircleAvatar(
                              backgroundColor: C.rose.withOpacity(0.18),
                              child: Text(group.profile.initials),
                            ),
                            title: Text(group.profile.displayName),
                            subtitle: Padding(
                              padding: const EdgeInsets.only(top: 8),
                              child: Text(
                                group.preview,
                                maxLines: 2,
                                overflow: TextOverflow.ellipsis,
                                style: const TextStyle(color: C.text2),
                              ),
                            ),
                            trailing: Text(
                              _formatRelativeTime(group.latestAt),
                              style: const TextStyle(color: C.text3),
                            ),
                            onTap: () async {
                              final paths = _paths;
                              if (paths == null) {
                                return;
                              }
                              await Navigator.push(
                                context,
                                MaterialPageRoute(
                                  builder: (_) => _HistoryDetailScreen(
                                    group: group,
                                    paths: paths,
                                  ),
                                ),
                              );
                            },
                          ),
                        );
                      },
                    ),
                  ),
      );
}

class _HistoryDetailScreen extends StatefulWidget {
  const _HistoryDetailScreen({
    required this.group,
    required this.paths,
  });

  final _HistoryGroup group;
  final SharedPaths paths;

  @override
  State<_HistoryDetailScreen> createState() => _HistoryDetailScreenState();
}

class _HistoryDetailScreenState extends State<_HistoryDetailScreen> {
  bool _reviewing = false;

  _HistoryGroup get group => widget.group;
  SharedPaths get paths => widget.paths;

  Future<void> _runReview() async {
    if (_reviewing) {
      return;
    }
    setState(() => _reviewing = true);
    final settingsStore = SettingsStore(paths: paths);
    final llmClient = LlmClient(settingsStore: settingsStore);
    final profileStore = ProfileStore(paths: paths);
    try {
      final transcript = group.messages
          .map((m) {
            final speaker =
                m.from == MessageSender.me ? '我' : group.profile.displayName;
            return '$speaker: ${m.text}';
          })
          .join('\n');
      final result = await llmClient.chat(
        systemPrompt:
            '${PromptCatalog.globalPrompt}\n\n${PromptCatalog.moduleReviewPrompt}\n\n# 当前任务：聊天复盘\n\n用户给你这段聊天记录，按"权力动态 / 失误诊断 / 修正方案"框架做客观分析。',
        userMessages: [
          {
            'role': 'user',
            'content':
                '[目标: ${group.profile.displayName}]（关系阶段：${group.profile.relationshipStage ?? '未填写'}）\n\n聊天记录（共 ${group.messages.length} 条，按时间顺序）：\n$transcript\n\n请按下面的 JSON 返回（不要其他文字、不要代码块）：\n{"review":"完整的复盘文字，200-400 字，按权力动态/失误诊断/修正方案三段写"}',
          },
        ],
      );
      final review = (result['review'] ?? '').toString().trim();
      if (review.isEmpty) {
        throw Exception('LLM 返回为空');
      }
      await profileStore.updateReview(group.profile.id, review);
      if (!mounted) {
        return;
      }
      await showDialog<void>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: Text('${group.profile.displayName} · 复盘'),
          content: SingleChildScrollView(
            child: Text(review, style: const TextStyle(height: 1.55)),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx),
              child: const Text('知道了'),
            ),
          ],
        ),
      );
    } catch (error) {
      if (!mounted) {
        return;
      }
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('复盘失败: $error')),
      );
    } finally {
      llmClient.dispose();
      if (mounted) {
        setState(() => _reviewing = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final feedbackStore = FeedbackStore(paths: paths);
    return Scaffold(
      appBar: AppBar(
        title: Text(group.profile.displayName),
        actions: [
          IconButton(
            tooltip: '复盘这段',
            onPressed: _reviewing ? null : _runReview,
            icon: _reviewing
                ? const SizedBox(
                    width: 18,
                    height: 18,
                    child: CircularProgressIndicator(strokeWidth: 2),
                  )
                : const Icon(Icons.history_edu),
          ),
        ],
      ),
      body: ListView.separated(
        padding: const EdgeInsets.fromLTRB(16, 16, 16, 24),
        itemCount: group.messages.length,
        separatorBuilder: (_, __) => const SizedBox(height: 12),
        itemBuilder: (context, index) {
          final message = group.messages[index];
          final isMe = message.from == MessageSender.me;
          return Align(
            alignment: isMe ? Alignment.centerRight : Alignment.centerLeft,
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 320),
              child: Column(
                crossAxisAlignment:
                    isMe ? CrossAxisAlignment.end : CrossAxisAlignment.start,
                children: [
                  Container(
                    padding: const EdgeInsets.all(14),
                    decoration: BoxDecoration(
                      color: isMe ? C.gold.withOpacity(0.18) : C.bg3,
                      borderRadius: BorderRadius.circular(16),
                      border: Border.all(
                        color: isMe ? C.gold.withOpacity(0.24) : C.borderMd,
                      ),
                    ),
                    child: Text(message.text),
                  ),
                  const SizedBox(height: 6),
                  Text(
                    _formatTime(message.ts),
                    style: const TextStyle(color: C.text3, fontSize: 12),
                  ),
                  if (isMe) ...[
                    const SizedBox(height: 8),
                    Wrap(
                      spacing: 8,
                      children: [
                        _FeedbackButton(
                          label: '👍',
                          onTap: () => _appendFeedback(
                            context,
                            feedbackStore,
                            message,
                            'up',
                          ),
                        ),
                        _FeedbackButton(
                          label: '👎',
                          onTap: () => _appendFeedback(
                            context,
                            feedbackStore,
                            message,
                            'down',
                          ),
                        ),
                        _FeedbackButton(
                          label: '⭐',
                          onTap: () => _appendFeedback(
                            context,
                            feedbackStore,
                            message,
                            'star',
                          ),
                        ),
                      ],
                    ),
                  ],
                ],
              ),
            ),
          );
        },
      ),
    );
  }

  Future<void> _appendFeedback(
    BuildContext context,
    FeedbackStore store,
    Message message,
    String score,
  ) async {
    await store.append(
      group.profile.id,
      messageTs: message.ts.millisecondsSinceEpoch,
      score: score,
    );
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(content: Text('已记录')),
    );
  }
}

class _FeedbackButton extends StatelessWidget {
  const _FeedbackButton({
    required this.label,
    required this.onTap,
  });

  final String label;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) => OutlinedButton(
        onPressed: onTap,
        style: OutlinedButton.styleFrom(
          minimumSize: const Size(44, 36),
          padding: const EdgeInsets.symmetric(horizontal: 12),
        ),
        child: Text(label),
      );
}

class _HistoryGroup {
  const _HistoryGroup({
    required this.profile,
    required this.messages,
    required this.latestAt,
    required this.preview,
  });

  final Profile profile;
  final List<Message> messages;
  final DateTime latestAt;
  final String preview;
}

String _formatRelativeTime(DateTime dt) {
  final diff = DateTime.now().difference(dt.toLocal());
  if (diff.inMinutes < 1) {
    return '刚刚';
  }
  if (diff.inMinutes < 60) {
    return '${diff.inMinutes}分钟前';
  }
  if (diff.inHours < 24) {
    return '${diff.inHours}小时前';
  }
  return '${diff.inDays}天前';
}

String _formatTime(DateTime dt) {
  final local = dt.toLocal();
  final hour = local.hour.toString().padLeft(2, '0');
  final minute = local.minute.toString().padLeft(2, '0');
  return '${local.month}/${local.day} $hour:$minute';
}
