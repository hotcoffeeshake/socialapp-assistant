import { Panel } from '../../components/Panel';
import type { ApprovalItem, ProfileOption } from './api';

type QueuePaneProps = {
  profiles: ProfileOption[];
  selectedProfileId: string;
  items: ApprovalItem[];
  selectedTurnId: number | null;
  onProfileChange: (profileId: string) => void;
  onSelectItem: (item: ApprovalItem) => void;
};

export function QueuePane({
  profiles,
  selectedProfileId,
  items,
  selectedTurnId,
  onProfileChange,
  onSelectItem,
}: QueuePaneProps) {
  return (
    <Panel eyebrow="Queue" title="Pending Queue">
      <div className="stack">
        <label className="field">
          <span className="field-label">Profile Filter</span>
          <select value={selectedProfileId} onChange={(event) => onProfileChange(event.target.value)}>
            <option value="">All Profiles</option>
            {profiles.map((profile) => (
              <option key={profile.contact_key} value={profile.contact_key}>
                {profile.contact_name || profile.contact_key}
              </option>
            ))}
          </select>
        </label>
        {items.length ? (
          items.map((item) => (
            <button
              key={item.turn_id}
              type="button"
              className={item.turn_id === selectedTurnId ? 'queue-item is-active' : 'queue-item'}
              onClick={() => onSelectItem(item)}
            >
              <strong>{item.profile_id}</strong>
              <span>{item.suggested_reply}</span>
            </button>
          ))
        ) : (
          <div className="empty-card">No pending approvals.</div>
        )}
      </div>
    </Panel>
  );
}
