// Spec 211 / F-046: PUT /api/terminal/terra/config must write the OpenClaw .env
// through the private atomic writer — a symlink planted at the .env path is
// refused (its target is left untouched) and a regular file is replaced 0600.
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import fs from 'node:fs';
import net from 'node:net';
import os from 'node:os';
import path from 'node:path';
import { authenticateFetch } from './local-key.mjs';

const visualRoot = path.resolve(import.meta.dirname, '..');
const tempRoot = fs.mkdtempSync(path.join(os.tmpdir(), 'netclaw-terra-211-'));
const home = path.join(tempRoot, 'openclaw');
const envFile = path.join(home, '.env');
let apiProcess;

const freePort = () => new Promise((resolve, reject) => {
  const probe = net.createServer();
  probe.once('error', reject);
  probe.listen(0, '127.0.0.1', () => { const { port } = probe.address(); probe.close(() => resolve(port)); });
});

try {
  fs.mkdirSync(home, { recursive: true, mode: 0o700 });
  fs.writeFileSync(envFile, 'OTHER=keep\nNETCLAW_TERRA_API_KEY=old\n', { mode: 0o644 });
  const port = await freePort();
  authenticateFetch(home);
  let output = '';
  apiProcess = spawn(process.execPath, ['server.js'], {
    cwd: visualRoot,
    env: { ...process.env, HUD_PORT: String(port), OPENCLAW_HOME: home, OPENAI_API_KEY: '', NETCLAW_TERRA_API_KEY: '',
      NETCLAW_TESTBED_FILE: path.join(tempRoot, 'testbed.yaml'), NETCLAW_TOPOLOGY_FILE: path.join(tempRoot, 'topology.json'),
      NETCLAW_TERMINAL_KNOWN_HOSTS_FILE: path.join(tempRoot, 'known-hosts.json') },
    stdio: ['ignore', 'pipe', 'pipe'], windowsHide: true,
  });
  apiProcess.stdout.on('data', c => { output += c; });
  apiProcess.stderr.on('data', c => { output += c; });
  const started = Date.now();
  for (;;) {
    try { if ((await fetch(`http://127.0.0.1:${port}/api/health`)).ok) break; } catch { /* starting */ }
    if (apiProcess.exitCode != null || Date.now() - started > 15000) throw new Error('server did not start:\n' + output);
    await new Promise(r => setTimeout(r, 50));
  }
  const put = apiKey => fetch(`http://127.0.0.1:${port}/api/terminal/terra/config`, {
    method: 'PUT', headers: { Origin: 'http://localhost:3000', 'Content-Type': 'application/json' }, body: JSON.stringify({ apiKey }),
  });

  // Regular file: replaced atomically, other lines kept, owner-only mode, one key line.
  assert.equal((await put('sk-test-terra-211')).status, 204);
  const text = fs.readFileSync(envFile, 'utf8');
  assert.match(text, /^OTHER=keep$/m);
  assert.equal((text.match(/^NETCLAW_TERRA_API_KEY=/gm) || []).length, 1);
  assert.match(text, /^NETCLAW_TERRA_API_KEY=sk-test-terra-211$/m);
  assert.equal(fs.lstatSync(envFile).mode & 0o777, 0o600);
  assert.equal(fs.readdirSync(home).filter(n => n.endsWith('.tmp')).length, 0);

  // Symlink planted at the .env path: refused, and the link target is untouched.
  const decoy = path.join(tempRoot, 'decoy-target');
  fs.writeFileSync(decoy, 'DECOY=unchanged\n');
  fs.rmSync(envFile);
  fs.symlinkSync(decoy, envFile);
  assert.equal((await put('sk-test-terra-hostile')).status, 500);
  assert.equal(fs.readFileSync(decoy, 'utf8'), 'DECOY=unchanged\n');
  assert.ok(fs.lstatSync(envFile).isSymbolicLink());
  console.log('terra-env-211: ok');
} finally {
  if (apiProcess && apiProcess.exitCode == null) apiProcess.kill('SIGTERM');
  fs.rmSync(tempRoot, { recursive: true, force: true });
}
