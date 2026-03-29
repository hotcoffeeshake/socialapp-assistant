import { Button } from '../../components/Button';
import { FormField } from '../../components/FormField';
import { Panel } from '../../components/Panel';

type LlmPanelProps = {
  form: {
    enabled: boolean;
    provider: string;
    baseUrl: string;
    model: string;
    timeout: number;
    insecure: boolean;
    prompt: string;
    apiKey: string;
  };
  status: string;
  testStatus: string;
  loading: boolean;
  onChange: (field: string, value: string | number | boolean) => void;
  onSave: () => void;
  onTest: () => void;
};

export function LlmPanel({ form, status, testStatus, loading, onChange, onSave, onTest }: LlmPanelProps) {
  return (
    <Panel eyebrow="Module 02" title="LLM Settings">
      <div className="form-grid">
        <label className="checkbox-field">
          <input type="checkbox" checked={form.enabled} onChange={(event) => onChange('enabled', event.target.checked)} />
          <span>Enable LLM replies</span>
        </label>
        <FormField label="Provider">
          <select value={form.provider} onChange={(event) => onChange('provider', event.target.value)}>
            <option value="xenodia">Xenodia</option>
            <option value="openai">OpenAI</option>
            <option value="zai">Z.AI</option>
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
        <FormField label="API Key" hint="Leave empty to keep local runtime secret handling.">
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
      <FormField label="System Prompt">
        <textarea rows={8} value={form.prompt} onChange={(event) => onChange('prompt', event.target.value)} />
      </FormField>
      <div className="action-row">
        <Button disabled={loading} onClick={onSave}>
          Save LLM
        </Button>
        <Button tone="secondary" disabled={loading || !form.enabled} onClick={onTest}>
          Test LLM
        </Button>
      </div>
      <p className="status-copy">{status}</p>
      <p className="status-copy">{testStatus}</p>
    </Panel>
  );
}
