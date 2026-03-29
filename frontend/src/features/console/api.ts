import { getJson, sendJson } from '../../lib/http';

export type ProfileOption = {
  contact_key: string;
  contact_name?: string;
};

export type ApprovalItem = {
  turn_id: number;
  profile_id: string;
  suggested_reply: string;
  strategy_tag?: string;
  generation_source?: string;
  created_at?: string;
  coach_reason?: string;
};

export type ProfileDetail = {
  profile_id: string;
  dossier?: {
    display_name?: string;
    analysis_text?: string;
  };
  recent_turns?: Array<{
    incoming_text?: string;
    suggested_reply?: string;
    final_reply?: string;
  }>;
};

export function getProfiles() {
  return getJson<{ items: ProfileOption[] }>('/profiles?limit=100');
}

export function getApprovals(profileId: string) {
  const query = profileId ? `?profile_id=${encodeURIComponent(profileId)}` : '';
  return getJson<{ items: ApprovalItem[] }>(`/approvals${query}`);
}

export function getProfileDetail(profileId: string) {
  return getJson<ProfileDetail>(`/profiles/${encodeURIComponent(profileId)}/detail?limit=20`);
}

export function approveTurn(turnId: number, profileId: string, finalReply: string, aiDraft: string) {
  return sendJson<{ approval_recorded: boolean; sample_count: number }>(`/approvals/${turnId}/approve`, 'POST', {
    profile_id: profileId,
    final_reply: finalReply,
    ai_draft: aiDraft,
  });
}

export function rejectTurn(turnId: number, profileId: string) {
  return sendJson<{ ok: boolean; new_turn_id?: number }>(`/approvals/${turnId}/reject-regenerate`, 'POST', {
    profile_id: profileId,
  });
}
