// Spec 209 T025 / CLI-08: `netclaw sso logout` always signs this computer out and retries an
// unconfirmed server revocation on the next run. Runs the real CLI against a local HTTPS fixture.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { execFileSync, spawn } from 'node:child_process';
import fs from 'node:fs';
import https from 'node:https';
import os from 'node:os';
import path from 'node:path';
import { once } from 'node:events';
import { fileURLToPath } from 'node:url';

const CLI = fileURLToPath(new URL('../sso-client.mjs', import.meta.url));
const INSTALLATION = '22222222-2222-4222-8222-222222222222';
const COOKIE = 'c'.repeat(43), CSRF = 's'.repeat(43), SUBJECT = '33333333-3333-4333-8333-333333333333';

function fixture(t) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'netclaw-sso-cli-'));
  t.after(() => fs.rmSync(dir, { recursive: true, force: true }));
  execFileSync('/usr/bin/openssl', ['req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-keyout', path.join(dir, 'key.pem'),
    '-out', path.join(dir, 'cert.pem'), '-days', '1', '-subj', '/CN=localhost', '-addext', 'subjectAltName=DNS:localhost'], { stdio: 'ignore' });
  const state = { deleteStatus: 200, calls: [] };
  const expires = Date.now() + 3_600_000;
  const json = (res, status, value, headers = {}) => { res.writeHead(status, { 'Content-Type': 'application/json', ...headers }); res.end(JSON.stringify(value)); };
  const server = https.createServer({ key: fs.readFileSync(path.join(dir, 'key.pem')), cert: fs.readFileSync(path.join(dir, 'cert.pem')) }, (req, res) => {
    state.calls.push({ method: req.method, url: req.url, cookie: req.headers.cookie });
    if (req.url === '/api/runtime') return json(res, 200, { installationId: INSTALLATION, kind: 'openclaw', role: 'border',
      capabilities: { protectedProfile: true, protectedProduction: true, identityAdministration: { schema: 1 }, sso: { schema: 1 } } });
    if (req.url === '/api/hud/owner/session') {
      if (req.headers.cookie !== `__Host-nc_owner_${INSTALLATION}=${COOKIE}`) return json(res, 401, { code: 'owner_session_required' });
      if (req.method === 'GET') return json(res, 200, { authenticated: true, installation_id: INSTALLATION, csrf_token: CSRF, expires_ms: expires,
        reference_subject: SUBJECT, principal: { issuer: 'local', subject: SUBJECT, display_name: 'Owner', roles: ['owner'] } });
      if (req.method === 'DELETE') {
        assert.equal(req.headers['x-netclaw-csrf'], CSRF);
        if (state.deleteStatus !== 200) return json(res, state.deleteStatus, { code: 'unavailable' });
        return json(res, 200, { authenticated: false }, { 'Set-Cookie': `__Host-nc_owner_${INSTALLATION}=; Path=/; HttpOnly; SameSite=Strict; Secure; Max-Age=0` });
      }
    }
    json(res, 404, { code: 'not_found' });
  });
  const home = path.join(dir, 'state'), root = path.join(home, 'netclaw', 'sso');
  fs.mkdirSync(root, { recursive: true, mode: 0o700 });
  fs.chmodSync(path.join(home, 'netclaw'), 0o700); fs.chmodSync(root, 0o700);
  return { dir, state, server, root, expires,
    async listen() { server.listen(0, 'localhost'); await once(server, 'listening'); t.after(() => server.close()); return `https://localhost:${server.address().port}`; },
    files(origin) {
      const key = createHash('sha256').update(origin + '\n' + INSTALLATION).digest('hex');
      return { saved: path.join(root, key + '.json'), pending: path.join(root, key + '.pending-revoke.json') };
    },
    save(origin) { fs.writeFileSync(this.files(origin).saved, JSON.stringify({ origin, installation: INSTALLATION, cookie: COOKIE }), { mode: 0o600 }); },
    async run(origin, action) {
      const child = spawn(process.execPath, [CLI, action, '--origin', origin, '--installation', INSTALLATION], {
        env: { ...process.env, XDG_STATE_HOME: home, NODE_EXTRA_CA_CERTS: path.join(dir, 'cert.pem') } });
      let out = ''; child.stdout.on('data', d => { out += d; }); child.stderr.on('data', d => { out += d; });
      const [code] = await once(child, 'exit');
      return { code, out };
    } };
}

test('an unreachable Border: sign-out clears this computer and keeps a pending revocation that the next run retries', async t => {
  const f = fixture(t);
  const origin = await f.listen();
  f.server.close(); await once(f.server, 'close');
  f.save(origin);
  const out = await f.run(origin, 'logout');
  assert.equal(out.code, 0, out.out); assert.match(out.out, /Signed out on this computer/);
  const { saved, pending } = f.files(origin);
  assert.equal(fs.existsSync(saved), false);
  const record = JSON.parse(fs.readFileSync(pending, 'utf8'));
  assert.equal(record.cookie, COOKIE); assert.ok(record.expires_ms > Date.now());
  assert.equal(fs.statSync(pending).mode & 0o077, 0); assert.ok(!fs.readFileSync(pending, 'utf8').includes(CSRF));
  // Back online on the same port: any later run retries the revocation first.
  f.server.listen(Number(new URL(origin).port), 'localhost'); await once(f.server, 'listening');
  const status = await f.run(origin, 'status');
  assert.equal(status.code, 1); assert.match(status.out, /No saved Border session/);
  assert.ok(f.state.calls.some(c => c.method === 'DELETE' && c.url === '/api/hud/owner/session'));
  assert.equal(fs.existsSync(pending), false);
});

test('a refused revocation keeps the session expiry; a confirmed one leaves nothing behind', async t => {
  const f = fixture(t);
  const origin = await f.listen();
  f.save(origin); f.state.deleteStatus = 503;
  const out = await f.run(origin, 'logout');
  assert.equal(out.code, 0, out.out); assert.match(out.out, /did not confirm/);
  const { saved, pending } = f.files(origin);
  assert.equal(JSON.parse(fs.readFileSync(pending, 'utf8')).expires_ms, f.expires);
  assert.equal(fs.existsSync(saved), false);
  fs.rmSync(pending); f.save(origin); f.state.deleteStatus = 200;
  const clean = await f.run(origin, 'logout');
  assert.equal(clean.code, 0, clean.out); assert.match(clean.out, /^Signed out\./m);
  assert.equal(fs.existsSync(saved), false); assert.equal(fs.existsSync(pending), false);
});
