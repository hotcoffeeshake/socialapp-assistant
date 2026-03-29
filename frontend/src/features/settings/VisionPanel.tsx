import { Button } from '../../components/Button';
import { FormField } from '../../components/FormField';
import { Panel } from '../../components/Panel';

type VisionPanelProps = {
  form: {
    provider: string;
    baseUrl: string;
    model: string;
    timeout: number;
    insecure: boolean;
    apiKey: string;
  };
  status: string;
  loading: boolean;
  onChange: (field: string, value: string | number | boolean) => void;
  onSave: () => void;
};

export function VisionPanel({ form, status, loading, onChange, onSave }: VisionPanelProps) {
  return (
    <Panel eyebrow="Module 01" title="Vision Settings">
      <div className="form-grid">
        <FormField label="Provider">
          <select value={form.provider} onChange={(event) => onChange('provider', event.target.value)}>
            <option value="zai">Z.AI</option>
            <option value="xenodia">Xenodia</option>
            <option value="openai">OpenAI</option>
            <option value="custom">Custom</option>
          </select>
        </FormField>
        <FormField label="Base URL">
          <input value={form.baseUrl} onChange={(event) => onChange('baseUrl', event.target.value)} />
        </FormField>
        <FormField label="Model">
          <input value={form.model} onChange={(event) => onChange('model', event.target.value)} />
        </FormField>
        <FormField label="Timeout">
          <input
            type="number"
            min="1"
            max="180"
            value={form.timeout}
            onChange={(event) => onChange('timeout', Number(event.target.value))}
          />
        </FormField>
        <FormField label="API Key" hint="Leave empty to keep local secret fallback.">
          <input
            type="password"
            value={form.apiKey}
            onChange={(event) => onChange('apiKey', event.target.value)}
            placeholder="Optional override"
          />
        </FormField>
        <label className="checkbox-field">
          <input type="checkbox" checked={form.insecure} onChange={(event) => onChange('insecure', event.target.checked)} />
          <span>Skip SSL verification (testing only)</span>
        </label>
      </div>
      <div className="action-row">
        <Button disabled={loading} onClick={onSave}>
          Save Vision
        </Button>
      </div>
      <p className="status-copy">{status}</p>
    </Panel>
  );
}
