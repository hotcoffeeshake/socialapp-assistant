import 'package:flutter/material.dart';
import 'package:google_fonts/google_fonts.dart';

// ── Colour tokens (mirrors ai_dating_ui.html CSS variables) ──────────────────
class AppColors {
  static const bg = Color(0xFF09090F);
  static const bg1 = Color(0xFF0E0E18);
  static const bg2 = Color(0xFF13131C);
  static const bg3 = Color(0xFF1A1A27);
  static const bg4 = Color(0xFF222233);

  static const border = Color(0x12FFFFFF);
  static const borderMd = Color(0x1FFFFFFF);

  static const gold = Color(0xFFE8A050);
  static const goldDim = Color(0xFFC4843A);
  static const goldGlow = Color(0x2EE8A050);

  static const rose = Color(0xFFD06585);
  static const roseDim = Color(0xFFA84E6A);
  static const roseGlow = Color(0x2ED06585);

  static const text = Color(0xFFEDE9F7);
  static const text2 = Color(0xFFA09DB8);
  static const text3 = Color(0xFF5E5C74);

  // Semantic
  static const success = Color(0xFF4CAF82);
  static const error = Color(0xFFCF6679);
}

// ── Text styles ───────────────────────────────────────────────────────────────
class AppText {
  // Display: Fraunces italic (logo, hero headings)
  static TextStyle display(double size, {Color? color, FontWeight? weight}) =>
      GoogleFonts.fraunces(
        fontSize: size,
        fontStyle: FontStyle.italic,
        fontWeight: weight ?? FontWeight.w700,
        color: color ?? AppColors.text,
      );

  // UI: Plus Jakarta Sans (everything else)
  static TextStyle ui(double size, {Color? color, FontWeight? weight}) =>
      GoogleFonts.plusJakartaSans(
        fontSize: size,
        fontWeight: weight ?? FontWeight.w400,
        color: color ?? AppColors.text,
      );
}

// ── Theme ─────────────────────────────────────────────────────────────────────
ThemeData buildAppTheme() {
  final base = ThemeData.dark();
  return base.copyWith(
    scaffoldBackgroundColor: AppColors.bg,
    colorScheme: base.colorScheme.copyWith(
      surface: AppColors.bg1,
      primary: AppColors.gold,
      secondary: AppColors.rose,
      onPrimary: AppColors.bg,
      onSurface: AppColors.text,
      error: AppColors.error,
    ),
    appBarTheme: AppBarTheme(
      backgroundColor: AppColors.bg1,
      surfaceTintColor: Colors.transparent,
      elevation: 0,
      titleTextStyle: AppText.ui(17, weight: FontWeight.w600),
      iconTheme: const IconThemeData(color: AppColors.text2),
    ),
    cardTheme: CardTheme(
      color: AppColors.bg2,
      elevation: 0,
      shape: RoundedRectangleBorder(
        borderRadius: BorderRadius.circular(16),
        side: const BorderSide(color: AppColors.border),
      ),
      margin: EdgeInsets.zero,
    ),
    dividerColor: AppColors.border,
    textButtonTheme: TextButtonThemeData(
      style: TextButton.styleFrom(foregroundColor: AppColors.gold),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: AppColors.bg3,
      border: OutlineInputBorder(
        borderRadius: BorderRadius.circular(12),
        borderSide: const BorderSide(color: AppColors.border),
      ),
      enabledBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(12),
        borderSide: const BorderSide(color: AppColors.border),
      ),
      focusedBorder: OutlineInputBorder(
        borderRadius: BorderRadius.circular(12),
        borderSide: const BorderSide(color: AppColors.gold, width: 1.5),
      ),
      labelStyle: AppText.ui(14, color: AppColors.text2),
      hintStyle: AppText.ui(14, color: AppColors.text3),
      contentPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
    ),
    snackBarTheme: SnackBarThemeData(
      backgroundColor: AppColors.bg3,
      contentTextStyle: AppText.ui(14),
      behavior: SnackBarBehavior.floating,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
    ),
  );
}
