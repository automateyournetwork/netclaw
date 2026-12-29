// Builds ONLY two entries for the Edge Border (spec 9000): the HUD's standard chat (chat-standard.html -> src/chat-edge/main.jsx, which
// mounts src/dashboard/StandardChat.jsx unchanged) served at /chat, and the NetClaw Canvas (canvas.html -> src/canvas-chat) at /chat/canvas.
// The Canvas source is not modified; this is a separate build configuration: base '/chat/' so the Edge app can serve the
// output under /chat, outDir inside the Edge deployment directory. Run: npx vite build -c vite.chat-edge.config.js
import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import { resolve } from 'node:path';
import { copyFileSync, mkdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const rootDir = fileURLToPath(new URL('.', import.meta.url));

export default defineConfig({
  base: '/chat/',
  define: { __NETCLAW_EDGE_CHAT__: 'true' },
  publicDir: false,   // do not copy the HUD's public/ (avatars, fixtures, ...) into the Edge image
  plugins: [react(), {
    name: 'edge-chat-no-pal',   // StandardChat lazy-imports the Pal voice avatar (three.js) only when pal=true, which the Edge never sets: stub it
    enforce: 'pre',
    resolveId(source) { return /(^|\/)LocalPal\.jsx$/.test(source) ? '\0edge-localpal-stub' : null; },
    load(id) { return id === '\0edge-localpal-stub' ? 'export default function LocalPal() { return null; }' : null; },
  }, {
    name: 'edge-chat-logo',   // the only static file the Canvas references (App.jsx: /logos/netclaw.png)
    closeBundle() {
      const out = resolve(rootDir, '../../deploy/catalyst-edge/chat-dist/logos');
      mkdirSync(out, { recursive: true });
      copyFileSync(resolve(rootDir, 'public/logos/netclaw.png'), resolve(out, 'netclaw.png'));
      // keep the Canvas's MIT notice (Adam Mason / Tech Built Right) next to the shipped bundle
      copyFileSync(resolve(rootDir, 'src/canvas-chat/LICENSE'), resolve(out, '../LICENSE-canvas'));
    },
  }],
  build: {
    outDir: resolve(rootDir, '../../deploy/catalyst-edge/chat-dist'),
    emptyOutDir: true,
    manifest: true,
    rollupOptions: { input: { canvas: resolve(rootDir, 'canvas.html'), 'chat-standard': resolve(rootDir, 'chat-standard.html') } },
  },
});
