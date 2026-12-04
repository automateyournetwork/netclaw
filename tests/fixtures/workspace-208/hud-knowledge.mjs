/** Actual Chrome observer for a fresh local qualification Border and synthetic users. */
import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import path from 'node:path';
import { createHash, X509Certificate } from 'node:crypto';
import { pathToFileURL } from 'node:url';
const { chromium } = await import(pathToFileURL(process.env.NETCLAW_PLAYWRIGHT_MODULE));
const read = async (name) =>
  (await fs.readFile(path.join(process.env.NETCLAW_FIXTURE_DIR, name), 'utf8')).trim();
const origin = await read('origin');
const cert = new X509Certificate(await read('hud.crt'));
const spki = createHash('sha256')
  .update(cert.publicKey.export({ type: 'spki', format: 'der' }))
  .digest('base64');
const browser = await chromium.launch({
  executablePath: process.env.NETCLAW_CHROME,
  args: ['--ignore-certificate-errors-spki-list=' + spki],
});
const title = 'Campus intermittent ISE authentication · HUD ' + Date.now();
const remedy = 'Review the Campus EAP certificate mapping with the identity team.';
const search = 'sporadic endpoint login denial on the campus network';
try {
  async function login(account) {
    const ctx = await browser.newContext();
    await ctx.route('**/*', (r) => (new URL(r.request().url()).origin === origin ? r.continue() : r.abort()));
    const page = await ctx.newPage();
    page.setDefaultTimeout(23000);
    await page.goto(origin);
    await page.getByLabel('Username', { exact: true }).fill(account);
    await page.getByLabel('Password', { exact: true }).fill(await read(account + '.pw'));
    await page.getByRole('button', { name: 'Sign in', exact: true }).click();
    const team = page.getByRole('region', { name: 'Team knowledge', exact: true });
    await team.getByRole('button', { name: 'Team knowledge', exact: true }).click();
    return { page, team };
  }
  const author = await login('hud-a'),
    reviewer = await login('hud-r'),
    reader = await login('hud-b');
  const button = (ui, name) => ui.team.getByRole('button', { name, exact: true });
  const article = (ui) =>
    ui.team.getByRole('article').filter({ has: ui.page.getByRole('heading', { name: title, exact: true }) });
  async function find() {
    await reader.team.getByLabel('Search team knowledge').fill(search);
    const response = reader.page.waitForResponse(
      (r) =>
        r.url() === origin + '/api/hud/workspace' && r.request().postDataJSON()?.action === 'knowledge_search',
    );
    await button(reader, 'Search findings').click();
    const body = await (await response).json();
    assert(Array.isArray(body.entries), JSON.stringify(body));
    return body.entries;
  }
  await button(author, 'Suggest from personal memory').click();
  await button(author, 'Draft team finding').first().click();
  await author.team.getByLabel('Title', { exact: true }).fill(title);
  await author.team
    .getByRole('textbox', { name: /^Finding/ })
    .fill(
      'Intermittent campus authentication failures appeared while Identity Services Engine evaluated the Campus EAP network access policy.',
    );
  await author.team.getByLabel('Recommendation', { exact: true }).fill(remedy);
  await author.team.getByLabel('Verification profile', { exact: true }).fill('ise-auth-case');
  await author.team.getByLabel('Technologies (comma separated)').fill('ISE, RADIUS');
  await button(author, 'Preview for team').click();
  await button(author, 'Confirm this revision for review').waitFor();
  assert((await author.team.innerText()).includes('knowledge:team'));
  assert(!(await find()).some((row) => row.title === title));
  await button(author, 'Back to draft').click();
  await button(author, 'Preview for team').click();
  await button(author, 'Confirm this revision for review').click();
  await author.team.getByText(/Submitted for independent review/).waitFor();
  assert(!(await find()).some((row) => row.title === title));
  await button(reviewer, 'Review inbox').click();
  await article(reviewer).getByText(remedy, { exact: true }).waitFor();
  await article(reviewer).getByRole('button', { name: 'Approve publication' }).click();
  await article(reviewer).waitFor({ state: 'detached' });
  const hit = (await find()).find((row) => row.title === title);
  assert(hit && hit.author !== hit.reviewer && hit.source && hit.reviewed && hit.reason.includes('similarity'));
  assert.equal(hit.recommendation, undefined);
  await article(reader).getByRole('button', { name: 'Verify applicability' }).click();
  await article(reader)
    .getByText(new RegExp(remedy.replace(/[.]/g, '\\.')))
    .waitFor();
  await reader.page.getByRole('button', { name: 'Sign out', exact: true }).click();
  await reader.page.getByLabel('Username', { exact: true }).waitFor();
  assert(!(await reader.page.locator('body').innerText()).includes(remedy));
  console.log(
    JSON.stringify({
      browser: browser.version(),
      entry: hit.id,
      digest: hit.digest,
      privatePreview: true,
      confirmedPendingInvisible: true,
      independentApproval: true,
      semanticHit: hit.reason,
      freshReadReleasedRecommendation: true,
      signOutCleared: true,
    }),
  );
} finally {
  await browser.close();
}
