import { type RouteObject } from 'react-router-dom';

import { ConsolePage } from '../features/console/ConsolePage';
import { SettingsPage } from '../features/settings/SettingsPage';

export const routes: RouteObject[] = [
  {
    path: '/console',
    element: <ConsolePage />,
  },
  {
    path: '/admin/settings',
    element: <SettingsPage />,
  },
  {
    path: '/admin/llm',
    element: <SettingsPage initialSection="llm" />,
  },
  {
    path: '*',
    element: <SettingsPage />,
  },
];
