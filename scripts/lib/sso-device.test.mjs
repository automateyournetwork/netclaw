import { test } from 'node:test';
import assert from 'node:assert/strict';
import { deviceLogin, ssoProviders } from './sso-device.mjs';
const origin = 'https://border.example.test';
function fixture(statuses = [], extra = {}) {
  const controller = new AbortController();
  let time = 0, polls = 0;
  const intervals = [];
  const args = { origin, provider:'company', client:'cli', signal:controller.signal,
    now:() => time, pause:async ms => { intervals.push(ms); time += ms; }, present:async () => {},
    request:async (path) => {
      if (path.endsWith('/device')) return {deviceCode:'d'.repeat(43),userCode:'QWER-TYUI',verificationUri:origin+'/auth/sso/verify',interval:2,expiresIn:60,...extra};
      const code = statuses[polls++];
      if (code) throw Object.assign(Error(code),{code});
      return {authenticated:true};
    }};
  return {args,controller,intervals,polls:()=>polls};
}
test('polling honors pending and slows by five seconds after each slowdown',async()=>{
  const f = fixture(['authorization_pending','slow_down','authorization_pending']);
  assert.deepEqual(await deviceLogin(f.args),{authenticated:true});
  assert.deepEqual(f.intervals,[2000,2000,7000,7000]);
});
test('expiry, cancellation and a changed verification origin cannot redeem',async()=>{
  const expired = fixture([], {expiresIn:1});
  await assert.rejects(deviceLogin(expired.args),/expired/); assert.equal(expired.polls(),0);
  const cancelled = fixture();
  cancelled.args.present = async () => cancelled.controller.abort();
  await assert.rejects(deviceLogin(cancelled.args),{name:'AbortError'}); assert.equal(cancelled.polls(),0);
  const changed = fixture([],{verificationUri:'https://changed.example.test/auth/sso/verify'});
  await assert.rejects(deviceLogin(changed.args),/Invalid Border/); assert.equal(changed.polls(),0);
});
test('a denied device code terminates immediately and provider ids are unique',async()=>{
  const denied = fixture(['access_denied']); await assert.rejects(deviceLogin(denied.args),/access_denied/);
  assert.equal(denied.polls(),1);
  const p = {id:'company',label:'Company'}; assert.throws(()=>ssoProviders({providers:[p,p]}));
});

test('concurrent CLI credentials cannot overwrite or clear the replacement session',async t=>{
  const {mkdtempSync,readFileSync,rmSync,statSync} = await import('node:fs');
  const {tmpdir} = await import('node:os');
  const path = await import('node:path');
  const {spawnSync} = await import('node:child_process');
  const {fileURLToPath} = await import('node:url');
  const dir=mkdtempSync(path.join(tmpdir(),'netclaw-sso-'));
  t.after(()=>rmSync(dir,{recursive:true,force:true}));
  const file=path.join(dir,'session.json');
  const write=(previous,next)=>spawnSync('python3',['-I','-B',fileURLToPath(new URL('sso-session-store.py',import.meta.url)),file],
    {input:JSON.stringify([previous,next===null?null:{cookie:next}])}).status;
  assert.equal(write(null,'first'),0);
  assert.equal(write(null,'other'),1);
  assert.equal(write('first','second'),0);
  assert.equal(write('first',null),1);
  assert.equal((statSync(file).mode&0o777),0o600);
  assert.deepEqual(JSON.parse(readFileSync(file)),{cookie:'second'});
  assert.equal(write('second',null),0);
});
