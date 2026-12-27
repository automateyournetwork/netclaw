// Edge Border profile (unpublished candidate): detection, route allow-list, data adapters, the unchanged ordinary-Border paths, and the
// improved discovery error. The Python side runs the real discoverCloudBorder/OwnerClient against the real Edge handler
// (tests/catalyst_edge/test_vscode_profile.py).
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { build } from 'esbuild';
import { pathToFileURL } from 'node:url';
import { load } from './load.mjs';

const E = await load('src/client/edge.ts');
const { discoverCloudBorder, labAccess, cloudExecutionMode, cloudAccessMode, identityAdministration } = await load('src/client/owner.ts');
const ID = '22222222-2222-4222-8222-222222222222', ORIGIN = 'https://edge.example.test';
const edge = (over = {}) => ({ kind: 'openclaw', role: 'border', installationId: ID, label: 'NetClaw Edge Border', netclaw: { version: '2.4.0', minimumClient: '2.0.0' }, readiness: { ready: true },
  capabilities: { protectedProfile: true, protectedOperations: true, protectedProduction: true, identityAdministration: { schema: 1 },
    edgeProfile: { schema: 1, features: ['connect', 'status', 'chat'], edgePath: '/edge', explainAsk: true, writes: false } }, ...over });
const lab = { installationId: ID, kind: 'openclaw', role: 'border', readiness: { ready: true }, capabilities: { protectedProfile: true, protectedOperations: true, protectedProduction: true },
  access: { mode: 'open-lab', principal: { issuer: 'open-lab', subject: ID, display_name: 'Unauthenticated lab operator', roles: ['lab-operator'] } } };

test('edgeProfile is strict: only a valid edgeProfile block on a border runtime is an Edge', () => {
  assert.equal(E.edgeProfile(edge()).explainAsk, true);
  for (const bad of [lab, undefined, null, {}, edge({ role: undefined }), edge({ kind: 'hermes' })]) assert.equal(E.edgeProfile(bad), undefined);
  for (const p of [{ schema: 2 }, { features: 'x' }, { writes: true }, { edgePath: 'https://evil' }, { features: ['Bad Name'] }, { features: Array(40).fill('a') }]) {
    const r = edge(); Object.assign(r.capabilities.edgeProfile, p); assert.equal(E.edgeProfile(r), undefined, JSON.stringify(p));
  }
});

test('the Edge allow-list is the profile and chat only, never a generic route', () => {
  for (const [m, r] of [['GET', '/api/hud/edge/status'], ['GET', '/api/hud/edge/cards/qos'], ['GET', '/api/hud/edge/explain?card=cpu'], ['POST', '/api/hud/edge/explain/ask'],
    ['POST', '/api/hud/edge/handoff'], ['POST', '/api/chat'], ['GET', '/api/chat/gateway'], ['POST', '/api/chat/gateway/wake'], ['POST', '/api/chat/conversations']]) assert.ok(E.edgeRouteAllowed(m, r), m + r);
  for (const [m, r] of [['GET', '/api/hud/operations/catalog'], ['POST', '/api/hud/operations'], ['GET', '/api/n2n'], ['GET', '/api/hud/edge/../owner/accounts'], ['PUT', '/api/hud/edge/status'],
    ['GET', '/api/terminal/devices'], ['POST', '/api/hud/edge/status'], ['GET', '/api/hud/edge/cards/a b']]) assert.ok(!E.edgeRouteAllowed(m, r), m + r);
});

test('adapters: findings, diagnostics, status chip, timeline, cards, members, neighbours', () => {
  const rows = E.findingRows({ findings: [{ severity: 'critical', text: 'Disk full', evidence: '99%', card: 'ioxapp', card_title: 'IOx' }, { severity: 'warning', text: 'Flap', evidence: '', card: 'l2stability', card_title: 'L2' },
    { severity: 'ok', text: 'fine', card: 'time' }, { severity: 'bogus', text: 'x', card: '../bad' }, 'junk'] });
  assert.equal(rows.length, 4); assert.equal(rows[3].severity, 'info'); assert.equal(rows[3].card, 'unknown');
  assert.deepEqual(E.groupFindings(rows).map(g => g.severity), ['critical', 'warning', 'info', 'ok']);
  const d = E.diagnosticsByCard(rows);
  assert.equal(d.get('ioxapp')[0].severity, 0); assert.equal(d.get('l2stability')[0].severity, 1); assert.equal(d.has('time'), false);
  assert.deepEqual(E.statusChip({ catclaw: { status: 'red', reason: 'Disk\nfull' } }), { colour: 'red', reason: 'Disk full' });
  assert.equal(E.statusChip({}).colour, 'unknown'); assert.equal(E.statusChip({ catclaw: { status: 'green' } }).colour, 'green');
  const tl = E.timelineRows({ entries: [{ type: 'episode', id: 'ep-1', severity: 'warning', summary: '3 changes', items: [{ t: 1700000000, title: 'Gi1/0/1 down', card: 'physical' }] }, { type: 'item', severity: 'info', item: { id: 'x', title: 'ntp ok', t: 1700000100 } }] });
  assert.equal(tl[0].episode, true); assert.equal(tl[0].card, 'physical'); assert.match(tl[0].detail[0], /2023-11-14.*Gi1\/0\/1 down/); assert.equal(tl[1].title, 'ntp ok');
  assert.deepEqual(E.cardRows({ cards: [{ id: 'qos', title: 'QoS', section: 'interfaces' }, { id: '../x' }] }), [{ id: 'qos', title: 'QoS', section: 'interfaces', core: false }]);
  assert.deepEqual(E.cardRows({ cards: [{ id: 'rhcard', title: 'Routing health', section: 'core', kind: 'core' }] }), [{ id: 'rhcard', title: 'Routing health', section: 'core', core: true }]);
  assert.equal(E.memberRows({ members: [{ name: 'netbox', state: 'ready', where: 'remote', live: true, last_seen_s: 4, skills: [1, 2] }] })[0].detail, 'seen 4s ago · 2 skills');
  const mm = E.memberRows({ members: [{ name: 'jev', state: 'active', where: 'remote', live: true, mode: 'warm', last_result: 'in sync' }, { name: 'x', mode: 'lukewarm' }] });
  assert.equal(mm[0].mode, 'warm'); assert.equal(mm[0].detail, 'in sync'); assert.equal(mm[1].mode, undefined);
  assert.equal(E.modeLabel('cold'), 'cold (asleep, wakes on demand)'); assert.equal(E.modeLabel(undefined), '');
  assert.deepEqual(E.neighbourRows({ routing: { ospf: { verdict: 'healthy', detail: '2 up' }, bgp: 5 } }), [{ protocol: 'ospf', verdict: 'healthy', detail: '2 up' }]);
});

test('card page escapes everything, runs only a nonce script and Ask is optional; running text and gateway pill', () => {
  const html = E.cardPageHtml('cpu', { x: '<img onerror=1>' }, { title: '<b>CPU</b>', reason: '</p><script>1</script>', checks: [{ status: 'ok', headline: '<h>', value: '"v"' }], commands: ['show x'] }, 'NONCE');
  assert.ok(!/<img|<b>CPU|<script>1/.test(html)); assert.match(html, /nonce-NONCE/); assert.match(html, /Ask NetClaw/);
  assert.ok(!/Ask NetClaw/.test(E.cardPageHtml('cpu', {}, undefined, '')));
  assert.match(E.runningText({ sections: { aaa: { text: 'aaa new-model\n' }, snmp: { error: 'Boom' } } }), /section aaa =====\naaa new-model\n!\n.*snmp.*\n! could not be read \(Boom\)/s);
  assert.equal(E.gatewayPill({ state: 'asleep' }).state, 'asleep'); assert.equal(E.gatewayPill({ ok: true, waking: true }).state, 'waking'); assert.equal(E.gatewayPill({}).state, 'ready');
  assert.throws(() => E.chatReply({ error: 'busy' }), /busy/); assert.equal(E.chatReply({ response: 'hi' }), 'hi');
  assert.equal(E.sanitizeThread('chat-1234-abcd'), 'chat-1234-abcd'); assert.equal(E.sanitizeThread('../x'), undefined);
});

test('ordinary Borders are untouched: open-lab and protected contracts, no Edge detection, same discovery error prefix', async t => {
  const original = globalThis.fetch; t.after(() => { globalThis.fetch = original; });
  const serve = doc => { globalThis.fetch = async () => new Response(JSON.stringify(doc), { status: 200, headers: { 'Content-Type': 'application/json' } }); };
  serve(lab); const r = await discoverCloudBorder(ORIGIN);
  assert.equal(E.edgeProfile(r), undefined); assert.equal(labAccess(r.access).mode, 'open-lab'); assert.equal(cloudExecutionMode(r), 'protected'); assert.equal(cloudAccessMode(r), 'open-lab');
  serve({ ...lab, access: undefined }); await assert.rejects(discoverCloudBorder(ORIGIN), /did not advertise an verified cloud Border\. Check the address and server mode\./);
  serve({ ...lab, role: undefined }); await assert.rejects(discoverCloudBorder(ORIGIN), /Failed check: Border role/);
});

test('the Edge document passes the same discovery checks without any Edge-specific branch, and the error explains an Edge without the profile', async t => {
  const original = globalThis.fetch; t.after(() => { globalThis.fetch = original; });
  const serve = doc => { globalThis.fetch = async () => new Response(JSON.stringify(doc), { status: 200, headers: { 'Content-Type': 'application/json' } }); };
  serve(edge()); const r = await discoverCloudBorder(ORIGIN);
  assert.equal(cloudAccessMode(r), 'named-local'); assert.ok(identityAdministration(r)); assert.ok(E.edgeProfile(r));
  serve({ kind: 'openclaw', installationId: ID, label: 'NetClaw Edge Border', readiness: {}, capabilities: { protectedOperations: false } });   // the old minimal document
  await assert.rejects(discoverCloudBorder(ORIGIN), e => /did not advertise an verified cloud Border/.test(e.message) && /Failed check: Border role/.test(e.message) && /NetClaw Edge Border that does not yet serve the VS Code profile/.test(e.message) && !e.message.includes(ID));
  globalThis.fetch = async () => { throw new Error('secret-host-detail'); };
  await assert.rejects(discoverCloudBorder(ORIGIN), e => /Failed check: reach the address/.test(e.message) && !/secret-host-detail/.test(e.message));
});

async function viewsOwner() {
  const file = path.join(fs.mkdtempSync(path.join(os.tmpdir(), 'netclaw-edge-native-')), 'n.mjs');
  await build({ stdin: { contents: "export {assertCloudCommand} from './src/views/owner';", resolveDir: process.cwd() }, outfile: file, bundle: true, platform: 'node', format: 'esm', target: 'node22', logLevel: 'silent', plugins: [{ name: 'vscode-fixture', setup(b) {
    b.onResolve({ filter: /^vscode$/ }, () => ({ path: 'vscode', namespace: 'fixture' }));
    b.onLoad({ filter: /.*/, namespace: 'fixture' }, () => ({ contents: "export const env={remoteName:undefined}; export const workspace={isTrusted:true}; export class EventEmitter {event=()=>({dispose(){}});fire(){}dispose(){}};", loader: 'js' }));
  } }] });
  return import(pathToFileURL(file).href);
}
test('commands: an Edge says "not available on an Edge Border"; an ordinary Border keeps its exact old behaviour', async () => {
  const { assertCloudCommand } = await viewsOwner();
  for (const name of ['manageBorderAccounts', 'ownerPrepare', 'openResourceAccess', 'openNamedWorkspace', 'openChat', 'configureMcp']) assert.throws(() => assertCloudCommand(name, true, [], edge()), /not available on an Edge Border/, name);
  for (const name of ['ownerSignIn', 'ownerSignOut', 'selectConnection', 'openOverview', 'refresh']) assert.doesNotThrow(() => assertCloudCommand(name, true, [], edge()), name);
  // ordinary Border: byte-for-byte the previous results
  assert.throws(() => assertCloudCommand('startClaw', true, [], lab), /local profile|unavailable|supports protected owner operations/);
  assert.doesNotThrow(() => assertCloudCommand('ownerPrepare', true, [], lab));
  assert.throws(() => assertCloudCommand('manageBorderAccounts', true, [], lab), /Named account administration is unavailable/);
  assert.doesNotThrow(() => assertCloudCommand('startClaw', false, [], edge()));   // local profiles are not affected by an Edge runtime object
});
