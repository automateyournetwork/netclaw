// Runs INSIDE a real VS Code extension host (scripts/edge-editor.mjs): the real extension against a real (dev-authenticated) Edge app over HTTPS.
const vscode = require('vscode'), assert = require('node:assert/strict'), fs = require('node:fs'), path = require('node:path');
const pause = ms => new Promise(r => setTimeout(r, ms));
exports.run = async () => {
  const origin = process.env.NETCLAW_TEST_URL, id = process.env.NETCLAW_TEST_ID, report = process.env.NETCLAW_TEST_REPORT, out = { checks: [] };
  const ok = (label, extra) => { out.checks.push(label); if (extra) out[label] = extra; fs.writeFileSync(report, JSON.stringify(out, null, 2)); };
  const ext = vscode.extensions.getExtension('NetClaw.netclaw'); assert.ok(ext, 'the extension under development is present');
  const api = await ext.activate(); ok('activated', vscode.version);
  const profile = await api.profiles.save({ label: 'Edge dev', url: origin, installationId: id, mode: 'remote-border', harness: 'openclaw' });
  await api.connection.connect(profile);
  assert.equal(api.connection.identity.role, 'border'); assert.equal(api.connection.identity.installationId, id);
  ok('discovery accepted (role border, pinned installation id)');
  const edgeMod = api.connection.owner.runtime.capabilities.edgeProfile; assert.equal(edgeMod.schema, 1); ok('edgeProfile advertised', edgeMod.features.length);
  const session = await api.connection.owner.login('pw', 'admin'); assert.equal(session.principal.subject, 'admin'); api.connection.changed.fire();
  ok('sign-in with the switch login works', session.principal.roles);
  let snap;
  for (let i = 0; i < 40; i++) { snap = await vscode.commands.executeCommand('netclaw.catclaw._snapshot'); if (snap.status.colour !== 'unknown' && /Critical/.test(JSON.stringify(snap.trees.findings))) break; await pause(250); }
  const labels = t => JSON.stringify(snap.trees[t]);
  assert.ok(snap.status.visible && /CatClaw/.test(snap.status.text) && ['green', 'yellow', 'red'].includes(snap.status.colour), 'status ' + JSON.stringify(snap.status));
  ok('status bar item', snap.status);
  assert.ok(/Critical/.test(labels('findings')) && /Interface Te1\/1\/1 is down/.test(labels('findings')), labels('findings')); ok('findings tree populated');
  assert.ok(/Core dashboard cards/.test(labels('cards')) && /Routing health/.test(labels('cards')), labels('cards').slice(0, 300)); ok('cards tree lists core cards', snap.trees.cards.map(c => c.label + ':' + c.description));
  assert.ok(/cold/.test(labels('members')) && /hot/.test(labels('members')) && /jev/.test(labels('members')), labels('members')); ok('members tree shows cold/warm/hot', snap.trees.members.map(m => m.label + ' ' + m.description));
  assert.ok(snap.trees.timeline.length >= 1 && !/Could not load/.test(labels('timeline')), labels('timeline').slice(0, 200)); ok('timeline tree', snap.trees.timeline.length);
  const diags = vscode.languages.getDiagnostics().flatMap(([uri, ds]) => ds.map(d => ({ uri: uri.toString(), source: d.source, severity: d.severity, message: d.message })));
  const mine = diags.filter(d => d.source === 'CatClaw');
  assert.ok(mine.some(d => d.severity === vscode.DiagnosticSeverity.Error && /Te1\/1\/1/.test(d.message)) && mine.some(d => d.severity === vscode.DiagnosticSeverity.Warning), JSON.stringify(diags));
  ok('Problems diagnostics (source CatClaw)', mine.map(d => d.severity + ' ' + d.message));
  // the embed: open the dashboard in VS Code's Simple Browser through the loopback proxy
  await vscode.commands.executeCommand('netclaw.catclaw.openDashboard');
  const state = await vscode.commands.executeCommand('netclaw.catclaw._embedState'); assert.ok(state.running && state.port > 0, JSON.stringify(state));
  let tab;
  for (let i = 0; i < 40 && !tab; i++) { tab = vscode.window.tabGroups.all.flatMap(g => g.tabs).find(t => /NetClaw Edge/.test(String(t.label))); if (!tab) await pause(250); }
  assert.ok(tab, 'a Simple Browser tab titled by the real Edge page is open: ' + vscode.window.tabGroups.all.flatMap(g => g.tabs.map(t => t.label)).join(' | '));
  ok('Simple Browser tab shows the real Edge page (title from the page itself)', tab.label);
  const url = state.testUrl; assert.match(url, /^http:\/\/127\.0\.0\.1:\d+\/[A-Za-z0-9_-]{43}\/edge$/);
  await pause(2500);
  if (process.env.NETCLAW_TEST_CDP_PORT && process.env.NETCLAW_TEST_SHOT) {
    try {
      const targets = await (await fetch('http://127.0.0.1:' + process.env.NETCLAW_TEST_CDP_PORT + '/json')).json();
      const page = targets.find(t => t.type === 'page' && /workbench/.test(t.url)); const ws = new WebSocket(page.webSocketDebuggerUrl);
      await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });
      const shot = await new Promise(res => { ws.onmessage = m => { const d = JSON.parse(m.data); if (d.id === 1) res(d.result && d.result.data); }; ws.send(JSON.stringify({ id: 1, method: 'Page.captureScreenshot', params: { format: 'png' } })); });
      if (shot) { fs.writeFileSync(process.env.NETCLAW_TEST_SHOT, Buffer.from(shot, 'base64')); ok('screenshot of the VS Code window with the embedded dashboard', process.env.NETCLAW_TEST_SHOT); }
      ws.close();
    } catch (e) { ok('screenshot skipped', String(e && e.message)); }
  }
  const r = await fetch(url.split('#')[0]); const html = await r.text();
  assert.equal(r.status, 200); assert.ok(/NetClaw|Edge|CatClaw/i.test(html) && html.length > 5000, 'the real /edge page: ' + html.length);
  assert.equal(r.headers.get('x-frame-options'), null); assert.ok(!/frame-ancestors/i.test(r.headers.get('content-security-policy') || ''));
  assert.equal(r.headers.get('set-cookie'), null);
  ok('proxy serves the real /edge page, frame headers gone, no Set-Cookie', html.length);
  const u = new URL(url), base = u.origin;
  assert.equal((await fetch(base + '/edge')).status, 404); assert.equal((await fetch(u.origin + '/' + 'x'.repeat(43) + '/edge')).status, 404);
  ok('no-token and wrong-token requests are refused');
  const viz = await fetch(url.replace(/\/edge\b.*$/, '/edge/viz')); assert.equal(viz.status, 200); await viz.arrayBuffer(); ok('live telemetry page /edge/viz through the proxy', viz.status);
  const chat = await fetch(url.replace(/\/edge\b.*$/, '/chat')); assert.ok([200, 303].includes(chat.status)); await chat.arrayBuffer(); ok('chat page /chat through the proxy', chat.status);
  const api2 = await fetch(url.replace(/\/edge\b.*$/, '/edge/api/state')); assert.equal(api2.status, 200); const st = await api2.json(); assert.ok(st && typeof st === 'object'); ok('Edge page API (/edge/api/state) works through the proxy with the cookie held server-side');
  // sign out: the proxy goes away with the session
  await vscode.commands.executeCommand('netclaw.ownerSignOut').then(() => undefined, () => undefined);
  await api.connection.owner.logout().catch(() => undefined); api.connection.changed.fire(); await pause(1500);
  const after = await vscode.commands.executeCommand('netclaw.catclaw._embedState');
  assert.equal(after.running, false); ok('the proxy stops when the session ends');
  out.complete = true; fs.writeFileSync(report, JSON.stringify(out, null, 2));
};
