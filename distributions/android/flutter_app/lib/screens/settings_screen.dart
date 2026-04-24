import 'package:flutter/material.dart';

import '../storage/paths.dart';
import '../storage/settings_store.dart';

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
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _url.dispose();
    _key.dispose();
    _model.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    final paths = await SharedPaths.resolve();
    final settings = await SettingsStore(paths: paths).read();
    _url.text = settings.url;
    _key.text = settings.apiKey;
    _model.text = settings.model;
    if (mounted) {
      setState(() {});
    }
  }

  Future<void> _save() async {
    final paths = await SharedPaths.resolve();
    await SettingsStore(paths: paths).write(
      LlmSettings(
        url: _url.text.trim(),
        apiKey: _key.text.trim(),
        model: _model.text.trim(),
      ),
    );
    if (mounted) {
      Navigator.pop(context);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(
          title: const Text('设置'),
          actions: [
            TextButton(onPressed: _save, child: const Text('保存')),
          ],
        ),
        body: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(
            children: [
              TextField(
                controller: _url,
                decoration: const InputDecoration(labelText: 'LLM API URL'),
              ),
              const SizedBox(height: 12),
              TextField(
                controller: _key,
                decoration: const InputDecoration(
                  labelText: 'API Key (可留空，走 guest 模式)',
                ),
              ),
              const SizedBox(height: 12),
              TextField(
                controller: _model,
                decoration: const InputDecoration(labelText: 'Model'),
              ),
            ],
          ),
        ),
      );
}
