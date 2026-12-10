#!/usr/bin/env node
// Spec 210 T032: the HUD administrator journey, live, against one local W0 standalone Border.
//
//   node admin-journey.mjs --node <run>/<site>/node0 --login https://r20a-local:PORT --trust <edge cert pem>
//
// In a real HUD build, in headless Chrome:
//   1. the owner signs in, and the identity bar and administrator screens are shown;
//   2. a role is granted (Engineer, 24 hours) and revoked in Resource assignments;
//   3. both changes appear in the Audit screen;
//   4. the retention policy is changed in Retention, and the change appears in Audit;
//   5. Recovery shows status only; a host-CLI drill (enroll-custodian, open-recovery, restore-admin)
//      then shows in the same screen, and the restored owner signs in with the new password;
//   6. the operator account sees no administrator screen, and its direct owner.admin call is refused
//      and audited.
// Output: one JSON line per step (no identifiers, emails or secrets). Screenshots and the private
// detail go to <node>/journey/. Secrets are read from the node's private secrets directory.
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import crypto from 'node:crypto';
import { createRequire } from 'node:module';
import { execFileSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.resolve(HERE, '../../..');
const arg = name => { const i = process.argv.indexOf(name); return i < 0 ? undefined : process.argv[i + 1]; };
const node = path.resolve(arg('--node')), login = new URL(arg('--login')).origin, trust = arg('--trust');
const secretsDir = path.join(node, 'secrets'), out = path.join(node, 'journey');
fs.mkdirSync(out, { mode: 0o700, recursive: true });
const site = JSON.parse(fs.readFileSync(path.join(node, 'site.json'), 'utf8'));
const read = file => fs.readFileSync(path.join(secretsDir, file), 'utf8').trim();
const privateWrite = (file, value) => { const f = path.join(secretsDir, file); fs.writeFileSync(f, value, { mode: 0o600, flag: 'wx' }); return f; };
const spki = pem => crypto.createHash('sha256').update(new crypto.X509Certificate(fs.readFileSync(pem)).publicKey.export({ type: 'spki', format: 'der' })).digest('base64');
const host = new URL(login).hostname;

const requireFrom = createRequire(path.join(process.env.NETCLAW_PLAYWRIGHT_CORE ||
  path.join(os.homedir(), '.local/share/netclaw/spec155-native-tests/helper-package-v2/node_modules/playwright-core'), 'package.json'));
const { chromium } = requireFrom('./index.js');
const chrome = process.env.NETCLAW_CHROME || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const browser = await chromium.launch({ executablePath: chrome, headless: true, args: ['--no-first-run',
  '--ignore-certificate-errors-spki-list=' + spki(trust), `--host-resolver-rules=MAP ${host} 127.0.0.1,EXCLUDE localhost`] });

const steps = [];
let failed = false;
const step = (name, ok, extra = {}) => {
  const entry = { step: name, ...extra, status: ok ? 'pass' : 'fail', at: new Date().toISOString() };
  steps.push(entry); console.log(JSON.stringify(entry));
  if (!ok) failed = true;
  return ok;
};
const owner = (...args) => JSON.parse(execFileSync('python3', ['-B', path.join(REPO, 'scripts/protected-owner.py'),
  '--home', path.join(node, 'home'), ...args], { timeout: 120_000 }).toString() || 'null');

async function signIn(context, name, passwordFile) {
  const page = await context.newPage();
  page.on('dialog', dialog => dialog.accept());
  await page.goto(login);
  await page.getByLabel('Username').fill(name, { timeout: 30_000 });
  await page.getByLabel('Password').fill(read(passwordFile));
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await page.locator('.identity-bar').waitFor({ timeout: 30_000 });
  return page;
}
// The bar renders at once and adds the resource roles when the session's capabilities arrive.
const bar = async page => {
  await page.locator('.identity-bar', { hasText: /resource role/i }).waitFor({ timeout: 15_000 });
  return page.locator('.identity-bar').innerText();
};
const shot = (page, name) => page.screenshot({ path: path.join(out, name + '.png'), fullPage: true });
const admin = page => page.getByRole('region', { name: 'Administration' });

async function audit(page, event) {
  const region = admin(page);
  if (!await page.getByRole('region', { name: 'Identity audit' }).count()) await region.getByRole('button', { name: 'Audit', exact: true }).click();
  const view = page.getByRole('region', { name: 'Identity audit' });
  await view.getByLabel('Event contains').fill(event);
  await view.getByRole('button', { name: 'Show audit' }).click();
  await view.locator('tbody tr').first().waitFor();
  await page.waitForTimeout(300);
  return view.locator('tbody tr').evaluateAll(rows => rows.map(r => [...r.cells].map(c => c.textContent)));
}

try {
  // 1. Owner sign-in, identity bar, administrator screens.
  let ctx = await browser.newContext();
  let page = await signIn(ctx, 'owner', 'owner.pw');
  const line = await bar(page);
  step('owner_identity_bar', /R20A owner · Identity administrator · Resource roles: Administrator · local account/.test(line), { identity_bar: line });
  const screens = await admin(page).getByRole('toolbar').getByRole('button').allInnerTexts();
  step('owner_admin_screens', screens.join(',') === 'Audit,Retention,Recovery', { screens });
  await shot(page, '1-owner');

  // 2. Grant, then revoke, an Engineer role for the operator account in Resource assignments.
  const engineer = JSON.parse(read('engineer.json')).subject;
  await page.getByRole('button', { name: 'View resource assignments' }).click();
  const editor = page.locator('section', { has: page.getByRole('heading', { name: /Resource assignments · revision/ }) }).last();
  const heading = await editor.getByRole('heading').first().innerText();
  const before = Number(heading.match(/revision (\d+)/)[1]);
  const original = await editor.getByLabel('Policy bindings (JSON)').inputValue();
  await editor.getByLabel('Account subject').fill(engineer);
  await editor.locator('fieldset select').nth(0).selectOption('Engineer');
  await editor.locator('fieldset select').nth(1).selectOption('prepare');
  await editor.getByLabel('Qualified site ID').fill('r20a-local-1');
  await editor.getByRole('button', { name: 'Add 24-hour grant to draft' }).click();
  await editor.getByRole('button', { name: 'Review assignments' }).click();
  await editor.getByRole('button', { name: `Replace revision ${before}` }).click();
  await page.getByRole('heading', { name: `Resource assignments · revision ${before + 1}` }).waitFor();
  const granted = await page.locator('textarea').last().inputValue();
  step('role_granted', JSON.parse(granted).some(b => b.subject?.account === engineer && b.role === 'Engineer'),
    { revision: before + 1, role: 'Engineer', action: 'prepare' });
  const editor2 = page.locator('section', { has: page.getByRole('heading', { name: `Resource assignments · revision ${before + 1}` }) }).last();
  await editor2.getByLabel('Policy bindings (JSON)').fill(original);
  await editor2.getByRole('button', { name: 'Review assignments' }).click();
  await editor2.getByRole('button', { name: `Replace revision ${before + 1}` }).click();
  await page.getByRole('heading', { name: `Resource assignments · revision ${before + 2}` }).waitFor();
  const revoked = await page.locator('textarea').last().inputValue();
  step('role_revoked', !JSON.parse(revoked).some(b => b.subject?.account === engineer), { revision: before + 2 });

  // 3. Both changes in the Audit screen.
  const policyRows = await audit(page, 'resource_policy');
  const replaces = policyRows.filter(r => r[1] === 'resource_policy_replace' && r[4] === 'Completed');
  step('audit_shows_grant_and_revoke', replaces.length >= 2, { events: policyRows.map(r => [r[1], r[4]]) });
  await shot(page, '3-audit-policy');

  // 4. Retention change, then its audit record.
  await admin(page).getByRole('button', { name: 'Retention', exact: true }).click();
  const retention = page.getByRole('region', { name: 'Retention' });
  await retention.getByRole('button', { name: 'Show retention' }).click();
  const conversations = retention.getByLabel('Keep conversations (days)');
  await conversations.waitFor();
  const oldDays = await conversations.inputValue();
  const newDays = oldDays === '45' ? '60' : '45';
  await conversations.fill(newDays);
  await retention.getByRole('button', { name: 'Save retention' }).click();
  await page.getByText('Retention policy saved.').waitFor();
  const onDisk = JSON.parse(fs.readFileSync(path.join(node, 'home/netclaw-federation/retention.json'), 'utf8'));
  step('retention_changed', String(onDisk.days.conversations) === newDays, { conversations_days: { from: Number(oldDays), to: Number(newDays) } });
  const retentionRows = await audit(page, 'retention');
  step('audit_shows_retention', retentionRows.some(r => r[1] === 'retention_write' && r[4] === 'Completed'),
    { events: retentionRows.map(r => [r[1], r[4]]) });

  // 5. Recovery: status in the HUD, drill on the host CLI, status again.
  const recoveryStatus = async p => {
    if (!await p.getByRole('region', { name: 'Break-glass recovery' }).count()) await admin(p).getByRole('button', { name: 'Recovery', exact: true }).click();
    const region = p.getByRole('region', { name: 'Break-glass recovery' });
    await region.getByRole('button', { name: 'Show recovery status' }).click();
    await region.locator('dl').waitFor();
    await p.waitForTimeout(300);
    return { text: await region.locator('dl').innerText(), buttons: await region.getByRole('button').allInnerTexts() };
  };
  const first = await recoveryStatus(page);
  step('recovery_status_before', /0 enrolled/.test(first.text) && /Closed/.test(first.text),
    { shown: first.text.replace(/\n/g, ' | '), buttons: first.buttons });
  step('recovery_has_no_browser_action', first.buttons.every(b => b === 'Show recovery status'));
  await shot(page, '5a-recovery-before');
  const factorFile = path.join(secretsDir, 'custodian.factor'), grantFile = path.join(secretsDir, 'recovery.grant');
  owner('add', '--administrator', 'owner', '--admin-password-file', path.join(secretsDir, 'owner.pw'),
    '--name', 'custodian', '--display-name', 'R20A custodian', '--password-file', path.join(secretsDir, 'engineer.pw'));
  owner('enroll-custodian', '--administrator', 'owner', '--admin-password-file', path.join(secretsDir, 'owner.pw'),
    '--name', 'custodian', '--output', factorFile);
  const armed = await recoveryStatus(page);
  step('recovery_status_enrolled', /1 enrolled, 1 with an unused factor/.test(armed.text), { shown: armed.text.replace(/\n/g, ' | ') });
  owner('open-recovery', '--name', 'custodian', '--scope', 'restore-admin', '--reason', 'R20B T032 drill',
    '--factor-file', factorFile, '--output', grantFile);
  const opened = await recoveryStatus(page);
  step('recovery_window_open_in_hud', /Open/.test(opened.text) && /0 with an unused factor/.test(opened.text),
    { shown: opened.text.replace(/\n/g, ' | ') });
  await shot(page, '5b-recovery-open');
  const newPassword = privateWrite('owner.pw.restored', crypto.randomBytes(24).toString('base64url'));
  owner('restore-admin', '--name', 'owner', '--grant-file', grantFile, '--password-file', newPassword);
  await ctx.close();
  ctx = await browser.newContext();
  page = await signIn(ctx, 'owner', 'owner.pw.restored');
  const restored = await recoveryStatus(page);
  step('recovery_restore_shows_in_hud', /Closed/.test(restored.text) && !/Last administrator restore\s*—/.test(restored.text),
    { shown: restored.text.replace(/\n/g, ' | ') });
  const recoveryRows = await audit(page, 'recover');
  const restoreRows = await audit(page, 'restore');
  step('audit_shows_recovery_drill', recoveryRows.length > 0 && restoreRows.length > 0,
    { events: [...recoveryRows, ...restoreRows].map(r => [r[1], r[4]]) });
  await shot(page, '5c-recovery-restored');

  // 6. The operator: no administrator screen; a direct owner.admin call is refused and audited.
  const opCtx = await browser.newContext();
  const op = await signIn(opCtx, 'engineer', 'engineer.pw');
  const opLine = await bar(op);
  step('operator_identity_bar', /R20A engineer · Operator · No resource role · local account/.test(opLine), { identity_bar: opLine });
  step('operator_has_no_admin_screens', await admin(op).count() === 0);
  const direct = await op.evaluate(async installation => {
    const headers = { 'X-NetClaw-Installation': installation };
    const s = await (await fetch('/api/hud/owner/session', { headers })).json();
    const r = await fetch('/api/hud/operator/access', { method: 'POST', body: JSON.stringify({ action: 'recovery_status' }),
      headers: { ...headers, 'Content-Type': 'application/json', 'X-NetClaw-CSRF': s.csrf_token } });
    return { status: r.status, code: (await r.json().catch(() => ({}))).code };
  }, site.installationId);
  step('operator_direct_call_refused', direct.status === 403 && direct.code === 'administrator_required', { http: direct.status, code: direct.code });
  await shot(op, '6-operator');
  const refused = await audit(page, 'admin_refused');
  step('audit_shows_operator_refusal', refused.some(r => r[1] === 'admin_refused' && r[4] === 'Refused'),
    { events: refused.map(r => [r[1], r[4]]) });
  await opCtx.close();
} catch (error) {
  step('journey_error', false, { error: String(error.message).split('\n')[0].slice(0, 300) });
} finally {
  await browser.close();
  fs.writeFileSync(path.join(out, 'steps.json'), JSON.stringify(steps, null, 1), { mode: 0o600 });
}
process.exit(failed ? 1 : 0);
