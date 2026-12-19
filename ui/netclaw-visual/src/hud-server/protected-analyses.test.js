// Spec 250: HUD routes for contract v3 analyses. The Border decides authority; these routes only
// shape input, carry the session's auth context, and refuse malformed requests before the bridge.
import test from 'node:test';
import assert from 'node:assert/strict';
import express from 'express';
import crypto from 'node:crypto';
import { mountProtectedOperations } from './protected-operations.js';
import { ProtectedError } from './protected-client.js';

const ID = '00000000-0000-4000-8000-000000000250', COOKIE = 'c'.repeat(43), CSRF = 's'.repeat(43), SESSION_HASH = crypto.createHash('sha256').update('c'.repeat(43)).digest('hex');
const PRINCIPAL = { issuer: 'local', subject: '00000000-0000-4000-8000-0000000000a1', display_name: 'Alice', roles: ['operator'] };
const GRANT = '00000000-0000-4000-8000-00000000000a', OP = '00000000-0000-4000-8000-00000000000b';
const LIMITS = { inference_timeout_ms: 90000, tool_timeout_ms: 30000, max_inference_calls: 7, max_tool_calls: 6, max_output_bytes: 262144, max_input_tokens: 150000, max_output_tokens: 10000, max_wall_seconds: 600, max_devices: 1 };
const GRANT_LIMITS = { max_model_calls: 10, max_input_tokens: 200000, max_output_tokens: 20000, max_tool_calls: 8, max_wall_seconds: 900, max_output_bytes: 524288, max_devices: 1 };

async function fixture(t) {
  const calls = [], config = { enabled: true, secure: false, origins: [] };
  const client = { async call(method, params) {
    if (method === 'owner.features') return { named: true };
    if (method === 'owner.session') return { principal: PRINCIPAL, auth_generation: 1, session_hash: SESSION_HASH, csrf_token: CSRF, expires_ms: Date.now() + 3600000, installation_id: ID };
    calls.push({ method, params });
    assert.deepEqual(params.auth_context, { principal: PRINCIPAL, auth_generation: 1, session_hash: SESSION_HASH });
    if (method === 'analysis_grant' && params.grantee_subject === PRINCIPAL.subject) throw new ProtectedError('owner_only', 403);
    return { ok: method };
  } };
  const app = express(); const mounted = mountProtectedOperations(app, { installation: { installationId: ID }, config, client });
  const server = app.listen(0, '127.0.0.1'); await new Promise(resolve => server.once('listening', resolve));
  t.after(() => new Promise(resolve => server.close(resolve)));
  const url = `http://127.0.0.1:${server.address().port}`; config.origins.push(url);
  const headers = { Origin: url, 'X-NetClaw-Installation': ID, Cookie: `${mounted.cookieName}=${COOKIE}`, 'Content-Type': 'application/json', 'X-NetClaw-CSRF': CSRF };
  const request = (suffix, method = 'GET', body, extra = {}) => fetch(url + suffix, { method, headers: { ...headers, ...extra }, ...(body === undefined ? {} : { body: JSON.stringify(body) }) });
  return { request, calls };
}

const prepare = (change = {}) => ({ client_nonce: 'n-1', grant_id: GRANT, member_id: 'risk/member', model_profile_id: 'hosted-foundry-gpt-oss-120b-dz',
  task: 'Walk adjacent /24 subnets from 10.20.0.0/24.', tools: ['subnet_calculator'], resources: ['calculator'], limits: { ...LIMITS }, ...change });

test('each analysis route forwards exactly one bridge method with the session auth context', async t => {
  const f = await fixture(t);
  const routes = [
    ['/api/hud/analyses/grants', 'GET', undefined, 'analysis_grants', {}],
    ['/api/hud/analyses/grants', 'POST', { grantee_subject: '00000000-0000-4000-8000-0000000000b2', member_id: 'risk/member', tools: ['subnet_calculator'], resources: ['calculator'], limits: GRANT_LIMITS, ttl_ms: 3600000 }, 'analysis_grant', null],
    [`/api/hud/analyses/grants/${GRANT}/revoke`, 'POST', {}, 'analysis_revoke_grant', { grant_id: GRANT }],
    [`/api/hud/analyses/grants/${GRANT}/amend`, 'POST', { member_id: 'risk/member', tools: ['memory_get', 'subnet_calculator'], resources: ['calculator', 'memory'], limits: GRANT_LIMITS }, 'analysis_amend_grant',
      { grant_id: GRANT, member_id: 'risk/member', tools: ['memory_get', 'subnet_calculator'], resources: ['calculator', 'memory'], limits: GRANT_LIMITS }],
    ['/api/hud/analyses/catalog?member_id=risk%2Fmember', 'GET', undefined, 'analysis_catalog', { member_id: 'risk/member' }],
    ['/api/hud/analyses', 'POST', prepare(), 'analysis_prepare', null],
    [`/api/hud/analyses/${OP}/decision`, 'POST', { revision: 1, review_digest: 'a'.repeat(64), decision: 'approve' }, 'analysis_decision', { operation_id: OP, revision: 1, review_digest: 'a'.repeat(64), decision: 'approve' }],
  ];
  for (const [path, method, body, expected, params] of routes) {
    const response = await f.request(path, method, body);
    assert.equal(response.status, 200, path);
    const call = f.calls.at(-1); assert.equal(call.method, expected);
    const { auth_context: _auth, ...rest } = call.params;
    assert.deepEqual(rest, params ?? body);
  }
});

test('malformed analysis requests are refused before the bridge and marked not submitted', async t => {
  const f = await fixture(t);
  const bad = [
    prepare({ task: '' }), prepare({ task: 'x'.repeat(2001) }), prepare({ task: 'bell\u0007' }), prepare({ task: ' padded' }),
    prepare({ tools: ['b', 'a'] }), prepare({ tools: [] }), prepare({ resources: ['calculator', 'calculator'] }),
    prepare({ limits: { ...LIMITS, max_tool_calls: 0 } }), prepare({ limits: { ...LIMITS, extra: 1 } }), prepare({ limits: { ...LIMITS, expires_at_ms: 1 } }),
    prepare({ grant_id: 'not-a-uuid' }), { ...prepare(), unexpected: true },
  ];
  for (const body of bad) {
    const response = await f.request('/api/hud/analyses', 'POST', body);
    assert.equal(response.status, 400); assert.equal((await response.json()).admission, 'not_submitted');
  }
  assert.equal((await f.request(`/api/hud/analyses/${OP}/decision`, 'POST', { revision: 1, review_digest: 'a'.repeat(64), decision: 'maybe' })).status, 400);
  assert.equal((await f.request('/api/hud/analyses/grants/x/revoke', 'POST', {})).status, 400);
  assert.equal((await f.request('/api/hud/analyses/grants', 'POST', { grantee_subject: 'x' })).status, 400);
  assert.equal((await f.request(`/api/hud/analyses/grants/${GRANT}/amend`, 'POST', { member_id: 'risk/member', tools: ['subnet_calculator'], resources: ['calculator'] })).status, 400);
  assert.equal((await f.request(`/api/hud/analyses/grants/${GRANT}/amend`, 'POST', { member_id: 'risk/member', tools: ['subnet_calculator', 'memory_get'], resources: ['calculator'], limits: GRANT_LIMITS })).status, 400);
  assert.equal(f.calls.length, 0);
});

test('Border refusals pass through as fixed codes; CSRF is required for mutations', async t => {
  const f = await fixture(t);
  const refused = await f.request('/api/hud/analyses/grants', 'POST', { grantee_subject: PRINCIPAL.subject, member_id: 'risk/member', tools: ['subnet_calculator'], resources: ['calculator'], limits: GRANT_LIMITS, ttl_ms: 1000 });
  assert.equal(refused.status, 403); assert.equal((await refused.json()).code, 'owner_only');
  const before = f.calls.length;
  const noCsrf = await f.request('/api/hud/analyses', 'POST', prepare(), { 'X-NetClaw-CSRF': 'x'.repeat(43) });
  assert.notEqual(noCsrf.status, 200); assert.equal(f.calls.length, before);
});
