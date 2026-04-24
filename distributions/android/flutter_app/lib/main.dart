import 'package:flutter/material.dart';

import 'screens/home_screen.dart';

void main() => runApp(const SocialAssistantApp());

class SocialAssistantApp extends StatelessWidget {
  const SocialAssistantApp({super.key});

  @override
  Widget build(BuildContext context) => MaterialApp(
        title: 'Social Assistant',
        theme: ThemeData(
          colorScheme: ColorScheme.fromSeed(
            seedColor: const Color(0xFFFF7EB3),
          ),
          useMaterial3: true,
        ),
        home: const HomeScreen(),
      );
}
