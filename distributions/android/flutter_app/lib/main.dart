import 'dart:async';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'api/api_client.dart';

// ── Colours ───────────────────────────────────────────────────────────────────
class C {
  static const bg      = Color(0xFF09090F);
  static const bg1     = Color(0xFF0E0E18);
  static const bg2     = Color(0xFF13131C);
  static const bg3     = Color(0xFF1A1A27);
  static const bg4     = Color(0xFF222233);
  static const border  = Color(0x12FFFFFF);
  static const borderMd= Color(0x1FFFFFFF);
  static const gold    = Color(0xFFE8A050);
  static const goldDim = Color(0xFFC4843A);
  static const rose    = Color(0xFFD06585);
  static const text    = Color(0xFFEDE9F7);
  static const text2   = Color(0xFFA09DB8);
  static const text3   = Color(0xFF5E5C74);
  static const ok      = Color(0xFF4CAF82);
  static const err     = Color(0xFFCF6679);
}

// ── Theme ─────────────────────────────────────────────────────────────────────
ThemeData buildTheme() {
  return ThemeData.dark().copyWith(
    scaffoldBackgroundColor: C.bg,
    colorScheme: const ColorScheme.dark(
      surface: C.bg1, primary: C.gold, secondary: C.rose,
      onPrimary: C.bg, onSurface: C.text, error: C.err,
    ),
    appBarTheme: const AppBarTheme(
      backgroundColor: C.bg1, surfaceTintColor: Colors.transparent,
      elevation: 0, centerTitle: false,
      titleTextStyle: TextStyle(color: C.text, fontSize: 18, fontWeight: FontWeight.w700),
      iconTheme: IconThemeData(color: C.text2),
    ),
    cardTheme: CardThemeData(
      color: C.bg2, elevation: 0, margin: EdgeInsets.zero,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(16),
        side: const BorderSide(color: C.border),
      ),
    ),
    dividerColor: C.border,
    inputDecorationTheme: InputDecorationTheme(
      filled: true, fillColor: C.bg3,
      border: OutlineInputBorder(borderRadius: BorderRadius.circular(12),
          borderSide: const BorderSide(color: C.border)),
      enabledBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(12),
          borderSide: const BorderSide(color: C.border)),
      focusedBorder: OutlineInputBorder(borderRadius: BorderRadius.circular(12),
          borderSide: const BorderSide(color: C.gold, width: 1.5)),
      labelStyle: const TextStyle(color: C.text2, fontSize: 13),
      hintStyle: const TextStyle(color: C.text3, fontSize: 13),
      contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 13),
    ),
    switchTheme: SwitchThemeData(
      thumbColor: WidgetStateProperty.resolveWith((s) =>
          s.contains(WidgetState.selected) ? C.bg : C.text3),
      trackColor: WidgetStateProperty.resolveWith((s) =>
          s.contains(WidgetState.selected) ? C.gold : C.bg4),
    ),
    snackBarTheme: SnackBarThemeData(
      backgroundColor: C.bg3, contentTextStyle: const TextStyle(color: C.text),
      behavior: SnackBarBehavior.floating,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
    ),
  );
}

// ── Entry ─────────────────────────────────────────────────────────────────────
void main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await SystemChrome.setPreferredOrientations([DeviceOrientation.portraitUp]);
  SystemChrome.setSystemUIOverlayStyle(const SystemUiOverlayStyle(
    statusBarColor: Colors.transparent,
    statusBarIconBrightness: Brightness.light,
    systemNavigationBarColor: C.bg1,
    systemNavigationBarIconBrightness: Brightness.light,
  ));
  runApp(const App());
}

class App extends StatelessWidget {
  const App({super.key});
  @override
  Widget build(BuildContext context) => MaterialApp(
    title: '灵 · Social Assistant',
    debugShowCheckedModeBanner: false,
    theme: buildTheme(),
    home: const Shell(),
  );
}

// ── Shell: 3 tabs ─────────────────────────────────────────────────────────────
class Shell extends StatefulWidget {
  const Shell({super.key});
  @override
  State<Shell> createState() => _ShellState();
}

class _ShellState extends State<Shell> {
  int _idx = 0;
  int _pendingCount = 0;
  final _api = ApiClient();

  void _updateBadge(int count) {
    if (mounted) setState(() => _pendingCount = count);
  }

  @override
  Widget build(BuildContext context) {
    final screens = [
      HomeScreen(api: _api, onBadgeUpdate: _updateBadge),
      ProfilesScreen(api: _api),
      SettingsScreen(api: _api),
    ];
    return Scaffold(
      body: IndexedStack(index: _idx, children: screens),
      bottomNavigationBar: _BottomNav(
        index: _idx,
        badge: _pendingCount,
        onTap: (i) => setState(() => _idx = i),
      ),
    );
  }
}

class _BottomNav extends StatelessWidget {
  final int index;
  final int badge;
  final ValueChanged<int> onTap;
  const _BottomNav({required this.index, required this.badge, required this.onTap});

  @override
  Widget build(BuildContext context) {
    final items = [
      (Icons.chat_bubble_outline_rounded, Icons.chat_bubble_rounded, '对话'),
      (Icons.people_outline_rounded,      Icons.people_rounded,       '档案'),
      (Icons.settings_outlined,           Icons.settings_rounded,      '设置'),
    ];
    return Container(
      decoration: const BoxDecoration(
        color: C.bg1, border: Border(top: BorderSide(color: C.border)),
      ),
      child: SafeArea(
        top: false,
        child: SizedBox(
          height: 64,
          child: Row(
            children: List.generate(items.length, (i) {
              final sel = i == index;
              final item = items[i];
              return Expanded(
                child: GestureDetector(
                  onTap: () => onTap(i),
                  behavior: HitTestBehavior.opaque,
                  child: Stack(
                    alignment: Alignment.center,
                    children: [
                      // Active indicator bar at top
                      if (sel)
                        Positioned(
                          top: 0, left: (MediaQuery.of(context).size.width / 3 - 28) / 2,
                          child: Container(
                            width: 28, height: 2.5,
                            decoration: BoxDecoration(
                              gradient: const LinearGradient(colors: [C.gold, C.rose]),
                              borderRadius: BorderRadius.circular(3),
                            ),
                          ),
                        ),
                      Column(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          AnimatedSwitcher(
                            duration: const Duration(milliseconds: 160),
                            child: Icon(sel ? item.$2 : item.$1,
                                key: ValueKey(sel), color: sel ? C.gold : C.text3, size: 23),
                          ),
                          const SizedBox(height: 4),
                          Text(item.$3, style: TextStyle(
                            fontSize: 10.5, color: sel ? C.gold : C.text3,
                            fontWeight: sel ? FontWeight.w600 : FontWeight.w400,
                            letterSpacing: 0.2,
                          )),
                        ],
                      ),
                      // Badge on 对话 tab
                      if (i == 0 && badge > 0)
                        Positioned(
                          top: 8,
                          right: (MediaQuery.of(context).size.width / 3) / 2 - 18,
                          child: Container(
                            padding: const EdgeInsets.symmetric(horizontal: 4),
                            constraints: const BoxConstraints(minWidth: 17, minHeight: 17),
                            decoration: BoxDecoration(
                              color: C.rose, borderRadius: BorderRadius.circular(9),
                              border: Border.all(color: C.bg1, width: 2),
                            ),
                            child: Text('$badge',
                                textAlign: TextAlign.center,
                                style: const TextStyle(fontSize: 10, fontWeight: FontWeight.w700, color: Colors.white)),
                          ),
                        ),
                    ],
                  ),
                ),
              );
            }),
          ),
        ),
      ),
    );
  }
}

// ── Helpers ───────────────────────────────────────────────────────────────────
String _fmtTime(String? iso) {
  if (iso == null) return '';
  try {
    final d = DateTime.parse(iso);
    final m = DateTime.now().difference(d).inMinutes;
    if (m < 1) return '刚刚';
    if (m < 60) return '$m分钟前';
    final h = m ~/ 60;
    return h < 24 ? '$h小时前' : '${h ~/ 24}天前';
  } catch (_) { return ''; }
}

void _toast(BuildContext ctx, String msg) =>
    ScaffoldMessenger.of(ctx).showSnackBar(SnackBar(content: Text(msg)));

// ── Screen: Home (Conversation List) ─────────────────────────────────────────
class HomeScreen extends StatefulWidget {
  final ApiClient api;
  final ValueChanged<int> onBadgeUpdate;
  const HomeScreen({super.key, required this.api, required this.onBadgeUpdate});
  @override State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> with AutomaticKeepAliveClientMixin {
  @override bool get wantKeepAlive => true;

  List<Map<String,dynamic>> _items = [];
  bool _loading = true;
  bool _watchRunning = false;
  Map<String,dynamic> _settings = {};

  @override void initState() { super.initState(); _load(); }

  Future<void> _load() async {
    setState(() => _loading = true);
    try {
      final results = await Future.wait([
        widget.api.getApprovals(),
        widget.api.watchStatus(),
        widget.api.getSettings(),
      ]);
      final approvals = results[0] as List<Map<String,dynamic>>;
      final ws = results[1] as Map<String,dynamic>;
      final s  = results[2] as Map<String,dynamic>;
      final pending = approvals.where((a) => a['status'] == 'pending').toList()
        ..sort((a,b) => (b['turn_id'] as int? ?? 0).compareTo(a['turn_id'] as int? ?? 0));
      setState(() {
        _items = pending;
        _watchRunning = ws['running'] == true;
        _settings = s;
        _loading = false;
      });
      widget.onBadgeUpdate(pending.length);
    } catch (e) {
      setState(() => _loading = false);
      if (mounted) _toast(context, '加载失败: $e');
    }
  }

  Future<void> _toggleWatch() async {
    try {
      if (_watchRunning) { await widget.api.watchStop(); setState(() => _watchRunning = false); }
      else { await widget.api.watchStart(); setState(() => _watchRunning = true); }
    } catch (e) { if (mounted) _toast(context, '操作失败: $e'); }
  }

  String get _pkgLabel {
    final pkgs = (_settings['watch_packages'] as List?) ?? [];
    if (pkgs.isEmpty) return 'App';
    final p = pkgs.first.toString();
    if (p.contains('soulapp')) return 'Soul';
    if (p.contains('tantan')) return '探探';
    if (p.contains('tinder')) return 'Tinder';
    return p.split('.').last;
  }

  @override
  Widget build(BuildContext context) {
    super.build(context);
    final interval = _settings['poll_interval_seconds'] ?? 20;
    return Scaffold(
      body: SafeArea(
        child: Column(children: [
          // Header
          Container(
            height: 58,
            padding: const EdgeInsets.symmetric(horizontal: 20),
            color: C.bg,
            child: Row(children: [
              ShaderMask(
                shaderCallback: (r) => const LinearGradient(
                    colors: [C.gold, C.rose]).createShader(r),
                child: const Text('灵',
                    style: TextStyle(fontFamily: 'serif', fontSize: 28,
                        fontStyle: FontStyle.italic, fontWeight: FontWeight.w600, color: Colors.white)),
              ),
              const SizedBox(width: 12),
              Text('Soul',
                  style: const TextStyle(fontFamily: 'serif', fontStyle: FontStyle.italic,
                      fontSize: 19, fontWeight: FontWeight.w600, color: C.text)),
              const Spacer(),
              GestureDetector(
                onTap: _toggleWatch,
                child: AnimatedContainer(
                  duration: const Duration(milliseconds: 250),
                  padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 5),
                  decoration: BoxDecoration(
                    color: _watchRunning ? C.gold.withOpacity(0.12) : C.bg3,
                    borderRadius: BorderRadius.circular(20),
                    border: Border.all(color: _watchRunning
                        ? C.gold.withOpacity(0.35) : C.border),
                  ),
                  child: Row(mainAxisSize: MainAxisSize.min, children: [
                    if (_watchRunning)
                      _PulseDot(color: C.gold)
                    else
                      Container(width: 6, height: 6,
                          decoration: const BoxDecoration(shape: BoxShape.circle, color: C.text3)),
                    const SizedBox(width: 5),
                    Text(_watchRunning ? '轮询中' : '已停止',
                        style: TextStyle(fontSize: 11.5, fontWeight: FontWeight.w600,
                            color: _watchRunning ? C.gold : C.text3, letterSpacing: 0.2)),
                  ]),
                ),
              ),
            ]),
          ),

          Expanded(
            child: RefreshIndicator(
              color: C.gold, backgroundColor: C.bg2, onRefresh: _load,
              child: _loading
                  ? const Center(child: CircularProgressIndicator(color: C.gold))
                  : CustomScrollView(slivers: [
                      SliverToBoxAdapter(child: _SectionLabel('进行中的对话')),
                      _items.isEmpty
                          ? SliverToBoxAdapter(
                              child: Padding(
                                padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 36),
                                child: Column(children: [
                                  const Text('暂无待审批草稿',
                                      textAlign: TextAlign.center,
                                      style: TextStyle(color: C.text3, fontSize: 13)),
                                  const SizedBox(height: 4),
                                  const Text('AI 检测到新消息后会出现在这里',
                                      textAlign: TextAlign.center,
                                      style: TextStyle(color: C.text3, fontSize: 11.5)),
                                ]),
                              ),
                            )
                          : SliverList(
                              delegate: SliverChildBuilderDelegate(
                                (ctx, i) {
                                  final item = _items[i];
                                  return Column(children: [
                                    if (i > 0) const Divider(color: C.border, height: 1, indent: 20, endIndent: 20),
                                    _ConvItem(
                                      item: item,
                                      onTap: () async {
                                        await Navigator.push(ctx, MaterialPageRoute(
                                            builder: (_) => ChatScreen(api: widget.api, item: item)));
                                        _load();
                                      },
                                    ),
                                  ]);
                                },
                                childCount: _items.length,
                              ),
                            ),

                      // Today stats
                      SliverToBoxAdapter(child: _SectionLabel('今日统计')),
                      SliverToBoxAdapter(
                        child: Padding(
                          padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
                          child: Row(children: [
                            _StatCard(value: _items.length.toString(), label: 'AI草稿', color: C.gold),
                            const SizedBox(width: 8),
                            _StatCard(value: '-', label: '已使用回复', color: C.rose),
                            const SizedBox(width: 8),
                            _StatCard(value: _watchRunning ? '运行' : '停止', label: '监控状态', color: C.text),
                          ]),
                        ),
                      ),

                      const SliverToBoxAdapter(child: SizedBox(height: 80)),
                    ]),
            ),
          ),
        ]),
      ),
    );
  }
}

class _PulseDot extends StatefulWidget {
  final Color color;
  const _PulseDot({required this.color});
  @override State<_PulseDot> createState() => _PulseDotState();
}
class _PulseDotState extends State<_PulseDot> with SingleTickerProviderStateMixin {
  late final AnimationController _ctrl;
  late final Animation<double> _anim;
  @override void initState() {
    super.initState();
    _ctrl = AnimationController(vsync: this, duration: const Duration(milliseconds: 2000))..repeat(reverse: true);
    _anim = CurvedAnimation(parent: _ctrl, curve: Curves.easeInOut);
  }
  @override void dispose() { _ctrl.dispose(); super.dispose(); }
  @override
  Widget build(BuildContext context) => AnimatedBuilder(
    animation: _anim,
    builder: (_, __) => Opacity(
      opacity: 0.5 + _anim.value * 0.5,
      child: Transform.scale(scale: 0.85 + _anim.value * 0.15,
        child: Container(width: 6, height: 6, decoration: BoxDecoration(shape: BoxShape.circle, color: widget.color))),
    ),
  );
}

class _SectionLabel extends StatelessWidget {
  final String text;
  const _SectionLabel(this.text);
  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.fromLTRB(20, 18, 20, 8),
    child: Text(text.toUpperCase(), style: const TextStyle(
        fontSize: 11, fontWeight: FontWeight.w700, letterSpacing: 1.2, color: C.text3)),
  );
}

class _StatCard extends StatelessWidget {
  final String value, label;
  final Color color;
  const _StatCard({required this.value, required this.label, required this.color});
  @override
  Widget build(BuildContext context) => Expanded(
    child: Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: C.bg2, borderRadius: BorderRadius.circular(16),
        border: Border.all(color: C.border),
      ),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(value, style: TextStyle(fontSize: 24, fontFamily: 'serif', fontWeight: FontWeight.w600, color: color)),
        const SizedBox(height: 4),
        Text(label, style: const TextStyle(fontSize: 11.5, color: C.text3)),
      ]),
    ),
  );
}

class _ConvItem extends StatelessWidget {
  final Map<String,dynamic> item;
  final VoidCallback onTap;
  const _ConvItem({required this.item, required this.onTap});

  @override
  Widget build(BuildContext context) {
    final name = (item['profile_name'] ?? item['profile_id'] ?? '?').toString();
    final msg   = (item['latest_message'] ?? '').toString();
    final drafts = (item['drafts'] as List?) ?? [];
    final hasDraft = drafts.isNotEmpty;
    final initial = name.isNotEmpty ? name[0].toUpperCase() : '?';
    final time  = _fmtTime(item['created_at']?.toString());

    return GestureDetector(
      onTap: onTap,
      child: Container(
        color: Colors.transparent,
        padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 13),
        child: Row(children: [
          // Avatar with optional gold ring
          SizedBox(width: 56, height: 56, child: Stack(children: [
            if (hasDraft)
              Container(
                width: 56, height: 56,
                decoration: const BoxDecoration(
                  shape: BoxShape.circle,
                  gradient: LinearGradient(colors: [C.gold, C.rose],
                      begin: Alignment.topLeft, end: Alignment.bottomRight),
                ),
              ),
            Positioned(
              left: hasDraft ? 2 : 0,
              top:  hasDraft ? 2 : 0,
              child: Container(
                width: hasDraft ? 52 : 52,
                height: hasDraft ? 52 : 52,
                decoration: BoxDecoration(
                  shape: BoxShape.circle,
                  color: C.bg3,
                  border: hasDraft ? Border.all(color: C.bg, width: 2) : null,
                ),
                child: Center(child: Text(initial,
                    style: const TextStyle(fontSize: 17, fontWeight: FontWeight.w700, color: C.text2))),
              ),
            ),
          ])),
          const SizedBox(width: 14),
          Expanded(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(name, style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600, color: C.text),
                maxLines: 1, overflow: TextOverflow.ellipsis),
            const SizedBox(height: 2),
            Text(
              hasDraft ? (drafts.first is String ? drafts.first : (drafts.first as Map)['text']?.toString() ?? msg) : (msg.isEmpty ? '暂无消息' : msg),
              style: TextStyle(fontSize: 13, color: hasDraft ? C.gold : C.text2),
              maxLines: 1, overflow: TextOverflow.ellipsis,
            ),
          ])),
          const SizedBox(width: 12),
          Column(crossAxisAlignment: CrossAxisAlignment.end, mainAxisAlignment: MainAxisAlignment.center, children: [
            Text(time, style: const TextStyle(fontSize: 11.5, color: C.text3)),
            const SizedBox(height: 6),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
              decoration: BoxDecoration(
                color: hasDraft ? C.gold.withOpacity(0.12) : C.rose.withOpacity(0.12),
                borderRadius: BorderRadius.circular(10),
                border: Border.all(color: hasDraft
                    ? C.gold.withOpacity(0.2) : C.rose.withOpacity(0.2)),
              ),
              child: Text(hasDraft ? 'AI草稿' : '待回复',
                  style: TextStyle(fontSize: 10.5, fontWeight: FontWeight.w600,
                      color: hasDraft ? C.gold : C.rose)),
            ),
          ]),
        ]),
      ),
    );
  }
}

// ── Screen: Chat (with bottom AI panel) ───────────────────────────────────────
class ChatScreen extends StatefulWidget {
  final ApiClient api;
  final Map<String,dynamic> item;
  const ChatScreen({super.key, required this.api, required this.item});
  @override State<ChatScreen> createState() => _ChatScreenState();
}

class _ChatScreenState extends State<ChatScreen> {
  bool _panelExpanded = false;
  bool _generating = false;
  bool _filling = false;
  String _suggestion = '';
  bool _hasSuggestion = false;
  late List<String> _drafts;
  int _draftIdx = 0;
  int? _turnId;

  @override
  void initState() {
    super.initState();
    final raw = (widget.item['drafts'] as List?) ?? [];
    _drafts = raw.map((d) => d is String ? d : (d as Map)['text']?.toString() ?? '').toList();
    _turnId = (widget.item['turn_id'] as num?)?.toInt();
    if (_drafts.isNotEmpty) {
      _hasSuggestion = true;
      _suggestion = _drafts[0];
    }
  }

  String get _profileId => widget.item['profile_id']?.toString() ?? '';
  String get _name => (widget.item['profile_name'] ?? widget.item['profile_id'] ?? '?').toString();
  String get _latestMsg => widget.item['latest_message']?.toString() ?? '';

  Future<void> _generate() async {
    if (_generating) return;
    if (!_panelExpanded) { setState(() => _panelExpanded = true); await Future.delayed(const Duration(milliseconds: 300)); }
    if (_hasSuggestion && _suggestion.isNotEmpty && _turnId != null) { await _fill(); return; }

    setState(() { _generating = true; _suggestion = ''; _hasSuggestion = false; });
    try {
      if (_turnId != null && _drafts.isNotEmpty) {
        final res = await widget.api.regenerateDraft(turnId: _turnId!, profileId: _profileId);
        final newDrafts = ((res['drafts'] as List?) ?? [])
            .map((d) => d is String ? d : (d as Map)['text']?.toString() ?? '').toList();
        _drafts = newDrafts.isNotEmpty ? newDrafts : _drafts;
        _draftIdx = 0;
      } else {
        await widget.api.triggerWatch(packageName: 'com.soulapp.android', profileId: _profileId, message: _latestMsg);
        for (var i = 0; i < 15; i++) {
          await Future.delayed(const Duration(seconds: 2));
          final cur = await widget.api.getCurrentDraft();
          if (cur['turn_id'] != null && (cur['drafts'] as List?)?.isNotEmpty == true) {
            _turnId = (cur['turn_id'] as num).toInt();
            _drafts = ((cur['drafts'] as List?) ?? [])
                .map((d) => d is String ? d : (d as Map)['text']?.toString() ?? '').toList();
            _draftIdx = 0;
            break;
          }
        }
      }
      if (_drafts.isEmpty) throw Exception('服务器未返回草稿');
      setState(() { _suggestion = _drafts[_draftIdx]; _hasSuggestion = true; _generating = false; });
    } catch (e) {
      setState(() { _generating = false; _suggestion = '生成失败: $e'; });
      if (mounted) _toast(context, '⚠️ $e');
    }
  }

  Future<void> _fill() async {
    if (_suggestion.isEmpty || _turnId == null) { _toast(context, '暂无草稿可填入'); return; }
    setState(() => _filling = true);
    try {
      await widget.api.fillDraft(turnId: _turnId!, finalReply: _suggestion, profileId: _profileId);
      if (mounted) {
        _toast(context, '✦ 已填入输入框，请手动点发送');
        setState(() { _filling = false; _hasSuggestion = false; });
      }
    } catch (e) { if (mounted) { _toast(context, '填入失败: $e'); setState(() => _filling = false); } }
  }

  Future<void> _regen() async {
    if (_generating) return;
    setState(() { _hasSuggestion = false; _suggestion = ''; });
    if (_turnId != null) {
      try { await widget.api.rejectRegen(_turnId!, profileId: _profileId); } catch (_) {}
      _turnId = null; _drafts = [];
    }
    await _generate();
  }

  void _shiftDraft(int delta) {
    final next = _draftIdx + delta;
    if (next < 0 || next >= _drafts.length) return;
    setState(() { _draftIdx = next; _suggestion = _drafts[next]; });
  }

  @override
  Widget build(BuildContext context) {
    final initial = _name.isNotEmpty ? _name[0].toUpperCase() : '?';
    return Scaffold(
      backgroundColor: C.bg,
      body: SafeArea(
        child: Stack(children: [
          Column(children: [
            // Header
            Container(
              height: 58, color: C.bg1,
              padding: const EdgeInsets.symmetric(horizontal: 12),
              child: Row(children: [
                GestureDetector(
                  onTap: () => Navigator.pop(context),
                  child: Container(width: 38, height: 38,
                      decoration: const BoxDecoration(shape: BoxShape.circle, color: C.bg3),
                      child: const Icon(Icons.arrow_back_rounded, color: C.text, size: 18)),
                ),
                const SizedBox(width: 10),
                Container(width: 34, height: 34,
                    decoration: BoxDecoration(borderRadius: BorderRadius.circular(10), color: C.bg3),
                    child: Center(child: Text(initial,
                        style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w700, color: C.text2)))),
                const SizedBox(width: 10),
                Expanded(child: Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisAlignment: MainAxisAlignment.center, children: [
                  Text(_name, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w600, color: C.text)),
                  Text(_turnId != null ? 'Turn #$_turnId' : '模式B',
                      style: const TextStyle(fontSize: 12, color: C.text3)),
                ])),
                GestureDetector(
                  onTap: () => _toast(context, '打开档案'),
                  child: Container(width: 38, height: 38,
                      decoration: const BoxDecoration(shape: BoxShape.circle, color: C.bg3),
                      child: const Icon(Icons.person_outline_rounded, color: C.text2, size: 19)),
                ),
              ]),
            ),

            // Chat messages
            Expanded(
              child: ListView(
                padding: EdgeInsets.fromLTRB(16, 8, 16, _panelExpanded ? 240 : 90),
                children: [
                  if (_latestMsg.isNotEmpty) ...[
                    Row(crossAxisAlignment: CrossAxisAlignment.end, children: [
                      Container(width: 30, height: 30, decoration: const BoxDecoration(shape: BoxShape.circle, color: C.bg3),
                          child: Center(child: Text(initial, style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w700, color: C.text2)))),
                      const SizedBox(width: 8),
                      Flexible(child: Container(
                        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
                        decoration: const BoxDecoration(
                          color: C.bg3,
                          borderRadius: BorderRadius.only(
                              topRight: Radius.circular(22), topLeft: Radius.circular(22),
                              bottomRight: Radius.circular(22), bottomLeft: Radius.circular(4)),
                        ),
                        child: Text(_latestMsg, style: const TextStyle(fontSize: 14.5, color: C.text, height: 1.55)),
                      )),
                      const SizedBox(width: 8),
                      const Text('刚刚', style: TextStyle(fontSize: 10.5, color: C.text3)),
                    ]),
                  ],
                ],
              ),
            ),
          ]),

          // AI Panel (pinned at bottom above tab bar)
          Positioned(
            left: 0, right: 0, bottom: 0,
            child: _AiPanel(
              expanded: _panelExpanded,
              generating: _generating,
              filling: _filling,
              hasSuggestion: _hasSuggestion,
              suggestion: _suggestion,
              draftIdx: _draftIdx,
              draftCount: _drafts.length,
              onToggle: () => setState(() => _panelExpanded = !_panelExpanded),
              onCollapse: () => setState(() => _panelExpanded = false),
              onGenerate: _generate,
              onRegen: _regen,
              onShift: _shiftDraft,
            ),
          ),
        ]),
      ),
    );
  }
}

class _AiPanel extends StatelessWidget {
  final bool expanded, generating, filling, hasSuggestion;
  final String suggestion;
  final int draftIdx, draftCount;
  final VoidCallback onToggle, onCollapse, onGenerate, onRegen;
  final ValueChanged<int> onShift;

  const _AiPanel({
    required this.expanded, required this.generating, required this.filling,
    required this.hasSuggestion, required this.suggestion,
    required this.draftIdx, required this.draftCount,
    required this.onToggle, required this.onCollapse,
    required this.onGenerate, required this.onRegen, required this.onShift,
  });

  @override
  Widget build(BuildContext context) {
    return AnimatedContainer(
      duration: const Duration(milliseconds: 380),
      curve: Curves.fastOutSlowIn,
      decoration: BoxDecoration(
        color: C.bg1,
        borderRadius: const BorderRadius.vertical(top: Radius.circular(28)),
        border: const Border(top: BorderSide(color: C.border)),
        boxShadow: [BoxShadow(color: Colors.black.withOpacity(0.5), blurRadius: 20, offset: const Offset(0, -4))],
      ),
      child: expanded ? _buildExpanded(context) : _buildCollapsed(),
    );
  }

  Widget _buildCollapsed() => GestureDetector(
    onTap: onToggle,
    child: SizedBox(
      height: 70,
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 16),
        child: Row(children: [
          Container(width: 28, height: 28,
              decoration: const BoxDecoration(
                  gradient: LinearGradient(colors: [C.gold, C.rose]), borderRadius: BorderRadius.all(Radius.circular(8))),
              child: const Center(child: Text('✦', style: TextStyle(fontSize: 14, color: C.bg)))),
          const SizedBox(width: 10),
          Expanded(child: Text(
            hasSuggestion && suggestion.isNotEmpty
                ? suggestion.length > 28 ? '${suggestion.substring(0, 28)}…' : suggestion
                : '点击生成AI回复建议',
            style: TextStyle(fontSize: 13.5, color: hasSuggestion ? C.gold : C.text2),
            maxLines: 1, overflow: TextOverflow.ellipsis,
          )),
          const SizedBox(width: 10),
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 3),
            decoration: BoxDecoration(
              color: C.bg3, borderRadius: BorderRadius.circular(12),
              border: Border.all(color: C.border),
            ),
            child: const Text('模式B', style: TextStyle(fontSize: 11, color: C.text3, letterSpacing: 0.5, fontWeight: FontWeight.w700)),
          ),
        ]),
      ),
    ),
  );

  Widget _buildExpanded(BuildContext context) => Column(mainAxisSize: MainAxisSize.min, children: [
    // Handle
    GestureDetector(
      onTap: onCollapse,
      child: Container(
        height: 36, alignment: Alignment.center,
        child: Container(width: 36, height: 4, decoration: BoxDecoration(color: C.bg4, borderRadius: BorderRadius.circular(2))),
      ),
    ),

    // Label
    Padding(
      padding: const EdgeInsets.fromLTRB(16, 0, 16, 12),
      child: Row(children: [
        Container(width: 28, height: 28,
            decoration: const BoxDecoration(
                gradient: LinearGradient(colors: [C.gold, C.rose]), borderRadius: BorderRadius.all(Radius.circular(8))),
            child: const Center(child: Text('✦', style: TextStyle(fontSize: 14, color: C.bg)))),
        const SizedBox(width: 8),
        const Text('AI回复建议', style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: C.text2)),
        const Spacer(),
        Container(
          padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 3),
          decoration: BoxDecoration(
            color: C.gold.withOpacity(0.1), borderRadius: BorderRadius.circular(12),
            border: Border.all(color: C.gold.withOpacity(0.2)),
          ),
          child: const Text('模式A · 自动填入', style: TextStyle(fontSize: 11, color: C.gold, letterSpacing: 0.5, fontWeight: FontWeight.w700)),
        ),
      ]),
    ),

    // Suggestion box
    Container(
      margin: const EdgeInsets.symmetric(horizontal: 16),
      padding: const EdgeInsets.all(14),
      constraints: const BoxConstraints(minHeight: 72),
      decoration: BoxDecoration(
        color: C.bg2, borderRadius: BorderRadius.circular(16),
        border: Border.all(color: hasSuggestion ? C.gold.withOpacity(0.3) : C.border),
        boxShadow: hasSuggestion ? [BoxShadow(color: C.gold.withOpacity(0.08), blurRadius: 10)] : [],
      ),
      child: generating
          ? const Center(child: SizedBox(height: 36, child: Row(mainAxisAlignment: MainAxisAlignment.center, children: [
              SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2, color: C.gold)),
              SizedBox(width: 10),
              Text('生成中…', style: TextStyle(color: C.text3, fontSize: 13)),
            ])))
          : Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(
                suggestion.isEmpty ? '点击下方按钮生成回复建议' : suggestion,
                style: TextStyle(fontSize: 15, color: suggestion.isEmpty ? C.text3 : C.text, height: 1.6,
                    fontStyle: suggestion.isEmpty ? FontStyle.italic : FontStyle.normal),
              ),
              // Draft nav
              if (hasSuggestion && draftCount > 1) ...[
                const SizedBox(height: 10),
                Container(height: 1, color: C.border),
                const SizedBox(height: 8),
                Row(mainAxisAlignment: MainAxisAlignment.spaceBetween, children: [
                  GestureDetector(
                    onTap: draftIdx > 0 ? () => onShift(-1) : null,
                    child: Container(
                      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 4),
                      decoration: BoxDecoration(color: C.bg3, borderRadius: BorderRadius.circular(8), border: Border.all(color: C.border)),
                      child: Text('‹ 上一条', style: TextStyle(fontSize: 15, color: draftIdx > 0 ? C.text2 : C.text3)),
                    ),
                  ),
                  Text('${draftIdx + 1} / $draftCount', style: const TextStyle(fontSize: 12, color: C.text3)),
                  GestureDetector(
                    onTap: draftIdx < draftCount - 1 ? () => onShift(1) : null,
                    child: Container(
                      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 4),
                      decoration: BoxDecoration(color: C.bg3, borderRadius: BorderRadius.circular(8), border: Border.all(color: C.border)),
                      child: Text('下一条 ›', style: TextStyle(fontSize: 15, color: draftIdx < draftCount - 1 ? C.text2 : C.text3)),
                    ),
                  ),
                ]),
              ],
            ]),
    ),

    // Actions
    Padding(
      padding: const EdgeInsets.fromLTRB(16, 10, 16, 16),
      child: Row(children: [
        // Copy
        _IconBtn(
          icon: Icons.copy_rounded, color: C.text2,
          onTap: () {
            if (suggestion.isEmpty) { _toast(context, '暂无建议可复制'); return; }
            Clipboard.setData(ClipboardData(text: suggestion));
            _toast(context, '✓ 已复制');
          },
        ),
        const SizedBox(width: 8),
        // Regen
        _IconBtn(icon: Icons.refresh_rounded, color: C.text2, onTap: generating ? null : onRegen),
        const SizedBox(width: 8),
        // Generate / Fill button
        Expanded(child: GestureDetector(
          onTap: generating || filling ? null : onGenerate,
          child: AnimatedContainer(
            duration: const Duration(milliseconds: 250),
            height: 52,
            decoration: BoxDecoration(
              gradient: generating || filling
                  ? null
                  : const LinearGradient(colors: [C.gold, C.rose], begin: Alignment.topLeft, end: Alignment.bottomRight),
              color: generating || filling ? C.bg3 : null,
              borderRadius: BorderRadius.circular(16),
              boxShadow: generating || filling ? [] : [BoxShadow(color: C.gold.withOpacity(0.3), blurRadius: 20, offset: const Offset(0, 4))],
            ),
            child: Center(child: generating || filling
                ? const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2, color: C.gold))
                : Row(mainAxisAlignment: MainAxisAlignment.center, children: [
                    const Text('✦', style: TextStyle(fontSize: 14, color: C.bg)),
                    const SizedBox(width: 7),
                    Text(
                      hasSuggestion && suggestion.isNotEmpty ? '填入输入框' : '生成回复',
                      style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w700, color: C.bg, letterSpacing: 0.2),
                    ),
                  ])),
          ),
        )),
      ]),
    ),

    SizedBox(height: MediaQuery.of(context).padding.bottom),
  ]);
}

class _IconBtn extends StatelessWidget {
  final IconData icon;
  final Color color;
  final VoidCallback? onTap;
  const _IconBtn({required this.icon, required this.color, required this.onTap});
  @override
  Widget build(BuildContext context) => GestureDetector(
    onTap: onTap,
    child: Container(
      width: 44, height: 44,
      decoration: BoxDecoration(
        color: C.bg3, borderRadius: BorderRadius.circular(10),
        border: Border.all(color: C.border),
      ),
      child: Icon(icon, color: onTap == null ? C.text3 : color, size: 18),
    ),
  );
}

// ── Screen: Profiles ──────────────────────────────────────────────────────────
class ProfilesScreen extends StatefulWidget {
  final ApiClient api;
  const ProfilesScreen({super.key, required this.api});
  @override State<ProfilesScreen> createState() => _ProfilesScreenState();
}

class _ProfilesScreenState extends State<ProfilesScreen> with AutomaticKeepAliveClientMixin {
  @override bool get wantKeepAlive => true;

  List<Map<String,dynamic>> _profiles = [];
  bool _loading = true;

  @override void initState() { super.initState(); _load(); }

  Future<void> _load() async {
    setState(() => _loading = true);
    try {
      final items = await widget.api.getDossiers();
      setState(() { _profiles = items; _loading = false; });
    } catch (e) {
      setState(() => _loading = false);
      if (mounted) _toast(context, '加载失败: $e');
    }
  }

  Future<void> _delete(String profileId, String name) async {
    final ok = await showDialog<bool>(context: context, builder: (ctx) => AlertDialog(
      backgroundColor: C.bg2,
      title: const Text('删除档案'),
      content: Text('确定删除 $name 的档案？'),
      actions: [
        TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('取消', style: TextStyle(color: C.text2))),
        TextButton(onPressed: () => Navigator.pop(ctx, true),
            child: const Text('删除', style: TextStyle(color: C.err))),
      ],
    ));
    if (ok != true) return;
    try { await widget.api.deleteProfile(profileId); _load(); }
    catch (e) { if (mounted) _toast(context, '删除失败: $e'); }
  }

  Future<void> _addProfile() async {
    final nameCtrl = TextEditingController();
    final textCtrl = TextEditingController();
    await showModalBottomSheet(
      context: context, isScrollControlled: true, backgroundColor: C.bg2,
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(28))),
      builder: (ctx) => Padding(
        padding: EdgeInsets.only(left: 20, right: 20, top: 16, bottom: MediaQuery.of(ctx).viewInsets.bottom + 24),
        child: Column(mainAxisSize: MainAxisSize.min, children: [
          Container(width: 40, height: 4, decoration: BoxDecoration(color: C.borderMd, borderRadius: BorderRadius.circular(2))),
          const SizedBox(height: 18),
          const Align(alignment: Alignment.centerLeft, child: Text('新建档案', style: TextStyle(fontSize: 17, fontWeight: FontWeight.w700))),
          const SizedBox(height: 16),
          TextField(controller: nameCtrl, decoration: const InputDecoration(labelText: '名字 / ID'), autofocus: true),
          const SizedBox(height: 12),
          TextField(controller: textCtrl, decoration: const InputDecoration(
              labelText: '简介（可选）', hintText: '从对方 bio、聊天记录等粘贴…'), maxLines: 3),
          const SizedBox(height: 18),
          SizedBox(
            width: double.infinity, height: 52,
            child: ElevatedButton(
              style: ElevatedButton.styleFrom(backgroundColor: C.gold, foregroundColor: C.bg,
                  shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)), elevation: 0),
              onPressed: () async {
                final name = nameCtrl.text.trim();
                if (name.isEmpty) return;
                Navigator.pop(ctx);
                try {
                  if (textCtrl.text.trim().isNotEmpty) {
                    await widget.api.saveDossierText(profileId: name, displayName: name, text: textCtrl.text.trim());
                  }
                  if (mounted) { _toast(context, '✓ 档案已创建'); _load(); }
                } catch (e) { if (mounted) _toast(context, '失败: $e'); }
              },
              child: const Text('保存', style: TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
            ),
          ),
        ]),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    super.build(context);
    return Scaffold(
      body: SafeArea(
        child: Column(children: [
          // Header
          Container(
            height: 58, color: C.bg,
            padding: const EdgeInsets.symmetric(horizontal: 20),
            child: Row(children: [
              ShaderMask(
                shaderCallback: (r) => const LinearGradient(colors: [C.gold, C.rose]).createShader(r),
                child: const Text('灵', style: TextStyle(fontFamily: 'serif', fontSize: 28,
                    fontStyle: FontStyle.italic, fontWeight: FontWeight.w600, color: Colors.white)),
              ),
              const SizedBox(width: 12),
              Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisAlignment: MainAxisAlignment.center, children: const [
                Text('档案', style: TextStyle(fontSize: 17, fontWeight: FontWeight.w600, letterSpacing: -0.3, color: C.text)),
                Text('对象画像库', style: TextStyle(fontSize: 12, color: C.text2)),
              ]),
              const Spacer(),
              GestureDetector(
                onTap: _load,
                child: Container(width: 38, height: 38, decoration: const BoxDecoration(shape: BoxShape.circle, color: C.bg3),
                    child: const Icon(Icons.search_rounded, color: C.text2, size: 19)),
              ),
            ]),
          ),

          Expanded(
            child: RefreshIndicator(
              color: C.gold, backgroundColor: C.bg2, onRefresh: _load,
              child: _loading
                  ? const Center(child: CircularProgressIndicator(color: C.gold))
                  : _profiles.isEmpty
                      ? const Center(child: Column(mainAxisSize: MainAxisSize.min, children: [
                          Text('还没有档案', style: TextStyle(color: C.text3, fontSize: 13)),
                          SizedBox(height: 4),
                          Text('点击右下角 + 建立新档案', style: TextStyle(color: C.text3, fontSize: 11.5)),
                        ]))
                      : ListView.builder(
                          padding: const EdgeInsets.fromLTRB(16, 12, 16, 100),
                          itemCount: _profiles.length,
                          itemBuilder: (ctx, i) {
                            final p = _profiles[i];
                            final pid  = p['profile_id']?.toString() ?? '';
                            final name = p['display_name']?.toString() ?? pid;
                            final text = p['dossier_text']?.toString() ?? '';
                            final initial = name.isNotEmpty ? name[0].toUpperCase() : '?';
                            return Padding(
                              padding: const EdgeInsets.only(bottom: 10),
                              child: Container(
                                decoration: BoxDecoration(
                                  color: C.bg2, borderRadius: BorderRadius.circular(22),
                                  border: Border.all(color: C.border),
                                ),
                                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                                  // Card header
                                  Padding(
                                    padding: const EdgeInsets.all(16),
                                    child: Row(children: [
                                      Container(width: 48, height: 48,
                                          decoration: BoxDecoration(borderRadius: BorderRadius.circular(14), color: C.bg3),
                                          child: Center(child: Text(initial,
                                              style: const TextStyle(fontFamily: 'serif', fontStyle: FontStyle.italic, fontSize: 22, fontWeight: FontWeight.w600, color: C.text2)))),
                                      const SizedBox(width: 14),
                                      Expanded(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                                        Text(name, style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600, color: C.text)),
                                        Text(pid, style: const TextStyle(fontSize: 12, color: C.text3)),
                                      ])),
                                      Container(
                                        padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 3),
                                        decoration: BoxDecoration(
                                          color: text.isNotEmpty ? C.ok.withOpacity(0.1) : C.gold.withOpacity(0.1),
                                          borderRadius: BorderRadius.circular(10),
                                          border: Border.all(color: text.isNotEmpty ? C.ok.withOpacity(0.2) : C.gold.withOpacity(0.2)),
                                        ),
                                        child: Text(text.isNotEmpty ? '已建档' : '建档中',
                                            style: TextStyle(fontSize: 11, fontWeight: FontWeight.w600,
                                                color: text.isNotEmpty ? C.ok : C.gold)),
                                      ),
                                    ]),
                                  ),
                                  // Bio
                                  if (text.isNotEmpty)
                                    Padding(
                                      padding: const EdgeInsets.fromLTRB(16, 0, 16, 12),
                                      child: Text(
                                        text.length > 120 ? '${text.substring(0, 120)}…' : text,
                                        style: const TextStyle(fontSize: 13, color: C.text2, height: 1.6),
                                      ),
                                    ),
                                  // Footer
                                  Container(
                                    padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
                                    decoration: const BoxDecoration(
                                      border: Border(top: BorderSide(color: C.border)),
                                    ),
                                    child: Row(children: [
                                      _SmBtn(label: '📷 补充资料', ghost: true,
                                          onTap: () => _toast(context, '请从手机直接上传截图')),
                                      const SizedBox(width: 8),
                                      _SmBtn(label: '🗑️', ghost: true,
                                          onTap: () => _delete(pid, name)),
                                    ]),
                                  ),
                                ]),
                              ),
                            );
                          },
                        ),
            ),
          ),
        ]),
      ),
      floatingActionButton: FloatingActionButton(
        onPressed: _addProfile, backgroundColor: C.gold, foregroundColor: C.bg,
        child: const Icon(Icons.add_rounded, size: 28),
      ),
    );
  }
}

class _SmBtn extends StatelessWidget {
  final String label;
  final bool ghost;
  final VoidCallback onTap;
  const _SmBtn({required this.label, required this.ghost, required this.onTap});
  @override
  Widget build(BuildContext context) => GestureDetector(
    onTap: onTap,
    child: Container(
      height: 34,
      padding: const EdgeInsets.symmetric(horizontal: 14),
      decoration: BoxDecoration(
        gradient: ghost ? null : const LinearGradient(colors: [C.gold, C.rose]),
        color: ghost ? Colors.transparent : null,
        borderRadius: BorderRadius.circular(8),
        border: ghost ? Border.all(color: C.border) : null,
      ),
      child: Center(child: Text(label, style: TextStyle(
          fontSize: 12.5, fontWeight: FontWeight.w600, color: ghost ? C.text2 : C.bg))),
    ),
  );
}

// ── Screen: Settings ──────────────────────────────────────────────────────────
class SettingsScreen extends StatefulWidget {
  final ApiClient api;
  const SettingsScreen({super.key, required this.api});
  @override State<SettingsScreen> createState() => _SettingsScreenState();
}

class _SettingsScreenState extends State<SettingsScreen> with AutomaticKeepAliveClientMixin {
  @override bool get wantKeepAlive => true;

  Map<String,dynamic> _settings = {};
  bool _loading = true;
  bool _modeA = false;
  bool _watchRunning = false;

  @override void initState() { super.initState(); _load(); }

  Future<void> _load() async {
    setState(() => _loading = true);
    try {
      final results = await Future.wait([widget.api.getSettings(), widget.api.watchStatus()]);
      final s  = results[0] as Map<String,dynamic>;
      final ws = results[1] as Map<String,dynamic>;
      setState(() {
        _settings = s;
        _modeA = (s['approval_mode'] ?? 'mode_b').toString() == 'mode_a';
        _watchRunning = ws['running'] == true;
        _loading = false;
      });
    } catch (e) {
      setState(() => _loading = false);
      if (mounted) _toast(context, '加载失败: $e');
    }
  }

  Future<void> _toggleWatch() async {
    try {
      if (_watchRunning) { await widget.api.watchStop(); setState(() => _watchRunning = false); }
      else { await widget.api.watchStart(); setState(() => _watchRunning = true); }
      if (mounted) _toast(context, _watchRunning ? '📡 OCR轮询已启动' : '⏸ OCR轮询已停止');
    } catch (e) { if (mounted) _toast(context, '操作失败: $e'); }
  }

  Future<void> _setMode(bool isA) async {
    setState(() => _modeA = isA);
    try {
      await widget.api.putSettings({'approval_mode': isA ? 'mode_a' : 'mode_b'});
      if (mounted) _toast(context, '已切换到模式${isA ? "A" : "B"}');
    } catch (e) { if (mounted) _toast(context, '保存失败: $e'); }
  }

  Future<void> _editServerUrl() async {
    final ctrl = TextEditingController(text: widget.api.baseUrl);
    final ok = await showDialog<bool>(context: context, builder: (ctx) => AlertDialog(
      backgroundColor: C.bg2,
      title: const Text('服务器地址'),
      content: TextField(controller: ctrl, decoration: const InputDecoration(hintText: 'http://127.0.0.1:8080'), autofocus: true),
      actions: [
        TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('取消', style: TextStyle(color: C.text2))),
        TextButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('保存', style: TextStyle(color: C.gold))),
      ],
    ));
    if (ok == true && ctrl.text.trim().isNotEmpty) {
      widget.api.baseUrl = ctrl.text.trim();
      _toast(context, '已更新');
    }
  }

  String get _pkgLabel {
    final pkgs = (_settings['watch_packages'] as List?) ?? [];
    if (pkgs.isEmpty) return 'App';
    final p = pkgs.first.toString();
    if (p.contains('soulapp')) return 'Soul';
    if (p.contains('tantan')) return '探探';
    if (p.contains('tinder')) return 'Tinder';
    return p.split('.').last;
  }

  @override
  Widget build(BuildContext context) {
    super.build(context);
    final interval = _settings['poll_interval_seconds'] ?? 20;
    final vm = (_settings['vision_model'] ?? 'GLM-4.6V').toString();
    final vp = (_settings['vision_provider'] ?? 'Z.AI').toString();

    return Scaffold(
      body: SafeArea(
        child: Column(children: [
          // Header
          Container(
            height: 58, color: C.bg,
            padding: const EdgeInsets.symmetric(horizontal: 20),
            child: Row(children: [
              ShaderMask(
                shaderCallback: (r) => const LinearGradient(colors: [C.gold, C.rose]).createShader(r),
                child: const Text('灵', style: TextStyle(fontFamily: 'serif', fontSize: 28,
                    fontStyle: FontStyle.italic, fontWeight: FontWeight.w600, color: Colors.white)),
              ),
              const SizedBox(width: 12),
              Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisAlignment: MainAxisAlignment.center, children: const [
                Text('设置', style: TextStyle(fontSize: 17, fontWeight: FontWeight.w600, letterSpacing: -0.3, color: C.text)),
                Text('AI 助手配置', style: TextStyle(fontSize: 12, color: C.text2)),
              ]),
            ]),
          ),

          Expanded(
            child: _loading
                ? const Center(child: CircularProgressIndicator(color: C.gold))
                : RefreshIndicator(
                    color: C.gold, backgroundColor: C.bg2, onRefresh: _load,
                    child: ListView(padding: const EdgeInsets.only(bottom: 40), children: [

                      // Self card
                      Container(
                        margin: const EdgeInsets.fromLTRB(16, 16, 16, 8),
                        padding: const EdgeInsets.all(16),
                        decoration: BoxDecoration(
                          color: C.bg2, borderRadius: BorderRadius.circular(20),
                          border: Border.all(color: C.borderMd),
                        ),
                        child: Row(children: [
                          Container(width: 48, height: 48, decoration: BoxDecoration(borderRadius: BorderRadius.circular(14), color: C.bg3),
                              child: const Center(child: Text('😊', style: TextStyle(fontSize: 22)))),
                          const SizedBox(width: 14),
                          const Expanded(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                            Text('我的画像', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w600, color: C.text)),
                            SizedBox(height: 2),
                            Text('慢热·真诚·看重互动质量', style: TextStyle(fontSize: 12.5, color: C.text2)),
                            Text('偏好从细节切入而非套路', style: TextStyle(fontSize: 12.5, color: C.text2)),
                          ])),
                          GestureDetector(
                            onTap: () => _toast(context, '✏️ 编辑自身画像'),
                            child: Container(width: 36, height: 36, decoration: BoxDecoration(borderRadius: BorderRadius.circular(10), color: C.bg3),
                                child: const Center(child: Text('✏️', style: TextStyle(fontSize: 16)))),
                          ),
                        ]),
                      ),

                      // OCR Watch banner
                      GestureDetector(
                        onTap: _toggleWatch,
                        child: Container(
                          margin: const EdgeInsets.fromLTRB(16, 8, 16, 0),
                          padding: const EdgeInsets.all(16),
                          decoration: BoxDecoration(
                            color: C.bg2, borderRadius: BorderRadius.circular(16),
                            border: Border.all(color: C.border),
                          ),
                          child: Row(children: [
                            Container(width: 40, height: 40, decoration: BoxDecoration(borderRadius: BorderRadius.circular(12), color: C.bg3),
                                child: const Center(child: Text('📡', style: TextStyle(fontSize: 20)))),
                            const SizedBox(width: 14),
                            Expanded(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                              const Text('OCR 自动轮询', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w600, color: C.text)),
                              Text(_watchRunning ? '运行中 · $_pkgLabel · 每${interval}秒' : '已停止',
                                  style: const TextStyle(fontSize: 12.5, color: C.text3)),
                            ])),
                            Switch(value: _watchRunning, onChanged: (_) => _toggleWatch()),
                          ]),
                        ),
                      ),

                      // Mode selector
                      _SectionLabel('工作模式'),
                      Container(
                        margin: const EdgeInsets.symmetric(horizontal: 16),
                        padding: const EdgeInsets.all(16),
                        decoration: BoxDecoration(
                          color: C.bg2, borderRadius: BorderRadius.circular(16),
                          border: Border.all(color: C.border),
                        ),
                        child: Column(children: [
                          // Toggle pills
                          Container(
                            height: 44,
                            decoration: BoxDecoration(color: C.bg3, borderRadius: BorderRadius.circular(12)),
                            child: Row(children: [
                              Expanded(child: GestureDetector(
                                onTap: () => _setMode(true),
                                child: AnimatedContainer(
                                  duration: const Duration(milliseconds: 200),
                                  margin: const EdgeInsets.all(4),
                                  decoration: BoxDecoration(
                                    gradient: _modeA ? const LinearGradient(colors: [C.gold, C.rose]) : null,
                                    borderRadius: BorderRadius.circular(9),
                                  ),
                                  child: Center(child: Text('模式A · 自动填入',
                                      style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600,
                                          color: _modeA ? C.bg : C.text3))),
                                ),
                              )),
                              Expanded(child: GestureDetector(
                                onTap: () => _setMode(false),
                                child: AnimatedContainer(
                                  duration: const Duration(milliseconds: 200),
                                  margin: const EdgeInsets.all(4),
                                  decoration: BoxDecoration(
                                    color: !_modeA ? C.bg4 : null,
                                    borderRadius: BorderRadius.circular(9),
                                  ),
                                  child: Center(child: Text('模式B · 审阅发送',
                                      style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600,
                                          color: !_modeA ? C.text : C.text3))),
                                ),
                              )),
                            ]),
                          ),
                          const SizedBox(height: 12),
                          RichText(text: TextSpan(
                            children: [
                              TextSpan(text: _modeA ? '模式A' : '模式B',
                                  style: const TextStyle(color: C.text2, fontSize: 12.5, fontWeight: FontWeight.w600)),
                              TextSpan(
                                text: _modeA
                                    ? '：检测到新消息后自动生成AI回复并填入输入框，你直接点发送即可。'
                                    : '：AI生成建议后等待你审阅，确认后再填入并发送，全程你把控节奏。',
                                style: const TextStyle(color: C.text3, fontSize: 12.5, height: 1.6),
                              ),
                            ],
                          )),
                        ]),
                      ),

                      // AI config rows
                      _SectionLabel('AI 配置'),
                      Container(
                        margin: const EdgeInsets.symmetric(horizontal: 16),
                        decoration: BoxDecoration(
                          color: C.bg2, borderRadius: BorderRadius.circular(16),
                          border: Border.all(color: C.border),
                        ),
                        child: Column(children: [
                          _SettingRow(
                            iconEmoji: '🔌', iconBg: C.gold.withOpacity(0.1),
                            title: '服务器地址', subtitle: widget.api.baseUrl,
                            trailing: const Icon(Icons.chevron_right_rounded, color: C.text3, size: 18),
                            onTap: _editServerUrl,
                          ),
                          _SettingRow(
                            iconEmoji: '👁️', iconBg: C.rose.withOpacity(0.1),
                            title: '视觉识别', subtitle: '$vm · $vp',
                            trailing: const SizedBox(),
                          ),
                          _SettingRow(
                            iconEmoji: '⏱️', iconBg: const Color(0x1A60A5FA),
                            title: '轮询间隔', subtitle: '$interval 秒',
                            trailing: const SizedBox(),
                            isLast: true,
                          ),
                        ]),
                      ),

                      // About
                      _SectionLabel('关于'),
                      Container(
                        margin: const EdgeInsets.symmetric(horizontal: 16),
                        decoration: BoxDecoration(
                          color: C.bg2, borderRadius: BorderRadius.circular(16),
                          border: Border.all(color: C.border),
                        ),
                        child: _SettingRow(
                          iconEmoji: '✦', iconBg: C.gold.withOpacity(0.1),
                          title: '版本', subtitle: 'v1.0.0',
                          trailing: const SizedBox(),
                          isLast: true,
                          onTap: () => _toast(context, '灵 v1.0.0'),
                        ),
                      ),

                      const SizedBox(height: 16),
                    ]),
                  ),
          ),
        ]),
      ),
    );
  }
}

class _SettingRow extends StatelessWidget {
  final String iconEmoji, title, subtitle;
  final Color iconBg;
  final Widget trailing;
  final VoidCallback? onTap;
  final bool isLast;
  const _SettingRow({
    required this.iconEmoji, required this.iconBg,
    required this.title, required this.subtitle, required this.trailing,
    this.onTap, this.isLast = false,
  });
  @override
  Widget build(BuildContext context) => GestureDetector(
    onTap: onTap,
    child: Container(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 13),
      decoration: isLast ? null : const BoxDecoration(
          border: Border(bottom: BorderSide(color: C.border))),
      child: Row(children: [
        Container(width: 36, height: 36, decoration: BoxDecoration(color: iconBg, borderRadius: BorderRadius.circular(10)),
            child: Center(child: Text(iconEmoji, style: const TextStyle(fontSize: 17)))),
        const SizedBox(width: 12),
        Expanded(child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(title, style: const TextStyle(fontSize: 14, color: C.text)),
          Text(subtitle, style: const TextStyle(fontSize: 12, color: C.text3)),
        ])),
        trailing,
      ]),
    ),
  );
}
