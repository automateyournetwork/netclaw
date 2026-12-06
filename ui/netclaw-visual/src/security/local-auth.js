/**
 * Spec 209 FR-004 (audit A-08): authenticate the local single-user HUD.
 *
 * Loopback and Origin checks (local-access.js) only stop other sites; they never
 * established who is calling. Every /api route now needs either the owner's
 * binding cookie, marked `localAuth: 2` when it was issued from the private key,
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
const EXEMPT_GET = new Set(['/api/runtime', OPEN_PATH, '/api/hud/documentation', '/api/hud/reference', '/api/hud/openapi.json']);

export class LocalAuthError extends Error {}

export function localAccessFile(home) { return path.join(home, 'netclaw-hud', 'local-access.json'); }

function privateDirectory(directory) {
  fs.mkdirSync(directory, { recursive: true, mode: 0o700 });
  const info = fs.lstatSync(directory);
  if (!info.isDirectory() || info.isSymbolicLink() || (process.platform !== 'win32' && (info.mode & 0o077 || info.uid !== process.getuid()))) throw new LocalAuthError('local_access_unsafe');
}

export function readLocalAccess(home, installationId) {
  const file = localAccessFile(home);
  const fd = fs.openSync(file, fs.constants.O_RDONLY | (fs.constants.O_NOFOLLOW || 0));
  try {
    const info = fs.fstatSync(fd);
    if (!info.isFile() || info.size > 4096 || (process.platform !== 'win32' && (info.mode & 0o077 || info.uid !== process.getuid() || info.nlink !== 1))) throw new LocalAuthError('local_access_unsafe');
    let value;
    try { value = JSON.parse(fs.readFileSync(fd, 'utf8')); } catch { throw new LocalAuthError('local_access_unsafe'); }
    if (!value || value.schemaVersion !== 1 || value.installationId !== installationId || !KEY.test(value.key || '') || Object.keys(value).length !== 3) throw new LocalAuthError('local_access_unsafe');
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
  for (const part of (req.headers.cookie || '').split(';')) {
    const item = part.trim();
    for (const name of names) if (item.startsWith(name + '=')) {
      const value = item.slice(name.length + 1);
      if (/^[a-f0-9]{48}$/.test(value)) return value;
    }
  }
  return null;
}

/**
 * @param {object} options
 * @param {string} options.key            the private local key
 * @param {{installationId:string, kind:string}} options.installation
 * @param {() => import('../hud-server/bindings.js').Bindings} options.bindings  lazy, the HUD's binding store
 * @param {boolean} [options.legacy]      NETCLAW_HUD_LEGACY_LOCAL=1 (dated R20B removal)
 */
export function createLocalAuth({ key, installation, bindings, legacy = false, now = Date.now, warn = message => console.warn(message) }) {
  if (!KEY.test(key || '')) throw new LocalAuthError('local_access_unsafe');
  const used = new Map();
  const cookieNames = () => {
    const name = bindings().cookieName || 'nc_hud';
    return installation.kind === 'openclaw' && name !== 'nc_hud' ? [name, 'nc_hud'] : [name];
  };
  const keyOk = req => {
    const supplied = req.headers[LOCAL_KEY_HEADER];
    return typeof supplied === 'string' && equal(supplied, key);
  };
  const authenticatedCookie = req => {
    const cookie = cookieValue(req, cookieNames());
    if (!cookie) return null;
    try { return bindings().read(cookie).localAuth === 2 ? cookie : null; } catch { return null; }
  };
  const authenticatedRequest = req => keyOk(req) || Boolean(authenticatedCookie(req));
  const deprecated = req => { warn(`[netclaw-hud] DEPRECATED: NETCLAW_HUD_LEGACY_LOCAL=1 admitted an unauthenticated ${req.method} ${req.path || req.url}; this exception is removed before NetClaw 2.0. Use \`netclaw hud open\`.`); return true; };
  const legacyAllowed = req => legacy && deprecated(req);

  /** Mark (or create) the binding as authenticated by the key; preserves an existing legacy binding. */
  const issue = (req, res) => {
    const store = bindings();
    let cookie = cookieValue(req, cookieNames()), state = null;
    try { state = cookie ? store.read(cookie) : null; } catch { state = null; }
    if (!state) { cookie = store.create(); state = store.read(cookie); }
    if (state.localAuth !== 2) { state.localAuth = 2; store.save(cookie, state); }
    res.set('Set-Cookie', `${store.cookieName || 'nc_hud'}=${cookie}; HttpOnly; SameSite=Strict; Path=/; Max-Age=2592000`);
    return cookie;
  };

  const verifyOpen = code => {
    const match = /^([a-f0-9]{32})\.([0-9]{1,12})\.([a-f0-9]{64})$/.exec(typeof code === 'string' ? code : '');
    if (!match) return false;
    const [, nonce, expText, supplied] = match, exp = Number(expText), seconds = Math.floor(now() / 1000);
    for (const [seen, until] of used) if (until < seconds) used.delete(seen);
    if (exp < seconds || exp > seconds + OPEN_TTL_SECONDS || used.has(nonce)) return false;
    if (!equal(supplied, mac(key, installation.installationId, nonce, exp))) return false;
    used.set(nonce, exp);
    return true;
  };

  const middleware = (req, res, next) => {
    const route = req.path;
    if (!route.startsWith('/api/') && route !== '/api') return next();
    if (req.method === 'GET' && (EXEMPT_GET.has(route) || route.startsWith('/api/hud/documentation/'))) return next();
    if (authenticatedRequest(req) || legacyAllowed(req)) return next();
    res.set('Cache-Control', 'no-store').status(401).json({ code: 'local_auth_required', error: 'This HUD needs a fresh sign-in link. Run `netclaw hud open`.' });
  };

  const mount = app => {
    app.get(OPEN_PATH, (req, res) => {
      res.set({ 'Cache-Control': 'no-store', 'Referrer-Policy': 'no-referrer' });
      const site = req.headers['sec-fetch-site'];
      if (!['none', 'same-origin'].includes(site) || !verifyOpen(req.query.c)) return res.status(401).json({ code: 'local_open_refused', error: 'This sign-in link is invalid, expired or already used. Run `netclaw hud open`.' });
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
      // Legacy flow only: fall through to the pre-2.0 cookie route.
      if (legacy) return next();
      return res.status(401).json({ code: 'local_auth_required', error: 'This HUD needs a fresh sign-in link. Run `netclaw hud open`.' });
    });
  };

  const wsAllowed = req => authenticatedRequest(req) || legacyAllowed({ method: 'UPGRADE', path: '/ws' });

  return { middleware, mount, authenticatedRequest, wsAllowed, verifyOpen };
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
