// Container entry point: prepare the state volume, then run the OpenClaw
// gateway, the HUD API and Caddy. If any of them exits, the container exits and
// Docker's restart policy starts a clean set (spec 314).
import fs from 'node:fs';
import path from 'node:path';
import { randomBytes } from 'node:crypto';
import { execFileSync, spawn } from 'node:child_process';
import { resolveRuntime } from '/opt/netclaw/scripts/runtime-selection.mjs';
import { requireHumanEntry } from '/opt/netclaw/scripts/lib/human-entry.mjs';
import { parseEnvData } from '/opt/netclaw/ui/netclaw-visual/src/security/private-files.js';
import { ensureLocalAccess, openUrl } from '/opt/netclaw/ui/netclaw-visual/src/security/local-auth.js';
import { STATE, caddyfile, readSettings } from './settings.mjs';

const REPO = '/opt/netclaw', RUNTIME = '/opt/netclaw-runtime', SEED = path.join(RUNTIME, 'seed');
const LINKS = path.join(RUNTIME, 'links');
const CONFIG = path.join(STATE, 'openclaw.json'), ENV_FILE = path.join(STATE, '.env');
const log = message => console.log(`[netclaw] ${message}`);
const python = (...args) => execFileSync('python3', args, { cwd: REPO, stdio: ['ignore', 'ignore', 'inherit'] });

function writePrivate(file, text) {
  const temporary = `${file}.${randomBytes(6).toString('hex')}.tmp`;
  fs.writeFileSync(temporary, text, { mode: 0o600, flag: 'wx' });
  fs.renameSync(temporary, file);
}

function prepareState() {
  fs.accessSync(STATE, fs.constants.W_OK);
  fs.chmodSync(STATE, 0o700);
  const stamp = path.join(STATE, '.netclaw-image'), build = fs.readFileSync(path.join(RUNTIME, 'build-id'), 'utf8').trim();
  // The configuration is copied last, so an interrupted first start is repeated.
  const fresh = !fs.existsSync(CONFIG);
  if (fresh) {
    log('Preparing a new state volume...');
    fs.cpSync(SEED, STATE, { recursive: true, verbatimSymlinks: true, filter: source => source !== path.join(SEED, 'openclaw.json') });
  }
  // Runtimes belong to the image. Links keep their recorded absolute paths valid.
  for (const name of fs.readdirSync(STATE)) { // Links left by a previous image.
    const entry = path.join(STATE, name);
    if (fs.lstatSync(entry).isSymbolicLink() && fs.readlinkSync(entry).startsWith(LINKS + path.sep)) fs.unlinkSync(entry);
  }
  for (const name of fs.readdirSync(LINKS)) {
    const link = path.join(STATE, name);
    if (fs.lstatSync(link, { throwIfNoEntry: false })) throw Error(`${link} was not created by this image. Move it aside before starting.`);
    fs.symlinkSync(path.join(LINKS, name), link);
  }
  // Give the operator a testbed of their own instead of a link into the image.
  const testbed = path.join(STATE, 'workspace/testbed/testbed.yaml');
  if (fs.lstatSync(testbed, { throwIfNoEntry: false })?.isSymbolicLink()) {
    const text = fs.readFileSync(testbed);
    fs.unlinkSync(testbed);
    fs.writeFileSync(testbed, text, { mode: 0o600 });
  }
  if (fresh) fs.copyFileSync(path.join(SEED, 'openclaw.json'), CONFIG);
  else if (!fs.existsSync(stamp) || fs.readFileSync(stamp, 'utf8').trim() !== build) {
    log('New image: refreshing bundled skills and tool registrations...');
    const components = fs.readFileSync(path.join(SEED, 'netclaw-components.conf'), 'utf8').split('\n').filter(line => line && !line.startsWith('#')).join(' ');
    python('scripts/deploy-skills.py', '--source', `${REPO}/workspace/skills`, '--destination', `${STATE}/workspace/skills`,
      '--backups', `${STATE}/skill-deployment-backups`, '--state-base', path.basename(STATE));
    python('scripts/install-mcp-config.py', '--repo', REPO, '--runtime-root', `${STATE}/python-runtimes`, '--components', components,
      '--output', `${STATE}/netclaw-selected-mcp.json`, '--config', CONFIG);
  }
  fs.writeFileSync(stamp, build + '\n', { mode: 0o600 });
  return fresh;
}

function configure(settings, fresh) {
  const text = fs.existsSync(ENV_FILE) ? fs.readFileSync(ENV_FILE, 'utf8') : '';
  if (!parseEnvData(text).OPENCLAW_GATEWAY_TOKEN)
    writePrivate(ENV_FILE, `${text}${text && !text.endsWith('\n') ? '\n' : ''}OPENCLAW_GATEWAY_TOKEN=${randomBytes(32).toString('hex')}\n`);
  const before = fs.readFileSync(CONFIG, 'utf8'), config = JSON.parse(before);
  const gateway = config.gateway ??= {};
  Object.assign(gateway, { mode: 'local', bind: 'loopback', port: 18789,
    auth: { mode: 'token', token: { source: 'env', provider: 'default', id: 'OPENCLAW_GATEWAY_TOKEN' } } });
  ((gateway.http ??= {}).endpoints ??= {}).chatCompletions = { enabled: true };
  const defaults = (config.agents ??= {}).defaults ??= {};
  defaults.workspace ??= path.join(STATE, 'workspace');
  // An explicit NETCLAW_MODEL always wins. The key-based default applies only
  // while no model is set, so a model chosen later in the HUD is kept.
  if (settings.model && (settings.explicitModel || fresh || !defaults.model)) defaults.model = { primary: settings.model };
  const after = JSON.stringify(config, null, 2) + '\n';
  if (after !== before) writePrivate(CONFIG, after);
}

function run(settings, installation) {
  const children = [];
  let stopping = false;
  const stop = code => {
    if (stopping) return;
    stopping = true;
    process.exitCode = code;
    for (const child of children) child.kill('SIGTERM');
    setTimeout(() => { for (const child of children) child.kill('SIGKILL'); process.exit(); }, 8000).unref();
  };
  process.once('SIGTERM', () => stop(0));
  process.once('SIGINT', () => stop(0));
  const launch = (name, command, args, options) => {
    const child = spawn(command, args, { stdio: ['ignore', 'inherit', 'inherit'], ...options });
    children.push(child);
    child.once('error', error => { log(`${name} could not start: ${error.message}`); stop(1); });
    child.once('exit', (code, signal) => { if (!stopping) { log(`${name} stopped (${signal || code}).`); stop(1); } });
  };
  const environment = { ...parseEnvData(fs.readFileSync(ENV_FILE, 'utf8')), ...process.env, OPENCLAW_HOME: process.env.HOME,
    OPENCLAW_STATE_DIR: STATE, OPENCLAW_CONFIG_PATH: CONFIG, OPENCLAW_NO_RESPAWN: '1',
    NETCLAW_RUNTIME: 'openclaw', NETCLAW_HUD_INSTALLATION_ID: installation.installationId,
    NETCLAW_TESTBED_FILE: path.join(STATE, 'workspace/testbed/testbed.yaml') };
  // Neither service needs the web password.
  delete environment.NETCLAW_HUD_PASSWORD;
  const hash = settings.domain
    ? execFileSync('caddy', ['hash-password', '--algorithm', 'bcrypt'], { input: settings.password + '\n', encoding: 'utf8', stdio: ['pipe', 'pipe', 'inherit'] }).trim() : '';
  const proxyConfig = '/tmp/netclaw.Caddyfile';
  fs.rmSync(proxyConfig, { force: true });
  fs.writeFileSync(proxyConfig, caddyfile(settings, hash), { mode: 0o600 });
  launch('OpenClaw gateway', 'openclaw', ['gateway', 'run'], { cwd: REPO, env: environment });
  launch('HUD', process.execPath, ['server.js'], { cwd: `${REPO}/ui/netclaw-visual`, env: environment });
  launch('Web server', 'caddy', ['run', '--config', proxyConfig, '--adapter', 'caddyfile'],
    { env: { HOME: process.env.HOME, PATH: process.env.PATH, XDG_DATA_HOME: path.join(STATE, 'web'), XDG_CONFIG_HOME: '/tmp' } });
}

try {
  // Compose passes unset options as empty strings, which would hide saved values.
  for (const name of Object.keys(process.env)) if (process.env[name] === '') delete process.env[name];
  const settings = readSettings();
  configure(settings, prepareState());
  const installation = resolveRuntime({ initialize: true });
  requireHumanEntry(installation.home);
  const key = ensureLocalAccess(installation.home, installation.installationId);
  if (!settings.model) log('No model provider key is set. Set ANTHROPIC_API_KEY or OPENROUTER_API_KEY and redeploy to enable chat.');
  run(settings, installation);
  if (!settings.domain) log('Local access only. From your computer: ssh -L 3000:127.0.0.1:3000 root@YOUR_VPS');
  log(`Sign-in link (one use, 2 minutes): ${openUrl(settings.origin, key, installation.installationId)}`);
  log('For a new link, run in this container: netclaw-login');
} catch (error) {
  log(`Not started: ${error.message}`);
  process.exitCode = 1;
}
