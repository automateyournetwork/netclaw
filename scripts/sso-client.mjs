import { createHash } from 'node:crypto';
import { constants, promises as fs } from 'node:fs';
import { homedir } from 'node:os';
import path from 'node:path';
import { parseArgs } from 'node:util';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { deviceLogin, ssoProviders, startedAtNotice } from './lib/sso-device.mjs';
import { verifyClusterRuntime } from '../ui/netclaw-visual/src/shared/cluster-binding.js';

const help = `netclaw sso providers|login|renew|status|logout --origin HTTPS_ORIGIN --installation UUID
  login --provider ID                  Sign in using a separate browser
  --anchor SHA256                       Required for first sign-in to an HA group
  link|unlink --name NAME --issuer ISSUER --subject SUBJECT   Manage an external account identity`;
const token = value => typeof value === 'string' && /^[A-Za-z0-9_-]{43}$/.test(value);
const safe = value => JSON.stringify(value).replace(/[\u007f-\u009f]/g, '');
const invalid = message => { throw Error(message); };

async function readProfile(file) {
  let handle;
  try {
    handle = await fs.open(file, constants.O_RDONLY | constants.O_NOFOLLOW);
    const stat = await handle.stat();
    if (!stat.isFile() || (stat.mode & 0o077) || stat.size > 4096 || stat.uid !== process.getuid()) invalid('The saved Border session has invalid permissions.');
    return JSON.parse(await handle.readFile('utf8'));
  } catch (e) { if (e.code === 'ENOENT') return null; throw e; }
  finally { await handle?.close(); }
}

async function run() {
  const { values: opts, positionals } = parseArgs({ allowPositionals: true, options: {
    origin:{type:'string'}, installation:{type:'string'}, provider:{type:'string'}, anchor:{type:'string'},
    name:{type:'string'}, issuer:{type:'string'}, subject:{type:'string'}, help:{type:'boolean'},
  } });
  if (opts.help || !positionals.length) { console.log(help); return; }
  const [action] = positionals;
  if (positionals.length !== 1 || !['providers','login','renew','status','logout','link','unlink'].includes(action)) invalid(help);
  const { origin, installation } = opts;
  if (!origin || new URL(origin).origin !== origin || !origin.startsWith('https://') || !/^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/.test(installation || '')) invalid(help);
  const root = path.join(process.env.XDG_STATE_HOME || path.join(homedir(), '.local', 'state'), 'netclaw', 'sso');
  await fs.mkdir(root, {recursive:true, mode:0o700});
  const dir = await fs.lstat(root);
  if (!dir.isDirectory() || (dir.mode & 0o077) || dir.uid !== process.getuid()) invalid('The Border session directory must be private to the current user.');
  const key = createHash('sha256').update(origin + '\n' + installation).digest('hex');
  const file = path.join(root, key + '.json');
  const saved = await readProfile(file);
  // Spec 209 CLI-08: a sign-out the Border did not confirm is kept here and retried on the next run.
  const pendingFile = path.join(root, key + '.pending-revoke.json');
  const readPending = async () => {
    const value = await readProfile(pendingFile).catch(() => null);
    return value && token(value.cookie) && Number.isSafeInteger(value.expires_ms) ? value : null;
  };
  const writePending = async record => {
    const handle = await fs.open(pendingFile, constants.O_WRONLY | constants.O_CREAT | constants.O_TRUNC | constants.O_NOFOLLOW, 0o600);
    try { await handle.writeFile(JSON.stringify(record)); await handle.sync(); } finally { await handle.close(); }
  };
  const store = replacement => {
    const helper = fileURLToPath(new URL('./lib/sso-session-store.py',import.meta.url));
    const result = spawnSync('python3',['-I','-B',helper,file],{
      input:JSON.stringify([saved?.cookie ?? null,replacement]),stdio:['pipe','ignore','ignore'],timeout:15000
    });
    if (result.status !== 0) invalid('The saved Border session changed. Check its status.');
  };
  if (saved && (saved.origin !== origin || saved.installation !== installation || !token(saved.cookie))) invalid('Invalid saved Border session.');
  const cookieName = '__Host-nc_owner_' + installation;
  let pin, csrf, expires, cookie = saved?.cookie;
  const request = async (route, body, signal, method = body ? 'POST' : 'GET') => {
    const bootstrap = route === '/api/hud/sso/device' && !body?.renew || route === '/api/hud/sso/token';
    const headers = {Accept:'application/json', 'X-NetClaw-Installation':installation};
    if (pin) { headers['X-NetClaw-Cluster-ID'] = pin.cluster_id; headers['X-NetClaw-Cluster-Generation'] = pin.generation; }
    if (cookie && (route === '/api/hud/owner/session' || route === '/api/hud/sso/link' || route === '/api/hud/sso/device' && body?.renew)) headers.Cookie = cookieName + '=' + cookie;
    if (body) {
      headers.Origin = origin; headers['Content-Type'] = 'application/json';
      if (bootstrap) headers['X-NetClaw-Owner-Bootstrap'] = '1';
      else headers['X-NetClaw-CSRF'] = csrf;
    }
    const timeout = AbortSignal.timeout(35000);
    const response = await fetch(origin + route, {headers, method, redirect:'error', cache:'no-store',
      signal:signal ? AbortSignal.any([timeout,signal]) : timeout, body:body ? JSON.stringify(body) : undefined});
    if (!response.headers.get('content-type')?.includes('application/json')) invalid('Invalid Border response.');
    const chunks = [];
    let bytes = 0;
    for await (const chunk of response.body) {
      bytes += chunk.length;
      if (bytes > 1024 * 1024) invalid('Border response exceeds its size limit.');
      chunks.push(chunk);
    }
    const value = JSON.parse(Buffer.concat(chunks).toString('utf8'));
    if (!response.ok) {
      if (route === '/api/hud/sso/token' && response.status === 400 && ['authorization_pending','slow_down'].includes(value?.code))
        throw Object.assign(Error('Waiting for browser authorization.'), {code:value.code});
      throw Object.assign(Error('Border refused the request (HTTP ' + response.status + ').'), {status:response.status});
    }
    const cookies = response.headers.getSetCookie();
    if (route === '/api/hud/sso/token') {
      if (cookies.length !== 1) invalid('Invalid Border session cookie.');
      const [pair,...attrs] = cookies[0].split(';').map(v => v.trim());
      const flags = attrs.map(v => v.toLowerCase());
      if (!pair.startsWith(cookieName + '=') || !token(pair.slice(cookieName.length+1)) || !['secure','httponly','path=/','samesite=strict'].every(v => flags.includes(v)) || flags.some(v => v.startsWith('domain='))) invalid('Invalid Border session cookie.');
      cookie = pair.slice(cookieName.length+1);
    } else if (cookies.length && !(route === '/api/hud/owner/session' && method === 'DELETE')) invalid('Unexpected Border session cookie.');
    return value;
  };
  // Spec 209 CLI-08: sign-out always clears this computer; an unconfirmed server revocation is kept to retry.
  async function signOutLocally() {
    await writePending({cookie:saved.cookie, expires_ms:expires ?? Date.now() + 12 * 60 * 60_000});
    store(null);
    console.log('Signed out on this computer. The Border did not confirm the server session ended; it stays valid until ' +
      new Date(expires ?? Date.now() + 12 * 60 * 60_000).toLocaleTimeString([], {hour:'2-digit', minute:'2-digit'}) +
      '. NetClaw retries the revocation the next time you run netclaw sso for this Border.');
  }
  let runtime;
  try { runtime = await request('/api/runtime'); }
  catch (error) { if (action === 'logout' && saved) return signOutLocally(); throw error; }
  if (runtime.installationId !== installation || runtime.kind !== 'openclaw' || runtime.role !== 'border' ||
      runtime.capabilities?.protectedProfile !== true || runtime.capabilities?.protectedProduction !== true ||
      runtime.capabilities?.identityAdministration?.schema !== 1 || runtime.capabilities?.sso?.schema !== 1) invalid('The selected endpoint does not advertise named Border SSO.');
  if (runtime.cluster) {
    if (runtime.access?.mode !== 'named-local' || saved && !saved.pin) invalid('The Border group identity changed.');
    ({pin} = await verifyClusterRuntime(runtime, {origin, pin:saved?.pin, acceptedAnchor:opts.anchor}));
  } else if (runtime.access !== undefined || saved?.pin || opts.anchor) invalid('The selected Border identity changed.');
  const session = value => {
    const p = value?.principal;
    if (value?.authenticated !== true || value.installation_id !== installation || !token(value.csrf_token) ||
        !Number.isSafeInteger(value.expires_ms) || value.expires_ms <= Date.now() || p?.issuer !== 'local' ||
        typeof p.subject !== 'string' || p.subject !== value.reference_subject || typeof p.display_name !== 'string' ||
        p.roles?.length !== 1 || !['operator','owner'].includes(p.roles[0])) invalid('Invalid named Border session.');
    csrf = value.csrf_token; expires = value.expires_ms;
    return p;
  };
  // Retry a pending revocation with its own cookie; the saved session is untouched.
  const pending = await readPending();
  if (pending) {
    const current = cookie;
    try {
      if (pending.expires_ms > Date.now()) {
        cookie = pending.cookie;
        try { session(await request('/api/hud/owner/session')); await request('/api/hud/owner/session',{},undefined,'DELETE'); }
        catch (error) { if (error.status !== 401) throw error; }
      }
      await fs.unlink(pendingFile).catch(() => {});
    } catch { /* retried on the next run until it expires */ }
    finally { cookie = current; csrf = undefined; expires = undefined; }
  }
  const renewal = action === 'renew';
  if (action === 'providers' || action === 'login' || renewal) {
    const providers = ssoProviders(await request('/api/hud/sso/providers'));
    if (action === 'providers') { for (const p of providers) console.log(p.id, safe(p.label)); return; }
    if (saved && !renewal) invalid('A session is saved for this Border. Sign out before switching accounts.');
    let previous;
    if (renewal) {
      if (!saved) invalid('No saved SSO session to renew.');
      const state = await request('/api/hud/owner/session');
      previous = session(state);
      if (!state.sso_provider || opts.provider && state.sso_provider !== opts.provider) invalid('Renew with the original identity provider.');
      opts.provider = state.sso_provider;
    }
    if (!providers.some(p => p.id === opts.provider)) invalid('Choose a configured provider with --provider.');
    const abort = new AbortController();
    const cancel = () => abort.abort();
    process.once('SIGINT',cancel);
    try {
      const p = session(await deviceLogin({origin, provider:opts.provider, client:'cli', request, signal:abort.signal, renew:renewal,
        present:async ({verificationUri,userCode,startedAt}) => {
          console.log('Open', verificationUri, 'and enter', userCode);
          if (startedAt) console.log(startedAtNotice(startedAt));
        }}));
      try {
        if (previous && p.subject !== previous.subject) invalid('The renewed account identity changed.');
        store({origin,installation,pin,cookie});
      } catch (error) {
        await request('/api/hud/owner/session',{},undefined,'DELETE').catch(() => {});
        throw error;
      }
      console.log('Signed in as',safe(p.display_name),safe(p.subject));
    } finally { process.off('SIGINT', cancel); }
    return;
  }
  if (!saved) invalid('No saved Border session. Use netclaw sso login.');
  let principal;
  try { principal = session(await request('/api/hud/owner/session')); }
  catch (error) {
    if (error.status === 401) { store(null); if (action === 'logout') { console.log('Signed out.'); return; } }
    if (action === 'logout') return signOutLocally();
    throw error;
  }
  if (action === 'status') { console.log('Signed in as', safe(principal.display_name), safe(principal.subject)); return; }
  if (action === 'logout') {
    try { await request('/api/hud/owner/session',{},undefined,'DELETE'); }
    catch (error) { if (error.status !== 401) return signOutLocally(); }
    store(null); console.log('Signed out.'); return;
  }
  if (principal.roles[0] !== 'owner' || !opts.name || !opts.issuer || !opts.subject) invalid('Identity administration requires a named administrator, --name, --issuer and --subject.');
  const result = await request('/api/hud/sso/link',{action,name:opts.name,issuer:opts.issuer,subject:opts.subject});
  if (result.updated !== true) invalid('The Border did not confirm the identity change.');
  console.log('External identity updated.');
}

run().catch(error => {
  // Errors from response parsers, fetch and the filesystem can contain private data.
  const safeError = error.constructor === Error && !error.cause && !error.code;
  console.error(safeError ? error.message : 'Border sign-in did not complete.');
  process.exitCode = 1;
});
