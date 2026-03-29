import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { SettingsPage } from './SettingsPage';

describe('SettingsPage', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('renders module navigation and the LLM panel inside the shared shell', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: string | URL | Request) => {
        const url = typeof input === 'string' ? input : input instanceof URL ? input.pathname : input.url;

        if (url.includes('/settings/llm')) {
          return {
            ok: true,
            json: async () => ({
              llm_enabled: true,
              llm_provider: 'openai',
              llm_model: 'gpt-5.4',
              llm_timeout: 30,
              llm_insecure_skip_verify: false,
              llm_system_prompt: 'test prompt',
              llm_api_key_present: true,
            }),
          } as Response;
        }

        if (url.includes('/settings/vision')) {
          return {
            ok: true,
            json: async () => ({
              ocr_provider: 'glm_ocr',
              vision_provider: 'zai',
              vision_model: 'glm-4.6v',
              vision_timeout: 30,
              vision_insecure_skip_verify: false,
              vision_api_key_present: false,
            }),
          } as Response;
        }

        if (url.includes('/settings/knowledge')) {
          return {
            ok: true,
            json: async () => ({ items: [] }),
          } as Response;
        }

        if (url.includes('/learning/report')) {
          return {
            ok: true,
            json: async () => ({
              scope: 'ALL',
              score: 0,
              metrics: {},
              approval_counts: {},
              recent_approved_samples: [],
            }),
          } as Response;
        }

        throw new Error(`Unexpected URL: ${url}`);
      }),
    );

    render(
      <MemoryRouter>
        <SettingsPage initialSection="llm" />
      </MemoryRouter>,
    );

    expect(screen.getByText('Vision')).toBeInTheDocument();
    expect(screen.getByText('Knowledge')).toBeInTheDocument();
    expect(await screen.findByText('LLM Settings')).toBeInTheDocument();
  });
});
