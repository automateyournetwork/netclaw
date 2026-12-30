import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import {createRequire} from 'node:module';
import {build} from 'esbuild';
import {load} from './load.mjs';
const require=createRequire(import.meta.url);
const schema=JSON.parse(fs.readFileSync('../../config/claw-plan.schema.json'));
const catalog=JSON.parse(fs.readFileSync('../../config/components/catalog.json'));
const adapters=JSON.parse(fs.readFileSync('../../config/components/harness-adapters.json'));
const {SetupDraft}=await load('src/setup/plan.ts');
const bundle=await build({entryPoints:['src/views/setup-wizard.ts'],bundle:true,write:false,platform:'node',format:'cjs',external:['vscode']});
const host=platform=>({platform,architecture:platform==='macos'?'arm64':'x64',osVersion:'26.0',remote:platform==='macos'?'local':'wsl',
  distribution:platform==='macos'?'':'Ubuntu-24.04',fingerprint:'c'.repeat(64)});

async function configure(platform,profile='labs'){
  const parent=fs.mkdtempSync(path.join(fs.realpathSync(os.tmpdir()),'netclaw-profile-'));
  const notices=[];
  const answers={'Name this focused':'Fixture','Separate runtime home':path.join(parent,'claw')};
  const picks={'Agent harness':'openclaw','Capability profile':profile};
  const vscode={window:{
    showInputBox:async({title})=>answers[title],
    showQuickPick:async(options,{title})=>options.find(o=>o.id===picks[title]),
    showInformationMessage:async message=>{notices.push(message);},
    showWarningMessage:async()=>undefined}};
  const module={exports:{}};
  new Function('require','module','exports',bundle.outputFiles[0].text)(name=>name==='vscode'?vscode:require(name),module,module.exports);
  const wizard=Object.create(module.exports.SetupWizard.prototype);
  wizard.catalog=catalog;wizard.adapters=adapters;
  wizard.providerChoice=async()=>({id:'anthropic',kind:'cloud',model:'fixture-model',apiMode:'anthropic',endpoint:'',credentialKeys:['ANTHROPIC_API_KEY']});
  wizard.persist=async()=>{};
  wizard.draft=new SetupDraft(schema,catalog);
  wizard.draft.replace({schema:1,shape:'focused',host:host(platform),claws:[]},0);
  await wizard.configureClaw();
  fs.rmSync(parent,{recursive:true,force:true});
  return {components:wizard.draft.snapshot().answers.claws[0].capabilities.components,notices};
}

test('the Labs profile leaves Proxmox out on macOS and says so',async()=>{
  const {components,notices}=await configure('macos');
  assert.ok(!components.includes('proxmox'));assert.ok(components.includes('containerlab'));
  assert.equal(notices.length,1);assert.match(notices[0],/Labs profile: proxmox\./);
});

test('the Labs profile keeps Proxmox where it runs',async()=>{
  const {components,notices}=await configure('wsl2');
  assert.ok(components.includes('proxmox'));assert.equal(notices.length,0);
});

test('every profile expands to components the host can run',async()=>{
  for(const platform of ['macos','wsl2'])for(const profile of catalog.profiles.map(p=>p.id)){
    const {components}=await configure(platform,profile);
    const elsewhere=components.filter(id=>!catalog.components.find(c=>c.id===id).platforms.includes(platform));
    assert.deepEqual(elsewhere,[],platform+' '+profile);
  }
});
