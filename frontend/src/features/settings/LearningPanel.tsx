import { Button } from '../../components/Button';
import { FormField } from '../../components/FormField';
import { Panel } from '../../components/Panel';
import type { LearningReport } from './api';

type LearningPanelProps = {
  profileId: string;
  report: LearningReport | null;
  loading: boolean;
  onProfileIdChange: (value: string) => void;
  onRefresh: () => void;
};

export function LearningPanel({ profileId, report, loading, onProfileIdChange, onRefresh }: LearningPanelProps) {
  return (
    <Panel eyebrow="Module 04" title="Learning Report">
      <div className="form-grid">
        <FormField label="Profile Id" hint="Leave empty to read the global report.">
          <input value={profileId} onChange={(event) => onProfileIdChange(event.target.value)} />
        </FormField>
      </div>
      <div className="action-row">
        <Button disabled={loading} onClick={onRefresh}>
          Refresh Learning
        </Button>
      </div>
      {report ? (
        <div className="report-card">
          <p>Scope: {report.scope}</p>
          <p>Score: {report.score}</p>
          <p>
            Approval: {report.approval_counts.approved || 0}/{report.approval_counts.rejected || 0}/
            {report.approval_counts.pending || 0}
          </p>
          <p>Guide Preview: {report.guide_preview || '暂无'}</p>
        </div>
      ) : (
        <div className="empty-card">Learning report not loaded yet.</div>
      )}
    </Panel>
  );
}
