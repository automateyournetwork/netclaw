import test from 'node:test';
import assert from 'node:assert/strict';
import { History } from './data.js';
import { ext, loadExt } from './ext.js';

test('port churn releases old history after one full window', () => {
  const h = new History(4);
  for (let t = 1; t < 100; t++) h.push({ t, interfaces: [{ name: String(t), rates: { rx_bps: t, tx_bps: t } }] });
  assert.deepEqual([...h.rx.keys()], ['96', '97', '98', '99']);
  assert.equal(h.tx.size, 4);
  assert.equal(h.lastPort.size, 4);
});

test('duplicate card requests share work and a late VLAN read cannot replace a new one', async (t) => {
  const replies = [];
  t.mock.method(globalThis, 'fetch', () => new Promise(resolve => replies.push(vlan => resolve({ ok: true, json: async () => ({ vlan }) }))));
  ext.query.stptree = '?vlan=10';
  const a = loadExt('stptree'), duplicate = loadExt('stptree');
  assert.equal(replies.length, 1);
  ext.query.stptree = '?vlan=20';
  const b = loadExt('stptree');
  replies[1](20);
  await b;
  replies[0](10);
  await Promise.all([a, duplicate]);
  assert.equal(ext.data.stptree.vlan, 20);
});
