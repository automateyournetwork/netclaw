import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import http from 'node:http';
import { randomBytes, randomUUID, createHash } from 'node:crypto';
import { once } from 'node:events';
import { createProtectedServer } from './protected-server.js';
import { readSsoConfig, hash, secret } from './sso-store.js';

const origin='https://border.example.test', canonical='https://login.example.test';
const issuer='https://identity.example.test', installationId=randomUUID();
async function fixture(t, registration={}, server={}) {
  const home=fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(),'netclaw-r16-')));
  t.after(()=>fs.rmSync(home,{recursive:true,force:true}));
  const write=(name,data)=>{const file=path.join(home,name);fs.writeFileSync(file,data,{mode:0o600});return file;};
  const row={id:'company',kind:'oidc',label:'Company',issuer,clientId:'web',
    allow:{groups:['engineers']},jit:true,clientSecretFile:write('secret',secret()),...registration};
  const keyFile=write('key',randomBytes(32));
  const configFile=write('conf',JSON.stringify({schemaVersion:1,loginOrigin:origin,keyFile,providers:[row]}));
  const installation={installationId,home};
  const sso=readSsoConfig({configFile},installation,null,origin);
  const prior=sso.providers.get('company'), sessions=new Map(), calls=[], seen=[];
  const operator={issuer:'local',subject:randomUUID(),roles:['operator'],display_name:'Operator'};
  sso.loginOrigin=canonical;
  sso.providers.set('company',{...prior,
    async authorize({state}) {return row.issuer+'/auth?state='+state;},
    async exchange({code}) {assert.equal(code,'example-code'); return {issuer:row.issuer,subject:'opaque-1',displayName:'Operator',validUntilMs:Date.now()+60000};}
  });
  const client={async call(method,args) {
    calls.push(method);seen.push({method,args});
    if (method==='owner.features') return {named:true};
    if (method==='owner.sso_denied') return {recorded:true};
    if (method==='owner.sso_device_event') {
      if (client.deviceEventFails) throw Error('audit unavailable');
      return {recorded:true};
    }
    if (method==='owner.sso_login' || method==='owner.sso_refresh') {
      assert.equal(args.issuer,row.issuer);
      const cookie=secret();
      sessions.set(cookie,{principal:operator,reference_subject:operator.subject,installation_id:installationId,
        csrf_token:secret(),auth_generation:1,expires_ms:Date.now()+60000,session_hash:createHash('sha256').update(cookie).digest('hex')});
      return {cookie};
    }
    if (method==='owner.session') return sessions.get(args.cookie);
    throw Error('unavailable');
  }};
  const app=createProtectedServer({origin,authority:new URL(origin).host,sso,installation,files:new Map(),...server},{client});
  app.listen(0,'127.0.0.1');await once(app,'listening');
  t.after(async()=>{app.closeAllConnections();await new Promise(r=>app.close(r));});
  async function send(url,{method='GET',body,form,headers={}}={}) {
    const u=new URL(url,origin);
    return new Promise((resolve,reject)=>{
      const req=http.request({hostname:'127.0.0.1',port:app.address().port,path:u.pathname+u.search,method,
        headers:{Host:u.host,'X-NetClaw-Installation':installationId,'X-NetClaw-Owner-Bootstrap':'1',
          ...(body?{'Content-Type':'application/json'}:{}),...(form?{'Content-Type':'application/x-www-form-urlencoded'}:{}),...headers}},res=>{
        let text='';res.setEncoding('utf8').on('data',s=>text+=s).on('end',()=>resolve({
          status:res.statusCode,headers:res.headers,location:res.headers.location,
          cookie:res.headers['set-cookie']?.[0].split(';')[0],text,
          value:text && res.headers['content-type']?.startsWith('application/json')?JSON.parse(text):null
        }));
      });
      req.on('error',reject);req.end(form?new URLSearchParams(form).toString():body?JSON.stringify(body):undefined);
    });
  }
  const post=(p,body,headers)=>send('/api/hud/sso/'+p,{method:'POST',body,headers});
  async function upstream(start,browserCookie) {
    const launch=await send(start,{headers:browserCookie?{Cookie:browserCookie}:{}});
    assert.equal(new URL(launch.location).origin,canonical);
    const auth=await send(launch.location,{headers:{'Sec-Fetch-Site':'cross-site'}});
    assert.equal(new URL(auth.location).origin,row.issuer);
    const state=new URL(auth.location).searchParams.get('state');
    const callback=canonical+'/auth/sso/callback/company?code=example-code&state='+state;
    assert.equal((await send(callback)).status,403);
    const result=await send(callback,{headers:{Cookie:auth.cookie,'Sec-Fetch-Site':'cross-site'}});
    assert.equal((await send(callback,{headers:{Cookie:auth.cookie}})).status,403);
    return result;
  }
  return {post,send,upstream,calls,sso,seen,sessions,client};
}

test('browser login binds initiating browser, canonical origin and one-use finish across an HTTPS proxy',async t=>{
  const {send,post,upstream,calls}=await fixture(t);
  const start=await post('start',{provider:'company'},{'X-Forwarded-Host':'unused.example.test'});
  assert.equal(new URL(start.value.authorizationUrl).origin,origin);
  assert.equal((await send(start.value.authorizationUrl,{method:'HEAD',headers:{Cookie:start.cookie}})).status,405);
  assert.equal((await send(start.value.authorizationUrl)).status,403);
  const back=await upstream(start.value.authorizationUrl,start.cookie);
  assert.equal(new URL(back.location).origin,origin);
  assert.equal((await send(back.location)).status,403);
  const finish=await send(back.location,{headers:{Cookie:start.cookie,'Sec-Fetch-Site':'cross-site'}});
  assert.equal(finish.status,200);
  assert.match(finish.text,/href="\/"/);
  assert.match(finish.cookie,/^__Host-nc_owner_/);
  assert.equal((await send(back.location,{headers:{Cookie:start.cookie}})).status,403);
  assert.equal(calls.filter(m=>m==='owner.sso_login').length,1);
  assert.equal((await send(canonical+'/api/hud/sso/providers')).status,403);
  assert.equal((await post('start',{provider:'company'},{Origin:'https://foreign.example.test'})).status,403);
});

test('a refused provider admission is audited once with issuer and registration only and still returns 403',async t=>{
  const {send,post,calls,sso,seen}=await fixture(t);
  const provider=sso.providers.get('company');
  sso.providers.set('company',{...provider,async exchange() {throw Error('sso_provider_denied');}});
  const start=await post('start',{provider:'company'});
  const launch=await send(start.value.authorizationUrl,{headers:{Cookie:start.cookie}});
  const auth=await send(launch.location,{headers:{'Sec-Fetch-Site':'cross-site'}});
  const callback=canonical+'/auth/sso/callback/company?code=example-code&state='+new URL(auth.location).searchParams.get('state');
  const refused=await send(callback,{headers:{Cookie:auth.cookie,'Sec-Fetch-Site':'cross-site'}});
  assert.equal(refused.status,403);
  assert.deepEqual(seen.filter(c=>c.method==='owner.sso_denied').map(c=>c.args),[{issuer:provider.issuer,client_id:provider.client_id}]);
  assert.equal(calls.filter(m=>m==='owner.sso_login').length,0);
  // The single-use grant is spent: a replay is refused before the provider or audit is reached again.
  assert.equal((await send(callback,{headers:{Cookie:auth.cookie}})).status,403);
  assert.equal(calls.filter(m=>m==='owner.sso_denied').length,1);
});

test('a failed refusal audit still refuses the callback',async t=>{
  const {send,post,sso,seen}=await fixture(t);
  const provider=sso.providers.get('company');
  sso.providers.set('company',{...provider,async exchange() {throw Error('sso_provider_denied');}});
  seen.push=function(entry){ if (entry.method==='owner.sso_denied') throw Error('audit unavailable'); return Array.prototype.push.call(this,entry); };
  const start=await post('start',{provider:'company'});
  const launch=await send(start.value.authorizationUrl,{headers:{Cookie:start.cookie}});
  const auth=await send(launch.location,{headers:{'Sec-Fetch-Site':'cross-site'}});
  const callback=canonical+'/auth/sso/callback/company?code=example-code&state='+new URL(auth.location).searchParams.get('state');
  assert.equal((await send(callback,{headers:{Cookie:auth.cookie,'Sec-Fetch-Site':'cross-site'}})).status,403);
});

test('GitHub.com callback requires its published authorization issuer and retains the account issuer',async t=>{
  const github='https://github.com';
  const {send,post,calls}=await fixture(t,{kind:'github',issuer:github,allow:{subjects:['125']}});
  const start=await post('start',{provider:'company'});
  const launch=await send(start.value.authorizationUrl,{headers:{Cookie:start.cookie}});
  const auth=await send(launch.location);
  const callback=new URL('/auth/sso/callback/company',canonical);
  callback.searchParams.set('code','example-code');
  callback.searchParams.set('state',new URL(auth.location).searchParams.get('state'));
  const headers={Cookie:auth.cookie,'Sec-Fetch-Site':'cross-site'};
  assert.equal((await send(callback,{headers})).status,403);
  callback.searchParams.set('iss',github);
  assert.equal((await send(callback,{headers})).status,403);
  callback.searchParams.set('iss',github+'/login/oauth');
  const returned=await send(callback,{headers});
  assert.equal(returned.status,303);
  assert.equal((await send(returned.location,{headers:{Cookie:start.cookie}})).status,200);
  assert.equal(calls.filter(m=>m==='owner.sso_login').length,1);
});

test('Mobile exchanges only the separately returned completion code with its state and proof',async t=>{
  const {post,upstream}=await fixture(t), verifier=secret(),state=secret();
  const start=await post('device',{provider:'company',client:'mobile',challenge:hash(verifier),state});
  const request=new URL(start.value.authorizationUrl).searchParams.get('request');
  const callback=await upstream(start.value.authorizationUrl);
  const handoff=new URL(callback.location);
  assert.equal(handoff.protocol,'ca.automateyournetwork.netclaw.mobile:');
  assert.equal(handoff.pathname,'/sso/complete');
  assert.equal(handoff.host,'');
  assert.equal(handoff.searchParams.get('state'),state);
  const code=handoff.searchParams.get('code');
  assert.notEqual(code,request);
  for (const invalid of [{code:request,state,verifier},{code,state:secret(),verifier},{code,state,verifier:secret()}]) {
    assert.equal((await post('token',invalid)).status,403);
  }
  const reply=await post('token',{code,state,verifier});
  assert.equal(reply.value.reference_subject,reply.value.principal.subject);
  assert.equal((await post('token',{code,state,verifier})).status,403);
});

test('device authorization enforces pins, explicit verification and polling interval',async t=>{
  const {post,send}=await fixture(t), verifier=secret();
  assert.equal((await post('device',{provider:'company',client:'cli',challenge:hash(verifier)},{'X-NetClaw-Installation':randomUUID()})).status,409);
  const start=await post('device',{provider:'company',client:'cli',challenge:hash(verifier)});
  assert.equal((await send(start.value.verificationUri)).status,200);
  const args={deviceCode:start.value.deviceCode,verifier};
  assert.equal((await post('token',args)).value.code,'authorization_pending');
  assert.equal((await post('token',args)).value.code,'slow_down');
  assert.equal((await post('link',{action:'link',name:'alex',issuer,subject:'other'})).status,401);
});

test('spec 209 FR-007: a verified person refused by policy is sent to the Border with the subject and still returns 403',async t=>{
  const {send,post,calls,sso,seen}=await fixture(t);
  const provider=sso.providers.get('company');
  sso.providers.set('company',{...provider,async exchange() {throw Object.assign(Error('sso_policy_denied'),{subject:'verified-subject'});}});
  const start=await post('start',{provider:'company'});
  const launch=await send(start.value.authorizationUrl,{headers:{Cookie:start.cookie}});
  const auth=await send(launch.location,{headers:{'Sec-Fetch-Site':'cross-site'}});
  const callback=canonical+'/auth/sso/callback/company?code=example-code&state='+new URL(auth.location).searchParams.get('state');
  assert.equal((await send(callback,{headers:{Cookie:auth.cookie,'Sec-Fetch-Site':'cross-site'}})).status,403);
  assert.deepEqual(seen.filter(c=>c.method==='owner.sso_denied').map(c=>c.args),
    [{issuer:provider.issuer,client_id:provider.client_id,subject:'verified-subject'}]);
  assert.equal(calls.filter(m=>m==='owner.sso_login').length,0);
});

test('spec 209 T045: a throttled identity provider gives 503 with Retry-After and no audit refusal',async t=>{
  const {send,post,sso,seen}=await fixture(t);
  const provider=sso.providers.get('company');
  sso.providers.set('company',{...provider,async exchange() {throw Object.assign(Error('sso_upstream_throttled'),{retryAfter:12});}});
  const start=await post('start',{provider:'company'});
  const launch=await send(start.value.authorizationUrl,{headers:{Cookie:start.cookie}});
  const auth=await send(launch.location,{headers:{'Sec-Fetch-Site':'cross-site'}});
  const callback=canonical+'/auth/sso/callback/company?code=example-code&state='+new URL(auth.location).searchParams.get('state');
  const throttled=await send(callback,{headers:{Cookie:auth.cookie,'Sec-Fetch-Site':'cross-site'}});
  assert.equal(throttled.status,503);
  assert.equal(throttled.headers['retry-after'],'12');
  assert.equal(seen.filter(c=>c.method==='owner.sso_denied').length,0);
});

// Spec 209 T052 (FR-028, HUD-07, CLI-05): code first, a confirm page, then an explicit approval.
async function deviceToApproval(f,{client='cli',headers={}}={}) {
  const verifier=secret();
  const start=await f.post('device',{provider:'company',client,challenge:hash(verifier)},headers);
  assert.equal(start.status,200);
  const code=start.value.userCode, web={Origin:origin,...headers};
  const checked=await f.send('/auth/sso/verify',{method:'POST',form:{userCode:code},headers:web});
  assert.equal(checked.status,200);
  assert.equal(checked.cookie,undefined);
  const confirmed=await f.send('/auth/sso/verify',{method:'POST',form:{userCode:code,confirm:'continue'},headers:web});
  assert.equal(confirmed.status,200);
  assert.match(confirmed.cookie,/^__Host-nc_sso_approve_/);
  const destination=/href="([^"]+)"/.exec(confirmed.text)[1].replaceAll('&amp;','&');
  assert.equal(new URL(destination).origin,canonical);
  const auth=await f.send(destination,{headers:{'Sec-Fetch-Site':'cross-site'}});
  const state=new URL(auth.location).searchParams.get('state');
  const back=await f.send(canonical+'/auth/sso/callback/company?code=example-code&state='+state,{headers:{Cookie:auth.cookie,'Sec-Fetch-Site':'cross-site'}});
  assert.equal(back.status,303);
  return {start,checked,back,approveCookie:confirmed.cookie,args:{deviceCode:start.value.deviceCode,verifier},request:new URL(back.location).searchParams.get('request')};
}
function captureAudit(t) {
  const lines=[], write=process.stderr.write;
  process.stderr.write=function(chunk,...rest){ if (String(chunk).startsWith('{"audit"')) { lines.push(JSON.parse(chunk)); return true; } return write.call(this,chunk,...rest); };
  t.after(()=>{process.stderr.write=write;});
  return lines;
}

test('spec 209 T052: a device grant records start, kind and address and shows them before and after sign-in',async t=>{
  const f=await fixture(t), audit=captureAudit(t), before=Date.now();
  const flow=await deviceToApproval(f);
  // The client gets the UTC start time to compare with the page; grants last 5 minutes.
  const startedAt=flow.start.value.startedAt;
  assert.match(startedAt,/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/);
  assert.ok(Math.abs(Date.parse(startedAt)-before)<2000);
  assert.equal(flow.start.value.expiresIn,300);
  assert.match(flow.checked.text,/NetClaw CLI/); assert.match(flow.checked.text,new RegExp(startedAt+' \\(UTC\\)'));
  assert.match(flow.checked.text,/127\.0\.0\.1/); assert.match(flow.checked.text,/Only continue if you started this sign-in yourself/);
  // After the provider callback the grant waits for approval; the CLI keeps polling.
  assert.equal(new URL(flow.back.location).origin,origin);
  assert.equal(new URL(flow.back.location).pathname,'/auth/sso/approve');
  assert.equal((await f.post('token',flow.args)).value.code,'authorization_pending');
  assert.equal(f.calls.filter(m=>m==='owner.sso_login').length,0);
  // The approval page and its POST bind to the browser that confirmed the code, and to Origin.
  assert.equal((await f.send(flow.back.location)).status,403);
  const page=await f.send(flow.back.location,{headers:{Cookie:flow.approveCookie,'Sec-Fetch-Site':'cross-site'}});
  assert.equal(page.status,200);
  assert.match(page.text,/Approve sign-in for NetClaw CLI/); assert.match(page.text,/127\.0\.0\.1/);
  assert.match(page.text,new RegExp(startedAt));
  const decide=(headers,decision='approve')=>f.send('/auth/sso/approve',{method:'POST',form:{request:flow.request,decision},headers});
  assert.equal((await decide({Cookie:flow.approveCookie})).status,403);
  assert.equal((await decide({Origin:origin})).status,403);
  assert.equal((await decide({Origin:'https://foreign.example.test',Cookie:flow.approveCookie})).status,403);
  assert.equal((await f.post('token',flow.args)).status,400);
  const approved=await decide({Origin:origin,Cookie:flow.approveCookie});
  assert.equal(approved.status,200);
  assert.match(approved.text,/Return to your NetClaw CLI window/);
  assert.equal((await decide({Origin:origin,Cookie:flow.approveCookie})).status,403);
  assert.deepEqual(audit.map(a=>a.audit),['sso_device_completed']);
  const recorded=f.seen.filter(e=>e.method==='owner.sso_device_event').map(e=>e.args);
  assert.equal(recorded.length,1); assert.equal(recorded[0].outcome,'completed'); assert.equal(recorded[0].kind,'cli');
  assert.equal(recorded[0].source_address,'127.0.0.1'); assert.equal(typeof recorded[0].client_id,'string');
  assert.equal(audit[0].kind,'cli'); assert.equal(audit[0].source_address,'127.0.0.1');
  assert.equal(Math.floor(audit[0].started_at_ms/1000)*1000,Date.parse(startedAt));
  const session=await f.post('token',flow.args);
  assert.equal(session.status,200);
  assert.equal(session.value.reference_subject,session.value.principal.subject);
  assert.equal(f.calls.filter(m=>m==='owner.sso_login').length,1);
});

test('spec 209 T052: a denied, expired or editor grant cannot be redeemed without its own approval',async t=>{
  const f=await fixture(t), audit=captureAudit(t);
  const denied=await deviceToApproval(f,{client:'editor'});
  const page=await f.send(denied.back.location,{headers:{Cookie:denied.approveCookie}});
  assert.match(page.text,/Approve sign-in for NetClaw for VS Code/);
  const refused=await f.send('/auth/sso/approve',{method:'POST',form:{request:denied.request,decision:'deny'},headers:{Origin:origin,Cookie:denied.approveCookie}});
  assert.equal(refused.status,200);
  assert.equal((await f.post('token',denied.args)).status,403);
  assert.deepEqual(audit.map(a=>a.audit),['sso_device_denied']);
  assert.deepEqual(f.seen.filter(e=>e.method==='owner.sso_device_event').map(e=>[e.args.outcome,e.args.kind]),[['denied','editor']]);
  assert.equal(f.calls.filter(m=>m==='owner.sso_login').length,0);
  // A code entered after its 5 minutes is refused at the first step.
  const late=await f.post('device',{provider:'company',client:'cli',challenge:hash(secret())});
  t.mock.timers.enable({apis:['Date'],now:Date.now()+300_001});
  assert.equal((await f.send('/auth/sso/verify',{method:'POST',form:{userCode:late.value.userCode},headers:{Origin:origin}})).status,403);
});

test('spec 209 FR-028: an approval the Border cannot record is refused and its grant is spent',async t=>{
  const f=await fixture(t), audit=captureAudit(t);
  const flow=await deviceToApproval(f);
  f.client.deviceEventFails=true;
  const refused=await f.send('/auth/sso/approve',{method:'POST',form:{request:flow.request,decision:'approve'},headers:{Origin:origin,Cookie:flow.approveCookie}});
  assert.equal(refused.status,503); assert.match(refused.text,/sign-in could not be recorded/);
  assert.deepEqual(audit.map(a=>a.audit),[]);
  f.client.deviceEventFails=false;
  assert.notEqual((await f.post('token',flow.args)).status,200);
  assert.equal(f.calls.filter(m=>m==='owner.sso_login').length,0);
});

test('spec 209 T054: a renewal stores the old session hash, never its cookie, and refreshes by hash',async t=>{
  const f=await fixture(t);
  const start=await f.post('start',{provider:'company'});
  const back=await f.upstream(start.value.authorizationUrl,start.cookie);
  const owner=(await f.send(back.location,{headers:{Cookie:start.cookie}})).cookie, raw=owner.split('=')[1];
  const oldHash=createHash('sha256').update(raw).digest('hex');
  const renew=await f.post('start',{provider:'company',renew:true},{Cookie:owner,'X-NetClaw-CSRF':f.sessions.get(raw).csrf_token,Origin:origin});
  assert.equal(renew.status,200);
  const row=await f.sso.store.get('id',new URL(renew.value.authorizationUrl).searchParams.get('request'));
  assert.equal(row.value.oldSessionHash,oldHash);
  assert.equal(Object.hasOwn(row.value,'oldCookie'),false);
  assert.doesNotMatch(JSON.stringify(row.value),new RegExp(raw));
  const again=await f.upstream(renew.value.authorizationUrl,renew.cookie);
  assert.equal((await f.send(again.location,{headers:{Cookie:renew.cookie}})).status,200);
  const refresh=f.seen.filter(c=>c.method==='owner.sso_refresh');
  assert.equal(refresh.length,1);
  assert.equal(refresh[0].args.session_hash,oldHash);
  assert.equal(Object.hasOwn(refresh[0].args,'cookie'),false);
});

test('spec 209 T054: grants in the v1 table, which could hold a raw cookie, are purged on upgrade',async t=>{
  const {DatabaseSync}=await import('node:sqlite');
  const {createGrantStore}=await import('./sso-store.js');
  const memory=new DatabaseSync(':memory:');
  t.after(()=>memory.close());
  memory.exec('CREATE TABLE nc_sso_grants (scope TEXT, id TEXT, stage TEXT, expiry INTEGER, device TEXT, human TEXT, upstream TEXT, data TEXT)');
  memory.prepare('INSERT INTO nc_sso_grants VALUES (?,?,?,?,?,?,?,?)').run('installation/x','old','created',Date.now()+60000,null,null,null,'legacy-material');
  const db={query:async(sql,args)=>memory.prepare(sql).all(...args),
    execute:async statements=>statements.map(([sql,...args])=>({rows_affected:memory.prepare(sql).run(...args).changes}))};
  await createGrantStore(db,'installation/x',randomBytes(32)).purge();
  assert.deepEqual(memory.prepare("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name").all().map(r=>r.name),['nc_sso_grants_v2']);
});

test('spec 209 T051: one address flooding SSO starts is refused alone; the trusted front address is used',async t=>{
  const f=await fixture(t,{},{trustedClientAddressHeader:true});
  const from=address=>({'X-NetClaw-Client-Address':address});
  for (let i=0;i<8;i++) assert.equal((await f.post('start',{provider:'company'},from('198.51.100.7'))).status,200);
  const reserved=await f.post('start',{provider:'company'},from('198.51.100.7'));
  assert.equal(reserved.status,429); assert.equal(reserved.value.code,'sso_address_capacity');
  assert.equal((await f.post('start',{provider:'company'},from('198.51.100.8'))).status,200);
  for (let i=0;i<20;i++) await f.post('start',{provider:'missing'},from('203.0.113.9'));
  const limited=await f.post('start',{provider:'company'},from('203.0.113.9'));
  assert.equal(limited.status,429); assert.equal(limited.value.code,'sso_rate_limited');
  assert.ok(Number(limited.headers['retry-after'])>=1);
  assert.equal((await f.post('start',{provider:'company'},from('198.51.100.8'))).status,200);
  assert.equal((await f.post('start',{provider:'company'},from('198.51.100.8, 203.0.113.9'))).status,400);
  // The confirm page shows the address the front reported.
  const device=await f.post('device',{provider:'company',client:'cli',challenge:hash(secret())},from('192.0.2.44'));
  const checked=await f.send('/auth/sso/verify',{method:'POST',form:{userCode:device.value.userCode},headers:{Origin:origin,...from('192.0.2.44')}});
  assert.match(checked.text,/192\.0\.2\.44/);
});
