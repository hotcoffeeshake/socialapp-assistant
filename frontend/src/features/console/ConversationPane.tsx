import { Panel } from '../../components/Panel';
import type { ApprovalItem, ProfileDetail } from './api';

type ConversationPaneProps = {
  item: ApprovalItem | null;
  detail: ProfileDetail | null;
  draft: string;
  onDraftChange: (value: string) => void;
};

export function ConversationPane({ item, detail, draft, onDraftChange }: ConversationPaneProps) {
  return (
    <Panel eyebrow="Review" title="Conversation Detail">
      {item ? (
        <div className="stack">
          <div className="report-card">
            <p>Profile: {item.profile_id}</p>
            <p>Strategy: {item.strategy_tag || '(empty)'}</p>
            <p>Source: {item.generation_source || '(empty)'}</p>
            <p>Created: {item.created_at || '(unknown)'}</p>
          </div>
          {detail?.dossier?.analysis_text ? <div className="report-card">{detail.dossier.analysis_text}</div> : null}
          <div className="report-card">{item.suggested_reply}</div>
          <label className="field">
            <span className="field-label">Final Reply</span>
            <textarea rows={8} value={draft} onChange={(event) => onDraftChange(event.target.value)} />
          </label>
          <div className="stack">
            {(detail?.recent_turns || []).slice(0, 4).map((turn, index) => (
              <div key={`${turn.incoming_text || ''}-${index}`} className="report-card">
                <p>Incoming: {turn.incoming_text || '(empty)'}</p>
                <p>Reply: {turn.final_reply || turn.suggested_reply || '(empty)'}</p>
              </div>
            ))}
          </div>
        </div>
      ) : (
        <div className="empty-card">Select a queue item to review the conversation.</div>
      )}
    </Panel>
  );
}
