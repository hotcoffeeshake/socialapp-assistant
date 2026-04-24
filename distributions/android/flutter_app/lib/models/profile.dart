import 'package:characters/characters.dart';

class Profile {
  final String id;
  final String displayName;
  final String? relationshipStage;
  final List<String> tags;
  final DateTime createdAt;
  final DateTime lastActiveAt;

  const Profile({
    required this.id,
    required this.displayName,
    this.relationshipStage,
    this.tags = const [],
    required this.createdAt,
    required this.lastActiveAt,
  });

  Map<String, dynamic> toJson() => {
        'id': id,
        'display_name': displayName,
        'relationship_stage': relationshipStage,
        'tags': tags,
        'created_at': createdAt.toIso8601String(),
        'last_active_at': lastActiveAt.toIso8601String(),
      };

  factory Profile.fromJson(Map<String, dynamic> j) => Profile(
        id: j['id'] as String,
        displayName: j['display_name'] as String,
        relationshipStage: j['relationship_stage'] as String?,
        tags: (j['tags'] as List?)?.cast<String>() ?? const [],
        createdAt: DateTime.parse(j['created_at'] as String),
        lastActiveAt: DateTime.parse(j['last_active_at'] as String),
      );

  Profile copyWith({
    String? displayName,
    String? relationshipStage,
    List<String>? tags,
    DateTime? lastActiveAt,
  }) {
    return Profile(
      id: id,
      displayName: displayName ?? this.displayName,
      relationshipStage: relationshipStage ?? this.relationshipStage,
      tags: tags ?? this.tags,
      createdAt: createdAt,
      lastActiveAt: lastActiveAt ?? this.lastActiveAt,
    );
  }

  String get initials {
    final t = displayName.trim();
    return t.isEmpty ? '?' : t.characters.first.toUpperCase();
  }
}
