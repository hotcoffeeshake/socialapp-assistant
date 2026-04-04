import 'package:flutter/material.dart';
import '../api/client.dart';
import '../theme.dart';

class SettingsScreen extends StatefulWidget {
  const SettingsScreen({super.key});
  @override
  State<SettingsScreen> createState() => _SettingsScreenState();
}

class _SettingsScreenState extends State<SettingsScreen> {
  Map<String, dynamic> _settings = {};
  bool _loading = true;
  bool _saving = false;

  // Controllers
  late TextEditingController _serverUrlCtrl;
  String _approvalMode = 'mode_b';
  bool _modeBAutoSend = false;
  double _pollInterval = 20.0;
  bool _useAdbKeyboard = true;
  bool _dryRun = false;

  @override
  void initState() {
    super.initState();
    _serverUrlCtrl = TextEditingController(text: api.baseUrl);
    _load();
  }

  @override
  void dispose() {
    _serverUrlCtrl.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    try {
      final s = await api.getSettings();
      setState(() {
        _settings = s;
        _approvalMode = s['approval_mode'] as String? ?? 'mode_b';
        _modeBAutoSend = s['mode_b_auto_send_enabled'] as bool? ?? false;
        _pollInterval = ((s['poll_interval_seconds'] as num?)?.toDouble() ?? 20.0)
            .clamp(1.0, 120.0);
        _useAdbKeyboard = s['use_adb_keyboard'] as bool? ?? true;
        _dryRun = s['dry_run'] as bool? ?? false;
        _loading = false;
      });
    } catch (e) {
      setState(() => _loading = false);
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text('加载设置失败: $e')));
      }
    }
  }

  Future<void> _save() async {
    // Update server URL first if changed
    final newUrl = _serverUrlCtrl.text.trim();
    if (newUrl.isNotEmpty && newUrl != api.baseUrl) {
      await api.setBaseUrl(newUrl);
    }

    setState(() => _saving = true);
    try {
      await api.updateSettings({
        'approval_mode': _approvalMode,
        'mode_b_auto_send_enabled': _modeBAutoSend,
        'poll_interval_seconds': _pollInterval.round(),
        'use_adb_keyboard': _useAdbKeyboard,
        'dry_run': _dryRun,
      });
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(const SnackBar(content: Text('设置已保存')));
      }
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
    return Scaffold(
      appBar: AppBar(
        title: Text('设置', style: AppText.ui(17, weight: FontWeight.w600)),
        actions: [
          TextButton(
            onPressed: _saving ? null : _save,
            child: _saving
                ? const SizedBox(
                    width: 18, height: 18,
                    child: CircularProgressIndicator(strokeWidth: 2, color: AppColors.gold))
                : const Text('保存'),
          ),
        ],
      ),
      body: _loading
          ? const Center(child: CircularProgressIndicator(color: AppColors.gold))
          : ListView(
              padding: const EdgeInsets.all(16),
              children: [
                // ── Server URL ─────────────────────────────────────────────
                _SectionHeader('连接'),
                const SizedBox(height: 10),
                TextField(
                  controller: _serverUrlCtrl,
                  decoration: const InputDecoration(
                    labelText: 'Python Server 地址',
                    hintText: 'http://127.0.0.1:8080',
                    prefixIcon: Icon(Icons.lan_outlined, color: AppColors.text3, size: 20),
                  ),
                  keyboardType: TextInputType.url,
                ),
                const SizedBox(height: 8),
                // Ping button
                Align(
                  alignment: Alignment.centerRight,
                  child: TextButton.icon(
                    onPressed: () async {
                      final ok = await api.ping();
                      if (mounted) {
                        ScaffoldMessenger.of(context).showSnackBar(SnackBar(
                          content: Text(ok ? '连接正常 ✓' : '无法连接到服务器'),
                        ));
                      }
                    },
                    icon: const Icon(Icons.wifi_tethering_rounded, size: 16),
                    label: const Text('测试连接'),
                  ),
                ),

                const SizedBox(height: 24),
                // ── Approval mode ──────────────────────────────────────────
                _SectionHeader('审批模式'),
                const SizedBox(height: 10),
                _ModeCard(
                  title: '模式 A — 轻审批',
                  subtitle: 'AI 自动填入输入框，你手动点发送',
                  selected: _approvalMode == 'mode_a',
                  onTap: () => setState(() => _approvalMode = 'mode_a'),
                  icon: Icons.auto_fix_high_rounded,
                  color: AppColors.gold,
                ),
                const SizedBox(height: 10),
                _ModeCard(
                  title: '模式 B — 完整审批（推荐）',
                  subtitle: '通知弹出草稿，你审核后手动填入并发送',
                  selected: _approvalMode == 'mode_b',
                  onTap: () => setState(() => _approvalMode = 'mode_b'),
                  icon: Icons.verified_outlined,
                  color: AppColors.rose,
                ),

                const SizedBox(height: 24),
                // ── Poll interval ──────────────────────────────────────────
                _SectionHeader('轮询间隔'),
                const SizedBox(height: 10),
                Container(
                  padding: const EdgeInsets.all(16),
                  decoration: BoxDecoration(
                    color: AppColors.bg2,
                    borderRadius: BorderRadius.circular(14),
                    border: Border.all(color: AppColors.border),
                  ),
                  child: Column(
                    children: [
                      Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          Text('每隔', style: AppText.ui(14, color: AppColors.text2)),
                          Text(
                            '${_pollInterval.round()} 秒',
                            style: AppText.ui(16, color: AppColors.gold, weight: FontWeight.w700),
                          ),
                        ],
                      ),
                      SliderTheme(
                        data: SliderTheme.of(context).copyWith(
                          activeTrackColor: AppColors.gold,
                          inactiveTrackColor: AppColors.bg4,
                          thumbColor: AppColors.gold,
                          overlayColor: AppColors.goldGlow,
                        ),
                        child: Slider(
                          min: 5,
                          max: 120,
                          divisions: 23,
                          value: _pollInterval,
                          onChanged: (v) => setState(() => _pollInterval = v),
                        ),
                      ),
                      Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          Text('5s', style: AppText.ui(11, color: AppColors.text3)),
                          Text('120s', style: AppText.ui(11, color: AppColors.text3)),
                        ],
                      ),
                    ],
                  ),
                ),

                const SizedBox(height: 24),
                // ── Advanced ───────────────────────────────────────────────
                _SectionHeader('高级'),
                const SizedBox(height: 10),
                _ToggleTile(
                  title: 'ADB 键盘输入（中文）',
                  subtitle: '需安装 ADB Keyboard app',
                  value: _useAdbKeyboard,
                  onChanged: (v) => setState(() => _useAdbKeyboard = v),
                ),
                const SizedBox(height: 10),
                _ToggleTile(
                  title: '演练模式 (dry run)',
                  subtitle: '生成草稿但不填入输入框',
                  value: _dryRun,
                  onChanged: (v) => setState(() => _dryRun = v),
                ),

                const SizedBox(height: 100),
              ],
            ),
    );
  }
}

// ── Helper widgets ─────────────────────────────────────────────────────────────
class _SectionHeader extends StatelessWidget {
  final String title;
  const _SectionHeader(this.title);
  @override
  Widget build(BuildContext context) => Text(
        title,
        style: AppText.ui(12, color: AppColors.text3, weight: FontWeight.w600),
      );
}

class _ModeCard extends StatelessWidget {
  final String title;
  final String subtitle;
  final bool selected;
  final VoidCallback onTap;
  final IconData icon;
  final Color color;
  const _ModeCard({
    required this.title,
    required this.subtitle,
    required this.selected,
    required this.onTap,
    required this.icon,
    required this.color,
  });

  @override
  Widget build(BuildContext context) {
    return GestureDetector(
      onTap: onTap,
      child: AnimatedContainer(
        duration: const Duration(milliseconds: 200),
        padding: const EdgeInsets.all(16),
        decoration: BoxDecoration(
          color: selected ? color.withOpacity(0.08) : AppColors.bg2,
          borderRadius: BorderRadius.circular(14),
          border: Border.all(
            color: selected ? color : AppColors.border,
            width: selected ? 1.5 : 1,
          ),
        ),
        child: Row(
          children: [
            Icon(icon, color: selected ? color : AppColors.text3, size: 22),
            const SizedBox(width: 14),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(title,
                      style: AppText.ui(14,
                          weight: FontWeight.w600,
                          color: selected ? color : AppColors.text)),
                  const SizedBox(height: 3),
                  Text(subtitle,
                      style: AppText.ui(12, color: AppColors.text2)),
                ],
              ),
            ),
            if (selected)
              Icon(Icons.check_circle_rounded, color: color, size: 20),
          ],
        ),
      ),
    );
  }
}

class _ToggleTile extends StatelessWidget {
  final String title;
  final String subtitle;
  final bool value;
  final ValueChanged<bool> onChanged;
  const _ToggleTile({
    required this.title,
    required this.subtitle,
    required this.value,
    required this.onChanged,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
      decoration: BoxDecoration(
        color: AppColors.bg2,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: AppColors.border),
      ),
      child: Row(
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(title, style: AppText.ui(14)),
                const SizedBox(height: 2),
                Text(subtitle, style: AppText.ui(12, color: AppColors.text3)),
              ],
            ),
          ),
          Switch(
            value: value,
            onChanged: onChanged,
            activeColor: AppColors.gold,
            inactiveTrackColor: AppColors.bg4,
          ),
        ],
      ),
    );
  }
}
