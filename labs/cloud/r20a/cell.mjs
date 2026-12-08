#!/usr/bin/env node
// Spec 209 T057: run one live matrix cell (contracts/matrix-cell.md) and write its receipt.
//
//   node cell.mjs --cell T1/keycloak/oidc-groups --run r20a-<run> --login https://HOST[:PORT]
//                 --installation <uuid> [--cluster <cluster_id>:<generation> --cluster-anchor <key id>]
//                 [--poll https://ORIGIN=<installation uuid>]...   every Border origin of the group
//                 --ingress loopback|gcp-passthrough-nlb|azure-standard-lb|aws-nlb|aws-instance-direct
//                 --trust <pem>...      certificates Chrome must accept (pinned by SPKI)
//                 [--ca <pem>]...       CAs for the revocation poll (Node HTTPS)
//                 [--provider-label "Keycloak (R20A matrix)"] [--keycloak-user engineer]
//                 [--headed --profile <dir>]    owner MFA: headed Chrome, isolated profile
//                 [--outsider-profile <dir>]    then a second profile where the owner signs in as a person
//                                               the policy does not admit: case outsider_refused (403, no session)
//                 [--local-account <name> --local-password-file <file>]   sign in with a named local account
//                 [--resolve <host>=<ip>]...   resolve these names only for Chrome and the poll (no DNS records)
//                 [--revocation none|group|logout|entra-group] [--revocation-group staff]
//                 entra-group: remove r20a-member from the mapped Entra group via entra.py (Entra sends no
//                 back-channel logout; the Border's re-admission must refuse within the bound), then re-add.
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
const INGRESS = ['loopback', 'gcp-passthrough-nlb', 'azure-standard-lb', 'aws-nlb', 'aws-instance-direct'];

export function parseArgs(argv) {
  const many = new Set(['--poll', '--trust', '--ca', '--resolve']);
  const flags = new Set(['--headed']);
  const out = { poll: [], trust: [], ca: [], resolve: [] };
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
  if (!['none', 'group', 'logout', 'entra-group'].includes(out.revocation)) throw Error('unknown revocation mode');
  out.revocationGroup ??= 'staff';
  out.allowedAction ??= 'audit';
  out.providerLabel ??= 'Keycloak (R20A matrix)';
  out.keycloakUser ??= 'engineer';
  // A group HUD asks the person to trust its enrollment anchor before anything else (ClusterTrustGate);
  // the cell accepts it only when the page shows the anchor the bundle recorded.
  if (!!out.cluster !== !!out.clusterAnchor) throw Error('--cluster and --cluster-anchor go together');
  if (out.clusterAnchor && !/^[a-f0-9]{64}$/.test(out.clusterAnchor)) throw Error('--cluster-anchor is a sha256 key id');
  if (!!out.localAccount !== !!out.localPasswordFile) throw Error('--local-account and --local-password-file go together');
  if (out.localAccount && out.revocation !== 'none') throw Error('provider revocation needs a provider sign-in');
  if (out.outsiderProfile && (!out.headed || out.localAccount || path.resolve(out.outsiderProfile) === path.resolve(out.profile || '')))
    throw Error('--outsider-profile needs --headed, a provider sign-in and its own profile directory');
  out.resolve = Object.fromEntries(out.resolve.map(v => {
    const [host, ip] = v.split('=');
    if (!/^[a-z0-9.-]+$/i.test(host || '') || !/^\d{1,3}(\.\d{1,3}){3}$/.test(ip || '')) throw Error('--resolve is host=ipv4');
    return [host.toLowerCase(), ip];
  }));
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

export function resolverRules(resolve) {
  const rules = Object.entries(resolve).map(([host, ip]) => `MAP ${host} ${ip}`);
  return rules.length ? ['--host-resolver-rules=' + rules.join(',') + ',EXCLUDE localhost'] : [];
}

export function poll(origin, installation, cookieName, cookieValue, ca, cluster, hosts = {}) {
  return new Promise(resolve => {
    const headers = { 'X-NetClaw-Installation': installation, Cookie: `${cookieName.replace(/_[a-f0-9-]{36}$/, '_' + installation)}=${cookieValue}` };
    if (cluster) Object.assign(headers, { 'X-NetClaw-Cluster-ID': cluster[0], 'X-NetClaw-Cluster-Generation': cluster[1] });
    const u = new URL('/api/hud/owner/session', origin);
    const req = https.request({ host: hosts[u.hostname] || u.hostname, servername: u.hostname, port: u.port || 443,
      path: u.pathname, headers: { Host: u.host, ...headers }, ca, agent: false,
      timeout: 10_000 }, res => { res.resume(); resolve(res.statusCode); });
    req.on('timeout', () => req.destroy(Error('timeout')));
    req.on('error', error => resolve('error:' + (error.code || error.message)));   // kept in the private archive
    req.end();
  });
}

function entra(...args) {
  return execFileSync('python3', ['-I', path.join(HERE, 'entra.py'), ...args], { timeout: 120_000 }).toString();
}

function admin(...args) {
  return execFileSync('python3', ['-I', path.join(HERE, 'keycloak/admin.py'), ...args], { timeout: 60_000 }).toString();
}

export async function runCell(args) {
  const requireFrom = createRequire(path.join(process.env.NETCLAW_PLAYWRIGHT_CORE ||
    path.join(os.homedir(), '.local/share/netclaw/spec155-native-tests/helper-package-v2/node_modules/playwright-core'), 'package.json'));
  const { chromium } = requireFrom('./index.js');
  const chrome = process.env.NETCLAW_CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
  const chromeArgs = ['--no-first-run', '--ignore-certificate-errors-spki-list=' + args.trust.map(spki).join(','), ...resolverRules(args.resolve)];
  const cluster = args.cluster ? args.cluster.split(':') : null;
  // No --ca: the system roots (a publicly trusted edge). An empty list would replace them with none.
  const ca = args.ca.length ? args.ca.map(f => fs.readFileSync(f)) : undefined;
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
      if (args.clusterAnchor) {
        const review = page.getByRole('region', { name: 'Cluster trust review' });
        await review.getByText(args.clusterAnchor, { exact: true }).waitFor({ timeout: 30_000 });
        await review.getByRole('button', { name: 'Trust cluster' }).click();
        detail.clusterTrust = 'anchor matched';
      }
      if (args.localAccount) {
        await page.getByLabel('Username').fill(args.localAccount, { timeout: 30_000 });
        await page.getByLabel('Password').fill(fs.readFileSync(args.localPasswordFile, 'utf8').trim());
        await page.getByRole('button', { name: 'Sign in', exact: true }).click();
      } else {
        await page.getByRole('button', { name: 'Sign in with ' + args.providerLabel }).click({ timeout: 30_000 });
      }
      if (!args.headed && !args.localAccount) {
        const secrets = JSON.parse(fs.readFileSync(path.join(process.env.NETCLAW_KC_STATE ||
          path.join(os.homedir(), '.local/share/netclaw/r20a-keycloak'), 'secrets.json'), 'utf8'));
        await page.locator('input[name=username]').fill(args.keycloakUser);
        await page.locator('input[name=password]').fill(secrets.passwords[args.keycloakUser]);
        await page.locator('input[type=submit],button[type=submit]').first().click();
      }
      // Wait to be back on the Border first: a provider's own page can also say "Signed in as" (Apple's
      // continue screen). A prelinked account's page shows the phrase twice (banner and card): take the first.
      const wait = args.headed ? 600_000 : 30_000;
      // A provider sign-in leaves the Border (to /auth/sso/… and the provider) before it returns.
      if (!args.localAccount) await page.waitForURL(u => u.origin !== args.login || u.pathname.startsWith('/auth/'), { timeout: wait });
      await page.waitForURL(u => u.origin === args.login && !u.pathname.startsWith('/auth/'), { timeout: wait });
      await page.getByText('Signed in as', { exact: false }).first().waitFor({ timeout: wait });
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
    // outsider_refused (opt-in): a person the provider verifies but the Border's policy does not admit
    // (e.g. a GitHub account outside the team) is refused at the callback and gets no session.
    if (args.outsiderProfile) {
      const outsider = await chromium.launchPersistentContext(path.resolve(args.outsiderProfile),
        { executablePath: chrome, headless: false, args: chromeArgs });
      try {
        const o = outsider.pages()[0] || await outsider.newPage();
        const callback = o.waitForResponse(r => new URL(r.url()).pathname.startsWith('/auth/sso/callback/'),
          { timeout: 600_000 });
        await o.goto(args.login);
        if (args.clusterAnchor) {
          const review = o.getByRole('region', { name: 'Cluster trust review' });
          await review.getByText(args.clusterAnchor, { exact: true }).waitFor({ timeout: 30_000 });
          await review.getByRole('button', { name: 'Trust cluster' }).click();
        }
        await o.getByRole('button', { name: 'Sign in with ' + args.providerLabel }).click({ timeout: 30_000 });
        const response = await callback;
        const session = (await outsider.cookies(args.login)).some(c => c.name.startsWith('__Host-nc_owner_'));
        record('outsider_refused', response.status() === 403 && !session, { status: response.status(), session });
      } catch (error) {
        record('outsider_refused', false, { error: String(error.message).slice(0, 200) });
      } finally {
        await outsider.close();
      }
    }
    // revocation
    if (args.revocation !== 'none') {
      const cookie = (await context.cookies(args.login)).find(c => c.name.startsWith('__Host-nc_owner_'));
      // Baseline: every Border accepts the session before the provider acts, so a refusal that
      // follows is the revocation, not a session the Border never honoured.
      const baseline = [];
      for (const border of args.poll) {
        baseline.push(cookie ? await poll(border.origin, border.installation, cookie.name, cookie.value, ca, cluster, args.resolve) : 'no-session-cookie');
      }
      const started = Date.now();
      if (args.revocation === 'entra-group') entra('membership', 'remove', 'member', args.revocationGroup);
      else if (args.revocation === 'group') admin('group', 'remove', args.keycloakUser, args.revocationGroup);
      else admin('logout', args.keycloakUser);
      const refused = new Map();
      try {
        while (Date.now() - started <= BOUND_MS && refused.size < args.poll.length) {
          for (const border of args.poll) {
            if (refused.has(border.origin)) continue;
            const status = cookie ? await poll(border.origin, border.installation, cookie.name, cookie.value, ca, cluster, args.resolve) : 0;
            if (status === 401 || status === 403) refused.set(border.origin, Date.now() - started);
          }
          if (refused.size < args.poll.length) await new Promise(r => setTimeout(r, 5_000));
        }
      } finally {
        if (args.revocation === 'entra-group') entra('membership', 'add', 'member', args.revocationGroup);
        else if (args.revocation === 'group') admin('group', 'add', args.keycloakUser, args.revocationGroup);
      }
      const elapsed = Math.max(0, ...refused.values());
      const ok = !!cookie && baseline.every(status => status === 200) && refused.size === args.poll.length && elapsed <= BOUND_MS;
      record('revocation', ok, { mode: args.revocation, borders: args.poll.length, baseline, per_border_ms: [...refused.values()] });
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
