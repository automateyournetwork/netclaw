// Only the signed-in owner can exchange a reviewed, server-held plan for one action.
import { execFile } from 'node:child_process';
import { createHash, randomBytes } from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { isDeepStrictEqual } from 'node:util';
import { cookieFrom } from './bindings.js';
import { readPrivate } from './runtime/selection.js';

const ENDPOINT = '/api/hud/studio/editor';
const TTL = 5 * 60 * 1000;
const errors = new Map([
  ['invalid', 400], ['unsupported', 422], ['unavailable', 503], ['uncertain', 503],
  ['stale', 409], ['draft', 409], ['scope', 422], ['review', 409], ['approval', 403],
  ['busy', 409], ['expired', 409], ['forbidden', 403],
]);
const keys = (obj, fields) => obj && typeof obj === 'object' && !Array.isArray(obj) &&
  Object.keys(obj).length === fields.length && fields.every(key => Object.hasOwn(obj, key));
const text = (value, pattern) => typeof value === 'string' && pattern.test(value);
const nameOK = s => text(s, /^[a-z][a-z0-9-]{0,47}$/);
const sha = s => text(s, /^[0-9a-f]{64}$/);
const versionOK = n => Number.isInteger(n) && n > 0 && n < 100000000;
const engineOK = e => e === 'native' || e === 'swamp';
const label = s => text(s, /^[a-z][a-z0-9-]{0,31}$/);
const list = (v, n, fn) => Array.isArray(v) && v.length <= n && v.every(fn);
const operation = v => text(v, /^[a-z][a-z0-9-]{0,79}\.[a-z][a-z0-9-]{0,79}$/);
function graph({ routers, steps }) {
  return list(routers, 6, v => text(v, /^[A-Za-z0-9][A-Za-z0-9_.-]{0,62}$/)) &&
    list(steps, 16, s => keys(s, ['id', 'op', 'after', 'argument']) && label(s.id) &&
      operation(s.op) && list(s.after, 15, label) && text(s.argument, /^[a-zA-Z0-9./:-]{0,128}$/)) &&
    steps.length >= 2 && steps.at(-1).op === 'studio.report';
}
function draftOK(d) {
  return keys(d, ['name', 'base', 'engine', 'routers', 'steps']) && nameOK(d.name) &&
    (d.base === 0 || versionOK(d.base)) && engineOK(d.engine) && graph(d);
}

function validRequest(b) {
  switch (b?.action) {
    case 'catalog': return keys(b, ['action']);
    case 'load': return keys(b, ['action', 'name', 'version']) && nameOK(b.name) && versionOK(b.version);
    case 'preview': return keys(b, ['action', 'draft']) && draftOK(b.draft);
    case 'prepareRun':
      return keys(b, ['action', 'name', 'version', 'engine', 'definition']) && nameOK(b.name) &&
        versionOK(b.version) && engineOK(b.engine) && sha(b.definition);
    case 'save':
    case 'run': return keys(b, ['action', 'ticket']) && sha(b.ticket);
    default: return false;
  }
}

function matches(b, data) {
  const saved = () => data.name === b.name && data.version === b.version &&
    data.definition === b.definition && data.engine === b.engine;
  switch (b.action) {
    case 'catalog':
      return keys(data, ['operations']) && list(data.operations, 512, item =>
        keys(item, ['op','provider','output','argument','dependency','effect','local']) &&
        operation(item.op) && typeof item.local === 'boolean' &&
        ['provider','output','argument','dependency','effect'].every(k => text(item[k], /^[a-zA-Z0-9_.-]{1,100}$/)));
    case 'load':
      return keys(data, ['draft','definition']) && draftOK(data.draft) &&
        data.draft.name === b.name && data.draft.base === b.version && sha(data.definition);
    case 'preview':
      return keys(data, ['draft','version','review']) && draftOK(data.draft) && sha(data.review) &&
        isDeepStrictEqual(data.draft, b.draft) &&
        versionOK(data.version) && data.version === b.draft.base + 1;
    case 'prepareRun':
      return keys(data, ['name','version','definition','engine','routers','steps']) && saved() && graph(data);
    case 'save':
      return keys(data, ['name','version','definition']) && data.name === b.draft.name &&
        data.definition === b.review && data.version === b.draft.base + 1;
    case 'run': {
      if (!keys(data, ['report'])) return false;
      const r = data.report;
      return r?.schema === 'netclaw.report.v1' && r.trigger === 'direct' && !r.schedule &&
        r.scenario === 'ops' && r.name === b.name && r.version === b.version &&
        r.definition === b.definition && r.engine === b.engine &&
        text(r.gait_commit, /^[0-9a-f]{40,64}$/) && text(r.run, /^[a-f0-9-]{36}$/) &&
        (b.engine === 'native' ? r.swamp_run === null : text(r.swamp_run, /^[a-f0-9-]{36}$/));
    }
    default: return false;
  }
}

function swampBin({ configPath, home }) {
  const config = readPrivate(configPath, 1024 * 1024);
  const selected = config.plugins?.entries?.['netclaw-studio-receipt']?.config?.swampBinDir;
  const dir = selected ?? path.join(path.dirname(home), '.local/bin');
  if (typeof dir !== 'string' || !path.isAbsolute(dir) || /[:\x00-\x1f\x7f]/.test(dir)) throw Error();
  const file = path.join(dir, 'swamp');
  if (selected === undefined && !fs.existsSync(file)) return '/usr/bin:/bin';
  for (const item of [dir, file]) {
    const st = fs.lstatSync(item);
    if (st.uid !== process.getuid() || st.mode & 0o022 || fs.realpathSync(item) !== item ||
        !(item === dir ? st.isDirectory() : st.isFile())) throw Error();
  }
  fs.accessSync(file, fs.constants.X_OK);
  return dir + ':/usr/bin:/bin';
}

export function editorRunner({ installation, root }, run = execFile) {
  return body => new Promise((resolve, reject) => {
    const { home } = installation;
    const bin = body.action === 'run' && body.engine === 'swamp' ? swampBin(installation) : '/usr/bin:/bin';
    const child = run('/usr/bin/python3', ['-I', '-B', path.join(root, 'scripts/workflow-editor.py')], {
      cwd: path.join(home, 'workspace'), shell: false, encoding: 'utf8', maxBuffer: 1024 * 1024,
      timeout: body.action === 'run' ? 2400000 : 60000,
      env: { HOME: path.dirname(home), PATH: bin, LANG: 'C.UTF-8',
        NETCLAW_RUNTIME: 'openclaw', OPENCLAW_STATE_DIR: home, NETCLAW_STUDIO_EDITOR: '1',
        SWAMP_NO_TELEMETRY: '1', SWAMP_NO_INBOX_NOTICE: '1' },
    }, (error, stdout, stderr) => {
      try {
        if (error || stderr) throw Error();
        resolve(JSON.parse(stdout));
      } catch { reject(Error('Editor unavailable')); }
    });
    // If the child exits early, wait for the callback so the writer stays locked.
    child.stdin.on('error', () => {});
    child.stdin.end(JSON.stringify(body));
  });
}

export function mountStudioEditor(app, options, authorized, available, invoke = editorRunner(options)) {
  const pending = new Map();
  const preparing = new Set();
  let active = 0;
  let writing = false;
  app.use(ENDPOINT, async (req, res) => {
    res.set('Cache-Control', 'no-store');
    const refuse = (error, status = errors.get(error)) => res.status(status).json({ error });
    if (req.method !== 'POST') return refuse('invalid', 405);
    if (!authorized(req) || !available() ||
        !['http://', 'https://'].some(protocol => req.headers.origin === protocol + req.headers.host) ||
        (req.headers['sec-fetch-site'] && req.headers['sec-fetch-site'] !== 'same-origin')) {
      return refuse('forbidden');
    }
    if (req.originalUrl !== ENDPOINT || !req.is('application/json') || req.headers['transfer-encoding'] ||
        Number(req.headers['content-length']) > 32768 || !validRequest(req.body)) return refuse('invalid');
    const session = createHash('sha256').update(cookieFrom(req)).digest('hex');
    const now = Date.now();
    for (const [key, record] of pending) if (record.until <= now) pending.delete(key);
    let body = req.body;
    const commit = body.action === 'save' || body.action === 'run';
    const prepare = body.action === 'preview' || body.action === 'prepareRun';
    if (commit) {
      const record = pending.get(session);
      if (!record || record.ticket !== body.ticket || record.request.action !== body.action) return refuse('expired');
      pending.delete(session);
      body = record.request;
    }
    if (active >= 3 || (commit && writing) || (prepare && preparing.has(session))) return refuse('busy');
    if (prepare) {
      pending.delete(session);
      preparing.add(session);
    }
    if (commit) writing = true;
    active++;
    try {
      const result = await invoke(body);
      if (!authorized(req) || !available()) return refuse(commit ? 'uncertain' : 'forbidden');
      if (keys(result, ['error']) && errors.has(result.error)) return refuse(result.error);
      if (!matches(body, result)) throw Error();
      if (!prepare) return res.json(result);
      if (pending.size >= 64) return refuse('busy');
      const ticket = randomBytes(32).toString('hex');
      const request = body.action === 'preview'
        ? { action: 'save', draft: result.draft, review: result.review, approve: true }
        : { ...body, action: 'run', approve: true };
      pending.set(session, { ticket, request, until: Date.now() + TTL });
      return res.json({ ...result, ticket });
    } catch { return refuse(commit ? 'uncertain' : 'unavailable'); }
    finally {
      active--;
      if (commit) writing = false;
      if (prepare) preparing.delete(session);
    }
  });
}
