class Approval {
  final int turnId;
  final String profileId;
  final String profileName;
  final String latestMessage;
  final List<String> drafts;
  final String status; // pending | approved | rejected
  final DateTime createdAt;

  const Approval({
    required this.turnId,
    required this.profileId,
    required this.profileName,
    required this.latestMessage,
    required this.drafts,
    required this.status,
    required this.createdAt,
  });

  factory Approval.fromJson(Map<String, dynamic> j) {
    final rawDrafts = j['drafts'] as List? ?? [];
    return Approval(
      turnId: (j['turn_id'] as num).toInt(),
      profileId: j['profile_id'] as String? ?? '',
      profileName: j['profile_name'] as String? ?? j['profile_id'] as String? ?? '?',
      latestMessage: j['latest_message'] as String? ?? '',
      drafts: rawDrafts.map((d) {
        if (d is String) return d;
        if (d is Map) return d['text'] as String? ?? d.toString();
        return d.toString();
      }).toList(),
      status: j['status'] as String? ?? 'pending',
      createdAt: j['created_at'] != null
          ? DateTime.tryParse(j['created_at'] as String) ?? DateTime.now()
          : DateTime.now(),
    );
  }

  bool get isPending => status == 'pending';
}
