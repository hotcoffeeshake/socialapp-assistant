import { Button } from '../../components/Button';
import { Panel } from '../../components/Panel';
import type { ApprovalItem } from './api';

type ActionPaneProps = {
  item: ApprovalItem | null;
  status: string;
  busy: boolean;
  onApprove: () => void;
  onReject: () => void;
};

export function ActionPane({ item, status, busy, onApprove, onReject }: ActionPaneProps) {
  return (
    <Panel eyebrow="Actions" title="Review Actions">
      {item ? (
        <div className="stack">
          <div className="report-card">
            <p>Turn Id: {item.turn_id}</p>
            <p>Profile: {item.profile_id}</p>
          </div>
          <div className="action-row">
            <Button disabled={busy} onClick={onApprove}>
              Approve & Learn
            </Button>
            <Button tone="secondary" disabled={busy} onClick={onReject}>
              Reject & Regenerate
            </Button>
          </div>
          <p className="status-copy">{status}</p>
        </div>
      ) : (
        <div className="empty-card">Queue actions appear here once an item is selected.</div>
      )}
    </Panel>
  );
}
