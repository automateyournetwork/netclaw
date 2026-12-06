/**
 * Spec 209 FR-001 (A-03): the local daemon API requires its key in
 * X-NetClaw-Daemon-Key. The key is read from the owner-private file the daemon
 * writes under the selected runtime home and is never put in argv or .env.
 */
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';

export const DAEMON_KEY_HEADER = 'X-NetClaw-Daemon-Key';
const LINE = /^NETCLAW_DAEMON_API_KEY=([A-Za-z0-9_-]{43,128})\n?$/;

export function daemonKeyPath({ home, env = process.env } = {}) {
  if (env.NETCLAW_DAEMON_API_KEY_FILE) return env.NETCLAW_DAEMON_API_KEY_FILE;
  const base = home || env.HERMES_HOME || env.OPENCLAW_STATE_DIR || path.join(os.homedir(), '.openclaw');
  return path.join(base, 'netclaw-federation', 'daemon-api.env');
}

export function readDaemonKey(file) {
  const fd = fs.openSync(file, fs.constants.O_RDONLY | fs.constants.O_NOFOLLOW);
  try {
    const info = fs.fstatSync(fd);
    const uid = typeof process.getuid === 'function' ? process.getuid() : info.uid;
    if (!info.isFile() || info.uid !== uid || (info.mode & 0o077) || info.nlink !== 1 || info.size > 256) throw Error('daemon_key_unsafe');
    const match = LINE.exec(fs.readFileSync(fd, 'utf8'));
    if (!match) throw Error('daemon_key_unsafe');
    return { key: match[1], stamp: `${info.ino}:${info.mtimeMs}` };
  } finally { fs.closeSync(fd); }
}

/** A cached reader that follows key rotation; returns null when unavailable. */
export function daemonKeySource(options = {}) {
  let cached = null;
  return () => {
    const file = daemonKeyPath(options);
    try {
      const info = fs.lstatSync(file);
      if (!cached || cached.file !== file || cached.stamp !== `${info.ino}:${info.mtimeMs}`) cached = { file, ...readDaemonKey(file) };
      return cached.key;
    } catch { cached = null; return null; }
  };
}

/** fetch() wrapper that adds the daemon key; a missing key fails like an offline daemon. */
export function daemonFetcher(keySource, fetcher = fetch) {
  return (url, init = {}) => {
    const key = keySource();
    if (!key) return Promise.reject(Object.assign(Error('daemon_key_unavailable'), { code: 'daemon_key_unavailable' }));
    const headers = new Headers(init.headers || {});
    headers.set(DAEMON_KEY_HEADER, key);
    if (init.body !== undefined && !headers.has('content-type')) headers.set('Content-Type', 'application/json');
    return fetcher(url, { ...init, headers });
  };
}
