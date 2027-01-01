import { execFile } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { parseEnvData } from '../security/private-files.js';
import { cookieFrom, readBounded } from './bindings.js';
import { gatewayAgentId } from './gateway-agent.js';
import { readPrivate } from './runtime/selection.js';
import { mountStudioEditor } from './studio-editor.js';

const BASE = '/api/hud/studio';
const NAME = /^[a-z][a-z0-9-]{0,47}$/;
const SHA = /^[a-f0-9]{64}$/;
const LIMITS = ['2', '10', '20', '40'];
const LOOPBACK = ['127.0.0.1', '::1', '::ffff:127.0.0.1'];
const MARKERS = ['netclaw-federation/protected-profile.json', 'netclaw-federation/protected-owner.sqlite',
  'netclaw-federation/ha-required.json', 'n2n/keys/protected/enrollment.json'];

function localPolicy(env) {
  return (!env.NETCLAW_HUD_AUTH || env.NETCLAW_HUD_AUTH === 'local') &&
    (!env.HUD_AGENT_ID || env.HUD_AGENT_ID === 'main') &&
    (!env.HUD_HOST || LOOPBACK.includes(env.HUD_HOST)) &&
    (!env.NETCLAW_RUNTIME || env.NETCLAW_RUNTIME === 'openclaw') &&
    !env.NETCLAW_OPEN_LAB_WORKSPACE_CONFIG && !env.NETCLAW_PROTECTED_ROLE_CONTRACT &&
    !env.N2N_GAIT_DIR && ![env.N2N_PROTECTED_OPERATIONS, env.NETCLAW_R17_NAMED_EXECUTION]
      .some(value => value && value !== '0');
}

function absent(file) {
  try { fs.lstatSync(file); return false; }
  catch (error) { if (error.code === 'ENOENT') return true; throw error; }
}

function owned(file, directory, mask = 0o077) {
  const stat = fs.lstatSync(file);
  return stat.uid === process.getuid() && !(stat.mode & mask) && fs.realpathSync(file) === file &&
    (directory ? stat.isDirectory() : stat.isFile() && stat.nlink === 1);
}

// Recheck the private installation before and after a read. A named or remote
// session must never inherit access from the single-operator server process.
export function studioAvailable({ installation, localAuth, root, remote, protectedMode, env = process.env }, editor = false, schedules = false) {
  try {
    if (process.platform !== 'linux' || localAuth?.mode !== 'local' || remote || protectedMode ||
        installation.kind !== 'openclaw' || !localPolicy(env)) return false;
    const { home, installationId, configPath } = installation;
    const store = path.join(home, 'workflow-studio');
    const library = path.join(store, 'library.sqlite');
    if (schedules && (!editor || env.NETCLAW_STUDIO_SCHEDULES !== '1' ||
        !owned(path.join(root, 'scripts/workflow-schedule.py'), false, 0o022))) return false;
    if (editor && (env.NETCLAW_STUDIO_EDITOR !== '1' ||
        (env.OPENCLAW_HOME && env.OPENCLAW_HOME !== env.HOME) ||
        !owned(path.join(root, 'scripts/workflow-editor.py'), false, 0o022) ||
        !owned(path.join(home, 'workspace'), true, 0o022))) return false;
    if (home !== path.join(env.HOME, '.openclaw') || env.OPENCLAW_STATE_DIR !== home ||
        configPath !== path.join(home, 'openclaw.json') || env.OPENCLAW_CONFIG_PATH !== configPath ||
        !owned(home, true) || !owned(path.join(home, 'netclaw-hud'), true) ||
        (!(editor && absent(store)) && !owned(store, true)) ||
        (!(editor && absent(library)) && !owned(library, false)) ||
        !owned(root, true, 0o022) || !owned(path.join(root, 'scripts'), true, 0o022) ||
        !owned(path.join(root, 'scripts/workflow-hud.py'), false, 0o022) ||
        MARKERS.some(marker => !absent(path.join(home, marker)))) return false;
    const identity = readPrivate(path.join(home, 'netclaw-hud/installation.json'));
    if (identity.schemaVersion !== 1 || !installationId || identity.installationId !== installationId) return false;
    for (const file of [path.join(home, '.env'), path.join(root, '.env')]) {
      if (!absent(file) && !localPolicy(parseEnvData(readBounded(file, 1024 * 1024)))) return false;
    }
    const config = readPrivate(configPath, 1024 * 1024);
    if (editor) {
      const agents = config.agents;
      const scopes = [agents?.defaults, agents?.entries?.main,
        ...(agents?.list ?? []).filter(agent => agent.id === 'main')];
      if (scopes.some(agent => agent?.workspace !== undefined &&
          ![path.join(home, 'workspace'), '~/.openclaw/workspace'].includes(agent.workspace))) return false;
    }
    return (config.gateway?.mode ?? 'local') === 'local' &&
      (config.gateway?.bind ?? 'loopback') === 'loopback' && gatewayAgentId(config, env.HUD_AGENT_ID) === 'main';
  } catch { return false; }
}

function parse(url) {
  if (typeof url !== 'string' || url.length > 256) return null;
  if (url === BASE) return ['index'];
  if (!url.startsWith(BASE + '/runs?')) return null;
  const query = new URLSearchParams(url.slice(BASE.length + 6));
  for (const key of query.keys()) {
    if (!['name', 'version', 'limit', 'offset'].includes(key) || query.getAll(key).length !== 1) return null;
  }
  const name = query.get('name') ?? '', version = query.get('version') ?? '';
  const limit = query.get('limit') ?? '10', offset = query.get('offset') ?? '0';
  if (!NAME.test(name) || !/^[1-9][0-9]{0,7}$/.test(version) || !LIMITS.includes(limit) ||
      !/^(0|[1-9][0-9]{0,2})$/.test(offset) || Number(offset) > 200 || Number(offset) % Number(limit)) return null;
  return ['runs', name, version, limit, offset];
}

export function studioReader({ installation, root }, run = execFile) {
  return args => new Promise((resolve, reject) => {
    const { home } = installation;
    run('/usr/bin/python3', ['-I', '-B', path.join(root, 'scripts/workflow-hud.py'), ...args], {
      cwd: root, shell: false, encoding: 'utf8', timeout: 30000, maxBuffer: 1024 * 1024,
      env: { HOME: path.dirname(home), PATH: '/usr/bin:/bin', LANG: 'C.UTF-8',
        OPENCLAW_STATE_DIR: home, NETCLAW_RUNTIME: 'openclaw', GIT_OPTIONAL_LOCKS: '0' },
    }, (error, stdout, stderr) => {
      try {
        if (error || stderr) throw Error();
        resolve(JSON.parse(stdout));
      } catch { reject(Error('Studio unavailable')); }
    });
  });
}

function validPage(data, args) {
  if (args[0] === 'index') {
    return Object.keys(data).length === 1 && Array.isArray(data.workflows) && data.workflows.length <= 100 &&
      data.workflows.every(w => typeof w.name === 'string' && NAME.test(w.name) && SHA.test(w.definition) &&
        Number.isInteger(w.version) && w.version > 0 && Array.isArray(w.steps) && w.steps.length <= 16);
  }
  const [, name, version, limit, offset] = args;
  return data.name === name && data.version === Number(version) && SHA.test(data.definition) &&
    data.offset === Number(offset) && typeof data.hasMore === 'boolean' &&
    Array.isArray(data.runs) && data.runs.length <= Number(limit) &&
    data.runs.every(r => r.schema === 'netclaw.report.v1' && r.name === name &&
      r.version === data.version && r.definition === data.definition &&
      ['direct', 'scheduled', 'assisted', 'unknown'].includes(r.trigger)) &&
    data.comparisons && !Array.isArray(data.comparisons) && typeof data.comparisons === 'object' &&
    Object.entries(data.comparisons).every(([n, c]) => ['1', '5', '10', '20'].includes(n) &&
      c.schema === 'netclaw.comparison.v1' && c.name === name && c.version === data.version &&
      c.definition === data.definition && c.pairs === Number(n) && c.pairs * 2 <= data.runs.length);
}

export function mountStudio(app, options, read = studioReader(options), edit) {
  const { installation, bindings, localAuth, allowedRequest } = options;
  let active = 0;
  const editor = (schedules = false) => studioAvailable(options, true, schedules);
  const available = () => studioAvailable(options) || editor();
  available.editor = editor;
  available.schedules = () => editor(true);
  const authorized = req => {
    try {
      if (!allowedRequest(req) || !LOOPBACK.includes(req.socket?.remoteAddress) ||
          req.headers['x-netclaw-installation'] !== installation.installationId ||
          !localAuth?.authenticatedRequest({ headers: { cookie: req.headers.cookie } })) return false;
      const owner = bindings.read(cookieFrom(req));
      return owner.localAuth === 2 && !owner.identity && owner.runtime === 'openclaw' &&
        owner.installationId === installation.installationId;
    } catch { return false; }
  };
  mountStudioEditor(app, options, authorized, editor, edit);
  app.use(BASE, async (req, res) => {
    res.set('Cache-Control', 'no-store');
    const refuse = status => res.status(status).json({ error: 'Workflow Studio unavailable.' });
    if (req.method !== 'GET') return refuse(405);
    if (!authorized(req)) return refuse(403);
    if (!available()) return refuse(409);
    const args = parse(req.originalUrl);
    if (!args || req.headers['transfer-encoding'] || Number(req.headers['content-length'] || 0)) return refuse(400);
    if (active >= 2) return refuse(429);
    active++;
    try {
      const empty = args[0] === 'index' && editor() &&
        absent(path.join(installation.home, 'workflow-studio/library.sqlite'));
      const data = empty ? { workflows: [] } : await read(args);
      if (!authorized(req) || !available()) return refuse(403);
      if (!validPage(data, args)) return refuse(503);
      return res.json(data);
    } catch { return refuse(503); }
    finally { active--; }
  });
  return available;
}
