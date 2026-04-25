import 'package:flutter/material.dart';

import 'profiles_screen.dart';

class HomeScreen extends StatelessWidget {
  const HomeScreen({super.key});

  @override
  Widget build(BuildContext context) =>
      const ProfilesScreen(showDashboardHeader: true);
}
