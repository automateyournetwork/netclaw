// Builds ONLY the Edge live-telemetry tab (spec 9000): viz-edge.html -> src/viz-edge (vanilla JS + three.js, no React, no CDN).
// base '/edge/viz/' so the Edge app serves the output at /edge/viz/assets/*; outDir inside the Edge deployment directory.
// Run: npx vite build -c vite.viz-edge.config.js   (the HTML has no inline script, so the strict `script-src 'self'` CSP holds)
import { defineConfig } from 'vite';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const rootDir = fileURLToPath(new URL('.', import.meta.url));

export default defineConfig({
  base: '/edge/viz/',
  publicDir: false,
  build: {
    outDir: resolve(rootDir, '../../deploy/catalyst-edge/viz-dist'),
    emptyOutDir: true,
    chunkSizeWarningLimit: 900,
    rollupOptions: { input: { 'viz-edge': resolve(rootDir, 'viz-edge.html'), 'nexus-viz': resolve(rootDir, 'nexus-viz.html') } },
  },
});
