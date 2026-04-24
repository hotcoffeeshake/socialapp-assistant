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
    _stage = TextEditingController(
      text: widget.existing?.relationshipStage ?? '',
    );
  }

  @override
  void dispose() {
    _name.dispose();
    _stage.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    final paths = await SharedPaths.resolve();
    final store = ProfileStore(paths: paths);
    if (widget.existing == null) {
      await store.create(
        displayName: _name.text.trim(),
        relationshipStage: _stage.text.trim(),
      );
    } else {
      await store.update(
        widget.existing!.copyWith(
          displayName: _name.text.trim(),
          relationshipStage: _stage.text.trim(),
          lastActiveAt: DateTime.now().toUtc(),
        ),
      );
    }
    if (mounted) {
      Navigator.pop(context);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(
          title: Text(widget.existing == null ? '新建档案' : '编辑档案'),
          actions: [
            TextButton(onPressed: _save, child: const Text('保存')),
          ],
        ),
        body: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(
            children: [
              TextField(
                controller: _name,
                decoration: const InputDecoration(labelText: '称呼 *'),
              ),
              const SizedBox(height: 12),
              TextField(
                controller: _stage,
                decoration: const InputDecoration(
                  labelText: '关系阶段（可选，如"暧昧期"）',
                ),
              ),
            ],
          ),
        ),
      );
}
