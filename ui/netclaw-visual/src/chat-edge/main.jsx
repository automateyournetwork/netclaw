// Edge Border entry for the HUD's REAL standard chat (spec 9000). Mounts src/dashboard/StandardChat.jsx unchanged, with the same
// bootstrap the dashboard uses (src/dashboard/main.jsx: bootstrapRuntime -> render) and the dashboard's own stylesheet.
// The only thing added here is the two-mode switch (Standard / Canvas); no HUD source file is modified.
import React from 'react';
import { createRoot } from 'react-dom/client';
import { bootstrapRuntime } from '../shared/runtime-client.js';
import '../dashboard/dashboard.css';

const root = createRoot(document.getElementById('root'));
bootstrapRuntime()
  .then(() => import('../dashboard/StandardChat.jsx'))
  .then(({ default: StandardChat }) => root.render(
    <main style={{ padding: '20px', maxWidth: 1000, margin: '0 auto' }}>
      <nav className="chat-switch" aria-label="Chat mode" style={{ marginBottom: 14, width: 'fit-content', flexDirection: 'row' }}>
        <button type="button" aria-pressed="true" disabled style={{ opacity: 1 }}>Standard chat</button>
        <a href="/chat/canvas">Canvas</a>
        <a href="/edge">Edge Border</a>
      </nav>
      <StandardChat active />
    </main>))
  .catch(error => root.render(<p role="alert">{error.message}</p>));
