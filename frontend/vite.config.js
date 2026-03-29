import { resolve } from 'node:path';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vitest/config';
var proxyPaths = [
    '/settings',
    '/approvals',
    '/profiles',
    '/learning',
    '/llm',
    '/vision',
    '/run',
    '/coach',
    '/self-profile',
];
export default defineConfig({
    plugins: [react()],
    build: {
        outDir: resolve(__dirname, '../src/social_assistant/ui_dist'),
        emptyOutDir: true,
    },
    server: {
        proxy: Object.fromEntries(proxyPaths.map(function (path) { return [
            path,
            {
                target: process.env.VITE_DEV_PROXY_TARGET || 'http://127.0.0.1:8000',
                changeOrigin: true,
            },
        ]; })),
    },
    test: {
        environment: 'jsdom',
        globals: true,
        setupFiles: './src/test/setup.ts',
    },
});
