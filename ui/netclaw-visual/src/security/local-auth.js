/**
 * Spec 209 FR-004 (audit A-08): authenticate the local single-user HUD.
 *
 * Loopback and Origin checks (local-access.js) only stop other sites; they never
 * established who is calling. Every /api route now needs either the owner's
 * binding cookie, authenticated under the current private key and sign-in mode,
 * or the key itself in X-NetClaw-Local-Key (non-browser clients). Browsers get
 * the cookie from a single-use, 120-second open link minted with the key
 * (`netclaw hud open`). See contracts/local-hud-auth.md.
 */
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';

export const LOCAL_KEY_HEADER = 'x-netclaw-local-key';
export const OPEN_PATH = '/api/hud/local/open';
const OPEN_TTL_SECONDS = 120;
const LABEL = 'netclaw-hud-open-v1';
const KEY = /^[a-f0-9]{64}$/;
const ITENTIAL_LABEL = 'netclaw-hud-itential-v1';
const ITENTIAL_SESSION_SECONDS = 8 * 3600;
export const WHOAMI_PATH = '/api/hud/whoami';
// VS Code hand-off (Itential mode): a signed-in HUD user mints a one-time code; VS Code trades it
// for its own session carrying the same Itential identity. The code travels in a header.
export const VSCODE_HANDOFF_PATH = '/api/hud/itential/vscode';
export const VSCODE_EXCHANGE_PATH = '/api/hud/itential/exchange';
const HANDOFF_HEADER = 'x-netclaw-handoff';
const HANDOFF_TTL_SECONDS = 120;
const EXEMPT_GET = new Set(['/api/runtime', OPEN_PATH, WHOAMI_PATH, '/api/hud/documentation', '/api/hud/reference', '/api/hud/openapi.json']);

export class LocalAuthError extends Error {}

export function localAccessFile(home) { return path.join(home, 'netclaw-hud', 'local-access.json'); }

function privateDirectory(directory, create = true) {
  if (create) fs.mkdirSync(directory, { recursive: true, mode: 0o700 });
  const info = fs.lstatSync(directory);
  if (!info.isDirectory() || info.isSymbolicLink() || (process.platform !== 'win32' && ((info.mode & 0o777) !== 0o700 || info.uid !== process.getuid()))) throw new LocalAuthError('local_access_unsafe');
}

export function readLocalAccess(home, installationId) {
  const file = localAccessFile(home);
  privateDirectory(path.dirname(file), false);
  const fd = fs.openSync(file, fs.constants.O_RDONLY | (fs.constants.O_NOFOLLOW || 0) | (fs.constants.O_NONBLOCK || 0));
  try {
    const info = fs.fstatSync(fd);
    if (!info.isFile() || info.size > 4096 || (process.platform !== 'win32' && ((info.mode & 0o777) !== 0o600 || info.uid !== process.getuid() || info.nlink !== 1))) throw new LocalAuthError('local_access_unsafe');
    let value;
    try { value = JSON.parse(fs.readFileSync(fd, 'utf8')); } catch { throw new LocalAuthError('local_access_unsafe'); }
    if (!value || value.schemaVersion !== 1 || value.installationId !== installationId || typeof value.key !== 'string' || !KEY.test(value.key) || Object.keys(value).length !== 3) throw new LocalAuthError('local_access_unsafe');
    return value.key;
  } finally { fs.closeSync(fd); }
}

/** Create the key with O_EXCL on first start; an existing file must already be safe. */
export function ensureLocalAccess(home, installationId) {
  try { return readLocalAccess(home, installationId); }
  catch (error) { if (error.code !== 'ENOENT') throw error; }
  privateDirectory(path.dirname(localAccessFile(home)));
  try {
    const fd = fs.openSync(localAccessFile(home), fs.constants.O_CREAT | fs.constants.O_EXCL | fs.constants.O_WRONLY | (fs.constants.O_NOFOLLOW || 0), 0o600);
    try { fs.writeFileSync(fd, JSON.stringify({ schemaVersion: 1, installationId, key: crypto.randomBytes(32).toString('hex') }) + '\n'); fs.fsyncSync(fd); }
    finally { fs.closeSync(fd); }
  } catch (error) { if (error.code !== 'EEXIST') throw error; }
  return readLocalAccess(home, installationId);
}

function mac(key, installationId, nonce, exp) {
  return crypto.createHmac('sha256', Buffer.from(key, 'hex')).update(`${LABEL}|${installationId}|${nonce}|${exp}`).digest('hex');
}

export function mintOpenCode(key, installationId, { now = Date.now(), ttl = OPEN_TTL_SECONDS } = {}) {
  const nonce = crypto.randomBytes(16).toString('hex');
  const exp = Math.floor(now / 1000) + Math.min(ttl, OPEN_TTL_SECONDS);
  return `${nonce}.${exp}.${mac(key, installationId, nonce, exp)}`;
}

export function openUrl(origin, key, installationId, options) {
  return `${origin}${OPEN_PATH}?c=${mintOpenCode(key, installationId, options)}`;
}

function equal(a, b) {
  const left = Buffer.from(String(a)), right = Buffer.from(String(b));
  return left.length === right.length && crypto.timingSafeEqual(left, right);
}

function cookieValue(req, names) {
  // Match the downstream binding reader: installation cookie first, then
  // legacy. Never authorize a different value from the one the route sees.
  const parts = (req.headers.cookie || '').split(';').map(part => part.trim());
  for (const name of names) {
    const selected = parts.filter(part => part.startsWith(name + '='));
    if (!selected.length) continue;
    const value = selected[0].slice(name.length + 1);
    return selected.length === 1 && /^[a-f0-9]{48}$/.test(value) ? value : null;
  }
  return null;
}

/**
 * @param {object} options
 * @param {string} options.key            the private local key
 * @param {{installationId:string, kind:string}} options.installation
 * @param {() => import('../hud-server/bindings.js').Bindings} options.bindings  lazy, the HUD's binding store
 */
/**
 * Itential mode (NETCLAW_HUD_AUTH=itential): the local key and plain local links are refused.
 * A session starts only from a one-time link the Border mints after the Platform has signed
 * the person in; the link carries their Platform username and groups (HMAC-bound to this HUD).
 */
export function createLocalAuth({ key, installation, bindings, now = Date.now,
  mode = process.env.NETCLAW_HUD_AUTH === 'itential' ? 'itential' : 'local',
  signInUrl = process.env.NETCLAW_HUD_SIGNIN_URL || '' }) {
  const itential = mode === 'itential';
  const requiredMessage = itential ? 'Sign in with Itential: open NetClaw HUD on your Itential Platform.' : 'This HUD needs a fresh sign-in link. Run `netclaw hud open`.';
  const refusedMessage = itential ? 'This sign-in link is invalid, expired or already used. Open NetClaw HUD on your Itential Platform again.' : 'This sign-in link is invalid, expired or already used. Run `netclaw hud open`.';
  const required = () => ({ code: 'local_auth_required', error: requiredMessage, ...(itential ? { signIn: 'itential', signInUrl } : {}) });
  if (typeof key !== 'string' || !KEY.test(key)) throw new LocalAuthError('local_access_unsafe');
  // Bind a cookie to its issuer, installation and authentication mode. Mutable
  // conversation data is deliberately independent of the session credential.
  const sessionTag = (cookie, state) => crypto.createHmac('sha256', Buffer.from(key, 'hex'))
    .update(JSON.stringify(['netclaw-hud-session-v1', installation.installationId, installation.kind,
      mode, cookie, state.expires, state.identity ?? null])).digest('hex');
  const saveSession = (cookie, state) => {
    state.localAuth = 2;
    state.sessionTag = sessionTag(cookie, state);
    bindings().save(cookie, state);
  };
  // Only valid, unexpired codes reach this point. Exclusive creation makes
  // redemption single-use across concurrent servers and ordinary restarts.
  const redeem = (nonce, exp, seconds) => {
    try {
      const store = bindings();
      store.ensure();
      const directory = path.join(store.directory, 'redeemed');
      privateDirectory(directory);
      for (const name of fs.readdirSync(directory)) {
        const match = /^(\d{1,12})-[a-f0-9]{32}$/.exec(name);
        if (match && Number(match[1]) < seconds) {
          try { fs.unlinkSync(path.join(directory, name)); } catch { /* Another process may have pruned it. */ }
        }
      }
      fs.writeFileSync(path.join(directory, `${exp}-${nonce}`), '', { flag: 'wx', mode: 0o600 });
      return true;
    } catch { return false; } // Includes a previously claimed code or unsafe storage.
  };
  const handoffs = new Map();
  const cookieNames = () => {
    const name = bindings().cookieName || 'nc_hud';
    return installation.kind === 'openclaw' && name !== 'nc_hud' ? [name, 'nc_hud'] : [name];
  };
  const keyOk = req => {
    if (itential) return false;
    const supplied = req.headers[LOCAL_KEY_HEADER];
    return typeof supplied === 'string' && equal(supplied, key);
  };
  const authenticatedState = cookie => {
    if (!cookie) return null;
    try {
      const state = bindings().read(cookie);
      if (state.localAuth !== 2 || !Number.isSafeInteger(state.expires) ||
          typeof state.sessionTag !== 'string' || !equal(state.sessionTag, sessionTag(cookie, state))) return null;
      if (itential && !(state.identity && state.identity.exp > Math.floor(now() / 1000))) return null;
      return state;
    } catch { return null; }
  };
  const authenticatedCookie = req => {
    const cookie = cookieValue(req, cookieNames());
    return authenticatedState(cookie) ? cookie : null;
  };
  const authenticatedRequest = req => keyOk(req) || Boolean(authenticatedCookie(req));

  // A fresh sign-in must never promote an untrusted cookie into a credential.
  // Preserve the owner's conversations on migration, under a new random handle.
  const issue = (req, res, identity = null) => {
    const store = bindings();
    let cookie = identity ? null : authenticatedCookie(req);
    if (!cookie) {
      const prior = identity ? null : cookieValue(req, cookieNames());
      let previous = null;
      if (prior) {
        try { previous = store.read(prior); } catch { /* expired or missing */ }
      }
      const migrate = previous && !previous.identity && !previous.sessionTag && previous.localAuth !== 0;
      cookie = store.create();
      const state = store.read(cookie);
      if (identity) {
        const at = Math.floor(now() / 1000);
        state.identity = { username: identity.u, groups: identity.g, role: identity.r, platform: identity.p, source: 'itential', job: identity.j, at, exp: at + ITENTIAL_SESSION_SECONDS };
      } else if (migrate) {
        state.tasks = previous.tasks;
        if (previous.acknowledged) state.acknowledged = previous.acknowledged;
      }
      saveSession(cookie, state);
      if (migrate) store.revoke(prior);
    }
    res.set('Set-Cookie', `${store.cookieName || 'nc_hud'}=${cookie}; HttpOnly; SameSite=Strict; Path=/; Max-Age=2592000`);
    return cookie;
  };

  const verifyIdentity = code => {
    const match = /^([a-f0-9]{32})\.([0-9]{1,12})\.([A-Za-z0-9_-]{1,4000})\.([a-f0-9]{64})$/.exec(typeof code === 'string' ? code : '');
    if (!match) return null;
    const [, nonce, expText, payload, supplied] = match, exp = Number(expText), seconds = Math.floor(now() / 1000);
    if (exp < seconds || exp > seconds + OPEN_TTL_SECONDS) return null;
    const expected = crypto.createHmac('sha256', Buffer.from(key, 'hex')).update(`${ITENTIAL_LABEL}|${installation.installationId}|${nonce}|${exp}|${payload}`).digest('hex');
    if (!equal(supplied, expected)) return null;
    let identity;
    try { identity = JSON.parse(Buffer.from(payload, 'base64url').toString('utf8')); } catch { return null; }
    if (!identity || typeof identity.u !== 'string' || !identity.u || !Array.isArray(identity.g)) return null;
    if (!redeem(nonce, exp, seconds)) return null;
    return { u: identity.u.slice(0, 200), g: identity.g.filter(g => typeof g === 'string').slice(0, 20), r: identity.r === 'admin' ? 'admin' : 'operator', p: String(identity.p || '').slice(0, 200), j: String(identity.j || '').slice(0, 64) };
  };

  const verifyOpen = code => {
    if (itential) return false;
    const match = /^([a-f0-9]{32})\.([0-9]{1,12})\.([a-f0-9]{64})$/.exec(typeof code === 'string' ? code : '');
    if (!match) return false;
    const [, nonce, expText, supplied] = match, exp = Number(expText), seconds = Math.floor(now() / 1000);
    if (exp < seconds || exp > seconds + OPEN_TTL_SECONDS) return false;
    if (!equal(supplied, mac(key, installation.installationId, nonce, exp))) return false;
    return redeem(nonce, exp, seconds);
  };

  const middleware = (req, res, next) => {
    const route = req.path;
    if (!route.startsWith('/api/') && route !== '/api') return next();
    if (req.method === 'GET' && (EXEMPT_GET.has(route) || route.startsWith('/api/hud/documentation/'))) return next();
    if (itential && req.method === 'POST' && route === VSCODE_EXCHANGE_PATH) return next();  // the one-time code is the credential
    if (authenticatedRequest(req)) return next();
    res.set('Cache-Control', 'no-store').status(401).json(required());
  };

  let mount = app => {
    app.get(OPEN_PATH, (req, res) => {
      res.set({ 'Cache-Control': 'no-store', 'Referrer-Policy': 'no-referrer' });
      if (itential) {
        // Arrives from the Platform (cross-site); the one-time, HUD-bound code is the credential.
        const identity = verifyIdentity(req.query.c);
        if (!identity) return res.status(401).json({ code: 'local_open_refused', error: refusedMessage, signIn: 'itential', signInUrl });
        try { issue(req, res, identity); } catch { return res.status(503).json({ error: 'Private session storage unavailable' }); }
        // Same-origin hop so the SameSite=Strict session cookie is sent with the first page load.
        return res.type('html').send('<!doctype html><meta charset="utf-8"><title>NetClaw HUD</title><script>location.replace("/")</script><a href="/">Open the NetClaw HUD</a>');
      }
      const site = req.headers['sec-fetch-site'];
      if (!['none', 'same-origin'].includes(site) || !verifyOpen(req.query.c)) return res.status(401).json({ code: 'local_open_refused', error: refusedMessage });
      try { issue(req, res); } catch { return res.status(503).json({ error: 'Private session storage unavailable' }); }
      return res.redirect(303, '/');
    });
    app.post('/api/hud/session', (req, res, next) => {
      res.set('Cache-Control', 'no-store');
      if (keyOk(req)) {
        try { issue(req, res); } catch { return res.status(503).json({ error: 'Private session storage unavailable' }); }
        return res.json({ authenticated: true });
      }
      const cookie = authenticatedCookie(req);
      if (cookie) {
        res.set('Set-Cookie', `${bindings().cookieName || 'nc_hud'}=${cookie}; HttpOnly; SameSite=Strict; Path=/; Max-Age=2592000`);
        return res.json({ authenticated: true });
      }
      return res.status(401).json(required());
    });
    app.get(WHOAMI_PATH, (req, res) => {
      res.set('Cache-Control', 'no-store');
      const cookie = authenticatedCookie(req);
      if (!cookie) return res.status(401).json(required());
      let identity = null;
      try { identity = bindings().read(cookie).identity || null; } catch { identity = null; }
      return res.json({ mode, identity: identity && { username: identity.username, groups: identity.groups, role: identity.role, platform: identity.platform, source: identity.source, expiresAt: identity.exp }, signInUrl: itential ? signInUrl : undefined });
    });
    app.post('/api/hud/signout', (req, res) => {
      res.set('Cache-Control', 'no-store');
      const store = bindings(), cookie = authenticatedCookie(req);
      if (cookie) {
        try {
          const state = store.read(cookie);
          state.localAuth = 0;
          delete state.sessionTag;
          delete state.identity;
          store.save(cookie, state);
        } catch { return res.status(503).json({ error: 'Private session storage unavailable' }); }
      }
      res.set('Set-Cookie', `${store.cookieName || 'nc_hud'}=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0`);
      return res.json({ signedOut: true, signInUrl: itential ? signInUrl : undefined });
    });
  };

  const wsAllowed = req => authenticatedRequest(req);

  if (itential) {
    const origMount = mount;
    const sweep = seconds => { for (const [code, entry] of handoffs) if (entry.until < seconds) handoffs.delete(code); };
    mount = app => {
      origMount(app);
      app.post(VSCODE_HANDOFF_PATH, (req, res) => {
        res.set('Cache-Control', 'no-store');
        const cookie = authenticatedCookie(req);
        let identity = null;
        try { identity = cookie ? bindings().read(cookie).identity : null; } catch { identity = null; }
        if (!identity) return res.status(401).json(required());
        const seconds = Math.floor(now() / 1000);
        sweep(seconds);
        if (handoffs.size >= 100) return res.status(429).json({ error: 'Too many pending VS Code sign-ins. Try again in two minutes.' });
        const code = crypto.randomBytes(32).toString('hex');
        handoffs.set(code, { cookie, until: seconds + HANDOFF_TTL_SECONDS });
        const hud = `http://127.0.0.1:${process.env.NETCLAW_HUD_PUBLISHED_PORT || '3000'}`;
        const uri = `vscode://netclaw.netclaw/itential?hud=${encodeURIComponent(hud)}&code=${code}`;
        return res.json({ uri, hud, expiresIn: HANDOFF_TTL_SECONDS });
      });
      app.post(VSCODE_EXCHANGE_PATH, (req, res) => {
        res.set('Cache-Control', 'no-store');
        // Browsers never reach this: VS Code calls it from Node, without an Origin or Fetch Metadata.
        if (req.headers.origin !== undefined || req.headers['sec-fetch-site'] !== undefined)
          return res.status(403).json({ code: 'handoff_refused', error: 'The VS Code sign-in is accepted from VS Code only.' });
        const supplied = req.headers[HANDOFF_HEADER];
        const seconds = Math.floor(now() / 1000);
        sweep(seconds);
        const entry = typeof supplied === 'string' && /^[a-f0-9]{64}$/.test(supplied) ? handoffs.get(supplied) : undefined;
        if (entry) handoffs.delete(supplied);
        // Authorize at redemption too. Signing out or revoking the browser
        // must cancel its outstanding VS Code handoffs.
        const source = entry && authenticatedState(entry.cookie);
        if (!source || entry.until < seconds)
          return res.status(401).json({ code: 'handoff_refused', error: 'This VS Code sign-in code is invalid, expired or already used. Use Connect VS Code in the HUD again.', signIn: 'itential', signInUrl });
        const store = bindings();
        let cookie, identity;
        try {
          cookie = store.create();
          const state = store.read(cookie);
          identity = { ...source.identity, client: 'vscode', at: seconds, exp: Math.min(source.identity.exp, seconds + ITENTIAL_SESSION_SECONDS) };
          state.identity = identity;
          saveSession(cookie, state);
        } catch { return res.status(503).json({ error: 'Private session storage unavailable' }); }
        res.set('Set-Cookie', `${store.cookieName || 'nc_hud'}=${cookie}; HttpOnly; SameSite=Strict; Path=/; Max-Age=2592000`);
        return res.json({ authenticated: true, username: identity.username, groups: identity.groups, expiresAt: identity.exp });
      });
    };
  }

  return { middleware, mount, authenticatedRequest, wsAllowed, verifyOpen, verifyIdentity, mode };
}

/** Process-control variables that would run code in NetClaw's own processes. */
const NEVER_WRITABLE = /^(NODE_OPTIONS|NODE_PATH|NODE_EXTRA_CA_CERTS|PATH|HOME|SHELL|ENV|BASH_ENV|ZDOTDIR|PYTHONPATH|PYTHONSTARTUP|PYTHONHOME|PYTHONUSERBASE|PERL5OPT|PERL5LIB|RUBYOPT|LD_[A-Z_]+|DYLD_[A-Z_]+|GIT_[A-Z_]+|SSH_AUTH_SOCK|OPENCLAW_[A-Z_]+|HERMES_HOME|NETCLAW_RUNTIME[A-Z_]*|NETCLAW_DAEMON_API_KEY[A-Z_]*|NETCLAW_HUD_[A-Z_]+)$/;

/**
 * PUT /api/env (HUD-02): only settings the configuration inventory shows, which
 * is the catalog plus keys already in the selected env file, and never a
 * process-control variable. Returns the refused keys.
 */
export function envKeysAllowed(envMap, existingKeys = () => []) {
  const declared = new Set(Object.values(envMap).flatMap(item => Array.isArray(item.env) ? item.env : []));
  return updates => {
    const existing = new Set(existingKeys());
    return Object.keys(updates).filter(name => NEVER_WRITABLE.test(name) || !/^[A-Za-z_][A-Za-z0-9_]*$/.test(name) || (!declared.has(name) && !existing.has(name)));
  };
}
