import 'package:flutter/material.dart';
import 'package:flutter/services.dart';

import 'screens/history_screen.dart';
import 'screens/home_screen.dart';
import 'screens/settings_screen.dart';
import 'theme.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await SystemChrome.setPreferredOrientations([DeviceOrientation.portraitUp]);
  SystemChrome.setSystemUIOverlayStyle(
    const SystemUiOverlayStyle(
      statusBarColor: Colors.transparent,
      statusBarIconBrightness: Brightness.light,
      systemNavigationBarColor: C.bg1,
      systemNavigationBarIconBrightness: Brightness.light,
    ),
  );
  runApp(const SocialAssistantApp());
}

class SocialAssistantApp extends StatelessWidget {
  const SocialAssistantApp({super.key});

  @override
  Widget build(BuildContext context) => MaterialApp(
        title: '灵 · Social Assistant',
        debugShowCheckedModeBanner: false,
        theme: buildTheme(),
        home: const Shell(),
      );
}

class Shell extends StatefulWidget {
  const Shell({super.key});

  @override
  State<Shell> createState() => _ShellState();
}

class _ShellState extends State<Shell> {
  int _index = 0;

  @override
  Widget build(BuildContext context) {
    const screens = [
      HomeScreen(),
      HistoryScreen(),
      SettingsScreen(),
    ];
    return Scaffold(
      body: IndexedStack(index: _index, children: screens),
      bottomNavigationBar: _BottomNav(
        index: _index,
        badge: 0,
        onTap: (value) => setState(() => _index = value),
      ),
    );
  }
}

class _BottomNav extends StatelessWidget {
  const _BottomNav({
    required this.index,
    required this.badge,
    required this.onTap,
  });

  final int index;
  final int badge;
  final ValueChanged<int> onTap;

  @override
  Widget build(BuildContext context) {
    final items = [
      (Icons.people_outline_rounded, Icons.people_rounded, '档案'),
      (Icons.history_outlined, Icons.history_rounded, '历史'),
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
            children: List.generate(items.length, (itemIndex) {
              final item = items[itemIndex];
              final selected = itemIndex == index;
              return Expanded(
                child: GestureDetector(
                  behavior: HitTestBehavior.opaque,
                  onTap: () => onTap(itemIndex),
                  child: Stack(
                    alignment: Alignment.center,
                    children: [
                      if (selected)
                        Positioned(
                          top: 0,
                          left: (MediaQuery.of(context).size.width /
                                      items.length -
                                  28) /
                              2,
                          child: Container(
                            width: 28,
                            height: 2.5,
                            decoration: BoxDecoration(
                              gradient: const LinearGradient(
                                colors: [C.gold, C.rose],
                              ),
                              borderRadius: BorderRadius.circular(3),
                            ),
                          ),
                        ),
                      Column(
                        mainAxisAlignment: MainAxisAlignment.center,
                        children: [
                          AnimatedSwitcher(
                            duration: const Duration(milliseconds: 160),
                            child: Icon(
                              selected ? item.$2 : item.$1,
                              key: ValueKey(selected),
                              color: selected ? C.gold : C.text3,
                              size: 23,
                            ),
                          ),
                          const SizedBox(height: 4),
                          Text(
                            item.$3,
                            style: TextStyle(
                              fontSize: 10.5,
                              color: selected ? C.gold : C.text3,
                              fontWeight:
                                  selected ? FontWeight.w600 : FontWeight.w400,
                              letterSpacing: 0.2,
                            ),
                          ),
                        ],
                      ),
                      if (itemIndex == 1 && badge > 0)
                        Positioned(
                          top: 8,
                          right: (MediaQuery.of(context).size.width /
                                      items.length) /
                                  2 -
                              18,
                          child: Container(
                            padding: const EdgeInsets.symmetric(horizontal: 4),
                            constraints: const BoxConstraints(
                              minWidth: 17,
                              minHeight: 17,
                            ),
                            decoration: BoxDecoration(
                              color: C.rose,
                              borderRadius: BorderRadius.circular(9),
                              border: Border.all(color: C.bg1, width: 2),
                            ),
                            child: Text(
                              '$badge',
                              textAlign: TextAlign.center,
                              style: const TextStyle(
                                fontSize: 10,
                                fontWeight: FontWeight.w700,
                                color: Colors.white,
                              ),
                            ),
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
