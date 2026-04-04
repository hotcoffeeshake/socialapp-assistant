class Profile {
  final String profileId;
  final String displayName;
  final String? dossierText;
  final List<String> icebreakers;
  final DateTime? updatedAt;

  const Profile({
    required this.profileId,
    required this.displayName,
    this.dossierText,
    this.icebreakers = const [],
    this.updatedAt,
  });

  factory Profile.fromJson(Map<String, dynamic> j) {
    final rawIce = j['icebreakers'] as List? ?? [];
    return Profile(
      profileId: j['profile_id'] as String? ?? '',
      displayName: j['display_name'] as String? ?? j['profile_id'] as String? ?? '?',
      dossierText: j['dossier_text'] as String?,
      icebreakers: rawIce.map((i) {
        if (i is String) return i;
        if (i is Map) return i['text'] as String? ?? i.toString();
        return i.toString();
      }).toList(),
      updatedAt: j['updated_at'] != null
          ? DateTime.tryParse(j['updated_at'] as String)
          : null,
    );
  }

  String get initials {
    final parts = displayName.trim().split(RegExp(r'\s+'));
    if (parts.length >= 2) return '${parts[0][0]}${parts[1][0]}'.toUpperCase();
    if (displayName.isNotEmpty) return displayName[0].toUpperCase();
    return '?';
  }
}
