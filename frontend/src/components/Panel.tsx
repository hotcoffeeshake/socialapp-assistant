import type { ReactNode } from 'react';

type PanelProps = {
  title?: string;
  eyebrow?: string;
  children: ReactNode;
};

export function Panel({ title, eyebrow, children }: PanelProps) {
  return (
    <section className="panel">
      {(eyebrow || title) && (
        <header className="panel-header">
          {eyebrow ? <div className="panel-eyebrow">{eyebrow}</div> : null}
          {title ? <h2 className="panel-title">{title}</h2> : null}
        </header>
      )}
      <div className="panel-body">{children}</div>
    </section>
  );
}
