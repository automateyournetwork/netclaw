import assert from 'node:assert/strict';
import test from 'node:test';
import { setTimeout as wait } from 'node:timers/promises';
import { fileURLToPath } from 'node:url';
import { build } from 'esbuild';
import { JSDOM } from 'jsdom';

const compiled = await build({
  stdin: {
    contents: `import React from 'react'; import {createRoot} from 'react-dom/client';
      import PersonalMemory from './PersonalMemory.jsx';
      const root=createRoot(document.getElementById('root'));
      window.openMemory=subject=>root.render(<PersonalMemory key={subject} subject={subject} api={window.api}/>);
      window.closeMemory=()=>root.unmount();`,
    resolveDir: fileURLToPath(new URL('.', import.meta.url)), loader: 'jsx',
  },
  bundle: true, write: false, format: 'iife', define: {'process.env.NODE_ENV':'"production"'},
});

async function until(check) {
  for (let attempt = 0; attempt < 300; attempt++) {
    const found = check();
    if (found) return found;
    await wait(10);
  }
  throw Error('Personal memory UI did not reach the expected state.');
}

test('HUD exports only documented active records and discards an export after account switch', async t => {
  const {window} = new JSDOM('<div id="root"></div>', {url:'https://localhost', runScripts:'outside-only'});
  t.after(() => { window.closeMemory(); window.close(); });
  window.TextEncoder = TextEncoder;
  window.Blob = Blob;
  let blob;
  window.URL.createObjectURL = value => { blob = value; return 'blob:test-memory'; };
  window.URL.revokeObjectURL = () => {};
  window.HTMLAnchorElement.prototype.click = () => {};
  const record = {id:'00000000-0000-4000-8000-000000000001',revision:'00000000-0000-4000-8000-000000000002',
    conversation:'00000000-0000-4000-8000-000000000003',created:Date.now(),expires:Date.now()+120000,content:'Fixture optic finding'};
  const response = {schemaVersion:1, memories:[{...record, internalField:'internal'}]};
  let resolveDelayed, hold = false;
  window.api = {workspace: async (subject, body) => {
    if (subject === 'second') return {memories:[]};
    if (body.action === 'memory_export' && hold) return new Promise(resolve => { resolveDelayed = resolve; });
    return response;
  }};
  window.eval(compiled.outputFiles[0].text);
  const button = name => [...window.document.querySelectorAll('button')].find(node => node.textContent === name && !node.disabled);
  window.openMemory('first');
  (await until(() => button('Personal memory'))).click();
  await until(() => window.document.body.textContent.includes(record.content));
  (await until(() => button('Export personal memory'))).click();
  await until(() => blob);
  assert.deepEqual(JSON.parse(await blob.text()), {schemaVersion:1, memories:[record]});
  const previous = blob;
  hold = true;
  (await until(() => button('Export personal memory'))).click();
  await until(() => resolveDelayed);
  window.openMemory('second');
  await until(() => !window.document.body.textContent.includes(record.content));
  resolveDelayed(response);
  await wait(20);
  assert.equal(blob, previous);
  assert.ok(!window.document.body.textContent.includes(record.content));
});
