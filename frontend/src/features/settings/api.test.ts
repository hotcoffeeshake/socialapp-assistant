import { afterEach, describe, expect, it, vi } from 'vitest';

import { getLlmSettings } from './api';

describe('settings api', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('loads LLM settings from the existing backend route', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({ llm_enabled: true, llm_provider: 'openai' }),
      }),
    );

    const result = await getLlmSettings();

    expect(result.llm_enabled).toBe(true);
    expect(result.llm_provider).toBe('openai');
  });
});
