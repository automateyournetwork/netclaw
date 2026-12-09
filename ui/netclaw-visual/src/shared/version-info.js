// NetClaw 2.0 client/Border version gate (owner decision 2026-12-09).
// /api/runtime advertises the installed NetClaw version and the oldest client
// release that can use it. Clients older than minimumClient stop and offer an
// update; 1.x clients ignore the field.
import fs from 'node:fs';
import path from 'node:path';

export function versionInfo(root) {
  let version;
  try { version = fs.readFileSync(path.join(root, 'VERSION'), 'utf8').trim(); } catch { return {}; }
  const m = /^(\d{1,4})\.(\d{1,4})\.(\d{1,4})$/.exec(version);
  if (!m) return {};
  return { netclaw: { version, minimumClient: `${Number(m[1])}.0.0` } };
}
