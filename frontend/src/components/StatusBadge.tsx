type StatusBadgeProps = {
  tone?: 'default' | 'accent' | 'success' | 'warning';
  children: string;
};

export function StatusBadge({ tone = 'default', children }: StatusBadgeProps) {
  return <span className={`status-badge status-${tone}`}>{children}</span>;
}
