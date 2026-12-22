import assert from 'node:assert/strict';
import test from 'node:test';
import { setTimeout as wait } from 'node:timers/promises';
import { fileURLToPath } from 'node:url';
import { build } from 'esbuild';
import { JSDOM } from 'jsdom';

const compiled = await build({
  stdin: {
    contents: `import React from 'react'; import {createRoot} from 'react-dom/client';
      import ResourceAccess from './ResourceAccess.jsx';
      const root=createRoot(document.getElementById('root'));
      window.show=(api,subject='editor')=>root.render(<ResourceAccess api={api} subject={subject}/>);`,
    resolveDir: fileURLToPath(new URL('.', import.meta.url)), loader: 'jsx',
  },
  bundle: true, write: false, format: 'iife', define: { 'process.env.NODE_ENV': '"production"' },
});

const digest='1'.repeat(64), version='2'.repeat(64), confirmation='3'.repeat(64);
const draft={id:'draft1',name:'management',state:'pending',kind:'standard',created_ms:1800000000000,digest};
function catalog(permissions=[], extra={}) {
  return {tenant:'blue',resources:[{id:'edge',platform:'iosxe',role:'branch'}],permissions,versions:[],
    drafts:[],exceptions:[],git_available:false,resource_limit:32,...extra};
}
async function until(check) {
  for (let i=0;i<150;i++) {const result=check(); if (result) return result; await wait(10);}
  throw Error('Expected control did not appear.');
}
async function screen(t, reply) {
  const w=new JSDOM('<div id="root"></div>',{runScripts:'outside-only',url:'https://hud.example.test/'}).window;
  w.eval(compiled.outputFiles[0].text);
  t.after(()=>w.close());
  const calls=[], api={referenceAudience:'alpha',access:async(subject,body)=>{
    if (body.action==='capabilities') return {schema:1,actions:['baseline']};
    assert.equal(body.action,'baseline');
    const local=JSON.parse(JSON.stringify(body)); calls.push(local);
    return reply(local.operation,local.input,local.tenant,subject);
  }};
  w.show(api);
  const text=()=>w.document.body.textContent;
  const button=name=>[...w.document.querySelectorAll('button')].find(b=>b.textContent.trim()===name);
  const click=async name=>(await until(()=>{const b=button(name); return b && !b.matches(':disabled') && b;})).click();
  const field=label=>[...w.document.querySelectorAll('label')].find(l=>l.textContent.trim().startsWith(label))?.control;
  const set=async (label,value)=>{
    const el=await until(()=>field(label));
    const proto=Object.getPrototypeOf(el);
    Object.getOwnPropertyDescriptor(proto,'value').set.call(el,value);
    el.dispatchEvent(new w.Event(el.tagName==='SELECT'?'change':'input',{bubbles:true}));
    await wait(1);
  };
  await set('Tenant ID','blue'); await click('Open workspace');
  await until(()=>button('Standards'));
  return {w,api,text,button,click,calls,field,set};
}

test('a tenant reader has scoped views, no mutation controls and no persisted findings',async t=>{
  const o=await screen(t,op=>op==='catalog'?catalog([],{versions:[{id:'private-standard',version,active:true,tenant:'blue'}]}):
    {version,tenant:'blue',definition:{id:'private-standard',scope:{},rules:[]}});
  assert.match(o.text(),/private-standard/);
  for (const b of ['New draft','Prepare service','Discovery','Activate','Approve','Run assessment']) assert.equal(o.button(b),undefined);
  await o.click('View version'); await until(()=>o.text().includes(version));
  await o.set('Tenant ID','red');
  assert.doesNotMatch(o.text(),/private-standard/);
  assert.equal(o.w.localStorage.length+o.w.sessionStorage.length,0);
  assert.equal(o.calls[1].tenant,'blue');
});

test('independent review is bound to the displayed digest without rendering a confirmation',async t=>{
  const o=await screen(t,op=>{
    if (op==='catalog') return catalog(['approve'],{drafts:[draft]});
    if (op==='review') return {...draft,requester:'requester',questions:[],definition:{id:draft.name,rules:[]},confirmation};
    if (op==='decide') return {...draft,state:'approved',version};
    throw Error();
  });
  await o.click('Review'); await until(()=>o.button('Approve'));
  assert.ok(o.text().includes(digest)); assert.ok(!o.text().includes(confirmation));
  await o.click('Approve');
  await until(()=>o.calls.some(c=>c.operation==='decide'));
  assert.deepEqual(o.calls.find(c=>c.operation==='decide').input,{id:draft.id,digest,confirmation,decision:'approve'});
  assert.equal(o.w.sessionStorage.length,0);
  assert.equal(o.calls.filter(c=>c.operation==='decide').length,1);
});

test('a changed draft or an unanswered clarification cannot be approved',async t=>{
  const o=await screen(t,op=>op==='catalog'?catalog(['approve'],{drafts:[draft]}):
    {...draft,digest:version,confirmation,questions:[{line:1,reason:'clarification_required'}]});
  await o.click('Review');
  await until(()=>o.w.document.querySelector('[role=alert]'));
  assert.equal(o.button('Approve'),undefined);
  assert.doesNotMatch(o.text(),new RegExp(confirmation));
});

test('assessment presents missing coverage separately from observed violations and drift',async t=>{
  const report={resource:'edge',assessed_ms:1800000000000,state:'unknown',conflicts:[],findings:[
    {rule:'management',state:'unknown',mode:'mandatory',baseline:'office',severity:'high',kind:'configuration',fact:'ssh.version',
      version,method:'equals',expected:2,observed:null,presence:'unknown',reason:'stale_or_partial',
      evidence:[{source:'backup',observed_ms:1800000000000,id:'incomplete-1',complete:false}]}]};
  const o=await screen(t,op=>op==='catalog'?catalog(['diagnose']):
    {coverage:{assessed:0,total:1,unassessed:1,unknown:1,non_compliant:0,compliant:0,approved_exception:0},
      reports:[report],drift:[{state:'baseline_changed',events:[]}],recommendations:[]});
  await o.click('Compliance'); await o.click('Run assessment');
  await until(()=>o.text().includes('incomplete-1'));
  assert.match(o.text(),/0 of 1/); assert.match(o.text(),/stale or partial/i); assert.match(o.text(),/baseline changed/i);
  assert.equal(o.button('Request exception'),undefined);
  assert.deepEqual(o.calls.find(x=>x.operation==='assess').input,{targets:['edge']});
});

test('questionnaire sends typed answers and clears a proposal when the request changes',async t=>{
  let turn=0;
  const o=await screen(t,op=>{
    if (op==='catalog') return catalog(['prepare']);
    if (op!=='prepare') throw Error();
    turn++;
    const scope={tenant:'blue',service:'vpn',resource:'edge',version,baseline:'private',sources:{customer:'inventory'},
      parameters:{customer:'ACME'},editable:{},authorized:false};
    return turn===1?{...scope,state:'questions',questions:[{field:'asn',type:'asn',reason:'required'},
      {field:'networks',type:'prefixes',reason:'required'}]}:{...scope,state:'validated_proposal',validated:true,digest,
      diff:[{fact:'vpn.description',before:null,after:'ACME-VPN-YOW',presence:'absent'}],verify:['Check routing'],
      validation:{conflicts:[],resource:'edge',mode:'proposal',state:'compliant',findings:[]},
      dependencies:[],rollback:['Restore prior configuration'],blockers:[]};
  });
  await o.click('Prepare service'); await o.set('Service request','Create VPN for ACME'); await o.click('Find requirements');
  await o.set('asn','64512'); await o.set('networks','192.0.2.0/24, 198.51.100.0/24'); await o.click('Continue');
  await until(()=>o.text().includes('ACME-VPN-YOW'));
  assert.deepEqual(o.calls.filter(c=>c.operation==='prepare').at(-1).input.answers,{asn:64512,networks:['192.0.2.0/24','198.51.100.0/24']});
  assert.equal(o.button('Execute'),undefined); assert.match(o.text(),/Restore prior configuration/);
  await o.set('Service request','Another request');
  assert.doesNotMatch(o.text(),/ACME-VPN-YOW/);
});

test('a denied read clears prior data and never relays arbitrary server text',async t=>{
  const o=await screen(t,op=>{
    if (op==='catalog') return catalog([],{versions:[{id:'private-standard',version,tenant:'blue',active:true}]});
    throw Object.assign(Error('private system failure'),{status:403});
  });
  await o.click('View version'); await until(()=>o.w.document.querySelector('[role=alert]'));
  assert.doesNotMatch(o.text(),/private-standard|private system/);
});

test('an in-flight read cannot repopulate a switched tenant or account',async t=>{
  let finish;
  const o=await screen(t,op=>op==='catalog'?catalog([],{versions:[{id:'private-standard',version,tenant:'blue',active:true}]}):
    new Promise(resolve=>{finish=resolve;}));
  await o.click('View version'); await until(()=>finish);
  await o.set('Tenant ID','red');
  finish({tenant:'blue',version,definition:{id:'private-standard',rules:[]}});
  await wait(20);
  assert.doesNotMatch(o.text(),/private-standard/);
  o.w.show(o.api,'new-account'); await until(()=>o.field('Tenant ID')?.value==='');
  assert.equal(o.w.localStorage.length+o.w.sessionStorage.length,0);
});


test('history requests earlier results using the same selected resource',async t=>{
  const o=await screen(t,(op,input)=>op==='catalog'?catalog():
    {total:44,earlier:input.before?null:20,reports:[]});
  await o.click('Compliance'); await o.click('Resource history'); await o.click('Earlier assessments');
  await until(()=>o.calls.filter(x=>x.operation==='history').length===2);
  assert.deepEqual(o.calls.at(-1).input,{resource:'edge',before:20});
  await until(()=>!o.button('Earlier assessments') && o.text().includes('44 total'));
  assert.match(o.text(),/44 total/);
});


test('a confirmed customer stays selected during subsequent questions',async t=>{
  let turn=0;
  const o=await screen(t,op=>{
    if (op==='catalog') return catalog(['prepare']);
    turn++;
    return {state:'questions',authorized:false,editable:{},
      ...(turn>1?{parameters:{customer:'ACME'},sources:{customer:'confirmed_inventory'}}:{}),
      questions:[turn===1?{field:'customer',reason:'select_authorized_value',choices:['ACME','WEST']}:
                           {field:'peer',reason:'required',type:'ipv4'}]};
  });
  await o.click('Prepare service');
  await o.set('Service request','Create a VPN for a customer.');
  await o.click('Find requirements');
  await o.set('customer',JSON.stringify('ACME'));
  await o.click('Continue');
  await o.set('peer','192.0.2.6');
  await o.click('Continue');
  await until(()=>turn===3);
  assert.deepEqual(o.calls.at(-1).input.answers,{customer:'ACME',peer:'192.0.2.6'});
});

test('named checks bind one explicitly selected profile and clear it across tenants',async t=>{
  const o=await screen(t,(op,input)=>op==='catalog'?catalog(['diagnose']):
    {coverage:{assessed:1,total:1,unassessed:0,unknown:0,non_compliant:0,compliant:1,approved_exception:0},
     collection:{profile:input.evidence_profile,client_nonce:input.client_nonce,expires_ms:Date.now()+60000,
       accounting:{confirmed_tools:1,confirmed_commands:1,archive_hits:0,unknown:0},citations:[],gaps:[]},
     reports:[],drift:[],recommendations:[]});
  await o.click('Compliance');
  await o.set('Read profile','team');
  await o.click('Run assessment');
  await until(()=>o.text().includes('1 tool call'));
  const sent=o.calls.find(x=>x.operation==='assess').input;
  assert.equal(sent.evidence_profile,'team');
  assert.match(sent.client_nonce,/^[0-9a-f-]{36}$/);
  await o.set('Tenant ID','red');
  assert.doesNotMatch(o.text(),/1 tool call|team/);
});


test('window requests never inherit manual target selection, service or a member profile',async t=>{
  const o=await screen(t,(op,input)=>{
    if (op==='catalog') return catalog(['read','diagnose']);
    assert.deepEqual(input,{window:'daily'});
    if (op==='assess_due') return {state:'no_due_window',window:'daily'};
    assert.equal(op,'inbox');
    return {window:'daily',expires_ms:Date.now()+60000,notifications:[
      {resource:'edge',baseline:'office',rule:'ssh',type:'new',after:'non_compliant',severity:'high',at_ms:Date.now()}]};
  });
  await o.click('Compliance');
  await o.set('Service ID','vpn');
  await o.set('Read profile','team');
  await o.set('Window ID','daily');
  await o.click('Run due window');
  await until(()=>o.text().includes('No window is due.'));
  await o.click('Read notifications');
  await until(()=>o.text().includes('new · edge · office / ssh'));
  await o.set('Window ID','other');
  assert.ok(!o.text().includes('office / ssh'));
});
