import test from 'node:test';
import assert from 'node:assert/strict';
import { analysisReferences } from '../shared/protected-operations-client.js';

test('analysis identifiers keep several conversations and nothing private', () => {
  const store = new Map(), storage = { getItem: k => store.has(k) ? store.get(k) : null, setItem: (k, v) => store.set(k, v) };
  const refs = analysisReferences('inst', 'subject-a', storage);
  refs.upsert({ client_nonce: 'n-1', label: 'first' });
  refs.upsert({ client_nonce: 'n-2', label: 'second', operation_id: '00000000-0000-4000-8000-000000000001' });
  refs.upsert({ client_nonce: 'n-1', label: 'first', operation_id: '00000000-0000-4000-8000-000000000002' });
  assert.deepEqual(refs.list().map(r => r.client_nonce), ['n-1', 'n-2']);
  assert.throws(() => refs.upsert({ client_nonce: 'bad nonce', label: 'x' }));
  assert.equal(analysisReferences('inst', 'subject-b', storage).list().length, 0);   // per user
  refs.remove('n-2'); assert.deepEqual(refs.list().map(r => r.client_nonce), ['n-1']);
  assert.ok(!JSON.stringify([...store.values()]).includes('review'));
});
