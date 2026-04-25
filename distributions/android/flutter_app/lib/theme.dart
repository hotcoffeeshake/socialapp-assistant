import 'package:flutter/material.dart';
import 'package:google_fonts/google_fonts.dart';

class C {
  static const bg = Color(0xFF09090F);
  static const bg1 = Color(0xFF0E0E18);
  static const bg2 = Color(0xFF13131C);
  static const bg3 = Color(0xFF1A1A27);
  static const bg4 = Color(0xFF222233);
  static const surface = bg2;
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

ThemeData buildTheme() {
  final base = ThemeData.dark();
  final titleStyle = GoogleFonts.notoSerifSc(
    color: C.text,
    fontSize: 18,
    fontWeight: FontWeight.w700,
  );
  return base.copyWith(
    useMaterial3: true,
    scaffoldBackgroundColor: C.bg,
    colorScheme: const ColorScheme.dark(
      surface: C.bg1,
      primary: C.gold,
      secondary: C.rose,
      onPrimary: C.bg,
      onSurface: C.text,
      error: C.err,
    ),
    appBarTheme: AppBarTheme(
      backgroundColor: C.bg1,
      surfaceTintColor: Colors.transparent,
      elevation: 0,
      centerTitle: false,
      titleTextStyle: titleStyle,
      iconTheme: const IconThemeData(color: C.text2),
    ),
    cardTheme: CardThemeData(
      color: C.bg2,
      elevation: 0,
      margin: EdgeInsets.zero,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(18),
        side: const BorderSide(color: C.border),
      ),
    ),
    dividerColor: C.border,
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: C.bg3,
      border: OutlineInputBorder(
        borderRadius: BorderRadius.circular(14),
        borderSide: const BorderSide(color: C.border),
      ),
      enabledBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(14),
        borderSide: const BorderSide(color: C.border),
      ),
      focusedBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(14),
        borderSide: const BorderSide(color: C.gold, width: 1.4),
      ),
      labelStyle: const TextStyle(color: C.text2, fontSize: 13),
      hintStyle: const TextStyle(color: C.text3, fontSize: 13),
      contentPadding: const EdgeInsets.symmetric(horizontal: 14, vertical: 13),
    ),
    snackBarTheme: SnackBarThemeData(
      backgroundColor: C.bg3,
      contentTextStyle: const TextStyle(color: C.text),
      behavior: SnackBarBehavior.floating,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
    ),
    chipTheme: base.chipTheme.copyWith(
      backgroundColor: C.bg3,
      selectedColor: C.rose.withOpacity(0.18),
      labelStyle: const TextStyle(color: C.text2, fontSize: 12),
      side: const BorderSide(color: C.borderMd),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(999)),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
        foregroundColor: C.gold,
        side: const BorderSide(color: C.borderMd),
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
      ),
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(
        backgroundColor: C.gold,
        foregroundColor: C.bg,
        padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 14),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
      ),
    ),
    floatingActionButtonTheme: const FloatingActionButtonThemeData(
      backgroundColor: C.gold,
      foregroundColor: C.bg,
    ),
  );
}
