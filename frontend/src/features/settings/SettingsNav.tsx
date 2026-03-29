import { StatusBadge } from '../../components/StatusBadge';

export type SettingsSection = 'vision' | 'llm' | 'knowledge' | 'learning';

type SettingsNavProps = {
  section: SettingsSection;
  onChange: (section: SettingsSection) => void;
};

const entries: Array<{ id: SettingsSection; label: string }> = [
  { id: 'vision', label: 'Vision' },
  { id: 'llm', label: 'LLM' },
  { id: 'knowledge', label: 'Knowledge' },
  { id: 'learning', label: 'Learning' },
];

export function SettingsNav({ section, onChange }: SettingsNavProps) {
  return (
    <div className="stack">
      <div className="stack-row">
        <StatusBadge tone="accent">Control Desk</StatusBadge>
      </div>
      <div className="settings-nav">
        {entries.map((entry) => (
          <button
            key={entry.id}
            type="button"
            className={entry.id === section ? 'nav-section is-active' : 'nav-section'}
            onClick={() => onChange(entry.id)}
          >
            {entry.label}
          </button>
        ))}
      </div>
    </div>
  );
}
