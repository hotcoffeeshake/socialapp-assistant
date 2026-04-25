import 'package:flutter/material.dart';

import '../models/profile.dart';
import '../storage/paths.dart';
import '../storage/profile_store.dart';

const relationshipStages = [
  '刚认识',
  '暧昧期',
  '在一起',
  '老朋友',
  '其他',
];

class ProfileEditScreen extends StatefulWidget {
  const ProfileEditScreen({super.key, this.existing});

  final Profile? existing;

  @override
  State<ProfileEditScreen> createState() => _ProfileEditScreenState();
}

class _ProfileEditScreenState extends State<ProfileEditScreen> {
  late TextEditingController _name;
  String? _stage;

  @override
  void initState() {
    super.initState();
    _name = TextEditingController(text: widget.existing?.displayName ?? '');
    final initialStage = widget.existing?.relationshipStage?.trim();
    _stage = relationshipStages.contains(initialStage) ? initialStage : '其他';
  }

  @override
  void dispose() {
    _name.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    final name = _name.text.trim();
    if (name.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('请输入称呼')),
      );
      return;
    }
    final paths = await SharedPaths.resolve();
    final store = ProfileStore(paths: paths);
    if (widget.existing == null) {
      await store.create(
        displayName: name,
        relationshipStage: _stage,
      );
    } else {
      await store.update(
        widget.existing!.copyWith(
          displayName: name,
          relationshipStage: _stage,
          lastActiveAt: DateTime.now().toUtc(),
        ),
      );
    }
    if (!mounted) {
      return;
    }
    Navigator.pop(context, true);
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(
          title: Text(widget.existing == null ? '新建档案' : '编辑档案'),
          actions: [
            TextButton(onPressed: _save, child: const Text('保存')),
          ],
        ),
        body: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            TextField(
              controller: _name,
              decoration: const InputDecoration(labelText: '称呼 *'),
            ),
            const SizedBox(height: 12),
            DropdownButtonFormField<String>(
              value: _stage,
              decoration: const InputDecoration(labelText: '关系阶段'),
              items: relationshipStages
                  .map(
                    (item) => DropdownMenuItem(
                      value: item,
                      child: Text(item),
                    ),
                  )
                  .toList(),
              onChanged: (value) => setState(() => _stage = value ?? '其他'),
            ),
          ],
        ),
      );
}
