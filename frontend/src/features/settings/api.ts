import { getJson, sendForm, sendJson } from '../../lib/http';

export type VisionSettings = {
  ocr_provider?: string | null;
  vision_provider?: string | null;
  vision_base_url?: string | null;
  vision_model?: string | null;
  vision_timeout?: number | null;
  vision_insecure_skip_verify?: boolean;
  vision_api_key_present?: boolean;
};

export type LlmSettings = {
  llm_enabled: boolean;
  llm_provider?: string | null;
  llm_base_url?: string | null;
  llm_model?: string | null;
  llm_timeout?: number | null;
  llm_insecure_skip_verify?: boolean;
  llm_system_prompt?: string | null;
  llm_api_key_present?: boolean;
};

export type KnowledgeItem = {
  id: string;
  title?: string | null;
  uploaded_at?: string | null;
  size?: number | null;
};

export type KnowledgeResponse = {
  count?: number;
  items: KnowledgeItem[];
};

export type LearningReport = {
  scope: string;
  score: number;
  metrics: Record<string, number>;
  approval_counts: Record<string, number>;
  recent_approved_samples: Array<{ ai_draft?: string; final_reply?: string }>;
  guide_preview?: string;
};

export type LlmTestResult = {
  ok: boolean;
  latency_seconds: number;
  preview_reply?: string;
};

export function getVisionSettings() {
  return getJson<VisionSettings>('/settings/vision');
}

export function saveVisionSettings(payload: Record<string, unknown>) {
  return sendJson<{ saved: boolean }>('/settings/vision', 'PUT', payload);
}

export function getLlmSettings() {
  return getJson<LlmSettings>('/settings/llm');
}

export function saveLlmSettings(payload: Record<string, unknown>) {
  return sendJson<{ saved: boolean }>('/settings/llm', 'PUT', payload);
}

export function runLlmTest(payload: Record<string, unknown>) {
  return sendJson<LlmTestResult>('/llm/test', 'POST', payload);
}

export function getKnowledgeItems() {
  return getJson<KnowledgeResponse>('/settings/knowledge');
}

export function deleteKnowledgeItem(itemId: string) {
  return sendJson<{ deleted: boolean; id: string }>(`/settings/knowledge/${encodeURIComponent(itemId)}`, 'DELETE');
}

export function uploadKnowledgeFile(file: File, title: string) {
  const form = new FormData();
  form.append('file', file);
  if (title.trim()) {
    form.append('title', title.trim());
  }
  return sendForm<{ saved: boolean }>('/settings/knowledge/upload', form);
}

export function getLearningReport(profileId: string) {
  const query = profileId.trim() ? `?profile_id=${encodeURIComponent(profileId.trim())}` : '';
  return getJson<LearningReport>(`/learning/report${query}`);
}

export function getProviderDefaults(kind: 'vision' | 'llm', provider: string) {
  if (kind === 'vision') {
    return {
      baseUrl:
        {
          zai: 'https://api.z.ai/api/paas/v4',
          xenodia: 'https://www.xenodia.xyz/v1',
          openai: 'https://api.openai.com/v1',
          custom: '',
        }[provider] ?? '',
      model: provider === 'zai' ? 'glm-4.6v' : '',
    };
  }

  return {
    baseUrl:
      {
        xenodia: 'https://www.xenodia.xyz/v1',
        openai: 'https://api.openai.com/v1',
        zai: 'https://open.bigmodel.cn/api/paas/v4',
        custom: '',
      }[provider] ?? '',
    model: provider === 'openai' || provider === 'xenodia' ? 'gpt-5.4' : '',
  };
}
