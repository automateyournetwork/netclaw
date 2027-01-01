// Exercise the browser renderers outside the shipped Edge kit.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import vm from 'node:vm';

function renderers(ports) {
  const view = {
    sample: { traffic: { state: 'current', ports }, cards: [] },
    t: {},
    document: { addEventListener() {} },
    chip: (value) => '[' + value + ']',
    esc: (value) => String(value ?? '—'),
    when: () => '',
    jump: () => '',
    search: '',
    vrf: '',
  };
  const source = (file) =>
    readFileSync(new URL('../../mcp-servers/catalyst-edge-mcp/nxos/static/' + file, import.meta.url), 'utf8');
  const fabric = source('fabric.js');
  vm.runInNewContext(
    [
      source('delegation.js'),
      source('observations.js'),
      fabric.slice(fabric.indexOf('function table('), fabric.indexOf('const subtitle =')),
      fabric.slice(fabric.indexOf('function rows('), fabric.indexOf('function table(')),
      fabric.slice(fabric.indexOf('const subtitle ='), fabric.indexOf('\n', fabric.indexOf('const subtitle ='))),
      fabric.slice(fabric.indexOf('function ospfInterfaces('), fabric.indexOf('function routing(')),
      fabric.slice(fabric.indexOf('function checkInfo('), fabric.indexOf('function rolePanel(')),
    ].join('\n'),
    view,
  );
  return view;
}

test('interface evidence still shows zero peers without a neighbor table', () => {
  const view = renderers();
  assert.equal(view.ospfInterfaces(), '');
  view.t.spines = [
    { interface: 'Lo0', type: 'LOOPBACK', neighbors: 0 },
    { interface: 'Eth1/8', type: 'P2P', neighbors: 0, state: 'up', vrf: 'red' },
    { interface: 'Eth1/9', type: 'P2P', neighbors: 1, state: 'up', vrf: 'blue' },
  ];
  view.vrf = 'red';
  const html = view.ospfInterfaces();
  assert.match(html, /OSPF interface counts/);
  assert.match(html, /Eth1\/8/);
  assert.match(html, /<td>0<\/td>/);
  assert.doesNotMatch(html, /Lo0|Eth1\/9|undefined/);
});

test('traffic overview includes quiet ports and keeps missing observations distinct', () => {
  const view = renderers([
    { state: 'observed', format: 'IPFIX', frames: 8, records: 3 },
    { state: 'quiet', format: 'IPFIX' },
    { state: 'quiet', format: 'NetFlow v9' },
    { state: 'rejected', format: 'IPFIX' },
  ]);
  const card = view.trafficPulse();
  assert.match(card, /IPFIX ↗<\/span><strong>3</);
  assert.match(card, /NetFlow v9 ↗<\/span><strong>0</);
  assert.match(card, /Capture ↗<\/span><strong>8</);
  assert.match(card, /drops unknown/);
  assert.doesNotMatch(card, /NaN|undefined/);
  const missing = renderers([{ state: 'unavailable', format: 'IPFIX' }]).trafficPulse();
  assert.match(missing, /IPFIX ↗<\/span><strong>—</);
  assert.match(missing, /Capture ↗<\/span><strong>—</);
});

test('CVE lookup success never draws a green verification badge on either switch', () => {
  const view = renderers();
  const id = 'CVE-2025-1234';
  const result = {
    member: 'cve',
    version: '10.6(2)',
    at: 1798675200,
    state: 'verified',
    count: 1,
    ids: [id],
    records: [{ id, status: 'Modified' }],
    missing: [],
  };
  for (const listed of [0, 1, null]) {
    const catalog = { date: '2026-12-30', checked: 1 };
    const local = view.checkInfo('cve', {
      ...result,
      kev: listed == null ? null : { ...catalog, ids: listed ? [id] : [] },
    });
    const remote = view.remoteReceipt({
      state: 'completed',
      ref: 'read',
      result: { ...result, missing: 0, kev: listed == null ? null : { ...catalog, listed } },
    });
    for (const body of [local, remote]) {
      assert.match(body, /NVD records retrieved/);
      assert.doesNotMatch(body, /\[verified\]|undefined|NaN/);
      if (listed == null) assert.match(body, /CISA KEV coverage unknown/);
      else assert.ok(body.includes(listed + ' of 1 listed') && body.includes(catalog.date));
    }
    if (listed === 1) assert.match(local, /Listed in KEV · CVE-2025-1234/);
    else assert.doesNotMatch(local, /Listed in KEV/);
  }
});

test('AEtest shows failed and unmeasured signals even if both parsers agree', () => {
  const view = renderers();
  const result = {
    member: 'pyats',
    ref: 'read',
    at: 200000,
    version: '10.6(2)',
    state: 'agrees',
    checks: [{ key: 'resources', edge: 96, genie: 96, state: 'agrees' }],
    aetest: {
      cpu: 'failed',
      memory: 'unknown',
      ospf: 'passed',
      isis: 'passed',
      evpn: 'passed',
      nve: 'passed',
      vni: 'passed',
    },
  };
  for (const render of [
    () => view.checkInfo('pyats', result),
    () => view.remoteReceipt({ state: 'completed', result }),
  ]) {
    const body = render();
    assert.match(body, /AEtest · observed health/);
    assert.match(body, /class="scroller" tabindex="0" role="group" aria-label="Condition, Outcome"/);
    assert.match(body, /CPU 96% · limit 90%<\/td><td>\[failed\]/);
    assert.match(body, /Memory at or below 90%<\/td><td>\[unknown\]/);
    assert.match(body, /Parser values agree/);
    assert.equal(body.match(/\[passed\]/g).length, 5);
  }
  delete result.aetest;
  assert.match(view.checkInfo('pyats', result), /No complete AEtest result/);
});

test('a completed remote comparison still presents each individual check state', () => {
  const view = renderers();
  const html = view.remoteReceipt({
    state: 'completed',
    result: { state: 'review', checks: [{ key: 'neighbors', state: 'different' }] },
  });
  assert.match(html, /<th>State<\/th>/);
  assert.match(html, /<td>\[different\]<\/td>/);
  assert.doesNotMatch(html, /<th>completed/);
  assert.match(view.remoteReceipt({ state: 'withdrawn' }), /withdrawn/);
});

test('the overview, handover and Viz separate connected members from their results', () => {
  const source = (file) => readFileSync(new URL('../../' + file, import.meta.url), 'utf8');
  const dashboard = source('mcp-servers/catalyst-edge-mcp/nxos/static/fabric.js');
  const viz = source('ui/netclaw-visual/src/viz-edge/nexus-observations.js');
  const sample = {
    state: 'current',
    findings: [],
    feeds: {},
    finished: 200000,
    specialists: [
      {
        role: 'psirt',
        name: 'Cisco PSIRT',
        status: 'warn',
        detail: 'Previous result. 7 release candidates.',
        observed_at: 190000,
      },
      {
        role: 'cve',
        name: 'NVD references',
        status: 'unknown',
        detail: 'No verified result.',
        observed_at: null,
      },
    ],
    risk_status: [{ name: 'psirt', scoped: true, live: true, state: 'active', heartbeat_age_s: 7 }],
  };
  const view = {
    sample,
    panel: (_key, body) => body,
    chip: (value) => '[' + value + ']',
    jump: () => '',
    row: (k, v) => k + ' ' + v,
    foot: (text) => text,
    fmt: (x) => x,
  };
  vm.runInNewContext(
    [
      dashboard.slice(dashboard.indexOf('const esc ='), dashboard.indexOf('const pages =')),
      dashboard.slice(
        dashboard.indexOf('const viewFor ='),
        dashboard.indexOf(';', dashboard.indexOf('const viewFor =')) + 1,
      ),
      dashboard.slice(dashboard.indexOf('function findings('), dashboard.indexOf('function sessions(')),
      dashboard.slice(dashboard.indexOf('function resultSummary('), dashboard.indexOf('function assistant(')),
      viz.slice(viz.indexOf('function specialistRows('), viz.indexOf('function operational(')),
    ].join('\n'),
    view,
  );
  for (const text of [view.findings(), view.specialistRows(sample).join(' ')]) {
    assert.match(text, /7 release candidates/);
    assert.match(text, /No verified result/);
    assert.match(text, /overlap/);
    assert.doesNotMatch(text, /No exceptions detected|undefined|Invalid Date/);
  }
  assert.match(view.findings(), /href="\/edge#security"/);
  assert.match(view.handoverText(), /1 review · 1 unknown/);
  assert.match(view.specialistRows(sample).join(' '), /7s ago/);
  sample.specialists[0].detail = '<img onerror=bad>';
  assert.doesNotMatch(view.findings(), /<img/);
  delete sample.specialists;
  assert.match(view.specialistRows(sample).join(' '), /unavailable/i);
});

test('Incident watch never turns peer incident counts into an overall health badge', () => {
  const source = readFileSync(
    new URL('../../mcp-servers/catalyst-edge-mcp/nxos/static/fabric.js', import.meta.url),
    'utf8',
  );
  const now = Date.now() / 1000;
  const remote = {
    current: true,
    status: 'green',
    at: now - 12,
    expires: now + 138,
    open: 0,
    uncertain: 0,
    conditions: [],
  };
  const incidents = { enabled: true, available: true, active: [], attempts: 0, limit: 5, remote };
  const view = {
    sample: { federation: { device: 'Other<Leaf>', incidents } },
    chip: (value, tone) => '[' + value + '/' + tone + ']',
    jump: () => '',
    panel: (_id, body, _wide, _title, badge) => badge + body,
  };
  vm.runInNewContext(
    source.slice(source.indexOf('const esc ='), source.indexOf('const pages =')) +
      source.slice(source.indexOf('function incidentPanel(')),
    view,
  );
  for (const compact of [false, true]) {
    const html = view.incidentPanel(compact);
    assert.match(html, /Other&lt;Leaf&gt;/);
    assert.match(html, /0 open/);
    assert.match(html, /excludes specialist findings/);
    assert.doesNotMatch(html, /green|\/good|Other<Leaf>|undefined/i);
  }
  remote.current = false;
  assert.match(view.incidentPanel(true), /incomplete/i);
  Object.assign(remote, { status: 'red', current: true, open: 2, uncertain: 1 });
  assert.match(view.incidentPanel(), /Critical\/critical.*2 open.*1 uncertain/);
  remote.at = now - 170;
  assert.doesNotMatch(view.incidentPanel(), /2 open|Other&lt;Leaf/);
  remote.at = now - 12;
  incidents.available = false;
  assert.doesNotMatch(view.incidentPanel(), /2 open|Other&lt;Leaf/);
  incidents.remote = null;
  assert.match(view.incidentPanel(), /peer incident report/i);
});
