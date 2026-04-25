import 'package:characters/characters.dart';

class Icebreaker {
  final String draft;
  final String reason;
  final String style;

  const Icebreaker({
    required this.draft,
    required this.reason,
    required this.style,
  });

  Map<String, dynamic> toJson() => {
        'draft': draft,
        'reason': reason,
        'style': style,
      };

  factory Icebreaker.fromJson(Map<String, dynamic> json) => Icebreaker(
        draft: (json['draft'] ?? json['text'] ?? '').toString(),
        reason: (json['reason'] ?? '').toString(),
        style: (json['style'] ?? '').toString(),
      );
}

class Profile {
  final String id;
  final String displayName;
  final String? relationshipStage;
  final List<String> tags;
  final DateTime createdAt;
  final DateTime lastActiveAt;
  final List<String> personalityTags;
  final List<String> interestTags;
  final String commStyle;
  final String riskNotes;
  final String suggestedStrategy;
  final List<Icebreaker> icebreakers;
  final String interactionGuide;
  final String latestReview;
  final DateTime? reviewedAt;

  const Profile({
    required this.id,
    required this.displayName,
    this.relationshipStage,
    this.tags = const [],
    required this.createdAt,
    required this.lastActiveAt,
    this.personalityTags = const [],
    this.interestTags = const [],
    this.commStyle = '',
    this.riskNotes = '',
    this.suggestedStrategy = '',
    this.icebreakers = const [],
    this.interactionGuide = '',
    this.latestReview = '',
    this.reviewedAt,
  });

  Map<String, dynamic> toJson() => {
        'id': id,
        'display_name': displayName,
        'relationship_stage': relationshipStage,
        'tags': tags,
        'created_at': createdAt.toIso8601String(),
        'last_active_at': lastActiveAt.toIso8601String(),
        'personality_tags': personalityTags,
        'interest_tags': interestTags,
        'comm_style': commStyle,
        'risk_notes': riskNotes,
        'suggested_strategy': suggestedStrategy,
        'icebreakers': icebreakers.map((item) => item.toJson()).toList(),
        'interaction_guide': interactionGuide,
        'latest_review': latestReview,
        'reviewed_at': reviewedAt?.toIso8601String(),
      };

  factory Profile.fromJson(Map<String, dynamic> j) {
    final now = DateTime.now().toUtc();
    final createdAt = _parseDateTime(j['created_at']) ?? now;
    final lastActiveAt =
        _parseDateTime(j['last_active_at'] ?? j['updated_at']) ?? createdAt;
    return Profile(
      id: (j['id'] ?? j['profile_id'] ?? '').toString(),
      displayName: (j['display_name'] ?? j['profile_id'] ?? '?').toString(),
      relationshipStage: _nullableString(j['relationship_stage']),
      tags: _stringList(j['tags']),
      createdAt: createdAt,
      lastActiveAt: lastActiveAt,
      personalityTags: _stringList(j['personality_tags']),
      interestTags: _stringList(j['interest_tags']),
      commStyle: _nullableString(j['comm_style']) ?? '',
      riskNotes: _nullableString(j['risk_notes']) ?? '',
      suggestedStrategy: _nullableString(j['suggested_strategy']) ?? '',
      icebreakers: _icebreakerList(j['icebreakers']),
      interactionGuide: _nullableString(j['interaction_guide']) ?? '',
      latestReview: _nullableString(j['latest_review']) ?? '',
      reviewedAt: _parseDateTime(j['reviewed_at']),
    );
  }

  Profile copyWith({
    String? displayName,
    String? relationshipStage,
    List<String>? tags,
    DateTime? lastActiveAt,
    List<String>? personalityTags,
    List<String>? interestTags,
    String? commStyle,
    String? riskNotes,
    String? suggestedStrategy,
    List<Icebreaker>? icebreakers,
    String? interactionGuide,
    String? latestReview,
    DateTime? reviewedAt,
  }) {
    return Profile(
      id: id,
      displayName: displayName ?? this.displayName,
      relationshipStage: relationshipStage ?? this.relationshipStage,
      tags: tags ?? this.tags,
      createdAt: createdAt,
      lastActiveAt: lastActiveAt ?? this.lastActiveAt,
      personalityTags: personalityTags ?? this.personalityTags,
      interestTags: interestTags ?? this.interestTags,
      commStyle: commStyle ?? this.commStyle,
      riskNotes: riskNotes ?? this.riskNotes,
      suggestedStrategy: suggestedStrategy ?? this.suggestedStrategy,
      icebreakers: icebreakers ?? this.icebreakers,
      interactionGuide: interactionGuide ?? this.interactionGuide,
      latestReview: latestReview ?? this.latestReview,
      reviewedAt: reviewedAt ?? this.reviewedAt,
    );
  }

  String get initials {
    final t = displayName.trim();
    return t.isEmpty ? '?' : t.characters.first.toUpperCase();
  }
}

DateTime? _parseDateTime(dynamic raw) {
  if (raw is String && raw.trim().isNotEmpty) {
    return DateTime.tryParse(raw)?.toUtc();
  }
  return null;
}

String? _nullableString(dynamic raw) {
  if (raw == null) {
    return null;
  }
  final value = raw.toString().trim();
  if (value.isEmpty || value == 'null') {
    return null;
  }
  return value;
}

List<String> _stringList(dynamic raw) {
  if (raw is! List) {
    return const [];
  }
  return raw
      .map((item) => item?.toString().trim() ?? '')
      .where((item) => item.isNotEmpty)
      .toList();
}

List<Icebreaker> _icebreakerList(dynamic raw) {
  if (raw is! List) {
    return const [];
  }
  return raw
      .map((item) {
        if (item is Map<String, dynamic>) {
          return Icebreaker.fromJson(item);
        }
        if (item is Map) {
          return Icebreaker.fromJson(Map<String, dynamic>.from(item));
        }
        if (item is String) {
          return Icebreaker(draft: item, reason: '', style: '');
        }
        return null;
      })
      .whereType<Icebreaker>()
      .toList();
}
