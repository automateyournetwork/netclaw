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
  };
  const source = (file) =>
    readFileSync(new URL('../../mcp-servers/catalyst-edge-mcp/nxos/static/' + file, import.meta.url), 'utf8');
  const fabric = source('fabric.js');
  vm.runInNewContext(
    [
      source('delegation.js'),
      source('observations.js'),
      fabric.slice(fabric.indexOf('function table('), fabric.indexOf('const subtitle =')),
    ].join('\n'),
    view,
  );
  return view;
}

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
