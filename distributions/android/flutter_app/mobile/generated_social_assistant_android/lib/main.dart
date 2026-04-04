import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import 'package:image_picker/image_picker.dart';
import 'api/api_client.dart';
import 'native/native_bridge.dart';

// ── Colours ───────────────────────────────────────────────────────────────────
class C {
  static const bg = Color(0xFF09090F);
  static const bg1 = Color(0xFF0E0E18);
  static const bg2 = Color(0xFF13131C);
  static const bg3 = Color(0xFF1A1A27);
  static const bg4 = Color(0xFF222233);
  static const border = Color(0x12FFFFFF);
  static const borderMd = Color(0x1FFFFFFF);
  static const gold = Color(0xFFE8A050);
  static const goldDim = Color(0xFFC4843A);
  static const rose = Color(0xFFD06585);
  static const text = Color(0xFFEDE9F7);
  static const text2 = Color(0xFFA09DB8);
  static const text3 = Color(0xFF5E5C74);
  static const ok = Color(0xFF4CAF82);
  static const err = Color(0xFFCF6679);
}

// ── Theme ─────────────────────────────────────────────────────────────────────
ThemeData buildTheme() {
  return ThemeData.dark().copyWith(
    scaffoldBackgroundColor: C.bg,
    colorScheme: const ColorScheme.dark(
      surface: C.bg1,
      primary: C.gold,
      secondary: C.rose,
      onPrimary: C.bg,
      onSurface: C.text,
      error: C.err,
    ),
    appBarTheme: const AppBarTheme(
      backgroundColor: C.bg1,
      surfaceTintColor: Colors.transparent,
      elevation: 0,
      centerTitle: false,
      titleTextStyle:
          TextStyle(color: C.text, fontSize: 18, fontWeight: FontWeight.w700),
      iconTheme: IconThemeData(color: C.text2),
    ),
    cardTheme: CardThemeData(
      color: C.bg2,
      elevation: 0,
      margin: EdgeInsets.zero,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(16),
        side: const BorderSide(color: C.border),
      ),
    ),
    dividerColor: C.border,
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: C.bg3,
      border: OutlineInputBorder(
          borderRadius: BorderRadius.circular(12),
          borderSide: const BorderSide(color: C.border)),
      enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(12),
          borderSide: const BorderSide(color: C.border)),
      focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(12),
          borderSide: const BorderSide(color: C.gold, width: 1.5)),
      labelStyle: const TextStyle(color: C.text2, fontSize: 13),
      hintStyle: const TextStyle(color: C.text3, fontSize: 13),
      contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 13),
    ),
    switchTheme: SwitchThemeData(
      thumbColor: WidgetStateProperty.resolveWith(
          (s) => s.contains(WidgetState.selected) ? C.bg : C.text3),
      trackColor: WidgetStateProperty.resolveWith(
          (s) => s.contains(WidgetState.selected) ? C.gold : C.bg4),
    ),
    snackBarTheme: SnackBarThemeData(
      backgroundColor: C.bg3,
      contentTextStyle: const TextStyle(color: C.text),
      behavior: SnackBarBehavior.floating,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
    ),
  );
}

// ── Entry ─────────────────────────────────────────────────────────────────────
void main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await AppNotificationCenter.instance.init();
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

class _ShellState extends State<Shell> with WidgetsBindingObserver {
  int _idx = 0;
  int _pendingCount = 0;
  final _api = ApiClient();
  bool _selfOnboardingChecked = false;
  Timer? _approvalNotifyTimer;
  int _lastSeenPendingTurnId = 0;
  bool _notifyBaselineReady = false;
  bool _useForegroundApprovalPolling = true;

  void _updateBadge(int count) {
    if (mounted) setState(() => _pendingCount = count);
  }

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    AppNotificationCenter.instance.jumpTarget
        .addListener(_handleNotificationJump);
    _bootstrapNotificationBridge();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      _checkSelfOnboarding();
    });
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _approvalNotifyTimer?.cancel();
    AppNotificationCenter.instance.jumpTarget
        .removeListener(_handleNotificationJump);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      _consumeNativePendingJump();
    }
  }

  void _handleNotificationJump() {
    final target = AppNotificationCenter.instance.jumpTarget.value;
    if (target == null || !mounted) return;
    setState(() => _idx = 0);
  }

  void _startApprovalNotificationPolling() {
    if (!_useForegroundApprovalPolling) return;
    _approvalNotifyTimer?.cancel();
    _pollAndNotifyModeBDrafts();
    _approvalNotifyTimer = Timer.periodic(const Duration(seconds: 12), (_) {
      _pollAndNotifyModeBDrafts();
    });
  }

  Future<void> _bootstrapNotificationBridge() async {
    await _syncNativeSettingsFromBackend();
    try {
      final enabled = await NativeBridge.isNotificationAccessEnabled();
      _useForegroundApprovalPolling = !enabled;
    } catch (_) {
      _useForegroundApprovalPolling = true;
    }
    if (!mounted) return;
    if (_useForegroundApprovalPolling) {
      _startApprovalNotificationPolling();
    } else {
      _approvalNotifyTimer?.cancel();
    }
    await _consumeNativePendingJump();
  }

  Future<void> _consumeNativePendingJump() async {
    try {
      final map = await NativeBridge.consumePendingApprovalJumpTarget();
      final target = ApprovalJumpTarget.fromMap(map);
      if (target != null) {
        AppNotificationCenter.instance.jumpTarget.value = target;
      }
    } catch (_) {
      // no-op
    }
  }

  Future<void> _syncNativeSettingsFromBackend() async {
    try {
      final settings = await _api.getSettings();
      final watchRaw =
          (settings['watch_packages'] as List?) ?? const <dynamic>[];
      final watchPackages =
          watchRaw.map((e) => '$e'.trim()).where((e) => e.isNotEmpty).toList();
      final rawInterval = settings['poll_interval_seconds'];
      final interval = rawInterval is num
          ? rawInterval.toInt()
          : int.tryParse('${rawInterval ?? ''}') ?? 60;
      final mode = (settings['approval_mode'] ?? 'B').toString().trim();
      await NativeBridge.syncSettings(
        backendBaseUrl: _api.baseUrl,
        watchPackages: watchPackages,
        pollIntervalSeconds: interval.clamp(1, 3600).toInt(),
        approvalMode: mode,
      );
    } catch (_) {
      // best-effort sync
    }
  }

  Future<void> _pollAndNotifyModeBDrafts() async {
    if (!_useForegroundApprovalPolling) return;
    try {
      final settings = await _api.getSettings();
      final modeRaw = (settings['approval_mode'] ?? 'A').toString().trim();
      final isModeB =
          modeRaw.toUpperCase() == 'B' || modeRaw.toLowerCase() == 'mode_b';
      if (!isModeB) {
        _notifyBaselineReady = false;
        _lastSeenPendingTurnId = 0;
        return;
      }
      final data = await _api.listApprovals(limit: 200, cleanupStale: false);
      final itemsRaw = (data['items'] as List?) ?? const <dynamic>[];
      final items = itemsRaw
          .whereType<Map>()
          .map((e) => e.cast<String, dynamic>())
          .toList();
      if (items.isEmpty) {
        _notifyBaselineReady = true;
        _lastSeenPendingTurnId = 0;
        return;
      }
      int latestTurnId = 0;
      Map<String, dynamic>? latestItem;
      for (final item in items) {
        final tid = item['turn_id'] is int
            ? (item['turn_id'] as int)
            : int.tryParse('${item['turn_id']}');
        if (tid == null || tid <= 0) continue;
        if (tid > latestTurnId) {
          latestTurnId = tid;
          latestItem = item;
        }
      }
      if (latestTurnId <= 0 || latestItem == null) return;
      if (!_notifyBaselineReady) {
        _notifyBaselineReady = true;
        _lastSeenPendingTurnId = latestTurnId;
        return;
      }
      if (latestTurnId <= _lastSeenPendingTurnId) return;
      _lastSeenPendingTurnId = latestTurnId;
      final profileId = (latestItem['profile_id'] ?? '').toString().trim();
      if (profileId.isEmpty) return;
      final incoming = (latestItem['incoming_text'] ?? '').toString().trim();
      final line = incoming
          .replaceAll('\n', ' ')
          .replaceFirst(
              RegExp(r'^\[(对方|other)\]\s*[::：]\s*', caseSensitive: false), '')
          .trim();
      final preview = line.isEmpty
          ? '你有新的待审批草稿，点击查看'
          : (line.length > 32 ? '${line.substring(0, 32)}…' : line);
      await AppNotificationCenter.instance.showPendingApprovalNotification(
        target: ApprovalJumpTarget(profileId: profileId, turnId: latestTurnId),
        body: '$profileId：$preview',
      );
    } catch (_) {
      // best-effort polling
    }
  }

  Future<void> _checkSelfOnboarding() async {
    if (_selfOnboardingChecked || !mounted) return;
    _selfOnboardingChecked = true;
    try {
      final data = await _api.getSelfProfile();
      final hasProfile = data['has_profile'] == true;
      if (hasProfile || !mounted) return;
      final action = await showDialog<String>(
        context: context,
        builder: (ctx) => AlertDialog(
          backgroundColor: C.bg2,
          title: const Text('先完成“我的画像”建档'),
          content: const Text(
            '首次使用建议先建档（文字或图片都可以），AI 才能给出更贴合你的回复策略。\n\n你也可以稍后再来。',
            style: TextStyle(color: C.text2),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx, 'later'),
              child: const Text('稍后再来', style: TextStyle(color: C.text2)),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(ctx, 'now'),
              child: const Text('去建档'),
            ),
          ],
        ),
      );
      if (!mounted) return;
      if (action == 'now') {
        setState(() => _idx = 2);
        _toast(context, '请在“我的画像”卡片点击 ✏️ 开始建档');
      } else {
        _toast(context, '提示：完成建档后可获得最佳回复效果');
      }
    } catch (_) {
      // ignore onboarding fetch failures
    }
  }

  @override
  Widget build(BuildContext context) {
    final screens = [
      ApprovalWorkbenchScreen(
        api: _api,
        onBadgeUpdate: _updateBadge,
        jumpListenable: AppNotificationCenter.instance.jumpTarget,
      ),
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
  const _BottomNav(
      {required this.index, required this.badge, required this.onTap});

  @override
  Widget build(BuildContext context) {
    final items = [
      (Icons.chat_bubble_outline_rounded, Icons.chat_bubble_rounded, '对话'),
      (Icons.people_outline_rounded, Icons.people_rounded, '档案'),
      (Icons.settings_outlined, Icons.settings_rounded, '设置'),
    ];
    return Container(
      decoration: const BoxDecoration(
        color: C.bg1,
        border: Border(top: BorderSide(color: C.border)),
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
                          top: 0,
                          left:
                              (MediaQuery.of(context).size.width / 3 - 28) / 2,
                          child: Container(
                            width: 28,
                            height: 2.5,
                            decoration: BoxDecoration(
                              gradient: const LinearGradient(
                                  colors: [C.gold, C.rose]),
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
                                key: ValueKey(sel),
                                color: sel ? C.gold : C.text3,
                                size: 23),
                          ),
                          const SizedBox(height: 4),
                          Text(item.$3,
                              style: TextStyle(
                                fontSize: 10.5,
                                color: sel ? C.gold : C.text3,
                                fontWeight:
                                    sel ? FontWeight.w600 : FontWeight.w400,
                                letterSpacing: 0.2,
                              )),
                        ],
                      ),
                      // Badge on 对话 tab
                      if (i == 0 && badge > 0)
                        Positioned(
                          top: 8,
                          right:
                              (MediaQuery.of(context).size.width / 3) / 2 - 18,
                          child: Container(
                            padding: const EdgeInsets.symmetric(horizontal: 4),
                            constraints: const BoxConstraints(
                                minWidth: 17, minHeight: 17),
                            decoration: BoxDecoration(
                              color: C.rose,
                              borderRadius: BorderRadius.circular(9),
                              border: Border.all(color: C.bg1, width: 2),
                            ),
                            child: Text('$badge',
                                textAlign: TextAlign.center,
                                style: const TextStyle(
                                    fontSize: 10,
                                    fontWeight: FontWeight.w700,
                                    color: Colors.white)),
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
  } catch (_) {
    return '';
  }
}

void _toast(BuildContext ctx, String msg) =>
    ScaffoldMessenger.of(ctx).showSnackBar(SnackBar(content: Text(msg)));

class ApprovalJumpTarget {
  final String profileId;
  final int? turnId;
  const ApprovalJumpTarget({required this.profileId, this.turnId});

  Map<String, dynamic> toJson() => {
        'profile_id': profileId,
        if (turnId != null) 'turn_id': turnId,
      };

  static ApprovalJumpTarget? fromPayload(String? payload) {
    final raw = (payload ?? '').trim();
    if (raw.isEmpty) return null;
    try {
      final obj = jsonDecode(raw);
      if (obj is! Map) return null;
      return fromMap(obj.cast<String, dynamic>());
    } catch (_) {
      return null;
    }
  }

  static ApprovalJumpTarget? fromMap(Map<String, dynamic>? map) {
    if (map == null) return null;
    final pid = (map['profile_id'] ?? '').toString().trim();
    if (pid.isEmpty) return null;
    final tid = map['turn_id'] is int
        ? (map['turn_id'] as int)
        : int.tryParse('${map['turn_id']}');
    return ApprovalJumpTarget(profileId: pid, turnId: tid);
  }
}

class AppNotificationCenter {
  AppNotificationCenter._();
  static final AppNotificationCenter instance = AppNotificationCenter._();

  final FlutterLocalNotificationsPlugin _plugin =
      FlutterLocalNotificationsPlugin();
  final ValueNotifier<ApprovalJumpTarget?> jumpTarget =
      ValueNotifier<ApprovalJumpTarget?>(null);
  bool _initialized = false;

  static const String _channelId = 'approval_drafts_channel';
  static const String _channelName = '待审批提醒';
  static const String _channelDesc = '模式B生成新待审批草稿时提醒';

  Future<void> init() async {
    if (_initialized) return;
    const initSettings = InitializationSettings(
      android: AndroidInitializationSettings('@mipmap/ic_launcher'),
    );
    await _plugin.initialize(
      initSettings,
      onDidReceiveNotificationResponse: (response) {
        final target = ApprovalJumpTarget.fromPayload(response.payload);
        if (target != null) {
          jumpTarget.value = target;
        }
      },
    );
    final android = _plugin.resolvePlatformSpecificImplementation<
        AndroidFlutterLocalNotificationsPlugin>();
    await android?.createNotificationChannel(const AndroidNotificationChannel(
      _channelId,
      _channelName,
      description: _channelDesc,
      importance: Importance.high,
    ));
    await android?.requestNotificationsPermission();
    final launch = await _plugin.getNotificationAppLaunchDetails();
    final payload = launch?.notificationResponse?.payload;
    if (launch?.didNotificationLaunchApp == true) {
      final target = ApprovalJumpTarget.fromPayload(payload);
      if (target != null) {
        jumpTarget.value = target;
      }
    }
    _initialized = true;
  }

  Future<void> showPendingApprovalNotification({
    required ApprovalJumpTarget target,
    required String body,
  }) async {
    if (!_initialized) return;
    const details = NotificationDetails(
      android: AndroidNotificationDetails(
        _channelId,
        _channelName,
        channelDescription: _channelDesc,
        importance: Importance.high,
        priority: Priority.high,
      ),
    );
    final id = target.turnId ?? DateTime.now().millisecondsSinceEpoch ~/ 1000;
    await _plugin.show(
      id,
      '新待审批回复',
      body,
      details,
      payload: jsonEncode(target.toJson()),
    );
  }
}

// ── Screen: Approval Workbench (Profile-scoped) ─────────────────────────────
class ApprovalWorkbenchScreen extends StatefulWidget {
  final ApiClient api;
  final ValueChanged<int> onBadgeUpdate;
  final ValueListenable<ApprovalJumpTarget?>? jumpListenable;
  const ApprovalWorkbenchScreen({
    super.key,
    required this.api,
    required this.onBadgeUpdate,
    this.jumpListenable,
  });

  @override
  State<ApprovalWorkbenchScreen> createState() =>
      _ApprovalWorkbenchScreenState();
}

class _ApprovalWorkbenchScreenState extends State<ApprovalWorkbenchScreen>
    with AutomaticKeepAliveClientMixin, WidgetsBindingObserver {
  @override
  bool get wantKeepAlive => true;

  final TextEditingController _draftController = TextEditingController();
  final TextEditingController _intentController = TextEditingController();
  List<Map<String, dynamic>> _profiles = <Map<String, dynamic>>[];
  String? _selectedProfileId;
  Map<String, dynamic>? _draft;
  List<Map<String, String>> _suggestionItems = <Map<String, String>>[];
  String _coachComment = '';
  String _pendingIncoming = '';
  List<Map<String, String>> _contextTurns = <Map<String, String>>[];
  List<Map<String, dynamic>> _approvedTurns = <Map<String, dynamic>>[];
  int _pendingCount = 0;
  int _cleanedCount = 0;
  String _status = '点击刷新获取待审批草稿';
  bool _loading = false;
  bool _suggestionLoading = false;
  bool _ocrRunning = false;
  bool _ocrSwitching = false;
  Timer? _ocrStatusTimer;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    widget.jumpListenable?.addListener(_handleExternalJump);
    _startOcrStatusPolling();
    _initLoad();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      _handleExternalJump();
    });
  }

  @override
  void dispose() {
    _ocrStatusTimer?.cancel();
    widget.jumpListenable?.removeListener(_handleExternalJump);
    WidgetsBinding.instance.removeObserver(this);
    _draftController.dispose();
    _intentController.dispose();
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed && mounted) {
      _refreshOcrStatus(silent: true);
      _loadDraft();
    }
  }

  void _startOcrStatusPolling() {
    _refreshOcrStatus(silent: true);
    _ocrStatusTimer?.cancel();
    _ocrStatusTimer = Timer.periodic(const Duration(seconds: 5), (_) {
      _refreshOcrStatus(silent: true);
    });
  }

  Future<void> _handleExternalJump() async {
    final target = widget.jumpListenable?.value;
    if (target == null || !mounted) return;
    if (widget.jumpListenable is ValueNotifier<ApprovalJumpTarget?>) {
      (widget.jumpListenable as ValueNotifier<ApprovalJumpTarget?>).value =
          null;
    }
    final pid = target.profileId.trim();
    if (pid.isEmpty) return;
    if (_selectedProfileId != pid) {
      setState(() => _selectedProfileId = pid);
    }
    await _loadDraft();
  }

  Future<void> _refreshOcrStatus({bool silent = false}) async {
    try {
      final ws = await widget.api.watchStatus();
      final running = ws['running'] == true;
      if (!mounted) return;
      if (_ocrRunning != running) {
        setState(() => _ocrRunning = running);
      }
    } catch (_) {
      if (!mounted) return;
      if (_ocrRunning) setState(() => _ocrRunning = false);
      if (!silent) _toast(context, '获取 OCR 状态失败');
    }
  }

  Future<void> _toggleOcrWorkflow() async {
    if (_ocrSwitching) return;
    setState(() => _ocrSwitching = true);
    try {
      if (_ocrRunning) {
        await widget.api.watchStop();
      } else {
        final selectedPid = (_selectedProfileId ?? '').trim();
        await widget.api.watchStart(
          profileId: selectedPid.isEmpty ? null : selectedPid,
        );
      }
      if (!mounted) return;
      _toast(context, _ocrRunning ? 'OCR识别已停止' : 'OCR识别已启动');
    } catch (e) {
      if (mounted) _toast(context, '切换 OCR 状态失败: $e');
    } finally {
      if (mounted) setState(() => _ocrSwitching = false);
      await _refreshOcrStatus(silent: true);
    }
  }

  Future<void> _initLoad() async {
    await _loadProfiles();
    await _loadDraft();
  }

  Future<void> _loadProfiles() async {
    // 审批页仅使用“档案页已有”的用户名（profile_dossiers），不混入仅OCR识别到的联系人。
    final dossiers = await widget.api.getDossiers();
    final fromDossier = dossiers
        .map((d) => {
              'profile_id': (d['profile_id'] ?? '').toString().trim(),
              'display_name': ((d['display_name'] ?? d['profile_id']) ?? '')
                  .toString()
                  .trim(),
            })
        .where((d) => (d['profile_id'] ?? '').toString().isNotEmpty)
        .toList();
    _profiles = fromDossier;
    final selected = (_selectedProfileId ?? '').trim();
    if (_profiles.isEmpty) {
      _selectedProfileId = null;
      return;
    }
    if (selected.isEmpty ||
        !_profiles.any((p) => (p['profile_id'] ?? '').toString() == selected)) {
      _selectedProfileId = (_profiles.first['profile_id'] ?? '').toString();
    }
  }

  Map<String, String> _splitChatSides(String text) {
    final lines = text
        .split('\n')
        .map((e) => e.trim())
        .where((e) => e.isNotEmpty)
        .toList();
    String otherText = '';
    String selfText = '';
    for (final line in lines) {
      final mOther = RegExp(
        r'^\[(对方|other)\]\s*[::：]\s*(.+)$',
        caseSensitive: false,
      ).firstMatch(line);
      if (mOther != null) otherText = (mOther.group(2) ?? '').trim();
      final mSelf = RegExp(
        r'^\[(我|self)\]\s*[::：]\s*(.+)$',
        caseSensitive: false,
      ).firstMatch(line);
      if (mSelf != null) selfText = (mSelf.group(2) ?? '').trim();
    }
    if (otherText.isEmpty) {
      otherText = text
          .replaceFirst(
            RegExp(r'^\[(对方|other|我|self)\]\s*[::：]\s*', caseSensitive: false),
            '',
          )
          .trim();
    }
    return {'other': otherText, 'self': selfText};
  }

  List<Map<String, String>> _parseSuggestionItems(Map<String, dynamic> data) {
    final items = <Map<String, String>>[];
    final rawItems = data['suggestion_items'];
    if (rawItems is List) {
      for (final row in rawItems) {
        if (row is! Map) continue;
        final reply = (row['reply'] ?? row['draft'] ?? '').toString().trim();
        if (reply.isEmpty) continue;
        final reason = (row['reason'] ?? '').toString().trim();
        items.add({
          'reply': reply,
          'reason': reason.isEmpty ? '该版本更贴合当前语境。' : reason,
        });
        if (items.length >= 3) break;
      }
    }
    if (items.isEmpty) {
      final fallback = (data['drafts'] as List? ?? [])
          .map((e) => e.toString().trim())
          .where((e) => e.isNotEmpty)
          .take(3);
      for (final draft in fallback) {
        items.add({'reply': draft, 'reason': '该版本更贴合当前语境。'});
      }
    }
    return items;
  }

  Future<void> _loadPendingContext({
    required String profileId,
    required int turnId,
    required String incomingText,
  }) async {
    try {
      final detail = await widget.api.getProfileDetail(profileId, limit: 40);
      final turnsRaw = (detail['recent_turns'] as List?) ?? const <dynamic>[];
      final turns = turnsRaw
          .whereType<Map>()
          .map((e) => e.cast<String, dynamic>())
          .toList();

      String pendingIncoming = incomingText.trim();
      final current = turns.where((t) {
        final id = t['turn_id'];
        final tid = id is int ? id : int.tryParse('$id');
        return tid == turnId;
      }).toList();
      if (current.isNotEmpty) {
        pendingIncoming =
            (current.first['incoming_text'] ?? '').toString().trim();
      }

      final historyTurns = <Map<String, String>>[];
      final approvedTurns = <Map<String, dynamic>>[];
      for (final t in turns) {
        final status = (t['approval_status'] ?? '').toString().trim();
        if (status == 'approved') {
          approvedTurns.add(t);
        }
        final id = t['turn_id'];
        final tid = id is int ? id : int.tryParse('$id');
        if (tid == turnId) continue;
        final incoming = (t['incoming_text'] ?? '').toString().trim();
        final split = _splitChatSides(incoming);
        final suggested = (t['suggested_reply'] ?? '').toString().trim();
        final approved = (t['approved_reply'] ?? '').toString().trim();
        final selfFinal = approved.isNotEmpty
            ? approved
            : (split['self'] ?? '').trim().isNotEmpty
                ? (split['self'] ?? '').trim()
                : suggested;
        historyTurns.add({
          'other': (split['other'] ?? '').trim(),
          'self': selfFinal,
        });
        if (historyTurns.length >= 3) break;
      }

      if (!mounted) return;
      setState(() {
        _pendingIncoming =
            (_splitChatSides(pendingIncoming)['other'] ?? '').trim();
        if (_pendingIncoming.isEmpty) _pendingIncoming = pendingIncoming;
        _contextTurns = historyTurns;
        _approvedTurns = approvedTurns;
      });
    } catch (_) {
      if (!mounted) return;
      setState(() {
        _pendingIncoming =
            (_splitChatSides(incomingText)['other'] ?? '').trim();
        if (_pendingIncoming.isEmpty) _pendingIncoming = incomingText;
        _contextTurns = <Map<String, String>>[];
        _approvedTurns = <Map<String, dynamic>>[];
      });
    }
  }

  Future<void> _loadSuggestions({String? topic}) async {
    final d = _draft;
    if (d == null) return;
    final profileId = (d['profile_id'] ?? '').toString().trim();
    final turnId = d['turn_id'] is int
        ? (d['turn_id'] as int)
        : int.tryParse('${d['turn_id']}');
    if (profileId.isEmpty || turnId == null || turnId <= 0) return;
    setState(() => _suggestionLoading = true);
    try {
      final data = await widget.api.coachReview(
        profileId: profileId,
        turnId: turnId,
        userTopic: (topic ?? '').trim().isEmpty ? null : topic!.trim(),
      );
      final items = _parseSuggestionItems(data);
      if (!mounted) return;
      setState(() {
        _coachComment = (data['coach_comment'] ?? data['review_text'] ?? '')
            .toString()
            .trim();
        _suggestionItems = items;
      });
    } catch (_) {
      final fallbackReply = (d['suggested_reply'] ?? '').toString().trim();
      if (!mounted) return;
      setState(() {
        _coachComment = '建议生成失败，先用当前草稿，可继续重试。';
        _suggestionItems = fallbackReply.isEmpty
            ? <Map<String, String>>[]
            : <Map<String, String>>[
                {'reply': fallbackReply, 'reason': '当前草稿（保底）'},
              ];
      });
    } finally {
      if (mounted) setState(() => _suggestionLoading = false);
    }
  }

  Future<void> _loadDraft() async {
    if (!mounted) return;
    setState(() {
      _loading = true;
      _status = '加载中...';
    });
    try {
      if (_profiles.isEmpty) await _loadProfiles();

      // Badge should reflect global pending count.
      try {
        final all =
            await widget.api.listApprovals(limit: 200, cleanupStale: true);
        widget.onBadgeUpdate((all['pending_count'] as num?)?.toInt() ?? 0);
      } catch (_) {}

      final pid = (_selectedProfileId ?? '').trim();
      if (pid.isEmpty) {
        if (!mounted) return;
        setState(() {
          _draft = null;
          _draftController.text = '';
          _pendingIncoming = '';
          _contextTurns = <Map<String, String>>[];
          _coachComment = '';
          _suggestionItems = <Map<String, String>>[];
          _approvedTurns = <Map<String, dynamic>>[];
          _status = '暂无档案，请先在档案页新建';
          _pendingCount = 0;
        });
        return;
      }

      final data = await widget.api.listApprovals(
        profileId: pid,
        limit: 20,
        cleanupStale: true,
      );
      final itemsRaw = (data['items'] as List?) ?? const <dynamic>[];
      final items = itemsRaw
          .whereType<Map>()
          .map((e) => e.cast<String, dynamic>())
          .toList();
      _pendingCount = (data['pending_count'] as num?)?.toInt() ?? items.length;
      _cleanedCount = (data['cleaned_count'] as num?)?.toInt() ?? 0;

      if (items.isNotEmpty) {
        final latest = items.first;
        _draft = latest;
        _draftController.text = (latest['suggested_reply'] ?? '').toString();
        _pendingIncoming = (latest['incoming_text'] ?? '').toString();
        _contextTurns = <Map<String, String>>[];
        _coachComment = '';
        _suggestionItems = _parseSuggestionItems(latest);
        _intentController.text = '';
        _status = 'profile=$pid 待审批 $_pendingCount 条'
            '${_cleanedCount > 0 ? '（已清理重复 $_cleanedCount 条）' : ''}';
        final turnId = latest['turn_id'] is int
            ? (latest['turn_id'] as int)
            : int.tryParse('${latest['turn_id']}');
        if (turnId != null) {
          await _loadPendingContext(
            profileId: pid,
            turnId: turnId,
            incomingText: (latest['incoming_text'] ?? '').toString(),
          );
        }
        await _loadSuggestions();
      } else {
        _draft = null;
        _draftController.text = '';
        _pendingIncoming = '';
        _contextTurns = <Map<String, String>>[];
        _coachComment = '';
        _suggestionItems = <Map<String, String>>[];
        _status = 'profile=$pid 当前没有待审批草稿';
        await _loadPendingContext(profileId: pid, turnId: -1, incomingText: '');
      }
    } catch (e) {
      _status = '加载失败: $e';
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _approveAndCopy() async {
    final d = _draft;
    if (d == null) return;
    final turnId = d['turn_id'] is int
        ? (d['turn_id'] as int)
        : int.tryParse('${d['turn_id']}');
    final profileId =
        (d['profile_id'] ?? _selectedProfileId ?? '').toString().trim();
    if (turnId == null || profileId.isEmpty) {
      _toast(context, '草稿信息不完整，无法提交');
      return;
    }
    final text = _draftController.text.trim();
    if (text.isEmpty) {
      _toast(context, '回复不能为空');
      return;
    }
    setState(() => _loading = true);
    try {
      await widget.api.approveTurn(
        turnId: turnId,
        profileId: profileId,
        finalReply: text,
        aiDraft: (d['suggested_reply'] ?? '').toString(),
      );
      await Clipboard.setData(ClipboardData(text: text));
      if (mounted) _toast(context, '已批准并复制到剪贴板');
      await _loadDraft();
    } catch (e) {
      if (mounted) _toast(context, '批准失败: $e');
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _rejectOnly() async {
    final d = _draft;
    if (d == null) return;
    final turnId = d['turn_id'] is int
        ? (d['turn_id'] as int)
        : int.tryParse('${d['turn_id']}');
    final profileId =
        (d['profile_id'] ?? _selectedProfileId ?? '').toString().trim();
    if (turnId == null || profileId.isEmpty) return;
    setState(() => _loading = true);
    try {
      await widget.api.rejectTurn(turnId: turnId, profileId: profileId);
      if (mounted) _toast(context, '已拒绝该建议');
      await _loadDraft();
    } catch (e) {
      if (mounted) _toast(context, '拒绝失败: $e');
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _rejectAndRegenerate({String? userTopic}) async {
    final d = _draft;
    if (d == null) return;
    final turnId = d['turn_id'] is int
        ? (d['turn_id'] as int)
        : int.tryParse('${d['turn_id']}');
    final profileId =
        (d['profile_id'] ?? _selectedProfileId ?? '').toString().trim();
    if (turnId == null || profileId.isEmpty) return;
    final topic = (userTopic ?? '').trim();
    setState(() => _loading = true);
    try {
      if (topic.isNotEmpty) {
        await widget.api
            .submitFeedback(turnId: turnId, note: 'regen_intent:$topic');
      }
      await widget.api
          .rejectAndRegenerate(turnId: turnId, profileId: profileId);
      if (mounted) _toast(context, '已拒绝并重新生成');
      await _loadDraft();
      if (topic.isNotEmpty) await _loadSuggestions(topic: topic);
    } catch (e) {
      if (mounted) _toast(context, '重生成失败: $e');
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Widget _buildPendingCard(Map<String, dynamic> d) {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: C.bg2,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: C.border),
      ),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(
          'turn_id: ${d['turn_id']} · profile: ${d['profile_id']}',
          style: const TextStyle(color: C.text2, fontWeight: FontWeight.w600),
        ),
        const SizedBox(height: 6),
        Text('strategy: ${(d['strategy_tag'] ?? '').toString()}',
            style: const TextStyle(color: C.text3, fontSize: 12)),
        const SizedBox(height: 12),
        _buildContextBox(),
        const SizedBox(height: 10),
        _buildSuggestionBox(),
        const SizedBox(height: 10),
        TextField(
          controller: _draftController,
          minLines: 2,
          maxLines: 5,
          style: const TextStyle(color: C.text),
          decoration: const InputDecoration(
            labelText: '可编辑后再批准',
          ),
        ),
        const SizedBox(height: 10),
        Wrap(
          spacing: 8,
          runSpacing: 8,
          children: [
            FilledButton(
              onPressed: _loading ? null : _approveAndCopy,
              child: const Text('批准并复制'),
            ),
            OutlinedButton(
              onPressed: _loading ? null : _rejectOnly,
              child: const Text('拒绝'),
            ),
            OutlinedButton(
              onPressed: _loading ? null : _rejectAndRegenerate,
              child: const Text('重新生成'),
            ),
          ],
        ),
      ]),
    );
  }

  Widget _buildContextBox() {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(10),
      decoration: BoxDecoration(
        color: C.bg3,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: C.border),
      ),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        const Text('待回复上下文',
            style: TextStyle(color: C.text, fontWeight: FontWeight.w700)),
        const SizedBox(height: 6),
        Text(
          '待回复信息：${_pendingIncoming.isEmpty ? '（未识别到）' : _pendingIncoming}',
          style: const TextStyle(color: C.text2, fontSize: 13),
        ),
        const SizedBox(height: 8),
        if (_contextTurns.isEmpty)
          const Text('上文：暂无', style: TextStyle(color: C.text3, fontSize: 12))
        else
          ..._contextTurns.asMap().entries.map((entry) {
            final idx = entry.key + 1;
            final row = entry.value;
            final other = (row['other'] ?? '').trim();
            final self = (row['self'] ?? '').trim();
            return Padding(
              padding: const EdgeInsets.only(bottom: 4),
              child: Text(
                '上文$idx  A:${other.isEmpty ? '（空）' : other}  B:${self.isEmpty ? '（空）' : self}',
                style: const TextStyle(color: C.text2, fontSize: 12),
              ),
            );
          }),
      ]),
    );
  }

  Widget _buildSuggestionBox() {
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(10),
      decoration: BoxDecoration(
        color: C.bg3,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: C.border),
      ),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        const Text('AI建议（3条）',
            style: TextStyle(color: C.text, fontWeight: FontWeight.w700)),
        if (_coachComment.isNotEmpty) ...[
          const SizedBox(height: 6),
          Text(_coachComment,
              style: const TextStyle(color: C.text2, fontSize: 12)),
        ],
        const SizedBox(height: 8),
        if (_suggestionLoading)
          const Text('正在生成建议...', style: TextStyle(color: C.text3))
        else if (_suggestionItems.isEmpty)
          const Text('暂无建议', style: TextStyle(color: C.text3))
        else
          ..._suggestionItems.asMap().entries.map((entry) {
            final idx = entry.key + 1;
            final row = entry.value;
            final reply = (row['reply'] ?? '').trim();
            final reason = (row['reason'] ?? '').trim();
            return Container(
              margin: const EdgeInsets.only(bottom: 8),
              padding: const EdgeInsets.all(8),
              decoration: BoxDecoration(
                color: C.bg2,
                borderRadius: BorderRadius.circular(10),
                border: Border.all(color: C.border),
              ),
              child:
                  Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Expanded(
                  child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text('$idx. $reply',
                            style:
                                const TextStyle(color: C.text, fontSize: 14)),
                        const SizedBox(height: 4),
                        Text(
                          '理由：${reason.isEmpty ? '更贴合当前语境。' : reason}',
                          style: const TextStyle(color: C.text3, fontSize: 12),
                        ),
                      ]),
                ),
                const SizedBox(width: 8),
                OutlinedButton(
                  onPressed: _loading
                      ? null
                      : () {
                          _draftController.text = reply;
                        },
                  child: const Text('使用'),
                ),
              ]),
            );
          }),
        const SizedBox(height: 8),
        TextField(
          controller: _intentController,
          style: const TextStyle(color: C.text),
          decoration: const InputDecoration(
            labelText: '告诉AI你的意图（例如：轻松一点、推进邀约）',
          ),
        ),
        const SizedBox(height: 8),
        OutlinedButton(
          onPressed: (_loading || _suggestionLoading)
              ? null
              : () async {
                  final topic = _intentController.text.trim();
                  if (topic.isEmpty) {
                    _toast(context, '请先输入你的意图');
                    return;
                  }
                  await _rejectAndRegenerate(userTopic: topic);
                },
          child: const Text('按意图重生成3条'),
        ),
      ]),
    );
  }

  Widget _buildApprovedFold() {
    if (_approvedTurns.isEmpty) return const SizedBox.shrink();
    return Container(
      width: double.infinity,
      decoration: BoxDecoration(
        color: C.bg2,
        borderRadius: BorderRadius.circular(16),
        border: Border.all(color: C.border),
      ),
      child: ExpansionTile(
        iconColor: C.text2,
        collapsedIconColor: C.text2,
        title: Text('已回复 ${_approvedTurns.length} 条（折叠）',
            style: const TextStyle(
                color: C.text2, fontSize: 13, fontWeight: FontWeight.w600)),
        children: _approvedTurns.take(10).map((t) {
          final incoming = (t['incoming_text'] ?? '').toString().trim();
          final approved = (t['approved_reply'] ?? '').toString().trim();
          return Padding(
            padding: const EdgeInsets.fromLTRB(12, 0, 12, 10),
            child: Container(
              width: double.infinity,
              padding: const EdgeInsets.all(8),
              decoration: BoxDecoration(
                color: C.bg3,
                borderRadius: BorderRadius.circular(10),
                border: Border.all(color: C.border),
              ),
              child: Text(
                'A: ${incoming.isEmpty ? '（空）' : incoming}\nB: ${approved.isEmpty ? '（空）' : approved}',
                style:
                    const TextStyle(color: C.text2, fontSize: 12, height: 1.5),
              ),
            ),
          );
        }).toList(),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    super.build(context);
    final d = _draft;
    return Scaffold(
      body: SafeArea(
        child: RefreshIndicator(
          color: C.gold,
          backgroundColor: C.bg2,
          onRefresh: _loadDraft,
          child: ListView(
            padding: const EdgeInsets.all(16),
            children: [
              Row(children: [
                FilledButton.icon(
                  onPressed: _loading ? null : _loadDraft,
                  icon: const Icon(Icons.refresh_rounded),
                  label: const Text('刷新草稿'),
                ),
                const SizedBox(width: 10),
                GestureDetector(
                  onTap: _ocrSwitching ? null : _toggleOcrWorkflow,
                  child: Container(
                    padding:
                        const EdgeInsets.symmetric(horizontal: 10, vertical: 7),
                    decoration: BoxDecoration(
                      color: _ocrRunning ? C.ok.withOpacity(0.14) : C.bg2,
                      borderRadius: BorderRadius.circular(14),
                      border: Border.all(
                        color: _ocrRunning ? C.ok.withOpacity(0.35) : C.border,
                      ),
                    ),
                    child: Row(mainAxisSize: MainAxisSize.min, children: [
                      if (_ocrRunning)
                        const _PulseDot(color: C.ok)
                      else
                        Container(
                          width: 6,
                          height: 6,
                          decoration: const BoxDecoration(
                            shape: BoxShape.circle,
                            color: C.text3,
                          ),
                        ),
                      const SizedBox(width: 5),
                      Text(
                          _ocrSwitching
                              ? '切换中...'
                              : (_ocrRunning ? 'OCR运行中' : 'OCR已停止'),
                          style: TextStyle(
                            fontSize: 11.5,
                            fontWeight: FontWeight.w600,
                            color: _ocrRunning ? C.ok : C.text3,
                          )),
                    ]),
                  ),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: Text(
                    _status,
                    style: const TextStyle(color: C.text2, fontSize: 12.5),
                  ),
                ),
              ]),
              const SizedBox(height: 12),
              DropdownButtonFormField<String>(
                value: (_selectedProfileId != null &&
                        _profiles.any((p) =>
                            (p['profile_id'] ?? '').toString() ==
                            _selectedProfileId))
                    ? _selectedProfileId
                    : null,
                decoration: const InputDecoration(labelText: '按档案审批'),
                items: _profiles
                    .map((p) => DropdownMenuItem<String>(
                          value: (p['profile_id'] ?? '').toString(),
                          child: Text(
                              (p['display_name'] ?? p['profile_id'] ?? '')
                                  .toString()),
                        ))
                    .toList(),
                onChanged: _loading
                    ? null
                    : (v) async {
                        setState(() => _selectedProfileId = v);
                        await _loadDraft();
                      },
              ),
              const SizedBox(height: 14),
              if (d == null)
                Container(
                  padding: const EdgeInsets.all(14),
                  decoration: BoxDecoration(
                    color: C.bg2,
                    borderRadius: BorderRadius.circular(16),
                    border: Border.all(color: C.border),
                  ),
                  child: const Text('当前档案暂无待审批草稿',
                      style: TextStyle(color: C.text2)),
                )
              else
                _buildPendingCard(d),
              const SizedBox(height: 12),
              _buildApprovedFold(),
              const SizedBox(height: 90),
            ],
          ),
        ),
      ),
    );
  }
}

// ── Screen: Home (Conversation List) ─────────────────────────────────────────
class HomeScreen extends StatefulWidget {
  final ApiClient api;
  final ValueChanged<int> onBadgeUpdate;
  const HomeScreen({super.key, required this.api, required this.onBadgeUpdate});
  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen>
    with AutomaticKeepAliveClientMixin, WidgetsBindingObserver {
  @override
  bool get wantKeepAlive => true;

  List<Map<String, dynamic>> _items = [];
  bool _loading = true;
  bool _watchRunning = false;
  Map<String, dynamic> _settings = {};

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _load();
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed && mounted) {
      _load();
    }
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    try {
      final results = await Future.wait([
        widget.api.getApprovals(),
        widget.api.watchStatus(),
        widget.api.getSettings(),
      ]);
      final approvals = results[0] as List<Map<String, dynamic>>;
      final ws = results[1] as Map<String, dynamic>;
      final s = results[2] as Map<String, dynamic>;
      final pending = approvals
          .where((a) =>
              (a['approval_status'] ?? a['status'] ?? 'pending').toString() ==
              'pending')
          .toList()
        ..sort((a, b) =>
            (b['turn_id'] as int? ?? 0).compareTo(a['turn_id'] as int? ?? 0));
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
      if (_watchRunning) {
        await widget.api.watchStop();
        setState(() => _watchRunning = false);
      } else {
        await widget.api.watchStart();
        setState(() => _watchRunning = true);
      }
    } catch (e) {
      if (mounted) _toast(context, '操作失败: $e');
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
    final interval = _settings['poll_interval_seconds'] ?? 60;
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
                shaderCallback: (r) =>
                    const LinearGradient(colors: [C.gold, C.rose])
                        .createShader(r),
                child: const Text('灵',
                    style: TextStyle(
                        fontFamily: 'serif',
                        fontSize: 28,
                        fontStyle: FontStyle.italic,
                        fontWeight: FontWeight.w600,
                        color: Colors.white)),
              ),
              const SizedBox(width: 12),
              Text('Soul',
                  style: const TextStyle(
                      fontFamily: 'serif',
                      fontStyle: FontStyle.italic,
                      fontSize: 19,
                      fontWeight: FontWeight.w600,
                      color: C.text)),
              const Spacer(),
              GestureDetector(
                onTap: _toggleWatch,
                child: AnimatedContainer(
                  duration: const Duration(milliseconds: 250),
                  padding:
                      const EdgeInsets.symmetric(horizontal: 12, vertical: 5),
                  decoration: BoxDecoration(
                    color: _watchRunning ? C.gold.withOpacity(0.12) : C.bg3,
                    borderRadius: BorderRadius.circular(20),
                    border: Border.all(
                        color: _watchRunning
                            ? C.gold.withOpacity(0.35)
                            : C.border),
                  ),
                  child: Row(mainAxisSize: MainAxisSize.min, children: [
                    if (_watchRunning)
                      _PulseDot(color: C.gold)
                    else
                      Container(
                          width: 6,
                          height: 6,
                          decoration: const BoxDecoration(
                              shape: BoxShape.circle, color: C.text3)),
                    const SizedBox(width: 5),
                    Text(_watchRunning ? '轮询中' : '已停止',
                        style: TextStyle(
                            fontSize: 11.5,
                            fontWeight: FontWeight.w600,
                            color: _watchRunning ? C.gold : C.text3,
                            letterSpacing: 0.2)),
                  ]),
                ),
              ),
            ]),
          ),

          Expanded(
            child: RefreshIndicator(
              color: C.gold,
              backgroundColor: C.bg2,
              onRefresh: _load,
              child: _loading
                  ? const Center(
                      child: CircularProgressIndicator(color: C.gold))
                  : CustomScrollView(slivers: [
                      SliverToBoxAdapter(child: _SectionLabel('进行中的对话')),
                      _items.isEmpty
                          ? SliverToBoxAdapter(
                              child: Padding(
                                padding: const EdgeInsets.symmetric(
                                    horizontal: 24, vertical: 36),
                                child: Column(children: [
                                  const Text('暂无待审批草稿',
                                      textAlign: TextAlign.center,
                                      style: TextStyle(
                                          color: C.text3, fontSize: 13)),
                                  const SizedBox(height: 4),
                                  const Text('AI 检测到新消息后会出现在这里',
                                      textAlign: TextAlign.center,
                                      style: TextStyle(
                                          color: C.text3, fontSize: 11.5)),
                                ]),
                              ),
                            )
                          : SliverList(
                              delegate: SliverChildBuilderDelegate(
                                (ctx, i) {
                                  final item = _items[i];
                                  return Column(children: [
                                    if (i > 0)
                                      const Divider(
                                          color: C.border,
                                          height: 1,
                                          indent: 20,
                                          endIndent: 20),
                                    _ConvItem(
                                      item: item,
                                      onTap: () async {
                                        await Navigator.push(
                                            ctx,
                                            MaterialPageRoute(
                                                builder: (_) => ChatScreen(
                                                    api: widget.api,
                                                    item: item)));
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
                            _StatCard(
                                value: _items.length.toString(),
                                label: 'AI草稿',
                                color: C.gold),
                            const SizedBox(width: 8),
                            _StatCard(
                                value: '-', label: '已使用回复', color: C.rose),
                            const SizedBox(width: 8),
                            _StatCard(
                                value: _watchRunning ? '运行' : '停止',
                                label: '监控状态',
                                color: C.text),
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
  @override
  State<_PulseDot> createState() => _PulseDotState();
}

class _PulseDotState extends State<_PulseDot>
    with SingleTickerProviderStateMixin {
  late final AnimationController _ctrl;
  late final Animation<double> _anim;
  @override
  void initState() {
    super.initState();
    _ctrl = AnimationController(
        vsync: this, duration: const Duration(milliseconds: 2000))
      ..repeat(reverse: true);
    _anim = CurvedAnimation(parent: _ctrl, curve: Curves.easeInOut);
  }

  @override
  void dispose() {
    _ctrl.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => AnimatedBuilder(
        animation: _anim,
        builder: (_, __) => Opacity(
          opacity: 0.5 + _anim.value * 0.5,
          child: Transform.scale(
              scale: 0.85 + _anim.value * 0.15,
              child: Container(
                  width: 6,
                  height: 6,
                  decoration: BoxDecoration(
                      shape: BoxShape.circle, color: widget.color))),
        ),
      );
}

class _SectionLabel extends StatelessWidget {
  final String text;
  const _SectionLabel(this.text);
  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.fromLTRB(20, 18, 20, 8),
        child: Text(text.toUpperCase(),
            style: const TextStyle(
                fontSize: 11,
                fontWeight: FontWeight.w700,
                letterSpacing: 1.2,
                color: C.text3)),
      );
}

class _StatCard extends StatelessWidget {
  final String value, label;
  final Color color;
  const _StatCard(
      {required this.value, required this.label, required this.color});
  @override
  Widget build(BuildContext context) => Expanded(
        child: Container(
          padding: const EdgeInsets.all(14),
          decoration: BoxDecoration(
            color: C.bg2,
            borderRadius: BorderRadius.circular(16),
            border: Border.all(color: C.border),
          ),
          child:
              Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(value,
                style: TextStyle(
                    fontSize: 24,
                    fontFamily: 'serif',
                    fontWeight: FontWeight.w600,
                    color: color)),
            const SizedBox(height: 4),
            Text(label, style: const TextStyle(fontSize: 11.5, color: C.text3)),
          ]),
        ),
      );
}

class _ConvItem extends StatelessWidget {
  final Map<String, dynamic> item;
  final VoidCallback onTap;
  const _ConvItem({required this.item, required this.onTap});

  @override
  Widget build(BuildContext context) {
    final name = (item['profile_name'] ?? item['profile_id'] ?? '?').toString();
    final msg = (item['latest_message'] ?? '').toString();
    final drafts = (item['drafts'] as List?) ?? [];
    final suggested = (item['suggested_reply'] ?? '').toString();
    final hasDraft = drafts.isNotEmpty || suggested.trim().isNotEmpty;
    final initial = name.isNotEmpty ? name[0].toUpperCase() : '?';
    final time = _fmtTime(item['created_at']?.toString());

    return GestureDetector(
      onTap: onTap,
      child: Container(
        color: Colors.transparent,
        padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 13),
        child: Row(children: [
          // Avatar with optional gold ring
          SizedBox(
              width: 56,
              height: 56,
              child: Stack(children: [
                if (hasDraft)
                  Container(
                    width: 56,
                    height: 56,
                    decoration: const BoxDecoration(
                      shape: BoxShape.circle,
                      gradient: LinearGradient(
                          colors: [C.gold, C.rose],
                          begin: Alignment.topLeft,
                          end: Alignment.bottomRight),
                    ),
                  ),
                Positioned(
                  left: hasDraft ? 2 : 0,
                  top: hasDraft ? 2 : 0,
                  child: Container(
                    width: hasDraft ? 52 : 52,
                    height: hasDraft ? 52 : 52,
                    decoration: BoxDecoration(
                      shape: BoxShape.circle,
                      color: C.bg3,
                      border:
                          hasDraft ? Border.all(color: C.bg, width: 2) : null,
                    ),
                    child: Center(
                        child: Text(initial,
                            style: const TextStyle(
                                fontSize: 17,
                                fontWeight: FontWeight.w700,
                                color: C.text2))),
                  ),
                ),
              ])),
          const SizedBox(width: 14),
          Expanded(
              child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                Text(name,
                    style: const TextStyle(
                        fontSize: 15,
                        fontWeight: FontWeight.w600,
                        color: C.text),
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis),
                const SizedBox(height: 2),
                Text(
                  hasDraft
                      ? (drafts.first is String
                          ? drafts.first
                          : (drafts.first as Map)['text']?.toString() ??
                              (suggested.isNotEmpty ? suggested : msg))
                      : (msg.isEmpty ? '暂无消息' : msg),
                  style: TextStyle(
                      fontSize: 13, color: hasDraft ? C.gold : C.text2),
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                ),
              ])),
          const SizedBox(width: 12),
          Column(
              crossAxisAlignment: CrossAxisAlignment.end,
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                Text(time,
                    style: const TextStyle(fontSize: 11.5, color: C.text3)),
                const SizedBox(height: 6),
                Container(
                  padding:
                      const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                  decoration: BoxDecoration(
                    color: hasDraft
                        ? C.gold.withOpacity(0.12)
                        : C.rose.withOpacity(0.12),
                    borderRadius: BorderRadius.circular(10),
                    border: Border.all(
                        color: hasDraft
                            ? C.gold.withOpacity(0.2)
                            : C.rose.withOpacity(0.2)),
                  ),
                  child: Text(hasDraft ? 'AI草稿' : '待回复',
                      style: TextStyle(
                          fontSize: 10.5,
                          fontWeight: FontWeight.w600,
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
  final Map<String, dynamic> item;
  const ChatScreen({super.key, required this.api, required this.item});
  @override
  State<ChatScreen> createState() => _ChatScreenState();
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

  List<String> _expandDrafts(String base) {
    final seed = base.trim();
    if (seed.isEmpty) return [];
    final normalized = seed.replaceAll(RegExp(r'[\r\n]+'), ' ').trim();
    final v2 = normalized.endsWith('～') ? normalized : '$normalized～';
    final v3 = normalized.contains('😄') ? normalized : '$normalized 😄';
    final out = <String>[];
    for (final x in [normalized, v2, v3, '$normalized 呀']) {
      final t = x.trim();
      if (t.isEmpty) continue;
      if (out.contains(t)) continue;
      out.add(t);
      if (out.length >= 3) break;
    }
    return out;
  }

  @override
  void initState() {
    super.initState();
    final raw = (widget.item['drafts'] as List?) ?? [];
    _drafts = raw
        .map((d) => d is String ? d : (d as Map)['text']?.toString() ?? '')
        .where((d) => d.trim().isNotEmpty)
        .toList();
    if (_drafts.isEmpty) {
      final base = (widget.item['suggested_reply'] ?? '').toString();
      _drafts = _expandDrafts(base);
    }
    _turnId = (widget.item['turn_id'] as num?)?.toInt();
    if (_drafts.isNotEmpty) {
      _hasSuggestion = true;
      _suggestion = _drafts[0];
    }
  }

  String get _profileId => widget.item['profile_id']?.toString() ?? '';
  String get _name =>
      (widget.item['profile_name'] ?? widget.item['profile_id'] ?? '?')
          .toString();
  String get _latestMsg => widget.item['latest_message']?.toString() ?? '';

  Future<void> _generate() async {
    if (_generating) return;
    if (!_panelExpanded) {
      setState(() => _panelExpanded = true);
      await Future.delayed(const Duration(milliseconds: 300));
    }
    if (_hasSuggestion && _suggestion.isNotEmpty && _turnId != null) {
      await _fill();
      return;
    }

    setState(() {
      _generating = true;
      _suggestion = '';
      _hasSuggestion = false;
    });
    try {
      if (_turnId != null && _drafts.isNotEmpty) {
        final res = await widget.api
            .regenerateDraft(turnId: _turnId!, profileId: _profileId);
        var newDrafts = ((res['drafts'] as List?) ?? [])
            .map((d) => d is String ? d : (d as Map)['text']?.toString() ?? '')
            .where((d) => d.trim().isNotEmpty)
            .toList();
        if (newDrafts.isEmpty) {
          newDrafts = _expandDrafts((res['suggested_reply'] ?? '').toString());
        }
        _drafts = newDrafts.isNotEmpty ? newDrafts : _drafts;
        _draftIdx = 0;
      } else {
        final trig = await widget.api.triggerWatch(
            packageName: 'com.soulapp.android',
            profileId: _profileId,
            message: _latestMsg);
        final trigDrafts = ((trig['drafts'] as List?) ?? [])
            .map((d) => d is String ? d : (d as Map)['text']?.toString() ?? '')
            .where((d) => d.trim().isNotEmpty)
            .toList();
        if (trigDrafts.isNotEmpty) {
          _turnId = (trig['turn_id'] as num?)?.toInt();
          _drafts = trigDrafts;
          _draftIdx = 0;
        }
        for (var i = 0; i < 15; i++) {
          if (_drafts.isNotEmpty) break;
          await Future.delayed(const Duration(seconds: 2));
          final cur = await widget.api.getCurrentDraft();
          if (cur['turn_id'] != null &&
              ((cur['drafts'] as List?)?.isNotEmpty == true ||
                  (cur['suggested_reply'] ?? '')
                      .toString()
                      .trim()
                      .isNotEmpty)) {
            _turnId = (cur['turn_id'] as num).toInt();
            var fetched = ((cur['drafts'] as List?) ?? [])
                .map((d) =>
                    d is String ? d : (d as Map)['text']?.toString() ?? '')
                .where((d) => d.trim().isNotEmpty)
                .toList();
            if (fetched.isEmpty) {
              fetched =
                  _expandDrafts((cur['suggested_reply'] ?? '').toString());
            }
            _drafts = fetched;
            _draftIdx = 0;
            break;
          }
        }
      }
      if (_drafts.isEmpty) throw Exception('服务器未返回草稿');
      setState(() {
        _suggestion = _drafts[_draftIdx];
        _hasSuggestion = true;
        _generating = false;
      });
    } catch (e) {
      setState(() {
        _generating = false;
        _suggestion = '生成失败: $e';
      });
      if (mounted) _toast(context, '⚠️ $e');
    }
  }

  Future<void> _fill() async {
    if (_suggestion.isEmpty || _turnId == null) {
      _toast(context, '暂无草稿可填入');
      return;
    }
    setState(() => _filling = true);
    try {
      await widget.api.fillDraft(
          turnId: _turnId!, finalReply: _suggestion, profileId: _profileId);
      if (mounted) {
        _toast(context, '✦ 已填入输入框，请手动点发送');
        setState(() {
          _filling = false;
          _hasSuggestion = false;
        });
      }
    } catch (e) {
      if (mounted) {
        _toast(context, '填入失败: $e');
        setState(() => _filling = false);
      }
    }
  }

  Future<void> _regen() async {
    if (_generating) return;
    setState(() {
      _hasSuggestion = false;
      _suggestion = '';
    });
    if (_turnId != null) {
      try {
        await widget.api.rejectRegen(_turnId!, profileId: _profileId);
      } catch (_) {}
      _turnId = null;
      _drafts = [];
    }
    await _generate();
  }

  void _shiftDraft(int delta) {
    final next = _draftIdx + delta;
    if (next < 0 || next >= _drafts.length) return;
    setState(() {
      _draftIdx = next;
      _suggestion = _drafts[next];
    });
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
              height: 58,
              color: C.bg1,
              padding: const EdgeInsets.symmetric(horizontal: 12),
              child: Row(children: [
                GestureDetector(
                  onTap: () => Navigator.pop(context),
                  child: Container(
                      width: 38,
                      height: 38,
                      decoration: const BoxDecoration(
                          shape: BoxShape.circle, color: C.bg3),
                      child: const Icon(Icons.arrow_back_rounded,
                          color: C.text, size: 18)),
                ),
                const SizedBox(width: 10),
                Container(
                    width: 34,
                    height: 34,
                    decoration: BoxDecoration(
                        borderRadius: BorderRadius.circular(10), color: C.bg3),
                    child: Center(
                        child: Text(initial,
                            style: const TextStyle(
                                fontSize: 15,
                                fontWeight: FontWeight.w700,
                                color: C.text2)))),
                const SizedBox(width: 10),
                Expanded(
                    child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                      Text(_name,
                          style: const TextStyle(
                              fontSize: 16,
                              fontWeight: FontWeight.w600,
                              color: C.text)),
                      Text(_turnId != null ? 'Turn #$_turnId' : '模式B',
                          style: const TextStyle(fontSize: 12, color: C.text3)),
                    ])),
                GestureDetector(
                  onTap: () => _toast(context, '打开档案'),
                  child: Container(
                      width: 38,
                      height: 38,
                      decoration: const BoxDecoration(
                          shape: BoxShape.circle, color: C.bg3),
                      child: const Icon(Icons.person_outline_rounded,
                          color: C.text2, size: 19)),
                ),
              ]),
            ),

            // Chat messages
            Expanded(
              child: ListView(
                padding:
                    EdgeInsets.fromLTRB(16, 8, 16, _panelExpanded ? 240 : 90),
                children: [
                  if (_latestMsg.isNotEmpty) ...[
                    Row(crossAxisAlignment: CrossAxisAlignment.end, children: [
                      Container(
                          width: 30,
                          height: 30,
                          decoration: const BoxDecoration(
                              shape: BoxShape.circle, color: C.bg3),
                          child: Center(
                              child: Text(initial,
                                  style: const TextStyle(
                                      fontSize: 13,
                                      fontWeight: FontWeight.w700,
                                      color: C.text2)))),
                      const SizedBox(width: 8),
                      Flexible(
                          child: Container(
                        padding: const EdgeInsets.symmetric(
                            horizontal: 14, vertical: 10),
                        decoration: const BoxDecoration(
                          color: C.bg3,
                          borderRadius: BorderRadius.only(
                              topRight: Radius.circular(22),
                              topLeft: Radius.circular(22),
                              bottomRight: Radius.circular(22),
                              bottomLeft: Radius.circular(4)),
                        ),
                        child: Text(_latestMsg,
                            style: const TextStyle(
                                fontSize: 14.5, color: C.text, height: 1.55)),
                      )),
                      const SizedBox(width: 8),
                      const Text('刚刚',
                          style: TextStyle(fontSize: 10.5, color: C.text3)),
                    ]),
                  ],
                ],
              ),
            ),
          ]),

          // AI Panel (pinned at bottom above tab bar)
          Positioned(
            left: 0,
            right: 0,
            bottom: 0,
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
    required this.expanded,
    required this.generating,
    required this.filling,
    required this.hasSuggestion,
    required this.suggestion,
    required this.draftIdx,
    required this.draftCount,
    required this.onToggle,
    required this.onCollapse,
    required this.onGenerate,
    required this.onRegen,
    required this.onShift,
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
        boxShadow: [
          BoxShadow(
              color: Colors.black.withOpacity(0.5),
              blurRadius: 20,
              offset: const Offset(0, -4))
        ],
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
              Container(
                  width: 28,
                  height: 28,
                  decoration: const BoxDecoration(
                      gradient: LinearGradient(colors: [C.gold, C.rose]),
                      borderRadius: BorderRadius.all(Radius.circular(8))),
                  child: const Center(
                      child: Text('✦',
                          style: TextStyle(fontSize: 14, color: C.bg)))),
              const SizedBox(width: 10),
              Expanded(
                  child: Text(
                hasSuggestion && suggestion.isNotEmpty
                    ? suggestion.length > 28
                        ? '${suggestion.substring(0, 28)}…'
                        : suggestion
                    : '点击生成AI回复建议',
                style: TextStyle(
                    fontSize: 13.5, color: hasSuggestion ? C.gold : C.text2),
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
              )),
              const SizedBox(width: 10),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 3),
                decoration: BoxDecoration(
                  color: C.bg3,
                  borderRadius: BorderRadius.circular(12),
                  border: Border.all(color: C.border),
                ),
                child: const Text('模式B',
                    style: TextStyle(
                        fontSize: 11,
                        color: C.text3,
                        letterSpacing: 0.5,
                        fontWeight: FontWeight.w700)),
              ),
            ]),
          ),
        ),
      );

  Widget _buildExpanded(BuildContext context) =>
      Column(mainAxisSize: MainAxisSize.min, children: [
        // Handle
        GestureDetector(
          onTap: onCollapse,
          child: Container(
            height: 36,
            alignment: Alignment.center,
            child: Container(
                width: 36,
                height: 4,
                decoration: BoxDecoration(
                    color: C.bg4, borderRadius: BorderRadius.circular(2))),
          ),
        ),

        // Label
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 0, 16, 12),
          child: Row(children: [
            Container(
                width: 28,
                height: 28,
                decoration: const BoxDecoration(
                    gradient: LinearGradient(colors: [C.gold, C.rose]),
                    borderRadius: BorderRadius.all(Radius.circular(8))),
                child: const Center(
                    child: Text('✦',
                        style: TextStyle(fontSize: 14, color: C.bg)))),
            const SizedBox(width: 8),
            const Text('AI回复建议',
                style: TextStyle(
                    fontSize: 13, fontWeight: FontWeight.w600, color: C.text2)),
            const Spacer(),
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 3),
              decoration: BoxDecoration(
                color: C.gold.withOpacity(0.1),
                borderRadius: BorderRadius.circular(12),
                border: Border.all(color: C.gold.withOpacity(0.2)),
              ),
              child: const Text('模式A · 自动填入',
                  style: TextStyle(
                      fontSize: 11,
                      color: C.gold,
                      letterSpacing: 0.5,
                      fontWeight: FontWeight.w700)),
            ),
          ]),
        ),

        // Suggestion box
        Container(
          margin: const EdgeInsets.symmetric(horizontal: 16),
          padding: const EdgeInsets.all(14),
          constraints: const BoxConstraints(minHeight: 72),
          decoration: BoxDecoration(
            color: C.bg2,
            borderRadius: BorderRadius.circular(16),
            border: Border.all(
                color: hasSuggestion ? C.gold.withOpacity(0.3) : C.border),
            boxShadow: hasSuggestion
                ? [BoxShadow(color: C.gold.withOpacity(0.08), blurRadius: 10)]
                : [],
          ),
          child: generating
              ? const Center(
                  child: SizedBox(
                      height: 36,
                      child: Row(
                          mainAxisAlignment: MainAxisAlignment.center,
                          children: [
                            SizedBox(
                                width: 16,
                                height: 16,
                                child: CircularProgressIndicator(
                                    strokeWidth: 2, color: C.gold)),
                            SizedBox(width: 10),
                            Text('生成中…',
                                style: TextStyle(color: C.text3, fontSize: 13)),
                          ])))
              : Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text(
                    suggestion.isEmpty ? '点击下方按钮生成回复建议' : suggestion,
                    style: TextStyle(
                        fontSize: 15,
                        color: suggestion.isEmpty ? C.text3 : C.text,
                        height: 1.6,
                        fontStyle: suggestion.isEmpty
                            ? FontStyle.italic
                            : FontStyle.normal),
                  ),
                  // Draft nav
                  if (hasSuggestion && draftCount > 1) ...[
                    const SizedBox(height: 10),
                    Container(height: 1, color: C.border),
                    const SizedBox(height: 8),
                    Row(
                        mainAxisAlignment: MainAxisAlignment.spaceBetween,
                        children: [
                          GestureDetector(
                            onTap: draftIdx > 0 ? () => onShift(-1) : null,
                            child: Container(
                              padding: const EdgeInsets.symmetric(
                                  horizontal: 12, vertical: 4),
                              decoration: BoxDecoration(
                                  color: C.bg3,
                                  borderRadius: BorderRadius.circular(8),
                                  border: Border.all(color: C.border)),
                              child: Text('‹ 上一条',
                                  style: TextStyle(
                                      fontSize: 15,
                                      color: draftIdx > 0 ? C.text2 : C.text3)),
                            ),
                          ),
                          Text('${draftIdx + 1} / $draftCount',
                              style: const TextStyle(
                                  fontSize: 12, color: C.text3)),
                          GestureDetector(
                            onTap: draftIdx < draftCount - 1
                                ? () => onShift(1)
                                : null,
                            child: Container(
                              padding: const EdgeInsets.symmetric(
                                  horizontal: 12, vertical: 4),
                              decoration: BoxDecoration(
                                  color: C.bg3,
                                  borderRadius: BorderRadius.circular(8),
                                  border: Border.all(color: C.border)),
                              child: Text('下一条 ›',
                                  style: TextStyle(
                                      fontSize: 15,
                                      color: draftIdx < draftCount - 1
                                          ? C.text2
                                          : C.text3)),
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
              icon: Icons.copy_rounded,
              color: C.text2,
              onTap: () {
                if (suggestion.isEmpty) {
                  _toast(context, '暂无建议可复制');
                  return;
                }
                Clipboard.setData(ClipboardData(text: suggestion));
                _toast(context, '✓ 已复制');
              },
            ),
            const SizedBox(width: 8),
            // Regen
            _IconBtn(
                icon: Icons.refresh_rounded,
                color: C.text2,
                onTap: generating ? null : onRegen),
            const SizedBox(width: 8),
            // Generate / Fill button
            Expanded(
                child: GestureDetector(
              onTap: generating || filling ? null : onGenerate,
              child: AnimatedContainer(
                duration: const Duration(milliseconds: 250),
                height: 52,
                decoration: BoxDecoration(
                  gradient: generating || filling
                      ? null
                      : const LinearGradient(
                          colors: [C.gold, C.rose],
                          begin: Alignment.topLeft,
                          end: Alignment.bottomRight),
                  color: generating || filling ? C.bg3 : null,
                  borderRadius: BorderRadius.circular(16),
                  boxShadow: generating || filling
                      ? []
                      : [
                          BoxShadow(
                              color: C.gold.withOpacity(0.3),
                              blurRadius: 20,
                              offset: const Offset(0, 4))
                        ],
                ),
                child: Center(
                    child: generating || filling
                        ? const SizedBox(
                            width: 20,
                            height: 20,
                            child: CircularProgressIndicator(
                                strokeWidth: 2, color: C.gold))
                        : Row(
                            mainAxisAlignment: MainAxisAlignment.center,
                            children: [
                                const Text('✦',
                                    style:
                                        TextStyle(fontSize: 14, color: C.bg)),
                                const SizedBox(width: 7),
                                Text(
                                  hasSuggestion && suggestion.isNotEmpty
                                      ? '填入输入框'
                                      : '生成回复',
                                  style: const TextStyle(
                                      fontSize: 15,
                                      fontWeight: FontWeight.w700,
                                      color: C.bg,
                                      letterSpacing: 0.2),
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
  const _IconBtn(
      {required this.icon, required this.color, required this.onTap});
  @override
  Widget build(BuildContext context) => GestureDetector(
        onTap: onTap,
        child: Container(
          width: 44,
          height: 44,
          decoration: BoxDecoration(
            color: C.bg3,
            borderRadius: BorderRadius.circular(10),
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
  @override
  State<ProfilesScreen> createState() => _ProfilesScreenState();
}

class _ProfilesScreenState extends State<ProfilesScreen>
    with AutomaticKeepAliveClientMixin {
  @override
  bool get wantKeepAlive => true;

  List<Map<String, dynamic>> _profiles = [];
  bool _loading = true;
  String _searchQuery = '';
  final ImagePicker _imagePicker = ImagePicker();
  final Map<String, String> _avatarByProfileId = <String, String>{};

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    try {
      final results = await Future.wait([
        widget.api.getProfiles(limit: 300, readyOnly: false),
        widget.api.getDossiers(),
      ]);
      final profiles = results[0] as List<Map<String, dynamic>>;
      final dossiers = results[1] as List<Map<String, dynamic>>;
      final dossierById = <String, Map<String, dynamic>>{};
      for (final row in dossiers) {
        final pid = (row['profile_id'] ?? '').toString().trim();
        if (pid.isEmpty) continue;
        dossierById[pid] = row;
      }
      final merged = <Map<String, dynamic>>[];
      final seen = <String>{};
      for (final p in profiles) {
        final pid = (p['profile_id'] ?? '').toString().trim();
        if (pid.isEmpty) continue;
        final d = dossierById[pid];
        merged.add({
          ...p,
          'dossier_text':
              (d?['dossier_text'] ?? d?['analysis_preview'] ?? '').toString(),
        });
        seen.add(pid);
      }
      for (final d in dossiers) {
        final pid = (d['profile_id'] ?? '').toString().trim();
        if (pid.isEmpty || seen.contains(pid)) continue;
        merged.add({
          'profile_id': pid,
          'display_name': (d['display_name'] ?? pid).toString(),
          'dossier_text':
              (d['dossier_text'] ?? d['analysis_preview'] ?? '').toString(),
        });
      }
      setState(() {
        _profiles = merged;
        _loading = false;
      });
      unawaited(_hydrateAvatars(merged));
    } catch (e) {
      setState(() => _loading = false);
      if (mounted) _toast(context, '加载失败: $e');
    }
  }

  Future<void> _hydrateAvatars(List<Map<String, dynamic>> profiles) async {
    for (final row in profiles) {
      final pid = (row['profile_id'] ?? '').toString().trim();
      if (pid.isEmpty || _avatarByProfileId.containsKey(pid)) continue;
      try {
        final detail = await widget.api.getProfileDetail(pid, limit: 1);
        final raw = (detail['uploaded_images'] as List?) ?? const <dynamic>[];
        if (raw.isEmpty) continue;
        final first = raw.first;
        if (first is! Map) continue;
        final url = (first['url'] ?? '').toString().trim();
        if (url.isEmpty) continue;
        if (!mounted) return;
        setState(() {
          _avatarByProfileId[pid] = url;
        });
      } catch (_) {
        // ignore avatar hydration errors
      }
    }
  }

  Future<void> _delete(String profileId, String name) async {
    final ok = await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
              backgroundColor: C.bg2,
              title: const Text('删除档案'),
              content: Text('确定删除 $name 的档案？'),
              actions: [
                TextButton(
                    onPressed: () => Navigator.pop(ctx, false),
                    child: const Text('取消', style: TextStyle(color: C.text2))),
                TextButton(
                    onPressed: () => Navigator.pop(ctx, true),
                    child: const Text('删除', style: TextStyle(color: C.err))),
              ],
            ));
    if (ok != true) return;
    try {
      await widget.api.deleteProfile(profileId);
      _load();
    } catch (e) {
      if (mounted) _toast(context, '删除失败: $e');
    }
  }

  Future<void> _openSearchDialog() async {
    final ctl = TextEditingController(text: _searchQuery);
    final keyword = await showDialog<String>(
      context: context,
      builder: (ctx) => AlertDialog(
        backgroundColor: C.bg2,
        title: const Text('搜索档案'),
        content: TextField(
          controller: ctl,
          autofocus: true,
          decoration: const InputDecoration(
            labelText: '输入名字或 ID',
            hintText: '例如：Angela',
          ),
        ),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(ctx, ''), child: const Text('清空')),
          TextButton(
              onPressed: () => Navigator.pop(ctx), child: const Text('取消')),
          FilledButton(
              onPressed: () => Navigator.pop(ctx, ctl.text.trim()),
              child: const Text('搜索')),
        ],
      ),
    );
    if (keyword == null) return;
    setState(() {
      _searchQuery = keyword;
    });
  }

  List<Map<String, dynamic>> _filteredProfiles() {
    final q = _searchQuery.trim().toLowerCase();
    if (q.isEmpty) return _profiles;
    return _profiles.where((p) {
      final id = (p['profile_id'] ?? '').toString().toLowerCase();
      final name = (p['display_name'] ?? '').toString().toLowerCase();
      return id.contains(q) || name.contains(q);
    }).toList();
  }

  Future<void> _openProfileDetail(
      String profileId, String displayName, String summary) async {
    await showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: C.bg2,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
      ),
      builder: (ctx) => DraggableScrollableSheet(
        expand: false,
        initialChildSize: 0.72,
        minChildSize: 0.5,
        maxChildSize: 0.95,
        builder: (ctx, controller) => FutureBuilder<Map<String, dynamic>>(
          future: widget.api.getProfileDetail(profileId, limit: 60),
          builder: (ctx, snap) {
            if (snap.connectionState != ConnectionState.done) {
              return const Center(
                child: CircularProgressIndicator(color: C.gold),
              );
            }
            if (snap.hasError) {
              return Center(
                child: Padding(
                  padding: const EdgeInsets.all(20),
                  child: Text(
                    '加载详情失败: ${snap.error}',
                    style: const TextStyle(color: C.err),
                  ),
                ),
              );
            }
            final detail = snap.data ?? const <String, dynamic>{};
            final dossier = detail['dossier'];
            final dossierMap =
                dossier is Map<String, dynamic> ? dossier : <String, dynamic>{};
            final analysis =
                (dossierMap['analysis_text'] ?? summary).toString().trim();
            final opener = (dossierMap['opener_text'] ?? '').toString().trim();
            final turns =
                (detail['recent_turns'] as List?)?.whereType<Map>().toList() ??
                    const <Map>[];
            return ListView(
              controller: controller,
              padding: const EdgeInsets.fromLTRB(16, 14, 16, 24),
              children: [
                Row(
                  children: [
                    Expanded(
                      child: Text(
                        displayName,
                        style: const TextStyle(
                          color: C.text,
                          fontSize: 17,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                    ),
                    Text(
                      profileId,
                      style: const TextStyle(color: C.text3, fontSize: 12),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                Container(
                  padding: const EdgeInsets.all(12),
                  decoration: BoxDecoration(
                    color: C.bg3,
                    borderRadius: BorderRadius.circular(12),
                    border: Border.all(color: C.border),
                  ),
                  child: Text(
                    analysis.isEmpty ? '暂无画像分析' : analysis,
                    style: const TextStyle(color: C.text2, height: 1.55),
                  ),
                ),
                if (opener.isNotEmpty) ...[
                  const SizedBox(height: 12),
                  Container(
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: C.bg3,
                      borderRadius: BorderRadius.circular(12),
                      border: Border.all(color: C.border),
                    ),
                    child: Text(
                      '首句：$opener',
                      style: const TextStyle(color: C.gold),
                    ),
                  ),
                ],
                const SizedBox(height: 14),
                const Text(
                  '最近聊天记录',
                  style: TextStyle(
                    color: C.text,
                    fontSize: 14,
                    fontWeight: FontWeight.w700,
                  ),
                ),
                const SizedBox(height: 8),
                if (turns.isEmpty)
                  const Text('暂无记录', style: TextStyle(color: C.text3))
                else
                  ...turns.take(20).map((row) {
                    final incoming = (row['incoming_text'] ?? '').toString();
                    final suggested = (row['suggested_reply'] ?? '').toString();
                    final approved = (row['approved_reply'] ?? '').toString();
                    final ts = (row['timestamp'] ?? '').toString();
                    return Container(
                      margin: const EdgeInsets.only(bottom: 8),
                      padding: const EdgeInsets.all(10),
                      decoration: BoxDecoration(
                        color: C.bg3,
                        borderRadius: BorderRadius.circular(10),
                        border: Border.all(color: C.border),
                      ),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          if (ts.isNotEmpty)
                            Text(ts,
                                style: const TextStyle(
                                    color: C.text3, fontSize: 11)),
                          if (incoming.isNotEmpty) ...[
                            const SizedBox(height: 4),
                            Text('A: $incoming',
                                style: const TextStyle(color: C.text2)),
                          ],
                          if (suggested.isNotEmpty) ...[
                            const SizedBox(height: 4),
                            Text('AI: $suggested',
                                style: const TextStyle(color: C.text3)),
                          ],
                          if (approved.isNotEmpty) ...[
                            const SizedBox(height: 4),
                            Text('B: $approved',
                                style: const TextStyle(color: C.ok)),
                          ],
                        ],
                      ),
                    );
                  }),
              ],
            );
          },
        ),
      ),
    );
  }

  Future<void> _addProfile({
    String? initialProfileId,
    String? initialDisplayName,
  }) async {
    final existingProfileId = (initialProfileId ?? '').trim();
    final isSupplementMode = existingProfileId.isNotEmpty;
    final nameCtrl = TextEditingController(
      text: (initialDisplayName ?? initialProfileId ?? '').trim(),
    );
    final textCtrl = TextEditingController();
    final picked = <XFile>[];
    var avatarIndex = 0;
    await showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: C.bg2,
      shape: const RoundedRectangleBorder(
          borderRadius: BorderRadius.vertical(top: Radius.circular(28))),
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setSheet) => Padding(
          padding: EdgeInsets.only(
              left: 20,
              right: 20,
              top: 16,
              bottom: MediaQuery.of(ctx).viewInsets.bottom + 24),
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            Container(
                width: 40,
                height: 4,
                decoration: BoxDecoration(
                    color: C.borderMd, borderRadius: BorderRadius.circular(2))),
            const SizedBox(height: 18),
            Align(
                alignment: Alignment.centerLeft,
                child: Text(isSupplementMode ? '补充档案资料' : '新建档案',
                    style: const TextStyle(
                        fontSize: 17, fontWeight: FontWeight.w700))),
            const SizedBox(height: 16),
            TextField(
                controller: nameCtrl,
                decoration: InputDecoration(
                    labelText:
                        isSupplementMode ? '显示名称（可选）' : '名字 / ID（例如：Angela）'),
                autofocus: initialProfileId == null),
            if (isSupplementMode) ...[
              const SizedBox(height: 6),
              Align(
                alignment: Alignment.centerLeft,
                child: Text(
                  '将补充到现有档案 ID: $existingProfileId',
                  style: const TextStyle(fontSize: 12, color: C.text3),
                ),
              ),
            ],
            const SizedBox(height: 12),
            TextField(
                controller: textCtrl,
                decoration: const InputDecoration(
                    labelText: '简介（可选）', hintText: '从对方 bio、聊天记录等粘贴…'),
                maxLines: 3),
            const SizedBox(height: 12),
            Align(
              alignment: Alignment.centerLeft,
              child: FilledButton.icon(
                onPressed: () async {
                  final files = await _imagePicker.pickMultiImage();
                  if (files.isEmpty) return;
                  setSheet(() {
                    picked
                      ..clear()
                      ..addAll(files);
                    avatarIndex = 0;
                  });
                },
                icon: const Icon(Icons.photo_library_outlined, size: 18),
                label: const Text('上传截图（可多张）'),
              ),
            ),
            if (picked.isNotEmpty) ...[
              const SizedBox(height: 8),
              const Align(
                alignment: Alignment.centerLeft,
                child: Text('选择头像',
                    style: TextStyle(fontSize: 12, color: C.text2)),
              ),
              const SizedBox(height: 6),
              SizedBox(
                height: 66,
                child: ListView.separated(
                  scrollDirection: Axis.horizontal,
                  itemCount: picked.length,
                  separatorBuilder: (_, __) => const SizedBox(width: 8),
                  itemBuilder: (ctx, idx) {
                    final selected = idx == avatarIndex;
                    return GestureDetector(
                      onTap: () => setSheet(() => avatarIndex = idx),
                      child: Container(
                        width: 66,
                        decoration: BoxDecoration(
                          borderRadius: BorderRadius.circular(10),
                          border: Border.all(
                              color: selected ? C.gold : C.border,
                              width: selected ? 2 : 1),
                          image: DecorationImage(
                            image: FileImage(File(picked[idx].path)),
                            fit: BoxFit.cover,
                          ),
                        ),
                      ),
                    );
                  },
                ),
              ),
              const SizedBox(height: 6),
              Align(
                alignment: Alignment.centerLeft,
                child: Text('已选 ${picked.length} 张',
                    style: const TextStyle(fontSize: 12, color: C.text2)),
              ),
            ],
            const SizedBox(height: 18),
            SizedBox(
              width: double.infinity,
              height: 52,
              child: ElevatedButton(
                style: ElevatedButton.styleFrom(
                    backgroundColor: C.gold,
                    foregroundColor: C.bg,
                    shape: RoundedRectangleBorder(
                        borderRadius: BorderRadius.circular(14)),
                    elevation: 0),
                onPressed: () async {
                  final rawName = nameCtrl.text.trim();
                  final profileId =
                      isSupplementMode ? existingProfileId : rawName;
                  final displayName = rawName.isNotEmpty
                      ? rawName
                      : (initialDisplayName ?? profileId);
                  if (profileId.isEmpty) return;
                  Navigator.pop(ctx);
                  try {
                    await widget.api.saveProfile(
                        profileId: profileId, displayName: displayName);
                    final text = textCtrl.text.trim();
                    if (picked.isNotEmpty || text.isNotEmpty) {
                      final imagePaths = picked.map((e) => e.path).toList();
                      if (avatarIndex >= 0 && avatarIndex < imagePaths.length) {
                        final avatarPath = imagePaths.removeAt(avatarIndex);
                        imagePaths.insert(0, avatarPath);
                      }
                      final data = await widget.api.uploadProfileDossier(
                        profileId: profileId,
                        displayName: displayName,
                        sourceText: text,
                        imagePaths: imagePaths,
                      );
                      final uploaded = (data['uploaded_images'] as List?) ??
                          const <dynamic>[];
                      if (uploaded.isNotEmpty &&
                          avatarIndex >= 0 &&
                          avatarIndex < uploaded.length) {
                        final row = uploaded[avatarIndex];
                        if (row is Map) {
                          final avatarUrl =
                              (row['url'] ?? '').toString().trim();
                          if (avatarUrl.isNotEmpty) {
                            if (mounted) {
                              setState(() {
                                _avatarByProfileId[profileId] = avatarUrl;
                              });
                            }
                          }
                        }
                      }
                    }
                    if (mounted) {
                      _toast(
                          context, isSupplementMode ? '✓ 档案资料已补充' : '✓ 档案已创建');
                      _load();
                    }
                  } catch (e) {
                    if (mounted) _toast(context, '失败: $e');
                  }
                },
                child: const Text('保存',
                    style:
                        TextStyle(fontSize: 16, fontWeight: FontWeight.w700)),
              ),
            ),
          ]),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    super.build(context);
    final visibleProfiles = _filteredProfiles();
    return Scaffold(
      body: SafeArea(
        child: Column(children: [
          // Header
          Container(
            height: 58,
            color: C.bg,
            padding: const EdgeInsets.symmetric(horizontal: 20),
            child: Row(children: [
              ShaderMask(
                shaderCallback: (r) =>
                    const LinearGradient(colors: [C.gold, C.rose])
                        .createShader(r),
                child: const Text('灵',
                    style: TextStyle(
                        fontFamily: 'serif',
                        fontSize: 28,
                        fontStyle: FontStyle.italic,
                        fontWeight: FontWeight.w600,
                        color: Colors.white)),
              ),
              const SizedBox(width: 12),
              Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: const [
                    Text('档案',
                        style: TextStyle(
                            fontSize: 17,
                            fontWeight: FontWeight.w600,
                            letterSpacing: -0.3,
                            color: C.text)),
                    Text('对象画像库',
                        style: TextStyle(fontSize: 12, color: C.text2)),
                  ]),
              const Spacer(),
              GestureDetector(
                onTap: _openSearchDialog,
                child: Container(
                    width: 38,
                    height: 38,
                    decoration: const BoxDecoration(
                        shape: BoxShape.circle, color: C.bg3),
                    child: const Icon(Icons.search_rounded,
                        color: C.text2, size: 19)),
              ),
            ]),
          ),

          if (_searchQuery.trim().isNotEmpty)
            Container(
              width: double.infinity,
              margin: const EdgeInsets.fromLTRB(16, 8, 16, 6),
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
              decoration: BoxDecoration(
                color: C.bg2,
                borderRadius: BorderRadius.circular(12),
                border: Border.all(color: C.border),
              ),
              child: Row(
                children: [
                  const Icon(Icons.search_rounded, color: C.text2, size: 16),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(
                      '搜索: $_searchQuery',
                      style: const TextStyle(color: C.text2, fontSize: 12.5),
                    ),
                  ),
                  GestureDetector(
                    onTap: () => setState(() => _searchQuery = ''),
                    child: const Icon(Icons.close_rounded,
                        color: C.text3, size: 16),
                  ),
                ],
              ),
            ),

          Expanded(
            child: RefreshIndicator(
              color: C.gold,
              backgroundColor: C.bg2,
              onRefresh: _load,
              child: _loading
                  ? const Center(
                      child: CircularProgressIndicator(color: C.gold))
                  : visibleProfiles.isEmpty
                      ? const Center(
                          child:
                              Column(mainAxisSize: MainAxisSize.min, children: [
                          Text('还没有档案',
                              style: TextStyle(color: C.text3, fontSize: 13)),
                          SizedBox(height: 4),
                          Text('点击右下角 + 建立新档案',
                              style: TextStyle(color: C.text3, fontSize: 11.5)),
                        ]))
                      : ListView.builder(
                          padding: const EdgeInsets.fromLTRB(16, 12, 16, 100),
                          itemCount: visibleProfiles.length,
                          itemBuilder: (ctx, i) {
                            final p = visibleProfiles[i];
                            final pid = p['profile_id']?.toString() ?? '';
                            final name = p['display_name']?.toString() ?? pid;
                            final text = p['dossier_text']?.toString() ?? '';
                            final initial =
                                name.isNotEmpty ? name[0].toUpperCase() : '?';
                            final avatarUrl = _avatarByProfileId[pid] ?? '';
                            return Padding(
                              padding: const EdgeInsets.only(bottom: 10),
                              child: Material(
                                color: Colors.transparent,
                                child: InkWell(
                                  borderRadius: BorderRadius.circular(22),
                                  onTap: () =>
                                      _openProfileDetail(pid, name, text),
                                  child: Ink(
                                    decoration: BoxDecoration(
                                      color: C.bg2,
                                      borderRadius: BorderRadius.circular(22),
                                      border: Border.all(color: C.border),
                                    ),
                                    child: Column(
                                        crossAxisAlignment:
                                            CrossAxisAlignment.start,
                                        children: [
                                          // Card header
                                          Padding(
                                            padding: const EdgeInsets.all(16),
                                            child: Row(children: [
                                              if (avatarUrl.isNotEmpty)
                                                ClipRRect(
                                                  borderRadius:
                                                      BorderRadius.circular(14),
                                                  child: Image.network(
                                                    avatarUrl.startsWith('http')
                                                        ? avatarUrl
                                                        : '${widget.api.baseUrl}$avatarUrl',
                                                    width: 48,
                                                    height: 48,
                                                    fit: BoxFit.cover,
                                                    errorBuilder:
                                                        (_, __, ___) =>
                                                            Container(
                                                      width: 48,
                                                      height: 48,
                                                      decoration: BoxDecoration(
                                                          borderRadius:
                                                              BorderRadius
                                                                  .circular(14),
                                                          color: C.bg3),
                                                      child: Center(
                                                          child: Text(initial,
                                                              style: const TextStyle(
                                                                  fontFamily:
                                                                      'serif',
                                                                  fontStyle:
                                                                      FontStyle
                                                                          .italic,
                                                                  fontSize: 22,
                                                                  fontWeight:
                                                                      FontWeight
                                                                          .w600,
                                                                  color: C
                                                                      .text2))),
                                                    ),
                                                  ),
                                                )
                                              else
                                                Container(
                                                    width: 48,
                                                    height: 48,
                                                    decoration: BoxDecoration(
                                                        borderRadius:
                                                            BorderRadius.circular(
                                                                14),
                                                        color: C.bg3),
                                                    child: Center(
                                                        child: Text(initial,
                                                            style: const TextStyle(
                                                                fontFamily:
                                                                    'serif',
                                                                fontStyle:
                                                                    FontStyle
                                                                        .italic,
                                                                fontSize: 22,
                                                                fontWeight:
                                                                    FontWeight
                                                                        .w600,
                                                                color:
                                                                    C.text2)))),
                                              const SizedBox(width: 14),
                                              Expanded(
                                                  child: Column(
                                                      crossAxisAlignment:
                                                          CrossAxisAlignment
                                                              .start,
                                                      children: [
                                                    Text(name,
                                                        style: const TextStyle(
                                                            fontSize: 15,
                                                            fontWeight:
                                                                FontWeight.w600,
                                                            color: C.text)),
                                                    Text(pid,
                                                        style: const TextStyle(
                                                            fontSize: 12,
                                                            color: C.text3)),
                                                  ])),
                                              Container(
                                                padding:
                                                    const EdgeInsets.symmetric(
                                                        horizontal: 9,
                                                        vertical: 3),
                                                decoration: BoxDecoration(
                                                  color: text.isNotEmpty
                                                      ? C.ok.withOpacity(0.1)
                                                      : C.gold.withOpacity(0.1),
                                                  borderRadius:
                                                      BorderRadius.circular(10),
                                                  border: Border.all(
                                                      color: text.isNotEmpty
                                                          ? C.ok
                                                              .withOpacity(0.2)
                                                          : C.gold.withOpacity(
                                                              0.2)),
                                                ),
                                                child: Text(
                                                    text.isNotEmpty
                                                        ? '已建档'
                                                        : '建档中',
                                                    style: TextStyle(
                                                        fontSize: 11,
                                                        fontWeight:
                                                            FontWeight.w600,
                                                        color: text.isNotEmpty
                                                            ? C.ok
                                                            : C.gold)),
                                              ),
                                            ]),
                                          ),
                                          // Bio
                                          if (text.isNotEmpty)
                                            Padding(
                                              padding:
                                                  const EdgeInsets.fromLTRB(
                                                      16, 0, 16, 12),
                                              child: Text(
                                                text.length > 120
                                                    ? '${text.substring(0, 120)}…'
                                                    : text,
                                                style: const TextStyle(
                                                    fontSize: 13,
                                                    color: C.text2,
                                                    height: 1.6),
                                              ),
                                            ),
                                          // Footer
                                          Container(
                                            padding: const EdgeInsets.symmetric(
                                                horizontal: 16, vertical: 10),
                                            decoration: const BoxDecoration(
                                              border: Border(
                                                  top: BorderSide(
                                                      color: C.border)),
                                            ),
                                            child: Row(children: [
                                              _SmBtn(
                                                  label: '📷 补充资料',
                                                  ghost: true,
                                                  onTap: () => _addProfile(
                                                      initialProfileId: pid,
                                                      initialDisplayName:
                                                          name)),
                                              const SizedBox(width: 8),
                                              _SmBtn(
                                                  label: '🗑️',
                                                  ghost: true,
                                                  onTap: () =>
                                                      _delete(pid, name)),
                                            ]),
                                          ),
                                        ]),
                                  ),
                                ),
                              ),
                            );
                          },
                        ),
            ),
          ),
        ]),
      ),
      floatingActionButton: FloatingActionButton(
        onPressed: _addProfile,
        backgroundColor: C.gold,
        foregroundColor: C.bg,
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
            gradient:
                ghost ? null : const LinearGradient(colors: [C.gold, C.rose]),
            color: ghost ? Colors.transparent : null,
            borderRadius: BorderRadius.circular(8),
            border: ghost ? Border.all(color: C.border) : null,
          ),
          child: Center(
              child: Text(label,
                  style: TextStyle(
                      fontSize: 12.5,
                      fontWeight: FontWeight.w600,
                      color: ghost ? C.text2 : C.bg))),
        ),
      );
}

// ── Screen: Settings ──────────────────────────────────────────────────────────
class SettingsScreen extends StatefulWidget {
  final ApiClient api;
  const SettingsScreen({super.key, required this.api});
  @override
  State<SettingsScreen> createState() => _SettingsScreenState();
}

class _SettingsScreenState extends State<SettingsScreen>
    with AutomaticKeepAliveClientMixin {
  @override
  bool get wantKeepAlive => true;

  Map<String, dynamic> _settings = {};
  bool _loading = true;
  bool _modeA = false;
  bool _watchRunning = false;
  Map<String, dynamic> _selfProfile = <String, dynamic>{};
  bool _selfHasProfile = false;
  bool _selfHintDismissed = false;
  final ImagePicker _selfPicker = ImagePicker();

  String _friendlyNetworkError(Object e) {
    final s = e.toString();
    if (s.contains('Connection refused') ||
        s.contains('SocketException') ||
        s.contains('Failed host lookup') ||
        s.contains('Connection closed before full header')) {
      return '连接后端失败。请在「设置-服务器地址」确认地址；若用电脑后端，请执行 adb reverse tcp:8010 tcp:8010。';
    }
    return '请求失败: $s';
  }

  int _parsePositiveInt(dynamic raw, {int fallback = 60}) {
    final value = raw is num ? raw.toInt() : int.tryParse('${raw ?? ''}');
    return (value ?? fallback).clamp(1, 3600).toInt();
  }

  List<String> _watchPackagesFromSettings(Map<String, dynamic> settings) {
    final raw = (settings['watch_packages'] as List?) ?? const <dynamic>[];
    return raw.map((e) => '$e'.trim()).where((e) => e.isNotEmpty).toList();
  }

  String _approvalModeFromSettings(Map<String, dynamic> settings) {
    final raw = (settings['approval_mode'] ?? (_modeA ? 'A' : 'B'))
        .toString()
        .trim()
        .toUpperCase();
    return (raw == 'A' || raw == 'MODE_A') ? 'A' : 'B';
  }

  Future<void> _syncNativeSettings(
      {Map<String, dynamic>? settingsOverride}) async {
    try {
      final src = settingsOverride ?? _settings;
      await NativeBridge.syncSettings(
        backendBaseUrl: widget.api.baseUrl,
        watchPackages: _watchPackagesFromSettings(src),
        pollIntervalSeconds:
            _parsePositiveInt(src['poll_interval_seconds'], fallback: 60),
        approvalMode: _approvalModeFromSettings(src),
      );
    } catch (_) {
      // best-effort sync
    }
  }

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    try {
      final results = await Future.wait([
        widget.api.getSettings(),
        widget.api.watchStatus(),
        widget.api.getSelfProfile()
      ]);
      final s = results[0] as Map<String, dynamic>;
      final ws = results[1] as Map<String, dynamic>;
      final sp = results[2] as Map<String, dynamic>;
      final profile = (sp['profile'] is Map<String, dynamic>)
          ? (sp['profile'] as Map<String, dynamic>)
          : <String, dynamic>{};
      final modeRaw =
          (s['approval_mode'] ?? 'B').toString().trim().toUpperCase();
      setState(() {
        _settings = s;
        _modeA = modeRaw == 'A' || modeRaw == 'MODE_A';
        _watchRunning = ws['running'] == true;
        _selfProfile = profile;
        _selfHasProfile = sp['has_profile'] == true;
        _loading = false;
      });
      await _syncNativeSettings(settingsOverride: s);
    } catch (e) {
      setState(() => _loading = false);
      if (mounted) _toast(context, '加载失败: $e');
    }
  }

  Future<void> _openSelfProfileEditor() async {
    final displayCtl = TextEditingController(
      text: (_selfProfile['display_name'] ?? '我').toString(),
    );
    final sourceCtl = TextEditingController(
      text: (_selfProfile['source_text'] ?? '').toString(),
    );
    final analysisCtl = TextEditingController(
      text: (_selfProfile['analysis_text'] ?? '').toString(),
    );
    XFile? pickedImage;
    var busy = false;
    var status = '';

    await showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: C.bg2,
      shape: const RoundedRectangleBorder(
        borderRadius: BorderRadius.vertical(top: Radius.circular(24)),
      ),
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setSheet) => Padding(
          padding: EdgeInsets.only(
            left: 16,
            right: 16,
            top: 12,
            bottom: MediaQuery.of(ctx).viewInsets.bottom + 14,
          ),
          child: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Container(
                  margin: const EdgeInsets.only(bottom: 12),
                  width: 36,
                  height: 4,
                  decoration: BoxDecoration(
                    color: C.borderMd,
                    borderRadius: BorderRadius.circular(2),
                  ),
                ),
                const Text(
                  '编辑我的画像',
                  style: TextStyle(fontSize: 16, fontWeight: FontWeight.w700),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: displayCtl,
                  decoration: const InputDecoration(labelText: '昵称（可选）'),
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: sourceCtl,
                  maxLines: 4,
                  decoration: const InputDecoration(
                    labelText: '个人资料文本',
                    hintText: '输入你的性格、偏好、边界、聊天风格等',
                  ),
                ),
                const SizedBox(height: 10),
                Row(
                  children: [
                    FilledButton.icon(
                      onPressed: busy
                          ? null
                          : () async {
                              final img = await _selfPicker.pickImage(
                                  source: ImageSource.gallery);
                              if (img == null) return;
                              setSheet(() => pickedImage = img);
                            },
                      icon: const Icon(Icons.photo_library_outlined, size: 18),
                      label: const Text('上传图片'),
                    ),
                    const SizedBox(width: 10),
                    Expanded(
                      child: Text(
                        pickedImage == null
                            ? '未选择图片'
                            : '已选: ${pickedImage!.name}',
                        style: const TextStyle(fontSize: 12, color: C.text2),
                        overflow: TextOverflow.ellipsis,
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                Row(
                  children: [
                    OutlinedButton(
                      onPressed: busy
                          ? null
                          : () async {
                              final text = sourceCtl.text.trim();
                              if (text.isEmpty && pickedImage == null) {
                                setSheet(() => status = '请先输入文本或选择图片');
                                return;
                              }
                              setSheet(() {
                                busy = true;
                                status = 'AI 正在分析...';
                              });
                              try {
                                String? b64;
                                if (pickedImage != null) {
                                  final bytes = await File(pickedImage!.path)
                                      .readAsBytes();
                                  b64 = base64Encode(bytes);
                                }
                                final ret = await widget.api.analyzeSelfProfile(
                                  displayName: displayCtl.text.trim(),
                                  sourceText: text,
                                  imageBase64: b64,
                                );
                                analysisCtl.text =
                                    (ret['analysis_text'] ?? '').toString();
                                setSheet(() => status = '分析完成，可修改后保存');
                              } catch (e) {
                                setSheet(() => status =
                                    '分析失败: ${_friendlyNetworkError(e)}');
                              } finally {
                                setSheet(() => busy = false);
                              }
                            },
                      child: const Text('AI 分析'),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        status,
                        style: const TextStyle(fontSize: 12, color: C.text3),
                        overflow: TextOverflow.ellipsis,
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 10),
                TextField(
                  controller: analysisCtl,
                  maxLines: 8,
                  decoration: const InputDecoration(
                    labelText: '导师点评（可编辑）',
                    hintText: '点击“AI 分析”后会生成，也可手动编辑',
                  ),
                ),
                const SizedBox(height: 12),
                SizedBox(
                  width: double.infinity,
                  child: FilledButton(
                    onPressed: busy
                        ? null
                        : () async {
                            final analysis = analysisCtl.text.trim();
                            if (analysis.isEmpty) {
                              setSheet(() => status = '请先生成或填写导师点评');
                              return;
                            }
                            setSheet(() => busy = true);
                            try {
                              final ok = await widget.api.ping();
                              if (!ok) {
                                setSheet(() => status = '后端不可用，请检查服务器地址和连接');
                                return;
                              }
                              await widget.api.saveSelfProfile(
                                displayName: displayCtl.text.trim(),
                                sourceText: sourceCtl.text.trim(),
                                analysisText: analysis,
                              );
                              if (!mounted) return;
                              Navigator.pop(ctx);
                              await _load();
                              if (mounted) _toast(context, '自身画像已保存');
                            } catch (e) {
                              setSheet(() =>
                                  status = '保存失败: ${_friendlyNetworkError(e)}');
                            } finally {
                              setSheet(() => busy = false);
                            }
                          },
                    child: const Text('保存画像'),
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }

  Future<void> _toggleWatch() async {
    try {
      if (_watchRunning) {
        await widget.api.watchStop();
        setState(() => _watchRunning = false);
      } else {
        await widget.api.watchStart();
        setState(() => _watchRunning = true);
      }
      if (mounted)
        _toast(context, _watchRunning ? '📡 OCR轮询已启动' : '⏸ OCR轮询已停止');
    } catch (e) {
      if (mounted) _toast(context, '操作失败: $e');
    }
  }

  Future<void> _setMode(bool isA) async {
    setState(() => _modeA = isA);
    try {
      await widget.api.putSettings({'approval_mode': isA ? 'A' : 'B'});
      _settings['approval_mode'] = isA ? 'A' : 'B';
      await _syncNativeSettings();
      if (mounted) _toast(context, '已切换到模式${isA ? "A" : "B"}');
    } catch (e) {
      if (mounted) _toast(context, '保存失败: $e');
    }
  }

  Future<void> _editServerUrl() async {
    final ctrl = TextEditingController(text: widget.api.baseUrl);
    final ok = await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
              backgroundColor: C.bg2,
              title: const Text('服务器地址'),
              content: TextField(
                  controller: ctrl,
                  decoration:
                      const InputDecoration(hintText: 'http://127.0.0.1:8080'),
                  autofocus: true),
              actions: [
                TextButton(
                    onPressed: () => Navigator.pop(ctx, false),
                    child: const Text('取消', style: TextStyle(color: C.text2))),
                TextButton(
                    onPressed: () => Navigator.pop(ctx, true),
                    child: const Text('保存', style: TextStyle(color: C.gold))),
              ],
            ));
    if (ok == true && ctrl.text.trim().isNotEmpty) {
      widget.api.baseUrl = ctrl.text.trim();
      await _syncNativeSettings();
      _toast(context, '已更新');
    }
  }

  Future<void> _editPollInterval() async {
    final raw = _settings['poll_interval_seconds'];
    final current =
        raw is num ? raw.toInt() : int.tryParse(raw?.toString() ?? '') ?? 60;
    final ctrl = TextEditingController(text: current.toString());
    final ok = await showDialog<bool>(
        context: context,
        builder: (ctx) => AlertDialog(
              backgroundColor: C.bg2,
              title: const Text('轮询间隔（秒）'),
              content: TextField(
                controller: ctrl,
                keyboardType: TextInputType.number,
                inputFormatters: [FilteringTextInputFormatter.digitsOnly],
                decoration: const InputDecoration(hintText: '1 - 120'),
                autofocus: true,
              ),
              actions: [
                TextButton(
                    onPressed: () => Navigator.pop(ctx, false),
                    child: const Text('取消', style: TextStyle(color: C.text2))),
                TextButton(
                    onPressed: () => Navigator.pop(ctx, true),
                    child: const Text('保存', style: TextStyle(color: C.gold))),
              ],
            ));
    if (ok != true) return;
    final parsed = int.tryParse(ctrl.text.trim());
    if (parsed == null || parsed < 1 || parsed > 120) {
      if (mounted) _toast(context, '请输入 1-120 之间的整数');
      return;
    }
    try {
      await widget.api.putSettings({'poll_interval_seconds': parsed});
      if (!mounted) return;
      setState(() => _settings['poll_interval_seconds'] = parsed);
      await _syncNativeSettings();
      _toast(context, '轮询间隔已更新为 ${parsed}s');
    } catch (e) {
      if (mounted) _toast(context, '保存失败: ${_friendlyNetworkError(e)}');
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
    final interval = _settings['poll_interval_seconds'] ?? 60;
    final vm = (_settings['vision_model'] ?? 'GLM-4.6V').toString();
    final vp = (_settings['vision_provider'] ?? 'Z.AI').toString();
    final selfTitle = (_selfProfile['display_name'] ?? '我的画像').toString();
    final selfAnalysis =
        (_selfProfile['analysis_text'] ?? '').toString().trim();
    final selfLine1 = selfAnalysis.isEmpty
        ? '未建档：建议先输入文本或上传图片'
        : selfAnalysis.split('\n').first.trim();
    final selfLine2 = selfAnalysis.isEmpty
        ? '建档后才能获得最佳回复效果'
        : (selfAnalysis.length > 42
            ? '${selfAnalysis.substring(0, 42)}...'
            : selfAnalysis);

    return Scaffold(
      body: SafeArea(
        child: Column(children: [
          // Header
          Container(
            height: 58,
            color: C.bg,
            padding: const EdgeInsets.symmetric(horizontal: 20),
            child: Row(children: [
              ShaderMask(
                shaderCallback: (r) =>
                    const LinearGradient(colors: [C.gold, C.rose])
                        .createShader(r),
                child: const Text('灵',
                    style: TextStyle(
                        fontFamily: 'serif',
                        fontSize: 28,
                        fontStyle: FontStyle.italic,
                        fontWeight: FontWeight.w600,
                        color: Colors.white)),
              ),
              const SizedBox(width: 12),
              Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: const [
                    Text('设置',
                        style: TextStyle(
                            fontSize: 17,
                            fontWeight: FontWeight.w600,
                            letterSpacing: -0.3,
                            color: C.text)),
                    Text('AI 助手配置',
                        style: TextStyle(fontSize: 12, color: C.text2)),
                  ]),
            ]),
          ),

          Expanded(
            child: _loading
                ? const Center(child: CircularProgressIndicator(color: C.gold))
                : RefreshIndicator(
                    color: C.gold,
                    backgroundColor: C.bg2,
                    onRefresh: _load,
                    child: ListView(
                        padding: const EdgeInsets.only(bottom: 40),
                        children: [
                          if (!_selfHasProfile && !_selfHintDismissed)
                            Container(
                              margin: const EdgeInsets.fromLTRB(16, 16, 16, 8),
                              padding: const EdgeInsets.all(14),
                              decoration: BoxDecoration(
                                color: C.bg2,
                                borderRadius: BorderRadius.circular(16),
                                border: Border.all(color: C.goldDim),
                              ),
                              child: Row(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  const Text('💡',
                                      style: TextStyle(fontSize: 18)),
                                  const SizedBox(width: 8),
                                  Expanded(
                                    child: Column(
                                      crossAxisAlignment:
                                          CrossAxisAlignment.start,
                                      children: [
                                        const Text(
                                          '建议先完成“我的画像”建档',
                                          style: TextStyle(
                                            fontSize: 14,
                                            fontWeight: FontWeight.w700,
                                            color: C.text,
                                          ),
                                        ),
                                        const SizedBox(height: 4),
                                        const Text(
                                          '你可以输入文字或上传图片生成导师点评。建档后聊天回复会更贴合你。',
                                          style: TextStyle(
                                              fontSize: 12.5, color: C.text2),
                                        ),
                                        const SizedBox(height: 8),
                                        Wrap(
                                          spacing: 8,
                                          children: [
                                            FilledButton(
                                              onPressed: _openSelfProfileEditor,
                                              child: const Text('立即建档'),
                                            ),
                                            OutlinedButton(
                                              onPressed: () => setState(() =>
                                                  _selfHintDismissed = true),
                                              child: const Text('稍后再来'),
                                            ),
                                          ],
                                        ),
                                      ],
                                    ),
                                  ),
                                ],
                              ),
                            ),

                          // Self card
                          Container(
                            margin: const EdgeInsets.fromLTRB(16, 16, 16, 8),
                            padding: const EdgeInsets.all(16),
                            decoration: BoxDecoration(
                              color: C.bg2,
                              borderRadius: BorderRadius.circular(20),
                              border: Border.all(color: C.borderMd),
                            ),
                            child: Row(children: [
                              Container(
                                  width: 48,
                                  height: 48,
                                  decoration: BoxDecoration(
                                      borderRadius: BorderRadius.circular(14),
                                      color: C.bg3),
                                  child: const Center(
                                      child: Text('😊',
                                          style: TextStyle(fontSize: 22)))),
                              const SizedBox(width: 14),
                              Expanded(
                                  child: Column(
                                      crossAxisAlignment:
                                          CrossAxisAlignment.start,
                                      children: [
                                    Text(selfTitle,
                                        style: const TextStyle(
                                            fontSize: 15,
                                            fontWeight: FontWeight.w600,
                                            color: C.text)),
                                    const SizedBox(height: 2),
                                    Text(selfLine1,
                                        style: const TextStyle(
                                            fontSize: 12.5, color: C.text2)),
                                    Text(selfLine2,
                                        maxLines: 1,
                                        overflow: TextOverflow.ellipsis,
                                        style: const TextStyle(
                                            fontSize: 12.5, color: C.text2)),
                                  ])),
                              GestureDetector(
                                onTap: _openSelfProfileEditor,
                                child: Container(
                                    width: 36,
                                    height: 36,
                                    decoration: BoxDecoration(
                                        borderRadius: BorderRadius.circular(10),
                                        color: C.bg3),
                                    child: const Center(
                                        child: Text('✏️',
                                            style: TextStyle(fontSize: 16)))),
                              ),
                            ]),
                          ),

                          // Mode selector
                          _SectionLabel('工作模式'),
                          Container(
                            margin: const EdgeInsets.symmetric(horizontal: 16),
                            padding: const EdgeInsets.all(16),
                            decoration: BoxDecoration(
                              color: C.bg2,
                              borderRadius: BorderRadius.circular(16),
                              border: Border.all(color: C.border),
                            ),
                            child: Column(children: [
                              // Toggle pills
                              Container(
                                height: 44,
                                decoration: BoxDecoration(
                                    color: C.bg3,
                                    borderRadius: BorderRadius.circular(12)),
                                child: Row(children: [
                                  Expanded(
                                      child: GestureDetector(
                                    onTap: () => _setMode(true),
                                    child: AnimatedContainer(
                                      duration:
                                          const Duration(milliseconds: 200),
                                      margin: const EdgeInsets.all(4),
                                      decoration: BoxDecoration(
                                        gradient: _modeA
                                            ? const LinearGradient(
                                                colors: [C.gold, C.rose])
                                            : null,
                                        borderRadius: BorderRadius.circular(9),
                                      ),
                                      child: Center(
                                          child: Text('模式A · 自动填入',
                                              style: TextStyle(
                                                  fontSize: 13,
                                                  fontWeight: FontWeight.w600,
                                                  color: _modeA
                                                      ? C.bg
                                                      : C.text3))),
                                    ),
                                  )),
                                  Expanded(
                                      child: GestureDetector(
                                    onTap: () => _setMode(false),
                                    child: AnimatedContainer(
                                      duration:
                                          const Duration(milliseconds: 200),
                                      margin: const EdgeInsets.all(4),
                                      decoration: BoxDecoration(
                                        color: !_modeA ? C.bg4 : null,
                                        borderRadius: BorderRadius.circular(9),
                                      ),
                                      child: Center(
                                          child: Text('模式B · 审阅发送',
                                              style: TextStyle(
                                                  fontSize: 13,
                                                  fontWeight: FontWeight.w600,
                                                  color: !_modeA
                                                      ? C.text
                                                      : C.text3))),
                                    ),
                                  )),
                                ]),
                              ),
                              const SizedBox(height: 12),
                              RichText(
                                  text: TextSpan(
                                children: [
                                  TextSpan(
                                      text: _modeA ? '模式A' : '模式B',
                                      style: const TextStyle(
                                          color: C.text2,
                                          fontSize: 12.5,
                                          fontWeight: FontWeight.w600)),
                                  TextSpan(
                                    text: _modeA
                                        ? '：检测到新消息后自动生成AI回复并填入输入框，你直接点发送即可。'
                                        : '：AI生成建议后等待你审阅，确认后再填入并发送，全程你把控节奏。',
                                    style: const TextStyle(
                                        color: C.text3,
                                        fontSize: 12.5,
                                        height: 1.6),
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
                              color: C.bg2,
                              borderRadius: BorderRadius.circular(16),
                              border: Border.all(color: C.border),
                            ),
                            child: Column(children: [
                              _SettingRow(
                                iconEmoji: '🔌',
                                iconBg: C.gold.withOpacity(0.1),
                                title: '服务器地址',
                                subtitle: widget.api.baseUrl,
                                trailing: const Icon(
                                    Icons.chevron_right_rounded,
                                    color: C.text3,
                                    size: 18),
                                onTap: _editServerUrl,
                              ),
                              _SettingRow(
                                iconEmoji: '👁️',
                                iconBg: C.rose.withOpacity(0.1),
                                title: '视觉识别',
                                subtitle: '$vm · $vp',
                                trailing: const SizedBox(),
                              ),
                              _SettingRow(
                                iconEmoji: '⏱️',
                                iconBg: const Color(0x1A60A5FA),
                                title: '轮询间隔',
                                subtitle: '$interval 秒',
                                trailing: const Icon(
                                    Icons.chevron_right_rounded,
                                    color: C.text3,
                                    size: 18),
                                onTap: _editPollInterval,
                                isLast: true,
                              ),
                            ]),
                          ),

                          // About
                          _SectionLabel('关于'),
                          Container(
                            margin: const EdgeInsets.symmetric(horizontal: 16),
                            decoration: BoxDecoration(
                              color: C.bg2,
                              borderRadius: BorderRadius.circular(16),
                              border: Border.all(color: C.border),
                            ),
                            child: _SettingRow(
                              iconEmoji: '✦',
                              iconBg: C.gold.withOpacity(0.1),
                              title: '版本',
                              subtitle: 'v1.0.0',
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
    required this.iconEmoji,
    required this.iconBg,
    required this.title,
    required this.subtitle,
    required this.trailing,
    this.onTap,
    this.isLast = false,
  });
  @override
  Widget build(BuildContext context) => GestureDetector(
        onTap: onTap,
        child: Container(
          padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 13),
          decoration: isLast
              ? null
              : const BoxDecoration(
                  border: Border(bottom: BorderSide(color: C.border))),
          child: Row(children: [
            Container(
                width: 36,
                height: 36,
                decoration: BoxDecoration(
                    color: iconBg, borderRadius: BorderRadius.circular(10)),
                child: Center(
                    child:
                        Text(iconEmoji, style: const TextStyle(fontSize: 17)))),
            const SizedBox(width: 12),
            Expanded(
                child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                  Text(title,
                      style: const TextStyle(fontSize: 14, color: C.text)),
                  Text(subtitle,
                      style: const TextStyle(fontSize: 12, color: C.text3)),
                ])),
            trailing,
          ]),
        ),
      );
}
