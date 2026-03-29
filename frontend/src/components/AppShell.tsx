import type { ReactNode } from 'react';
import { NavLink } from 'react-router-dom';

type AppShellProps = {
  title: string;
  sectionLabel: string;
  sidebar: ReactNode;
  main: ReactNode;
  aside: ReactNode;
};

export function AppShell({ title, sectionLabel, sidebar, main, aside }: AppShellProps) {
  return (
    <div className="app-shell">
      <header className="window-header">
        <div className="window-controls" aria-hidden="true">
          <span />
          <span />
          <span />
        </div>
        <div className="window-title">Control Console</div>
        <div className="window-meta">{sectionLabel}</div>
      </header>

      <div className="shell-body">
        <nav className="global-nav">
          <NavLink to="/console" className={({ isActive }) => (isActive ? 'nav-link is-active' : 'nav-link')}>
            Console
          </NavLink>
          <NavLink
            to="/admin/settings"
            className={({ isActive }) => (isActive ? 'nav-link is-active' : 'nav-link')}
          >
            Settings
          </NavLink>
        </nav>

        <section className="layout-grid">
          <div className="layout-pane">{sidebar}</div>
          <div className="layout-main">{main}</div>
          <div className="layout-pane">{aside}</div>
        </section>
      </div>

      <footer className="screen-footer">
        <span className="screen-label">Active Screen</span>
        <strong>{title}</strong>
      </footer>
    </div>
  );
}
