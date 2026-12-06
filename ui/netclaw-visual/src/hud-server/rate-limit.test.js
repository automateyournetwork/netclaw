// Spec 209 T051 (FR-027, HUD-05, BDR-16): per-caller sign-in throttles, the trusted front
// address, the break-glass allowance and SSO grant reservations.
import test from 'node:test';
import assert from 'node:assert/strict';
import express from 'express';
import { randomBytes } from 'node:crypto';
import { DatabaseSync } from 'node:sqlite';
import { clientAddress, createRateLimiter, normalizeAddress, LIMITS } from './rate-limit.js';
import { mountProtectedOperations } from './protected-operations.js';
import { ProtectedError } from './protected-client.js';
import { createGrantStore, GRANT_LIMITS, secret } from './sso-store.js';

const request = (peer, headers = {}) => {
  const rawHeaders = Object.entries(headers).flatMap(([k, v]) => [k, v]);
  const lower = Object.fromEntries(Object.entries(headers).map(([k, v]) => [k.toLowerCase(), v]));
  return { socket: { remoteAddress: peer }, rawHeaders, headers: lower, get: name => lower[name.toLowerCase()] };
};
const refusal = (fn, code) => assert.throws(fn, error => error instanceof ProtectedError && error.status === 429 && error.code === code);

test('limits are 5 per username+address, 20 per address and 600 global, with a 5 break-glass allowance', () => {
  assert.deepEqual({ ...LIMITS }, { perIdentity: 5, perAddress: 20, global: 600, breakGlass: 5, windowMs: 60_000 });
});

test('one address exhausting a username or its own bucket leaves other callers alone; refusals are not counted', () => {
  let time = 1_000_000;
  const limiter = createRateLimiter({ code: 'bootstrap_rate_limited', now: () => time });
  for (let i = 0; i < 5; i++) limiter.take({ address: '198.51.100.1', identity: 'user:owner' });
  refusal(() => limiter.take({ address: '198.51.100.1', identity: 'user:owner' }), 'bootstrap_rate_limited');
  // The same username from another address, and another username from the same address, still work.
  limiter.take({ address: '198.51.100.2', identity: 'user:owner' });
  for (let i = 0; i < 15; i++) limiter.take({ address: '198.51.100.1', identity: 'user:u' + i });
  refusal(() => limiter.take({ address: '198.51.100.1', identity: 'user:fresh' }), 'bootstrap_rate_limited');
  for (let i = 0; i < 50; i++) assert.throws(() => limiter.take({ address: '198.51.100.1', identity: 'user:x' + i }));
  limiter.take({ address: '198.51.100.3', identity: 'user:owner' });
  // Buckets reset after the window.
  time += 60_000;
  limiter.take({ address: '198.51.100.1', identity: 'user:owner' });
});

test('the global ceiling refuses everyone except the break-glass allowance, which is bounded on its own', () => {
  const limiter = createRateLimiter({ global: 30, perAddress: 20, now: () => 5 });
  for (let a = 0; a < 30; a++) limiter.take({ address: '203.0.113.' + a });
  assert.throws(() => limiter.take({ address: '203.0.113.200' }), e => e.status === 429 && e.retryAfter === 60);
  for (let i = 0; i < 5; i++) limiter.take({ address: '127.0.0.1', identity: 'user:owner' + i, local: true });
  refusal(() => limiter.take({ address: '127.0.0.1', identity: 'user:other', local: true }), 'rate_limited');
});

test('the key table is bounded: when it is full of live buckets a new caller is refused, never grown', () => {
  const limiter = createRateLimiter({ maxKeys: 4, now: () => 1 });
  for (let a = 0; a < 3; a++) limiter.take({ address: '192.0.2.' + a });
  assert.throws(() => limiter.take({ address: '192.0.2.200', identity: 'user:z' }), e => e.status === 429);
  assert.ok(limiter.size() <= 4);
});

test('X-NetClaw-Client-Address is believed only from loopback with the header trusted', () => {
  const header = { 'X-NetClaw-Client-Address': '198.51.100.9' };
  assert.deepEqual(clientAddress(request('127.0.0.1', header)), { address: '127.0.0.1', local: false });
  assert.deepEqual(clientAddress(request('192.0.2.7', header), { trustedHeader: true }), { address: '192.0.2.7', local: false });
  assert.deepEqual(clientAddress(request('::ffff:127.0.0.1', header), { trustedHeader: true }), { address: '198.51.100.9', local: false });
  assert.deepEqual(clientAddress(request('::1', { 'x-netclaw-client-address': '2001:DB8::1' }), { trustedHeader: true }), { address: '2001:db8::1', local: false });
  // No header from the loopback front with the header trusted: a direct request on the Border host.
  assert.deepEqual(clientAddress(request('127.0.0.1'), { trustedHeader: true }), { address: '127.0.0.1', local: true });
  for (const bad of ['198.51.100.9, 203.0.113.1', 'unknown', '', '1.2.3.4.5']) {
    assert.throws(() => clientAddress(request('127.0.0.1', { 'X-NetClaw-Client-Address': bad }), { trustedHeader: true }), e => e.status === 400);
  }
  const twice = request('127.0.0.1', header); twice.rawHeaders.push('x-netclaw-client-address', '203.0.113.1');
  assert.throws(() => clientAddress(twice, { trustedHeader: true }), e => e.status === 400);
  assert.equal(normalizeAddress('::ffff:192.0.2.1'), '192.0.2.1');
  assert.equal(normalizeAddress('not-an-ip'), null);
});

function memoryDb(t) {
  const memory = new DatabaseSync(':memory:');
  t.after(() => memory.close());
  return { query: async (sql, args) => memory.prepare(sql).all(...args),
    execute: async statements => statements.map(([sql, ...args]) => ({ rows_affected: memory.prepare(sql).run(...args).changes })) };
}

test('SSO grant reservations: 8 live grants per address and 64 device grants; browser grants keep their room', async t => {
  assert.deepEqual({ ...GRANT_LIMITS }, { total: 256, device: 64, perAddress: 8 });
  const store = createGrantStore(memoryDb(t), 'installation/x', randomBytes(32));
  const device = (address) => store.create(secret(), { kind: 'cli' }, secret(), randomBytes(6).toString('hex'), { address });
  for (let i = 0; i < 8; i++) await device('198.51.100.1');
  await assert.rejects(device('198.51.100.1'), /sso_address_capacity/);
  await assert.rejects(store.create(secret(), { kind: 'browser' }, null, null, { address: '198.51.100.1' }), /sso_address_capacity/);
  for (let i = 8; i < 64; i++) await device('203.0.113.' + i);
  await assert.rejects(device('192.0.2.1'), /sso_device_capacity/);
  await store.create(secret(), { kind: 'browser' }, null, null, { address: '192.0.2.1' });
  await store.create(secret(), { kind: 'mobile' }, null, null, { address: '192.0.2.2' });
});

async function loginFixture(t, { trusted = true } = {}) {
  const ID = '00000000-0000-4000-8000-000000000209', calls = [];
  const client = { async call(method, params) {
    calls.push({ method, params });
    if (method === 'owner.login') throw new ProtectedError('invalid_credentials', 401);
    if (method === 'owner.features') return { named: true };
    throw new ProtectedError('unavailable', 503);
  } };
  const config = { enabled: true, secure: false, origins: [], access: { mode: 'named-local' }, trustedClientAddressHeader: trusted };
  const app = express();
  mountProtectedOperations(app, { installation: { installationId: ID }, config, client });
  const server = app.listen(0, '127.0.0.1'); await new Promise(resolve => server.once('listening', resolve));
  t.after(() => new Promise(resolve => server.close(resolve)));
  const url = `http://127.0.0.1:${server.address().port}`; config.origins.push(url);
  const login = (username, address) => fetch(url + '/api/hud/owner/session', { method: 'POST',
    headers: { Origin: url, 'X-NetClaw-Installation': ID, 'Content-Type': 'application/json', 'X-NetClaw-Owner-Bootstrap': '1',
      ...(address ? { 'X-NetClaw-Client-Address': address } : {}) },
    body: JSON.stringify({ username, password: 'wrong-fixture-password' }) });
  return { login, calls };
}

test('password login: an anonymous flood no longer locks every user out, and the Border host keeps a break-glass path', async t => {
  const f = await loginFixture(t);
  for (let i = 0; i < 5; i++) assert.equal((await f.login('owner', '198.51.100.66')).status, 401);
  const limited = await f.login('owner', '198.51.100.66');
  assert.equal(limited.status, 429);
  assert.equal((await limited.json()).code, 'bootstrap_rate_limited');
  assert.ok(Number(limited.headers.get('retry-after')) >= 1);
  // Before: 10 attempts per process blocked everyone. Now another address, and the owner at the host, still reach the Border.
  assert.equal((await f.login('owner', '198.51.100.67')).status, 401);
  for (let i = 0; i < 15; i++) await f.login('user' + i, '198.51.100.66');
  assert.equal((await f.login('someone', '198.51.100.66')).status, 429);
  assert.equal((await f.login('owner')).status, 401);
  assert.equal(f.calls.filter(c => c.method === 'owner.login').length, 5 + 1 + 15 + 1);
});

test('without the trusted header configured the front address is ignored and the socket address is used', async t => {
  const f = await loginFixture(t, { trusted: false });
  for (let i = 0; i < 5; i++) await f.login('owner', '198.51.100.' + i);
  assert.equal((await f.login('owner', '198.51.100.200')).status, 429);
});
