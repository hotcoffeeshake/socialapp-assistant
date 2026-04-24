import 'package:flutter/material.dart';

import '../models/profile.dart';
import '../storage/paths.dart';
import '../storage/profile_store.dart';
import '../storage/shared_state.dart';
import 'profile_edit_screen.dart';

class ProfilesScreen extends StatefulWidget {
  const ProfilesScreen({super.key});

  @override
  State<ProfilesScreen> createState() => _ProfilesScreenState();
}

class _ProfilesScreenState extends State<ProfilesScreen> {
  List<Profile> _profiles = const [];
  String? _currentId;
  late SharedPaths _paths;
  late ProfileStore _store;
  late SharedState _state;

  @override
  void initState() {
    super.initState();
    _init();
  }

  Future<void> _init() async {
    _paths = await SharedPaths.resolve();
    _store = ProfileStore(paths: _paths);
    _state = SharedState(paths: _paths);
    await _reload();
  }

  Future<void> _reload() async {
    final list = await _store.list();
    final id = await _state.currentProfileId();
    if (mounted) {
      setState(() {
        _profiles = list;
        _currentId = id;
      });
    }
  }

  Future<void> _select(Profile p) async {
    await _state.setCurrentProfileId(p.id);
    await _state.pushRecentProfile(p.id);
    if (mounted) {
      Navigator.pop(context);
    }
  }

  Future<void> _delete(Profile p) async {
    await _store.delete(p.id);
    if (_currentId == p.id) {
      await _state.setCurrentProfileId(null);
    }
    await _reload();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
        appBar: AppBar(title: const Text('档案')),
        floatingActionButton: FloatingActionButton(
          onPressed: () async {
            await Navigator.push(
              context,
              MaterialPageRoute(builder: (_) => const ProfileEditScreen()),
            );
            _reload();
          },
          child: const Icon(Icons.add),
        ),
        body: _profiles.isEmpty
            ? const Center(child: Text('还没有档案，点 + 新建'))
            : ListView.separated(
                itemCount: _profiles.length,
                separatorBuilder: (_, __) => const Divider(height: 1),
                itemBuilder: (_, i) {
                  final p = _profiles[i];
                  final isCurrent = p.id == _currentId;
                  return ListTile(
                    leading: CircleAvatar(child: Text(p.initials)),
                    title: Text(p.displayName),
                    subtitle: Text(p.relationshipStage ?? ''),
                    trailing: isCurrent
                        ? const Icon(Icons.check, color: Colors.green)
                        : null,
                    onTap: () => _select(p),
                    onLongPress: () async {
                      final ok = await showDialog<bool>(
                        context: context,
                        builder: (_) => AlertDialog(
                          title: Text('删除 ${p.displayName}?'),
                          actions: [
                            TextButton(
                              onPressed: () => Navigator.pop(context, false),
                              child: const Text('取消'),
                            ),
                            TextButton(
                              onPressed: () => Navigator.pop(context, true),
                              child: const Text('删除'),
                            ),
                          ],
                        ),
                      );
                      if (ok == true) {
                        _delete(p);
                      }
                    },
                  );
                },
              ),
      );
}
