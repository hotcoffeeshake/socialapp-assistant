import { Button } from '../../components/Button';
import { FormField } from '../../components/FormField';
import { Panel } from '../../components/Panel';
import type { KnowledgeItem } from './api';

type KnowledgePanelProps = {
  title: string;
  items: KnowledgeItem[];
  loading: boolean;
  onTitleChange: (value: string) => void;
  onFileChange: (file: File | null) => void;
  onUpload: () => void;
  onDelete: (itemId: string) => void;
};

export function KnowledgePanel({
  title,
  items,
  loading,
  onTitleChange,
  onFileChange,
  onUpload,
  onDelete,
}: KnowledgePanelProps) {
  return (
    <Panel eyebrow="Module 03" title="Knowledge">
      <div className="form-grid">
        <FormField label="Title">
          <input value={title} onChange={(event) => onTitleChange(event.target.value)} />
        </FormField>
        <FormField label="File">
          <input type="file" onChange={(event) => onFileChange(event.target.files?.[0] ?? null)} />
        </FormField>
      </div>
      <div className="action-row">
        <Button disabled={loading} onClick={onUpload}>
          Upload Knowledge
        </Button>
      </div>
      <div className="stack">
        {items.length ? (
          items.map((item) => (
            <div key={item.id} className="list-card">
              <div>
                <strong>{item.title || item.id}</strong>
                <p className="status-copy">
                  {item.uploaded_at || 'No timestamp'} · {item.size || 0} chars
                </p>
              </div>
              <Button tone="ghost" onClick={() => onDelete(item.id)}>
                Delete
              </Button>
            </div>
          ))
        ) : (
          <div className="empty-card">Knowledge vault is empty.</div>
        )}
      </div>
    </Panel>
  );
}
