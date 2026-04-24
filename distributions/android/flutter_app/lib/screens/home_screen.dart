import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import '../models/profile.dart';
import '../storage/paths.dart';
import '../storage/profile_store.dart';
import '../storage/shared_state.dart';
import 'profiles_screen.dart';
import 'settings_screen.dart';

class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key});

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  Profile? _current;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final paths = await SharedPaths.resolve();
    final state = SharedState(paths: paths);
    final store = ProfileStore(paths: paths);
    final id = await state.currentProfileId();
    if (id != null) {
      final p = await store.get(id);
      if (mounted) {
        setState(() => _current = p);
      }
    }
  }

  Future<void> _openKeyboardSettings() async {
    const ch = MethodChannel('social_assistant/ime');
    try {
      await ch.invokeMethod('openKeyboardSettings');
    } catch (_) {}
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(
          title: const Text('Social Assistant'),
          actions: [
            IconButton(
              icon: const Icon(Icons.settings),
              onPressed: () => Navigator.push(
                context,
                MaterialPageRoute(builder: (_) => const SettingsScreen()),
              ),
            ),
          ],
        ),
        body: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Card(
                child: ListTile(
                  leading: const CircleAvatar(child: Icon(Icons.person)),
                  title: Text(_current?.displayName ?? '未选择对象'),
                  subtitle: Text(_current == null ? '去档案列表里选一个' : '当前对象'),
                  trailing: const Icon(Icons.chevron_right),
                  onTap: () async {
                    await Navigator.push(
                      context,
                      MaterialPageRoute(builder: (_) => const ProfilesScreen()),
                    );
                    _load();
                  },
                ),
              ),
              const SizedBox(height: 16),
              OutlinedButton.icon(
                icon: const Icon(Icons.keyboard),
                label: const Text('启用我们的键盘（系统设置）'),
                onPressed: _openKeyboardSettings,
              ),
            ],
          ),
        ),
      );
}
