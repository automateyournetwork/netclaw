#!/usr/bin/env node
// Spec 209 T057: run one live matrix cell (contracts/matrix-cell.md) and write its receipt.
//
//   node cell.mjs --cell T1/keycloak/oidc-groups --run r20a-<run> --login https://HOST[:PORT]
//                 --installation <uuid> [--cluster <cluster_id>:<generation>]
//                 [--poll https://ORIGIN=<installation uuid>]...   every Border origin of the group
//                 --ingress loopback|gcp-passthrough-nlb|azure-standard-lb|aws-nlb
//                 --trust <pem>...      certificates Chrome must accept (pinned by SPKI)
//                 [--ca <pem>]...       CAs for the revocation poll (Node HTTPS)
//                 [--provider-label "Keycloak (R20A matrix)"] [--keycloak-user engineer]
//                 [--headed --profile <dir>]    owner MFA: headed Chrome, isolated profile
//                 [--revocation none|group|logout] [--revocation-group staff]
//                 [--allowed-action audit] --receipts <dir> --archive <dir under ~/.local/share/netclaw/r20a-*>
//
// Cases, in order, each timestamped: signin, current_user, allowed, denied, revocation (when asked).
// - allowed: capabilities list the role's action and the action itself succeeds (default `audit`).
// - denied:  a Viewer's policy_replace is refused (403) before anything changes.
// - revocation: remove the person from the group (or log them out at the provider), then poll every
//   Border origin with the session until refused; pass within 330 s.
// The receipt holds no identifiers, emails or tokens; everything else goes to the private archive,
// whose sha256 the receipt records. Keycloak passwords are read from the fixture's private state.
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import https from 'node:https';
import crypto from 'node:crypto';
import { createRequire } from 'node:module';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

export const BOUND_MS = 330_000;
export const BORDER_LABEL = 'native protected Border; the TLS edge is R20A lab tooling (TLS 1.3 minimum); '
  + 'the sandboxed execution stack is qualified separately (specs 185, 198, 199)';
const HERE = path.dirname(fileURLToPath(import.meta.url));
const INGRESS = ['loopback', 'gcp-passthrough-nlb', 'azure-standard-lb', 'aws-nlb'];

export function parseArgs(argv) {
  const many = new Set(['--poll', '--trust', '--ca']);
  const flags = new Set(['--headed']);
  const out = { poll: [], trust: [], ca: [] };
  for (let i = 0; i < argv.length; i++) {
    const key = argv[i];
    if (!key.startsWith('--')) throw Error('unexpected argument ' + key);
    const name = key.slice(2).replace(/-([a-z])/g, (_, c) => c.toUpperCase());
    if (flags.has(key)) { out[name] = true; continue; }
    const value = argv[++i];
    if (value === undefined) throw Error('missing value for ' + key);
    if (many.has(key)) out[name].push(value); else out[name] = value;
  }
  const required = ['cell', 'run', 'login', 'installation', 'ingress', 'receipts', 'archive'];
  for (const r of required) if (!out[r]) throw Error('--' + r.replace(/[A-Z]/g, c => '-' + c.toLowerCase()) + ' is required');
  if (!/^T[1-5][a-d]?\/[a-z]+\/[a-z-]+$/.test(out.cell)) throw Error('invalid cell id');
  if (!/^r20a-[A-Za-z0-9-]+$/.test(out.run)) throw Error('run ids start with r20a-');
  if (!INGRESS.includes(out.ingress)) throw Error('unknown ingress');
  if (!/^[a-f0-9-]{36}$/.test(out.installation)) throw Error('invalid installation id');
  out.revocation ??= 'none';
  if (!['none', 'group', 'logout'].includes(out.revocation)) throw Error('unknown revocation mode');
  out.revocationGroup ??= 'staff';
  out.allowedAction ??= 'audit';
  out.providerLabel ??= 'Keycloak (R20A matrix)';
  out.keycloakUser ??= 'engineer';
  out.login = new URL(out.login).origin;
  out.poll = out.poll.map(v => { const [origin, installation] = v.split('='); return { origin: new URL(origin).origin, installation }; });
  if (!out.poll.length) out.poll = [{ origin: out.login, installation: out.installation }];
  const archive = path.resolve(out.archive.replace(/^~(?=\/)/, os.homedir()));
  if (!archive.startsWith(path.join(os.homedir(), '.local/share/netclaw/r20a-'))) throw Error('the archive lives under ~/.local/share/netclaw/r20a-*');
  out.archive = archive;
  return out;
}

export function spki(pem) {
  const cert = new crypto.X509Certificate(fs.readFileSync(pem));
  return crypto.createHash('sha256').update(cert.publicKey.export({ type: 'spki', format: 'der' })).digest('base64');
}

export function receiptName(cell) { return cell.replaceAll('/', '__') + '.json'; }

export function tilde(file) {
  const home = os.homedir();
  return file.startsWith(home + '/') ? '~' + file.slice(home.length) : file;
}

// The sanitized receipt: cases and timings only (data-model.md).
export function buildReceipt(args, observations, archiveFile, archiveSha) {
  const [topology, identity, authz] = args.cell.split('/');
  return { cell: args.cell, topology, identity, authz, status: 'live', run_id: args.run,
    at: observations[0]?.at || new Date().toISOString(),
    observations: observations.map(({ case: c, at, status, elapsed_ms }) => ({ case: c, at, status, elapsed_ms })),
    border: BORDER_LABEL, ingress: args.ingress, private_archive: tilde(archiveFile), sha256: archiveSha };
}

function poll(origin, installation, cookieName, cookieValue, ca, cluster) {
  return new Promise(resolve => {
    const headers = { 'X-NetClaw-Installation': installation, Cookie: `${cookieName.replace(/_[a-f0-9-]{36}$/, '_' + installation)}=${cookieValue}` };
    if (cluster) Object.assign(headers, { 'X-NetClaw-Cluster-ID': cluster[0], 'X-NetClaw-Cluster-Generation': cluster[1] });
    const u = new URL('/api/hud/owner/session', origin);
    const req = https.request({ host: u.hostname, port: u.port || 443, path: u.pathname, headers, ca, agent: false,
      timeout: 10_000 }, res => { res.resume(); resolve(res.statusCode); });
    req.on('timeout', () => req.destroy(Error('timeout')));
    req.on('error', () => resolve(0));
    req.end();
  });
}

function admin(...args) {
  return execFileSync('python3', ['-I', path.join(HERE, 'keycloak/admin.py'), ...args], { timeout: 60_000 }).toString();
}

export async function runCell(args) {
  const requireFrom = createRequire(path.join(process.env.NETCLAW_PLAYWRIGHT_CORE ||
    path.join(os.homedir(), '.local/share/netclaw/spec155-native-tests/helper-package-v2/node_modules/playwright-core'), 'package.json'));
  const { chromium } = requireFrom('./index.js');
  const chrome = process.env.NETCLAW_CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
  const chromeArgs = ['--no-first-run', '--ignore-certificate-errors-spki-list=' + args.trust.map(spki).join(',')];
  const cluster = args.cluster ? args.cluster.split(':') : null;
  const ca = args.ca.map(f => fs.readFileSync(f));
  const observations = [], detail = { cell: args.cell, run: args.run, cases: {} };
  const t0 = Date.now();
  const record = (name, ok, extra = {}) => {
    const entry = { case: name, at: new Date().toISOString(), status: ok ? 'pass' : 'fail', elapsed_ms: Date.now() - t0 };
    observations.push(entry); detail.cases[name] = { ...entry, ...extra };
    console.log(JSON.stringify({ case: name, status: entry.status, elapsed_ms: entry.elapsed_ms }));
    return ok;
  };
  const context = args.headed
    ? await chromium.launchPersistentContext(path.resolve(args.profile), { executablePath: chrome, headless: false, args: chromeArgs })
    : await (await chromium.launch({ executablePath: chrome, headless: true, args: chromeArgs })).newContext();
  detail.browser = context.browser()?.version() || 'persistent';
  const headers = { 'X-NetClaw-Installation': args.installation,
    ...(cluster ? { 'X-NetClaw-Cluster-ID': cluster[0], 'X-NetClaw-Cluster-Generation': cluster[1] } : {}) };
  try {
    const page = context.pages()[0] || await context.newPage();
    // signin
    let signed = false;
    try {
      await page.goto(args.login);
      await page.getByRole('button', { name: 'Sign in with ' + args.providerLabel }).click({ timeout: 30_000 });
      if (!args.headed) {
        const secrets = JSON.parse(fs.readFileSync(path.join(process.env.NETCLAW_KC_STATE ||
          path.join(os.homedir(), '.local/share/netclaw/r20a-keycloak'), 'secrets.json'), 'utf8'));
        await page.locator('input[name=username]').fill(args.keycloakUser);
        await page.locator('input[name=password]').fill(secrets.passwords[args.keycloakUser]);
        await page.locator('input[type=submit],button[type=submit]').first().click();
      }
      await page.getByText('Signed in as', { exact: false }).waitFor({ timeout: args.headed ? 600_000 : 30_000 });
      signed = new URL(page.url()).origin === args.login;
    } catch (error) { detail.signinError = String(error.message).slice(0, 300); }
    record('signin', signed);
    const api = (route, init = {}) => page.evaluate(async ({ route, init, headers }) => {
      const session = await fetch('/api/hud/owner/session', { headers });
      const state = session.status === 200 ? await session.json() : null;
      if (route === 'session') return { status: session.status, principal: state?.principal || null };
      const r = await fetch(route, { method: 'POST', body: JSON.stringify(init),
        headers: { ...headers, 'Content-Type': 'application/json', 'X-NetClaw-CSRF': state?.csrf_token || '' } });
      let body = null; try { body = await r.json(); } catch { /* empty */ }
      return { status: r.status, body };
    }, { route, init, headers });
    // current_user
    const session = await api('session');
    record('current_user', session.status === 200 && typeof session.principal?.display_name === 'string' &&
      Array.isArray(session.principal?.roles) && session.principal.roles.length > 0,
    { status: session.status, display_name: session.principal?.display_name, roles: session.principal?.roles });
    // allowed
    const capabilities = await api('/api/hud/operator/access', { action: 'capabilities' });
    const listed = capabilities.status === 200 && (capabilities.body?.actions || []).includes(args.allowedAction);
    // Perform the action, not only list it. `audit` needs no integration, so a bare Border serves it.
    const now = Date.now();
    const request = args.allowedAction === 'audit'
      ? { action: 'audit', from_ms: now - 3_600_000, to_ms: now, limit: 5 } : { action: args.allowedAction };
    const performed = listed ? await api('/api/hud/operator/access', request) : { status: 0 };
    record('allowed', listed && performed.status === 200,
      { status: capabilities.status, actions: capabilities.body?.actions, action: args.allowedAction, action_status: performed.status, action_code: performed.body?.code });
    // denied: outside the Viewer role; refused before any change.
    const denied = await api('/api/hud/operator/access', { action: 'policy_replace', revision: 1, bindings: [] });
    const after = await api('/api/hud/operator/access', { action: 'capabilities' });
    record('denied', [401, 403].includes(denied.status) && after.status === 200 &&
      JSON.stringify(after.body?.actions) === JSON.stringify(capabilities.body?.actions),
    { status: denied.status, code: denied.body?.code });
    // revocation
    if (args.revocation !== 'none') {
      const cookie = (await context.cookies(args.login)).find(c => c.name.startsWith('__Host-nc_owner_'));
      const started = Date.now();
      if (args.revocation === 'group') admin('group', 'remove', args.keycloakUser, args.revocationGroup);
      else admin('logout', args.keycloakUser);
      const refused = new Map();
      try {
        while (Date.now() - started <= BOUND_MS && refused.size < args.poll.length) {
          for (const border of args.poll) {
            if (refused.has(border.origin)) continue;
            const status = cookie ? await poll(border.origin, border.installation, cookie.name, cookie.value, ca, cluster) : 0;
            if (status === 401 || status === 403) refused.set(border.origin, Date.now() - started);
          }
          if (refused.size < args.poll.length) await new Promise(r => setTimeout(r, 5_000));
        }
      } finally {
        if (args.revocation === 'group') admin('group', 'add', args.keycloakUser, args.revocationGroup);
      }
      const elapsed = Math.max(0, ...refused.values());
      const ok = !!cookie && refused.size === args.poll.length && elapsed <= BOUND_MS;
      record('revocation', ok, { mode: args.revocation, borders: args.poll.length, per_border_ms: [...refused.values()] });
      observations.at(-1).elapsed_ms = ok ? elapsed : Date.now() - started;
      detail.cases.revocation.elapsed_ms = observations.at(-1).elapsed_ms;
    }
  } finally {
    await context.close();
    await context.browser()?.close();
  }
  fs.mkdirSync(args.archive, { recursive: true, mode: 0o700 });
  const archiveFile = path.join(args.archive, receiptName(args.cell).replace(/\.json$/, '.private.json'));
  fs.writeFileSync(archiveFile, JSON.stringify(detail, null, 1), { mode: 0o600 });
  const sha = crypto.createHash('sha256').update(fs.readFileSync(archiveFile)).digest('hex');
  const receipt = buildReceipt(args, observations, archiveFile, sha);
  fs.mkdirSync(args.receipts, { recursive: true });
  const file = path.join(args.receipts, receiptName(args.cell));
  fs.writeFileSync(file, JSON.stringify(receipt, null, 1) + '\n');
  return { file, receipt };
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const { file, receipt } = await runCell(parseArgs(process.argv.slice(2)));
  const failed = receipt.observations.filter(o => o.status !== 'pass').map(o => o.case);
  console.log(JSON.stringify({ receipt: file, failed }));
  process.exitCode = failed.length ? 1 : 0;
}
