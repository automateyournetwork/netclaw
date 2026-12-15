// Spec 227: the Single sign-on screen presents the Border's wizard state and never keeps a secret.
import assert from 'node:assert/strict';
import test from 'node:test';
import { setTimeout as wait } from 'node:timers/promises';
import { fileURLToPath } from 'node:url';
import { build } from 'esbuild';
import { JSDOM } from 'jsdom';
import { certificateDer, cleanMappings, nextStep, wizardMessage } from './sso-wizard-model.js';

const compiled = await build({
  stdin: {
    contents: `import React from 'react'; import {createRoot} from 'react-dom/client';
      import AdminScreens from './AdminScreens.jsx';
      const root=createRoot(document.getElementById('root'));
      window.show=element=>root.render(element); window.views={React, AdminScreens};`,
    resolveDir: fileURLToPath(new URL('.', import.meta.url)), loader: 'jsx',
  },
  bundle: true, write: false, format: 'iife', define: { 'process.env.NODE_ENV': '"production"' },
});
const OWNER = { issuer: 'local', subject: '00000000-0000-4000-8000-000000000227', display_name: 'Ada Admin', roles: ['owner'] };
const urls = { callback: 'https://border.example.test/auth/sso/callback/entra', signedOut: 'https://border.example.test/auth/sso/signed-out' };
async function until(check) {
  for (let i = 0; i < 200; i++) { const value = check(); if (value) return value; await wait(10); }
  throw Error('condition not reached');
}

test('model helpers: messages, mappings, next step, certificate bytes', () => {
  assert.match(wizardMessage({ details: { code: 'manifest_contains_secret', path: '$.passwordCredentials[0].secretText' } }), /secret value.*\(\$\.passwordCredentials\[0\]\.secretText\)/);
  assert.match(wizardMessage({ details: { code: 'mapping_invalid', field: 'id', index: 1 } }), /\(id in row 2\)/);
  assert.match(wizardMessage({ details: { code: 'mixed_admission' } }), /not both/);
  assert.deepEqual(cleanMappings([{ kind: 'role', id: ' NetClaw.Viewer ', label: ' v ', admit: true, resourceRole: '' }, { kind: 'group', id: ' ', label: '', admit: false, resourceRole: 'Viewer' }]),
    [{ kind: 'role', id: 'NetClaw.Viewer', label: 'v', admit: true, resourceRole: null }]);
  assert.match(nextStep({ draft: null }), /Start a draft/);
  assert.match(nextStep({ routes: true, draft: { clientId: 'c', tenantId: 't', credential: { ready: true }, validationCurrent: true, validation: { ok: true }, testCurrent: false } }), /test sign-in/);
  assert.deepEqual([...certificateDer('-----BEGIN CERTIFICATE-----\nAQID\n-----END CERTIFICATE-----\n')], [1, 2, 3]);
  assert.throws(() => certificateDer('-----BEGIN CERTIFICATE-----\n<script>\n-----END CERTIFICATE-----'));
});

test('the administrator sees the wizard, starts a draft and stores a secret without keeping it', async t => {
  const window = new JSDOM('<div id="root"></div>', { runScripts: 'outside-only', url: 'https://border.example.test/' }).window;
  t.after(() => window.close());
  window.eval(compiled.outputFiles[0].text);
  const calls = [];
  let draft = null, revision = 0;
  const state = () => ({ revision, loginOrigin: 'https://border.example.test', routes: true, cluster: false,
    active: [{ id: 'company', label: 'Company', kind: 'oidc' }], history: [], draft });
  const api = { admin: async () => ({}), ssoWizard: async (subject, command) => {
    assert.equal(subject, OWNER.subject);
    calls.push(command);
    if (command.action === 'start') { revision++; draft = { providerId: command.providerId, label: command.label, source: 'new', tenantId: null, clientId: null,
      manifest: null, imported: null, credential: null, admission: { mode: 'tenant', jit: true }, mappings: [], validation: null, test: null, urls,
      validationCurrent: false, testCurrent: false, activatable: false }; }
    if (command.action === 'credential') { revision++; draft = { ...draft, credential: { method: 'secret', origin: 'entered', ready: true } }; }
    return { state: state() };
  } };
  window.show(window.views.React.createElement(window.views.AdminScreens, { api, principal: OWNER, identityAdministration: true }));
  const button = label => [...window.document.querySelectorAll('button')].find(b => b.textContent === label);
  (await until(() => button('Single sign-on'))).click();
  (await until(() => button('New Entra draft'))).click();
  await until(() => window.document.body.textContent.includes(urls.callback));
  assert.ok(window.document.body.textContent.includes(urls.signedOut));
  const secretInput = window.document.querySelector('input[type="password"]');
  assert.ok(secretInput, 'the secret field is a password field');
  secretInput.value = 'super-secret-value-227';
  button('Store client secret').click();
  await until(() => window.document.body.textContent.includes('It will not be shown again'));
  assert.equal(secretInput.value, '', 'the field is cleared');
  assert.ok(!window.document.body.innerHTML.includes('super-secret-value-227'));
  assert.deepEqual(calls.map(c => c.action), ['status', 'start', 'credential']);
  assert.deepEqual(JSON.parse(JSON.stringify(calls[2])), { action: 'credential', method: 'secret', secret: 'super-secret-value-227', revision: 1 });
  assert.equal(button('Activate').disabled, true);
  assert.equal(button('Test sign-in').disabled, true);
});
