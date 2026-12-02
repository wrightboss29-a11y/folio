import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import { fileURLToPath } from 'node:url';
import folioDarkTheme from './scripts/dark-theme.mjs';

export default defineConfig({
  plugins: [react()],
  // Generates the dark theme from the light stylesheets (see scripts/dark-theme.mjs).
  css: { postcss: { plugins: [folioDarkTheme()] } },
  resolve: {
    preserveSymlinks: true,
    // pnpm keeps React's scheduler dependency beside react-dom in its virtual
    // store; preserveSymlinks bypasses the restricted Windows realpath call.
    alias: {
      scheduler: fileURLToPath(new URL('./node_modules/.pnpm/scheduler@0.28.0/node_modules/scheduler/index.js', import.meta.url)),
    },
  },
  server: { port: 5173, strictPort: true, proxy: { '/api': 'http://127.0.0.1:8766' } },
  // Serve the production UI separately when the existing monitor's process
  // cannot safely be restarted. All data requests still reach its local API.
  preview: { host: '127.0.0.1', port: 4173, strictPort: true, proxy: { '/api': 'http://127.0.0.1:8766' } },
  clearScreen: false,
});
