import 'package:flutter/material.dart';
import '../api/client.dart';
import '../models/approval.dart';
import '../theme.dart';
import 'draft_screen.dart';

class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key});
  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  List<Approval> _items = [];
  bool _loading = true;
  String? _error;
  Map<String, dynamic> _watchStatus = {};

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() { _loading = true; _error = null; });
    try {
      final results = await Future.wait([
        api.getApprovals(),
        api.watchStatus(),
      ]);
      setState(() {
        _items = (results[0] as List<Map<String, dynamic>>)
            .map(Approval.fromJson)
            .where((a) => a.isPending)
            .toList()
          ..sort((a, b) => b.createdAt.compareTo(a.createdAt));
        _watchStatus = results[1] as Map<String, dynamic>;
        _loading = false;
      });
    } catch (e) {
      setState(() { _error = e.toString(); _loading = false; });
    }
  }

  Future<void> _toggleWatch() async {
    final running = _watchStatus['running'] == true;
    try {
      if (running) {
        await api.watchStop();
      } else {
        await api.watchStart();
      }
      final status = await api.watchStatus();
      setState(() => _watchStatus = status);
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('操作失败: $e')),
        );
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final running = _watchStatus['running'] == true;
    return Scaffold(
      appBar: AppBar(
        title: Text('Social Assistant', style: AppText.display(20)),
        actions: [
          // Watch status pill
          GestureDetector(
            onTap: _toggleWatch,
            child: Container(
              margin: const EdgeInsets.only(right: 16),
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
              decoration: BoxDecoration(
                color: running ? AppColors.goldGlow : AppColors.bg3,
                borderRadius: BorderRadius.circular(20),
                border: Border.all(
                  color: running ? AppColors.gold : AppColors.border,
                ),
              ),
              child: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Container(
                    width: 7,
                    height: 7,
                    decoration: BoxDecoration(
                      shape: BoxShape.circle,
                      color: running ? AppColors.gold : AppColors.text3,
                    ),
                  ),
                  const SizedBox(width: 6),
                  Text(
                    running ? '监控中' : '已停止',
                    style: AppText.ui(12,
                        color: running ? AppColors.gold : AppColors.text3,
                        weight: FontWeight.w600),
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
      body: RefreshIndicator(
        color: AppColors.gold,
        backgroundColor: AppColors.bg2,
        onRefresh: _load,
        child: _buildBody(),
      ),
    );
  }

  Widget _buildBody() {
    if (_loading) {
      return const Center(child: CircularProgressIndicator(color: AppColors.gold));
    }
    if (_error != null) {
      return Center(
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            const Icon(Icons.wifi_off_rounded, color: AppColors.text3, size: 48),
            const SizedBox(height: 16),
            Text('无法连接到服务器', style: AppText.ui(16, color: AppColors.text2)),
            const SizedBox(height: 8),
            Text(_error!, style: AppText.ui(12, color: AppColors.text3),
                textAlign: TextAlign.center),
            const SizedBox(height: 24),
            TextButton(onPressed: _load, child: const Text('重试')),
          ],
        ),
      );
    }
    if (_items.isEmpty) {
      return Center(
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            const Icon(Icons.check_circle_outline_rounded,
                color: AppColors.text3, size: 56),
            const SizedBox(height: 16),
            Text('暂无待审批草稿', style: AppText.ui(16, color: AppColors.text2)),
            const SizedBox(height: 8),
            Text('AI 检测到新消息后会自动出现在这里',
                style: AppText.ui(13, color: AppColors.text3)),
          ],
        ),
      );
    }
    return ListView.separated(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
      itemCount: _items.length,
      separatorBuilder: (_, __) => const SizedBox(height: 10),
      itemBuilder: (ctx, i) => _ApprovalTile(
        approval: _items[i],
        onTap: () async {
          await Navigator.of(ctx).push(
            MaterialPageRoute(
              builder: (_) => DraftScreen(approval: _items[i]),
            ),
          );
          _load();
        },
      ),
    );
  }
}

class _ApprovalTile extends StatelessWidget {
  final Approval approval;
  final VoidCallback onTap;
  const _ApprovalTile({required this.approval, required this.onTap});

  @override
  Widget build(BuildContext context) {
    final draftCount = approval.drafts.length;
    return Material(
      color: Colors.transparent,
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(16),
        child: Container(
          padding: const EdgeInsets.all(16),
          decoration: BoxDecoration(
            color: AppColors.bg2,
            borderRadius: BorderRadius.circular(16),
            border: Border.all(color: AppColors.border),
          ),
          child: Row(
            children: [
              // Avatar
              Container(
                width: 46,
                height: 46,
                decoration: BoxDecoration(
                  shape: BoxShape.circle,
                  gradient: const LinearGradient(
                    colors: [AppColors.goldDim, AppColors.roseDim],
                    begin: Alignment.topLeft,
                    end: Alignment.bottomRight,
                  ),
                ),
                child: Center(
                  child: Text(
                    approval.profileName.isNotEmpty
                        ? approval.profileName[0].toUpperCase()
                        : '?',
                    style: AppText.ui(18, weight: FontWeight.w700, color: Colors.white),
                  ),
                ),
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
                            approval.profileName,
                            style: AppText.ui(15, weight: FontWeight.w600),
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                          ),
                        ),
                        // Draft count badge
                        if (draftCount > 0)
                          Container(
                            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                            decoration: BoxDecoration(
                              color: AppColors.goldGlow,
                              borderRadius: BorderRadius.circular(20),
                              border: Border.all(color: AppColors.gold.withOpacity(0.4)),
                            ),
                            child: Text(
                              '$draftCount 个草稿',
                              style: AppText.ui(11,
                                  color: AppColors.gold, weight: FontWeight.w600),
                            ),
                          ),
                      ],
                    ),
                    const SizedBox(height: 4),
                    Text(
                      approval.latestMessage,
                      style: AppText.ui(13, color: AppColors.text2),
                      maxLines: 2,
                      overflow: TextOverflow.ellipsis,
                    ),
                  ],
                ),
              ),
              const SizedBox(width: 8),
              const Icon(Icons.chevron_right_rounded, color: AppColors.text3),
            ],
          ),
        ),
      ),
    );
  }
}
