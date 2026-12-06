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
async function fixture(t, registration={}) {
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
  const app=createProtectedServer({origin,authority:new URL(origin).host,sso,installation,files:new Map()},{client});
  app.listen(0,'127.0.0.1');await once(app,'listening');
  t.after(async()=>{app.closeAllConnections();await new Promise(r=>app.close(r));});
  async function send(url,{method='GET',body,headers={}}={}) {
    const u=new URL(url,origin);
    return new Promise((resolve,reject)=>{
      const req=http.request({hostname:'127.0.0.1',port:app.address().port,path:u.pathname+u.search,method,
        headers:{Host:u.host,'X-NetClaw-Installation':installationId,'X-NetClaw-Owner-Bootstrap':'1',
          ...(body?{'Content-Type':'application/json'}:{}),...headers}},res=>{
        let text='';res.setEncoding('utf8').on('data',s=>text+=s).on('end',()=>resolve({
          status:res.statusCode,headers:res.headers,location:res.headers.location,
          cookie:res.headers['set-cookie']?.[0].split(';')[0],text,
          value:text && res.headers['content-type']?.startsWith('application/json')?JSON.parse(text):null
        }));
      });
      req.on('error',reject);req.end(body?JSON.stringify(body):undefined);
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
  return {post,send,upstream,calls,sso,seen};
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
