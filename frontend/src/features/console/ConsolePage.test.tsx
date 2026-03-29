import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { ConsolePage } from './ConsolePage';

describe('ConsolePage', () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it('renders queue, conversation, and action regions', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (input: string | URL | Request) => {
        const url = typeof input === 'string' ? input : input instanceof URL ? input.pathname : input.url;

        if (url.includes('/profiles')) {
          return {
            ok: true,
            json: async () => ({ items: [{ contact_key: 'alice', contact_name: 'Alice' }] }),
          } as Response;
        }

        if (url.includes('/approvals')) {
          return {
            ok: true,
            json: async () => ({
              items: [
                {
                  turn_id: 1,
                  profile_id: 'alice',
                  suggested_reply: '今晚一起喝杯咖啡吗？',
                  strategy_tag: 'playful',
                  generation_source: 'llm',
                  created_at: '2026-03-29 20:00:00',
                },
              ],
            }),
          } as Response;
        }

        if (url.includes('/profiles/alice/detail')) {
          return {
            ok: true,
            json: async () => ({
              profile_id: 'alice',
              dossier: { display_name: 'Alice', analysis_text: '喜欢旅行和摄影' },
              recent_turns: [{ incoming_text: '周末在做什么？', suggested_reply: '在整理照片' }],
            }),
          } as Response;
        }

        throw new Error(`Unexpected URL: ${url}`);
      }),
    );

    render(
      <MemoryRouter>
        <ConsolePage />
      </MemoryRouter>,
    );

    expect(await screen.findByText('Pending Queue')).toBeInTheDocument();
    expect(screen.getByText('Conversation Detail')).toBeInTheDocument();
    expect(screen.getByText('Review Actions')).toBeInTheDocument();
  });
});
