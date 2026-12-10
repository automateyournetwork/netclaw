// Spec 209 FR-004: every local HUD /api route and /ws upgrade needs the owner's
// key. Server-spawning smoke tests send it the way non-browser clients do.
import fs from 'node:fs';
import path from 'node:path';

export function localKeyReader(home) {
  return () => {
    try { return JSON.parse(fs.readFileSync(path.join(home, 'netclaw-hud', 'local-access.json'), 'utf8')).key || ''; }
    catch { return ''; }
  };
}

/** Wrap global fetch so every request carries X-NetClaw-Local-Key once the server created it. */
export function authenticateFetch(home) {
  const key = localKeyReader(home), original = globalThis.fetch;
  globalThis.fetch = (url, options = {}) => {
    const value = key();
    return original(url, value ? { ...options, headers: { ...(options.headers || {}), 'X-NetClaw-Local-Key': value } } : options);
  };
  return key;
}
