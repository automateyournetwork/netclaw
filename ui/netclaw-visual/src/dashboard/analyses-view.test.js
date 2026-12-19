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

test('memory permissions add the personal tools and the memory resource, sorted', async () => {
  const { withMemory } = await import('./analyses-memory.js');
  assert.deepEqual(withMemory(['subnet_calculator'], ['calculator'], 'none'), { tools: ['subnet_calculator'], resources: ['calculator'] });
  assert.deepEqual(withMemory(['subnet_calculator'], ['calculator'], 'read'), { tools: ['memory_get', 'subnet_calculator'], resources: ['calculator', 'memory'] });
  assert.deepEqual(withMemory(['pyats_run_show_command', 'subnet_calculator'], ['calculator', 'poc-1kv'], 'write'),
    { tools: ['memory_get', 'memory_put', 'pyats_run_show_command', 'subnet_calculator'], resources: ['calculator', 'memory', 'poc-1kv'] });
});
