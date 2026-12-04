// Exercise normal named HTTPS requests with independently running workers and provider observations.
import assert from 'node:assert/strict';
import {randomUUID} from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import {setTimeout as delay} from 'node:timers/promises';
import {workspaceProofClient} from '../workspace-203/client.mjs';

const [dir,phase,scenario,lot=''] = process.argv.slice(2);
assert.ok(/^[a-z0-9-]{0,32}$/.test(lot));
const recovery = scenario === 'recovery';
const prefix = (recovery ? 'runtime-recovery-' : 'runtime-') + (lot ? lot+'-' : '');
assert.ok(dir && ['publish','matched','mismatch','denied','drift'].includes(phase));
const load = name => fs.readFileSync(path.join(dir,name),'utf8').trim();
const save = (name,value) => fs.writeFileSync(path.join(dir,name),JSON.stringify(value,null,2),{mode:0o600,flag:'wx'});
const fixture = {origin:load('origin'),installationId:load('installation-id'),ca:load('hud-ca.crt')};
const sessions = [];
const marker = 'JuniperBadge481';
const query = recovery ? 'Celandine violin museum night shift badge readers stopped working. Can you find the instrument archive incident?' : 'Recurring Redwood residence hall wireless certificate failures: clients intermittently fail EAP TLS login at Juniper campus. Is there a reviewed incident that fits?';
async function session(name) {
  const client = workspaceProofClient(fixture);
  await client.verify();
  const subject = await client.login(name,load(name+'.pw'));
  sessions.push(client);
  async function request(body) {
    const response = await client.workspace(body);
    assert.equal(response.status,200,JSON.stringify({action:body?.action,code:response.body?.code}));
    return response.body;
  }
  return {name,subject,request};
}

async function publish() {
  const author = await session('runtime-a'), reviewer = await session('runtime-r');
  const {memories} = await author.request({action:'knowledge_suggestions'});
  const memory = memories.find(item => item.content.includes('runtime-a'));
  assert.ok(memory);
  const entry = {kind:'root_cause',title:recovery ? 'Celandine violin museum night shift badge readers in the instrument archive' : 'Recurring Redwood residence hall wireless certificate failures at Juniper campus',
    summary:recovery ? 'Instrument archive staff saw their night shift badges fail certificate authentication in the museum. The exact Cisco monitoring event identified a TLS error.' : 'Clients in the Redwood residence intermittently failed EAP TLS authentication at wireless login. The Campus EAP policy rejected the certificate handshake.',
    recommendation:'Use the reviewed supplicant trust-store checklist '+marker+' to investigate the matching failure.',
    technologies:['Cisco ISE','802.1X','EAP-TLS'],profile:recovery ? 'ise-recovery' : 'ise-auth-case',confidence:'high',supersedes:null};
  const packet = {entry,memoryId:memory.id,memoryRevision:memory.revision};
  const {id,digest,devices} = await author.request({action:'knowledge_preview',...packet});
  const ref = {id,digest};
  assert.deepEqual(devices,['campus/device-1']);
  await author.request({action:'knowledge_confirm',...packet,...ref});
  const {entries} = await reviewer.request({action:'knowledge_inbox'});
  assert.ok(entries.some(item => item.id === id && item.digest === digest && item.recommendation.includes(marker)));
  const decision = await reviewer.request({action:'knowledge_decide',...ref,decision:'approve'});
  assert.equal(decision.state,'approved');
  save(prefix+'reference.json',{...ref,author:author.subject,reviewer:reviewer.subject});
}

function observed(name) {
  const p = path.join(dir,'provider-observations.jsonl');
  return fs.existsSync(p) ? load('provider-observations.jsonl').split('\n').map(s=>JSON.parse(s))
    .filter(r=>r.model==='workspace-'+name) : [];
}
function create(kind,title,parent,content) {
  return {action:'create',nonce:randomUUID(),kind,title,parent,content};
}
async function conversation(name,positive,denied) {
  const {id:entry,digest,author,reviewer} = JSON.parse(load(prefix+'reference.json'));
  const user = await session(name);
  const before = observed(name).length;
  const {entries} = await user.request({action:'knowledge_search',query});
  if (denied) assert.ok(entries.every(row=>row.id!==entry));
  else {
    assert.equal(entries[0]?.id,entry);
    assert.ok(!Object.hasOwn(entries[0],'recommendation'));
    assert.equal(entries[0].author,author);
    assert.equal(entries[0].reviewer,reviewer);
    const checked = await user.request({action:'knowledge_verify',id:entry,digest});
    assert.equal(checked.verified,positive);
    assert.equal(Boolean(checked.recommendation?.includes(marker)),positive);
  }
  const {id:parent} = await user.request(create('conversation','Dorm Wi-Fi investigation',null,''));
  const {id:message} = await user.request(create('message','New incident',parent,query));
  let item;
  const until = Date.now()+180_000;
  // The worker returns running before native generation finishes. Once its provider
  // has received the turn, use the normal read to reconcile this same job.
  do {
    const {items} = await user.request();
    item = items.find(row=>row.id===message);
    if (item && !['running','admitted'].includes(item.state)) break;
    if (observed(name).length > before) {
      if (phase === 'drift' && !fs.existsSync(path.join(dir,'recovery-drift-ready'))) {
        // The external fixture controller changes the software release after a real provider
        // receives this one admitted job. It never sends a second generation request.
        save('recovery-provider-seen.json',{message,parent,entry});
        const deadline = Date.now()+60000;
        while (!fs.existsSync(path.join(dir,'recovery-drift-ready')) && Date.now()<deadline) await delay(100);
        assert.ok(fs.existsSync(path.join(dir,'recovery-drift-ready')));
      }
      ({item} = await user.request({action:'read',id:message}));
    }
    if (item && !['running','admitted'].includes(item.state)) break;
    await delay(400);
  } while (Date.now()<until);
  assert.equal(item?.state,'completed',message);
  const {items} = await user.request();
  const result = items.find(row=>row.kind==='result' && row.parent===message);
  assert.ok(result);
  const {item:reply} = await user.request({action:'read',id:result.id});
  const newInput = observed(name).slice(before);
  assert.equal(newInput.length,positive || denied ? 1 : 0);
  assert.equal(reply.content.includes(marker),positive && phase !== 'drift');
  if (phase==='drift') assert.match(reply.content,/withheld/i);
  if (!denied && phase!=='drift') assert.ok(reply.content.includes(entry));
  if (newInput.length) {
    assert.equal(newInput[0].tools,0);
    assert.equal(newInput[0].seen.includes(marker),positive);
    newInput[0].message_markers.forEach((tags,i) => {
      if (tags.includes(marker)) assert.equal(newInput[0].roles[i],'user');
    });
  }
  return {name,entry,parent,message,result:result.id,answer:reply.content,state:item.state,
    provider_calls:newInput.length,tools:newInput[0]?.tools ?? null,input_digest:newInput[0]?.messages_sha256 ?? null};
}
try {
  if (phase==='publish') await publish();
  else {
    const roles = phase==='denied' ? ['runtime-denied'] : phase==='drift' ? ['runtime-c'] : ['runtime-b','runtime-c'];
    const observations = [];
    for (const name of roles) observations.push(await conversation(name,phase==='matched' || phase==='drift',phase==='denied'));
    save(prefix+phase+'.json',observations);
  }
  console.log('Passed '+phase);
} finally {
  await Promise.allSettled(sessions.map(client=>client.logout()));
}
