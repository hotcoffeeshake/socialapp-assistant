import { useEffect, useState } from 'react';

import { AppShell } from '../../components/AppShell';
import {
  approveTurn,
  getApprovals,
  getProfileDetail,
  getProfiles,
  rejectTurn,
  type ApprovalItem,
  type ProfileDetail,
  type ProfileOption,
} from './api';
import { ActionPane } from './ActionPane';
import { ConversationPane } from './ConversationPane';
import { QueuePane } from './QueuePane';

export function ConsolePage() {
  const [profiles, setProfiles] = useState<ProfileOption[]>([]);
  const [selectedProfileId, setSelectedProfileId] = useState('');
  const [items, setItems] = useState<ApprovalItem[]>([]);
  const [selectedItem, setSelectedItem] = useState<ApprovalItem | null>(null);
  const [detail, setDetail] = useState<ProfileDetail | null>(null);
  const [draft, setDraft] = useState('');
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState('Pick a queue item to start reviewing.');

  async function loadQueue(profileId = selectedProfileId) {
    const [profileResult, approvalResult] = await Promise.all([getProfiles(), getApprovals(profileId)]);
    setProfiles(profileResult.items || []);
    setItems(approvalResult.items || []);

    const nextItem =
      approvalResult.items.find((item) => item.turn_id === selectedItem?.turn_id) ?? approvalResult.items[0] ?? null;
    setSelectedItem(nextItem);
    setDraft(nextItem?.suggested_reply || '');
  }

  useEffect(() => {
    void loadQueue();
  }, []);

  useEffect(() => {
    if (!selectedItem) {
      setDetail(null);
      return;
    }

    setDraft(selectedItem.suggested_reply || '');
    void getProfileDetail(selectedItem.profile_id)
      .then((result) => setDetail(result))
      .catch(() => setDetail(null));
  }, [selectedItem]);

  async function handleProfileChange(profileId: string) {
    setSelectedProfileId(profileId);
    await loadQueue(profileId);
  }

  async function handleApprove() {
    if (!selectedItem) {
      return;
    }
    setBusy(true);
    try {
      const result = await approveTurn(selectedItem.turn_id, selectedItem.profile_id, draft.trim(), selectedItem.suggested_reply);
      setStatus(`Approved. sample_count=${result.sample_count}`);
      await loadQueue(selectedProfileId);
    } catch (error) {
      setStatus(error instanceof Error ? error.message : 'Approve failed');
    } finally {
      setBusy(false);
    }
  }

  async function handleReject() {
    if (!selectedItem) {
      return;
    }
    setBusy(true);
    try {
      const result = await rejectTurn(selectedItem.turn_id, selectedItem.profile_id);
      setStatus(`Rejected. new_turn_id=${result.new_turn_id ?? '-'}`);
      await loadQueue(selectedProfileId);
    } catch (error) {
      setStatus(error instanceof Error ? error.message : 'Reject failed');
    } finally {
      setBusy(false);
    }
  }

  return (
    <AppShell
      title="Console"
      sectionLabel="Review Station"
      sidebar={
        <QueuePane
          profiles={profiles}
          selectedProfileId={selectedProfileId}
          items={items}
          selectedTurnId={selectedItem?.turn_id ?? null}
          onProfileChange={handleProfileChange}
          onSelectItem={setSelectedItem}
        />
      }
      main={<ConversationPane item={selectedItem} detail={detail} draft={draft} onDraftChange={setDraft} />}
      aside={<ActionPane item={selectedItem} status={status} busy={busy} onApprove={handleApprove} onReject={handleReject} />}
    />
  );
}
