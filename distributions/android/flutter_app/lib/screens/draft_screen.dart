import 'package:flutter/material.dart';
import '../api/client.dart';
import '../models/approval.dart';
import '../theme.dart';

class DraftScreen extends StatefulWidget {
  final Approval approval;
  const DraftScreen({super.key, required this.approval});
  @override
  State<DraftScreen> createState() => _DraftScreenState();
}

class _DraftScreenState extends State<DraftScreen> {
  int _selectedIndex = 0;
  bool _filling = false;
  bool _rejecting = false;
  late TextEditingController _editCtrl;

  @override
  void initState() {
    super.initState();
    _editCtrl = TextEditingController(
      text: widget.approval.drafts.isNotEmpty ? widget.approval.drafts[0] : '',
    );
  }

  @override
  void dispose() {
    _editCtrl.dispose();
    super.dispose();
  }

  void _selectDraft(int i) {
    setState(() {
      _selectedIndex = i;
      _editCtrl.text = widget.approval.drafts[i];
    });
  }

  Future<void> _fill() async {
    final text = _editCtrl.text.trim();
    if (text.isEmpty) return;
    setState(() => _filling = true);
    try {
      await api.fillDraft(
        turnId: widget.approval.turnId,
        finalReply: text,
        profileId: widget.approval.profileId,
      );
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(
            content: Row(children: [
              const Icon(Icons.check_circle_rounded, color: AppColors.success, size: 18),
              const SizedBox(width: 8),
              const Text('已填入输入框，请手动发送'),
            ]),
          ),
        );
        Navigator.of(context).pop();
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('填入失败: $e')),
        );
      }
    } finally {
      if (mounted) setState(() => _filling = false);
    }
  }

  Future<void> _approve() async {
    final text = _editCtrl.text.trim();
    if (text.isEmpty) return;
    setState(() => _filling = true);
    try {
      await api.approve(
        widget.approval.turnId,
        profileId: widget.approval.profileId,
        finalReply: text,
        aiDraft: widget.approval.drafts.isNotEmpty
            ? widget.approval.drafts[_selectedIndex]
            : null,
      );
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('已批准并记录')),
        );
        Navigator.of(context).pop();
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('操作失败: $e')),
        );
      }
    } finally {
      if (mounted) setState(() => _filling = false);
    }
  }

  Future<void> _reject({bool regenerate = false}) async {
    setState(() => _rejecting = true);
    try {
      if (regenerate) {
        await api.rejectAndRegenerate(
          widget.approval.turnId,
          profileId: widget.approval.profileId,
        );
        if (mounted) {
          ScaffoldMessenger.of(context)
              .showSnackBar(const SnackBar(content: Text('已拒绝，后台重新生成中…')));
          Navigator.of(context).pop();
        }
      } else {
        await api.reject(
          widget.approval.turnId,
          profileId: widget.approval.profileId,
        );
        if (mounted) {
          Navigator.of(context).pop();
        }
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('操作失败: $e')),
        );
      }
    } finally {
      if (mounted) setState(() => _rejecting = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final drafts = widget.approval.drafts;
    return Scaffold(
      appBar: AppBar(
        title: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(widget.approval.profileName, style: AppText.ui(16, weight: FontWeight.w600)),
            Text('AI 草稿审批', style: AppText.ui(12, color: AppColors.text3)),
          ],
        ),
        actions: [
          // Reject + regenerate
          IconButton(
            icon: _rejecting
                ? const SizedBox(
                    width: 18, height: 18,
                    child: CircularProgressIndicator(strokeWidth: 2, color: AppColors.text3))
                : const Icon(Icons.refresh_rounded, color: AppColors.text3),
            tooltip: '拒绝并重新生成',
            onPressed: _rejecting ? null : () => _reject(regenerate: true),
          ),
        ],
      ),
      body: Column(
        children: [
          // ── Conversation context ──────────────────────────────────────────
          Container(
            width: double.infinity,
            margin: const EdgeInsets.fromLTRB(16, 12, 16, 0),
            padding: const EdgeInsets.all(14),
            decoration: BoxDecoration(
              color: AppColors.bg2,
              borderRadius: BorderRadius.circular(14),
              border: Border.all(color: AppColors.border),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('对方消息', style: AppText.ui(11, color: AppColors.text3)),
                const SizedBox(height: 6),
                Text(
                  widget.approval.latestMessage,
                  style: AppText.ui(14, color: AppColors.text),
                ),
              ],
            ),
          ),

          // ── Draft selector tabs ───────────────────────────────────────────
          if (drafts.length > 1)
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 14, 16, 0),
              child: Row(
                children: List.generate(drafts.length, (i) {
                  final selected = i == _selectedIndex;
                  return Padding(
                    padding: EdgeInsets.only(right: i < drafts.length - 1 ? 8 : 0),
                    child: GestureDetector(
                      onTap: () => _selectDraft(i),
                      child: AnimatedContainer(
                        duration: const Duration(milliseconds: 200),
                        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 7),
                        decoration: BoxDecoration(
                          color: selected ? AppColors.goldGlow : AppColors.bg3,
                          borderRadius: BorderRadius.circular(20),
                          border: Border.all(
                            color: selected ? AppColors.gold : AppColors.border,
                          ),
                        ),
                        child: Text(
                          '草稿 ${i + 1}',
                          style: AppText.ui(13,
                              color: selected ? AppColors.gold : AppColors.text2,
                              weight: selected ? FontWeight.w600 : FontWeight.w400),
                        ),
                      ),
                    ),
                  );
                }),
              ),
            ),

          // ── Editable draft ────────────────────────────────────────────────
          Expanded(
            child: Padding(
              padding: const EdgeInsets.fromLTRB(16, 14, 16, 0),
              child: TextField(
                controller: _editCtrl,
                maxLines: null,
                expands: true,
                textAlignVertical: TextAlignVertical.top,
                style: AppText.ui(15),
                decoration: const InputDecoration(
                  hintText: '编辑回复内容…',
                ),
              ),
            ),
          ),

          // ── Action buttons ────────────────────────────────────────────────
          SafeArea(
            child: Padding(
              padding: const EdgeInsets.fromLTRB(16, 12, 16, 16),
              child: Column(
                children: [
                  // Primary: fill input box
                  SizedBox(
                    width: double.infinity,
                    height: 52,
                    child: ElevatedButton(
                      onPressed: _filling ? null : _fill,
                      style: ElevatedButton.styleFrom(
                        backgroundColor: AppColors.gold,
                        foregroundColor: AppColors.bg,
                        disabledBackgroundColor: AppColors.goldDim,
                        shape: RoundedRectangleBorder(
                            borderRadius: BorderRadius.circular(14)),
                        elevation: 0,
                      ),
                      child: _filling
                          ? const SizedBox(
                              width: 20, height: 20,
                              child: CircularProgressIndicator(
                                  strokeWidth: 2, color: AppColors.bg))
                          : Text('填入输入框',
                              style: AppText.ui(16, weight: FontWeight.w700, color: AppColors.bg)),
                    ),
                  ),
                  const SizedBox(height: 10),
                  Row(
                    children: [
                      // Approve (record without filling)
                      Expanded(
                        child: SizedBox(
                          height: 46,
                          child: OutlinedButton(
                            onPressed: _filling ? null : _approve,
                            style: OutlinedButton.styleFrom(
                              foregroundColor: AppColors.success,
                              side: const BorderSide(color: AppColors.success),
                              shape: RoundedRectangleBorder(
                                  borderRadius: BorderRadius.circular(12)),
                            ),
                            child: Text('批准记录',
                                style: AppText.ui(14,
                                    color: AppColors.success, weight: FontWeight.w600)),
                          ),
                        ),
                      ),
                      const SizedBox(width: 10),
                      // Reject
                      Expanded(
                        child: SizedBox(
                          height: 46,
                          child: OutlinedButton(
                            onPressed: _rejecting ? null : () => _reject(),
                            style: OutlinedButton.styleFrom(
                              foregroundColor: AppColors.text2,
                              side: const BorderSide(color: AppColors.border),
                              shape: RoundedRectangleBorder(
                                  borderRadius: BorderRadius.circular(12)),
                            ),
                            child: Text('丢弃',
                                style: AppText.ui(14, color: AppColors.text2)),
                          ),
                        ),
                      ),
                    ],
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}
