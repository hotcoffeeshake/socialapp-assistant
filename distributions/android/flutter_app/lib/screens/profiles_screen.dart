import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';
import '../api/client.dart';
import '../models/profile.dart';
import '../theme.dart';

class ProfilesScreen extends StatefulWidget {
  const ProfilesScreen({super.key});
  @override
  State<ProfilesScreen> createState() => _ProfilesScreenState();
}

class _ProfilesScreenState extends State<ProfilesScreen> {
  List<Profile> _profiles = [];
  bool _loading = true;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    try {
      final items = await api.getDossiers();
      setState(() {
        _profiles = items.map(Profile.fromJson).toList();
        _loading = false;
      });
    } catch (e) {
      setState(() => _loading = false);
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text('加载失败: $e')));
      }
    }
  }

  Future<void> _addProfile() async {
    final result = await showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppColors.bg2,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      builder: (_) => const _AddProfileSheet(),
    );
    if (result == true) _load();
  }

  Future<void> _deleteProfile(Profile p) async {
    final confirm = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: AppColors.bg2,
        title: Text('删除档案', style: AppText.ui(17, weight: FontWeight.w600)),
        content: Text('确定删除 ${p.displayName} 的档案？此操作不可撤销。',
            style: AppText.ui(14, color: AppColors.text2)),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('取消')),
          TextButton(
            onPressed: () => Navigator.pop(ctx, true),
            child: Text('删除', style: AppText.ui(14, color: AppColors.error)),
          ),
        ],
      ),
    );
    if (confirm != true) return;
    try {
      await api.deleteProfile(p.profileId);
      _load();
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text('删除失败: $e')));
      }
    }
  }

  Future<void> _renameProfile(Profile p) async {
    final ctrl = TextEditingController(text: p.displayName);
    final confirm = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: AppColors.bg2,
        title: Text('重命名', style: AppText.ui(17, weight: FontWeight.w600)),
        content: TextField(controller: ctrl),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('取消')),
          TextButton(
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('确定'),
          ),
        ],
      ),
    );
    if (confirm != true) return;
    final newName = ctrl.text.trim();
    if (newName.isEmpty || newName == p.displayName) return;
    try {
      await api.renameProfile(oldId: p.profileId, newId: newName);
      _load();
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text('重命名失败: $e')));
      }
    }
  }

  Future<void> _uploadMoreImages(Profile p) async {
    final picker = ImagePicker();
    final images = await picker.pickMultiImage();
    if (images.isEmpty) return;
    for (final img in images) {
      try {
        final bytes = await img.readAsBytes();
        await api.uploadDossierImage(
          profileId: p.profileId,
          displayName: p.displayName,
          imageBytes: bytes,
          filename: img.name,
        );
      } catch (e) {
        if (mounted) {
          ScaffoldMessenger.of(context)
              .showSnackBar(SnackBar(content: Text('上传 ${img.name} 失败: $e')));
        }
      }
    }
    if (mounted) {
      ScaffoldMessenger.of(context)
          .showSnackBar(const SnackBar(content: Text('已上传，档案已更新')));
    }
    _load();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: Text('档案库', style: AppText.ui(17, weight: FontWeight.w600))),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: _addProfile,
        backgroundColor: AppColors.gold,
        foregroundColor: AppColors.bg,
        icon: const Icon(Icons.person_add_rounded),
        label: Text('新建档案', style: AppText.ui(14, weight: FontWeight.w600, color: AppColors.bg)),
      ),
      body: RefreshIndicator(
        color: AppColors.gold,
        backgroundColor: AppColors.bg2,
        onRefresh: _load,
        child: _loading
            ? const Center(child: CircularProgressIndicator(color: AppColors.gold))
            : _profiles.isEmpty
                ? Center(
                    child: Column(
                      mainAxisAlignment: MainAxisAlignment.center,
                      children: [
                        const Icon(Icons.people_outline_rounded,
                            color: AppColors.text3, size: 56),
                        const SizedBox(height: 16),
                        Text('还没有档案', style: AppText.ui(16, color: AppColors.text2)),
                        const SizedBox(height: 8),
                        Text('点击右下角按钮添加对话对象',
                            style: AppText.ui(13, color: AppColors.text3)),
                      ],
                    ),
                  )
                : ListView.separated(
                    padding: const EdgeInsets.fromLTRB(16, 12, 16, 100),
                    itemCount: _profiles.length,
                    separatorBuilder: (_, __) => const SizedBox(height: 10),
                    itemBuilder: (ctx, i) => _ProfileTile(
                      profile: _profiles[i],
                      onUpload: () => _uploadMoreImages(_profiles[i]),
                      onRename: () => _renameProfile(_profiles[i]),
                      onDelete: () => _deleteProfile(_profiles[i]),
                    ),
                  ),
      ),
    );
  }
}

// ── Profile tile ──────────────────────────────────────────────────────────────
class _ProfileTile extends StatelessWidget {
  final Profile profile;
  final VoidCallback onUpload;
  final VoidCallback onRename;
  final VoidCallback onDelete;

  const _ProfileTile({
    required this.profile,
    required this.onUpload,
    required this.onRename,
    required this.onDelete,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: AppColors.bg2,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: AppColors.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              // Avatar
              Container(
                width: 48,
                height: 48,
                decoration: BoxDecoration(
                  shape: BoxShape.circle,
                  gradient: LinearGradient(
                    colors: [AppColors.rose, AppColors.gold],
                    begin: Alignment.topLeft,
                    end: Alignment.bottomRight,
                  ),
                ),
                child: Center(
                  child: Text(profile.initials,
                      style: AppText.ui(18, weight: FontWeight.w700, color: Colors.white)),
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(profile.displayName,
                        style: AppText.ui(15, weight: FontWeight.w600),
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis),
                    if (profile.updatedAt != null)
                      Text(
                        '更新于 ${_formatDate(profile.updatedAt!)}',
                        style: AppText.ui(12, color: AppColors.text3),
                      ),
                  ],
                ),
              ),
              // Actions menu
              PopupMenuButton<String>(
                color: AppColors.bg3,
                icon: const Icon(Icons.more_vert_rounded, color: AppColors.text3),
                onSelected: (val) {
                  if (val == 'upload') onUpload();
                  if (val == 'rename') onRename();
                  if (val == 'delete') onDelete();
                },
                itemBuilder: (_) => [
                  PopupMenuItem(
                    value: 'upload',
                    child: Row(children: [
                      const Icon(Icons.add_photo_alternate_outlined,
                          color: AppColors.text2, size: 18),
                      const SizedBox(width: 10),
                      Text('补充截图', style: AppText.ui(14, color: AppColors.text2)),
                    ]),
                  ),
                  PopupMenuItem(
                    value: 'rename',
                    child: Row(children: [
                      const Icon(Icons.edit_outlined, color: AppColors.text2, size: 18),
                      const SizedBox(width: 10),
                      Text('重命名', style: AppText.ui(14, color: AppColors.text2)),
                    ]),
                  ),
                  PopupMenuItem(
                    value: 'delete',
                    child: Row(children: [
                      const Icon(Icons.delete_outline_rounded,
                          color: AppColors.error, size: 18),
                      const SizedBox(width: 10),
                      Text('删除', style: AppText.ui(14, color: AppColors.error)),
                    ]),
                  ),
                ],
              ),
            ],
          ),
          if (profile.dossierText != null && profile.dossierText!.isNotEmpty) ...[
            const SizedBox(height: 12),
            const Divider(color: AppColors.border, height: 1),
            const SizedBox(height: 12),
            Text(
              profile.dossierText!,
              style: AppText.ui(13, color: AppColors.text2),
              maxLines: 3,
              overflow: TextOverflow.ellipsis,
            ),
          ],
          if (profile.icebreakers.isNotEmpty) ...[
            const SizedBox(height: 12),
            Wrap(
              spacing: 6,
              runSpacing: 6,
              children: profile.icebreakers.take(3).map((ice) => Container(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                decoration: BoxDecoration(
                  color: AppColors.roseGlow,
                  borderRadius: BorderRadius.circular(20),
                  border: Border.all(color: AppColors.rose.withOpacity(0.3)),
                ),
                child: Text(ice,
                    style: AppText.ui(11, color: AppColors.rose),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis),
              )).toList(),
            ),
          ],
        ],
      ),
    );
  }

  String _formatDate(DateTime dt) {
    return '${dt.month}/${dt.day} ${dt.hour.toString().padLeft(2, '0')}:${dt.minute.toString().padLeft(2, '0')}';
  }
}

// ── Add profile bottom sheet ──────────────────────────────────────────────────
class _AddProfileSheet extends StatefulWidget {
  const _AddProfileSheet();
  @override
  State<_AddProfileSheet> createState() => _AddProfileSheetState();
}

class _AddProfileSheetState extends State<_AddProfileSheet> {
  final _nameCtrl = TextEditingController();
  final _textCtrl = TextEditingController();
  final _picker = ImagePicker();
  final List<XFile> _images = [];
  bool _saving = false;

  @override
  void dispose() {
    _nameCtrl.dispose();
    _textCtrl.dispose();
    super.dispose();
  }

  Future<void> _pickImages() async {
    final imgs = await _picker.pickMultiImage();
    if (imgs.isNotEmpty) setState(() => _images.addAll(imgs));
  }

  Future<void> _save() async {
    final name = _nameCtrl.text.trim();
    if (name.isEmpty) {
      ScaffoldMessenger.of(context)
          .showSnackBar(const SnackBar(content: Text('请输入名字')));
      return;
    }
    setState(() => _saving = true);
    try {
      // Upload images first (if any)
      for (final img in _images) {
        final bytes = await img.readAsBytes();
        await api.uploadDossierImage(
          profileId: name,
          displayName: name,
          imageBytes: bytes,
          filename: img.name,
        );
      }
      // Save text dossier (if any)
      if (_textCtrl.text.trim().isNotEmpty) {
        await api.saveDossierText(
          profileId: name,
          displayName: name,
          sourceText: _textCtrl.text.trim(),
        );
      }
      if (mounted) Navigator.of(context).pop(true);
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text('保存失败: $e')));
      }
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: EdgeInsets.only(
        left: 20, right: 20, top: 24,
        bottom: MediaQuery.of(context).viewInsets.bottom + 24,
      ),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          // Handle bar
          Center(
            child: Container(
              width: 40, height: 4,
              margin: const EdgeInsets.only(bottom: 20),
              decoration: BoxDecoration(
                color: AppColors.border,
                borderRadius: BorderRadius.circular(2),
              ),
            ),
          ),
          Text('新建档案', style: AppText.ui(18, weight: FontWeight.w700)),
          const SizedBox(height: 20),
          TextField(
            controller: _nameCtrl,
            decoration: const InputDecoration(labelText: '名字 / ID'),
            autofocus: true,
          ),
          const SizedBox(height: 14),
          TextField(
            controller: _textCtrl,
            decoration: const InputDecoration(
              labelText: '简介（可选，粘贴 profile 文字）',
              hintText: '从对方 bio、聊天记录等粘贴…',
            ),
            maxLines: 4,
          ),
          const SizedBox(height: 14),
          // Image picker
          GestureDetector(
            onTap: _pickImages,
            child: Container(
              width: double.infinity,
              padding: const EdgeInsets.symmetric(vertical: 14),
              decoration: BoxDecoration(
                color: AppColors.bg3,
                borderRadius: BorderRadius.circular(12),
                border: Border.all(color: AppColors.border),
              ),
              child: Column(
                children: [
                  const Icon(Icons.add_photo_alternate_outlined,
                      color: AppColors.text3, size: 28),
                  const SizedBox(height: 6),
                  Text(
                    _images.isEmpty
                        ? '添加截图（可选）'
                        : '已选 ${_images.length} 张，点击添加更多',
                    style: AppText.ui(13, color: AppColors.text3),
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 20),
          SizedBox(
            width: double.infinity,
            height: 52,
            child: ElevatedButton(
              onPressed: _saving ? null : _save,
              style: ElevatedButton.styleFrom(
                backgroundColor: AppColors.gold,
                foregroundColor: AppColors.bg,
                shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
                elevation: 0,
              ),
              child: _saving
                  ? const SizedBox(
                      width: 20, height: 20,
                      child: CircularProgressIndicator(
                          strokeWidth: 2, color: AppColors.bg))
                  : Text('保存', style: AppText.ui(16, weight: FontWeight.w700, color: AppColors.bg)),
            ),
          ),
        ],
      ),
    );
  }
}
