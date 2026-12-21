// Spec 210 T021–T023, T031 (FR-011, FR-012, SC-006): the signed-in identity is always visible,
// items are labelled Personal or Shared, and a Viewer is offered no control the Border would refuse.
import assert from 'node:assert/strict';
import test from 'node:test';
import { setTimeout as wait } from 'node:timers/promises';
import { fileURLToPath } from 'node:url';
import { build } from 'esbuild';
import { JSDOM } from 'jsdom';
import { accountRole, adminScreens, auditQuery, identityLine, resourceRoles, retentionDraft, scopeBadge } from './identity-model.js';

const compiled = await build({
  stdin: {
    contents: `import React from 'react'; import {createRoot} from 'react-dom/client';
      import ResourceAccess from './ResourceAccess.jsx'; import AdminScreens from './AdminScreens.jsx';
      import IdentityBar, {ScopeBadge} from './IdentityBar.jsx';
      let root=createRoot(document.getElementById('root'));
      window.show=element=>{root.unmount();root=createRoot(document.getElementById('root'));root.render(element);};
      window.views={React, ResourceAccess, AdminScreens, IdentityBar, ScopeBadge};`,
    resolveDir: fileURLToPath(new URL('.', import.meta.url)), loader: 'jsx',
  },
  bundle: true, write: false, format: 'iife', define: { 'process.env.NODE_ENV': '"production"' },
});

const VIEWER = ['diagnose', 'diagnose_status', 'knowledge_search'];
const ENGINEER = [...VIEWER, 'execute', 'execute_status', 'prepare', 'prepare_status', 'status'];
const OWNER = { issuer: 'local', subject: '00000000-0000-4000-8000-000000000210', display_name: 'Ada Admin', roles: ['owner'] };
const OPERATOR = { ...OWNER, subject: '00000000-0000-4000-8000-000000000211', display_name: 'Vic Viewer', roles: ['operator'] };

function dom(t) {
  const window = new JSDOM('<div id="root"></div>', { runScripts: 'outside-only', url: 'https://hud.example.test/' }).window;
  window.sessionStorage.clear();
  window.eval(compiled.outputFiles[0].text);
  t.after(() => window.close());
  return window;
}
async function until(check) {
  for (let i = 0; i < 100; i++) { const value = check(); if (value) return value; await wait(10); }
  throw Error('condition not reached');
}
const buttons = window => [...window.document.querySelectorAll('button')].map(b => b.textContent);

test('identity line shows name, account role, resource roles and sign-in method', () => {
  assert.equal(accountRole(OWNER), 'Identity administrator');
  assert.equal(accountRole(OPERATOR), 'Operator');
  assert.deepEqual(resourceRoles(VIEWER), ['Viewer']);
  assert.deepEqual(resourceRoles(ENGINEER), ['Engineer', 'Viewer']);
  assert.deepEqual(resourceRoles(['policy_read', 'policy_replace', 'decide', 'audit']), ['Administrator', 'Approver', 'Auditor']);
  assert.deepEqual(resourceRoles([]), []);
  const providers = [{ id: 'entra', label: 'Microsoft Entra ID' }];
  assert.equal(identityLine({ principal: OPERATOR, sso_provider: 'entra' }, { providers, actions: VIEWER }),
    'Vic Viewer · Operator · Resource roles: Viewer · via Microsoft Entra ID');
  assert.equal(identityLine({ principal: OWNER }, { actions: [] }), 'Ada Admin · Identity administrator · No resource role · local account');
  assert.equal(identityLine({ principal: OWNER }), 'Ada Admin · Identity administrator · local account');
  assert.ok(!identityLine({ principal: OWNER }).includes(OWNER.subject), 'the raw subject is not the identity shown');
});

test('scope badges: workspace and memory are Personal, team knowledge is Shared', () => {
  for (const source of ['workspace', 'memory']) assert.equal(scopeBadge(source).label, 'Personal');
  for (const source of ['knowledge', 'suggestion']) assert.equal(scopeBadge(source).label, 'Shared');
  assert.throws(() => scopeBadge('elsewhere'));
});

test('administrator screens exist only for an identity administrator', () => {
  assert.deepEqual(adminScreens(OWNER, true), ['Audit', 'Retention', 'Recovery', 'Single sign-on']);
  assert.deepEqual(adminScreens(OPERATOR, true), []);
  assert.deepEqual(adminScreens(OWNER, false), []);
});

test('retention drafts and audit queries are validated before they leave the browser', () => {
  assert.deepEqual(retentionDraft({ conversations: '30', memory: 30, audit: 90, knowledge: 180 }, 'directory'),
    { schemaVersion: 1, days: { conversations: 30, memory: 30, audit: 90, knowledge: 180 }, audit: { export: 'directory' } });
  assert.throws(() => retentionDraft({ conversations: 30, memory: 30, audit: 6, knowledge: 30 }, 'directory'), /at least 7/);
  assert.throws(() => retentionDraft({ conversations: 0, memory: 30, audit: 30, knowledge: 30 }, 'directory'));
  assert.throws(() => retentionDraft({ conversations: 30, memory: 30, audit: 30, knowledge: 30 }, 'delete'));
  assert.deepEqual(auditQuery({ actor: ' x ', outcome: 'refused', hours: '2' }, 10_000_000),
    { action: 'identity_audit', limit: 50, actor: 'x', outcome: 'refused', since: 2_800_000 });
  assert.deepEqual(auditQuery({ outcome: 'bogus' }), { action: 'identity_audit', limit: 50 });
});

test('a Viewer is offered no approve, execute, prepare, policy or audit control', async t => {
  const window = dom(t);
  const { React, ResourceAccess } = window.views;
  const api = { referenceAudience: 'r', access: async (_s, body) => body.action === 'capabilities' ? { schema: 1, actions: VIEWER } : {} };
  window.show(React.createElement(ResourceAccess, { api, subject: OPERATOR.subject }));
  await until(() => window.document.querySelector('[aria-label="Resource access"]') && buttons(window).includes('Diagnose subnet') && buttons(window));
  const offered = buttons(window).join(' | ');
  for (const forbidden of ['Assigned reviews', 'Approve', 'Execute', 'Prepare change review', 'View resource assignments', 'Audit last hour'])
    assert.ok(!offered.includes(forbidden), `${forbidden} must be hidden from a Viewer: ${offered}`);
  // Positive control: an Engineer gets the prepare control.
  const engineer = { ...api, access: async (_s, body) => body.action === 'capabilities' ? { schema: 1, actions: ENGINEER } : {} };
  window.show(React.createElement(ResourceAccess, { api: engineer, subject: OPERATOR.subject }));
  await until(() => buttons(window).includes('Prepare change review'));
});

test('admin screens render nothing for an operator and call only owner.admin actions for an administrator', async t => {
  const window = dom(t);
  const { React, AdminScreens, IdentityBar, ScopeBadge } = window.views;
  const calls = [];
  const api = { admin: async (subject, command) => { calls.push([subject, command]);
    if (command.action === 'recovery_status') return { custodians: 2, armed_custodians: 1, window_open: false, last_grant_at_ms: null, last_restore_at_ms: null, actions: 'host_cli_only' };
    if (command.action === 'identity_audit') return { events: [{ seq: 7, at_ms: 1, event: 'admin_refused', actor: 'a', target: 'retention_write', detail: '', outcome: 'refused' }], next_after: null };
    return { policy: { days: { conversations: 90, memory: 90, audit: 90, knowledge: 90 }, export: 'directory' }, alarms: [] };
  } };
  window.show(React.createElement(AdminScreens, { api, principal: OPERATOR, identityAdministration: true }));
  await wait(20);
  assert.equal(window.document.querySelector('[aria-label="Administration"]'), null);
  window.show(React.createElement(AdminScreens, { api, principal: OWNER, identityAdministration: true }));
  await until(() => window.document.querySelector('[aria-label="Administration"]'));
  const click = label => [...window.document.querySelectorAll('button')].find(b => b.textContent === label).click();
  click('Recovery'); await until(() => buttons(window).includes('Show recovery status'));
  click('Show recovery status');
  const recovery = await until(() => window.document.querySelector('[aria-label="Break-glass recovery"] dl'));
  assert.match(recovery.textContent, /2 enrolled, 1 with an unused factor/);
  assert.ok(!buttons(window).some(label => /open recovery|restore/i.test(label)), 'no break-glass action in the browser');
  click('Audit'); await until(() => buttons(window).includes('Show audit'));
  click('Show audit');
  await until(() => window.document.querySelector('[aria-label="Identity audit"] tbody td'));
  assert.match(window.document.querySelector('[aria-label="Identity audit"] tbody').textContent, /admin_refused.*Refused/);
  assert.ok(calls.every(([subject]) => subject === OWNER.subject));
  assert.deepEqual(calls.map(([, c]) => c.action), ['recovery_status', 'identity_audit']);
  window.show(React.createElement('div', null, React.createElement(IdentityBar, { session: { principal: OPERATOR }, actions: VIEWER }),
    React.createElement(ScopeBadge, { source: 'workspace' }), React.createElement(ScopeBadge, { source: 'knowledge' })));
  await until(() => window.document.querySelector('.identity-bar'));
  assert.equal(window.document.querySelector('.identity-bar').textContent, 'Signed in as Vic Viewer · Operator · Resource roles: Viewer · local account');
  assert.deepEqual([...window.document.querySelectorAll('.scope-badge')].map(b => b.textContent), ['Personal', 'Shared']);
});

test('reachability requires its separate capability and clears the input on refresh',async t=>{
  const window=dom(t);
  const {React,ResourceAccess}=window.views;
  let capabilities=['diagnose'];
  const api={referenceAudience:'fixture',access:async(subject,body)=>{
    assert.equal(subject,OPERATOR.subject);
    assert.equal(body.action,'capabilities');
    return {schema:1,actions:capabilities};
  }};
  window.show(React.createElement(ResourceAccess,{api,subject:OPERATOR.subject}));
  await until(()=>buttons(window).includes('Diagnose subnet'));
  const refresh=()=>[...window.document.querySelectorAll('button')].find(b=>b.textContent==='Refresh permissions').click();
  assert.ok(!buttons(window).includes('Analyze flow'));
  capabilities=['diagnose','reachability'];
  refresh();
  await until(()=>buttons(window).includes('Analyze flow'));
  const panel=window.document.querySelector('[aria-label="Flow reachability"]');
  panel.querySelector('input[type=checkbox]').click();
  await until(()=>panel.textContent.includes('Working source IP'));
  capabilities=['diagnose'];
  refresh();
  await until(()=>!buttons(window).includes('Analyze flow'));
  assert.equal(window.sessionStorage.length,0);
});
