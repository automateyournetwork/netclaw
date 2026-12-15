import express from 'express';
import { randomBytes } from 'node:crypto';
import { ProtectedError, strictJson } from './protected-client.js';
import { secret, hash, grantLifetime } from './sso-store.js';
import { clientAddress, createRateLimiter, retryAfterHeader } from './rate-limit.js';

const API = '/api/hud/sso/', WEB = '/auth/sso/';
const token = v => typeof v === 'string' && /^[A-Za-z0-9_-]{43}$/.test(v);
const verifier = v => typeof v === 'string' && /^[A-Za-z0-9._~-]{43,128}$/.test(v);
const exact = (v,...keys) => v && typeof v === 'object' && !Array.isArray(v) &&
  Object.keys(v).length === keys.length && keys.every(k => Object.hasOwn(v,k));
const refuse = (status=403,code='sso_refused') => { throw new ProtectedError(code,status); };
const html = (res,title,content) => res.type('html').send('<!doctype html><meta charset=utf-8><title>'+title+'</title><main><h1>'+title+'</h1>'+content+'</main>');
const timing = grantLifetime/1000;
// Spec 209 FR-028: a device grant (CLI or editor) lives 5 minutes from its start.
export const deviceGrantLifetime = 300_000;
const escape = v => String(v).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[c]);
const clientLabel = kind => kind==='editor' ? 'NetClaw for VS Code' : 'NetClaw CLI';
const utc = ms => new Date(ms).toISOString().replace(/\.\d{3}Z$/,'Z');
const capacity = new Map([['sso_address_capacity',429],['sso_device_capacity',429]]);
function defaultAudit(event,detail) {
  // The HUD's own structured audit line (journal); the Border records the session it issues.
  process.stderr.write(JSON.stringify({audit:event,at_ms:Date.now(),...detail})+'\n');
}
export function ssoApiRoute(method,path) {
  return method === 'GET' && path === API+'providers' || method === 'POST' && ['start','device','token','link'].some(p=>path===API+p);
}
export function ssoCanonicalRoute(sso,method,path) {
  if (method==='POST' && path.startsWith(WEB+'backchannel/')) return sso.providers.has(path.slice((WEB+'backchannel/').length));
  // Spec 227: a staged wizard provider is reachable only on its real callback, for a test sign-in.
  const callback = path.startsWith(WEB+'callback/') ? path.slice((WEB+'callback/').length) : null;
  return method==='GET' && (path===WEB+'authorize' || path===WEB+'signed-out' || callback!==null && (sso.providers.has(callback) || Boolean(sso.wizard?.staged?.has(callback))));
}
export function mountSso(app,{sso,origin,installation,cluster,client,namedAvailable,session,authenticate,setCookie,publicSession,headerOnce,
  trustedHeader=false,limiter,audit=defaultAudit,now=()=>Date.now()}) {
  const router = express.Router({caseSensitive:true,strict:true});
  const wrap = handler => (req,res,next) => Promise.resolve().then(()=>handler(req,res)).catch(next);
  const get = (path,handler) => router.get(path,wrap(handler));
  const post = (path,...handlers) => router.post(path,...handlers.slice(0,-1),wrap(handlers.at(-1)));
  const {store,providers,loginOrigin} = sso;
  function sessionProvider(value) {
    return [...providers.values()].find(p=>p.issuer===value.sso_issuer && p.clientId===value.sso_client_id);
  }
  async function logoutContinuation(req,res,value) {
    const p=sessionProvider(value);
    if (!p || !p.endSessionUrl) return {};
    const request=secret(), binder=secret();
    await store.create(request,{kind:'logout',origin,provider:p.id,policyKey:p.policyKey,binder:hash(binder)});
    bindCookie(res,cookieKey('end',request),binder);
    return {providerLogoutUrl:origin+WEB+'end?request='+request};
  }
  const local = req => req.headers.host === new URL(origin).host;
  const canonical = req => req.headers.host === new URL(loginOrigin).host;
  const select = name => providers.get(name) || refuse(400,'provider_unavailable');
  const pin = (req,header,value) => headerOnce(req,header) && req.get(header)===value;
  const providerFor = row => {
    // Spec 227: a wizard test grant resolves only from the staged set, never from active providers.
    const p = row.value.staged===true ? sso.wizard?.staged?.get(row.value.provider) || refuse(400,'provider_unavailable') : select(row.value.provider);
    if (p.policyKey !== row.value.policyKey) refuse();
    return p;
  };
  function bindCookie(res,key,value,ttl=timing) {
    res.append('Set-Cookie',key+'='+value+'; Path=/; HttpOnly; Secure; SameSite=Lax; Max-Age='+ttl);
  }
  function cookieMatches(req,key,digest) {
    const values = (req.get('Cookie') || '').split(';').map(x=>x.trim()).filter(x=>x.startsWith(key+'='));
    return values.length===1 && token(values[0].slice(key.length+1)) && hash(values[0].slice(key.length+1))===digest;
  }
  const cookieKey = (slot,request) => '__Host-nc_sso_'+slot+'_'+hash(request).slice(0,16);
  const grant = async (column,value,stage) => {
    if (!value || value.length>256) refuse();
    const row = await store.get(column,value);
    if (!row || stage && row.stage!==stage) refuse();
    return row;
  };
  const single = (req,k) => {
    const params=new URL(req.originalUrl,origin).searchParams;
    const values=params.getAll(k);
    if (values.length!==1 || !values[0] || values[0].length>8192) refuse(400);
    return values[0];
  };
  // Spec 209 FR-027: per address and global buckets replace the process-wide counter.
  const throttle = limiter || createRateLimiter({code:'sso_rate_limited',now});
  const limit = req => { const c=clientAddress(req,{trustedHeader}); throttle.take(c); return c.address; };
  async function reserve(request,value,device,code,address) {
    // Spec 209 FR-027: grant reservations (64 device grants, 8 live grants per address).
    try { await store.create(request,value,device,code,{address}); }
    catch (error) { if (capacity.has(error.message)) refuse(capacity.get(error.message),error.message); throw error; }
  }
  router.use((req,res,next)=>{
    if (!['GET','POST'].includes(req.method)) refuse(405,'method_refused');
    if (req.path.startsWith(API)) {
      if (!local(req) || req.originalUrl!==req.path || !pin(req,'X-NetClaw-Installation',installation.installationId)) refuse(409,'installation_changed');
      if (cluster ? !pin(req,'X-NetClaw-Cluster-ID',cluster.cluster_id) || !pin(req,'X-NetClaw-Cluster-Generation',cluster.generation)
        : req.get('X-NetClaw-Cluster-ID')!==undefined || req.get('X-NetClaw-Cluster-Generation')!==undefined) refuse(409,'cluster_changed');
      if (req.method==='POST' && !pin(req,'Origin',origin) && !pin(req,'X-NetClaw-Owner-Bootstrap','1')) refuse();
    }
    next();
  });
  router.use(express.text({type:'application/json',limit:'8kb'}));
  router.use((req,_res,next)=>{
    if (req.method==='POST' && req.path.startsWith(API)) {
      try { req.body=strictJson(req.body); } catch { refuse(400,'invalid_json'); }
    }
    next();
  });
  get(API+'providers',async(_req,res)=>{
    if (!await namedAvailable()) refuse(503,'named_identity_unavailable');
    res.json({providers:[...providers.values()].map(({id,label})=>({id,label}))});
  });
  post(API+'link',async(req,res)=>{
    if (!exact(req.body,'action','name','issuer','subject') || !['link','unlink'].includes(req.body.action) ||
        req.body.action==='link' && ![...providers.values()].some(p=>p.issuer===req.body.issuer)) refuse(400);
    const auth=await authenticate(req);
    if (!auth.state.principal.roles.includes('owner')) refuse();
    const result=await client.call('owner.sso_link',{...req.body,cookie:auth.raw,csrf_token:auth.state.csrf_token});
    if (result?.updated!==true) refuse(503);
    res.json({updated:true});
  });
  async function start(req,res,kind) {
    const address=limit(req);
    if (!await namedAvailable()) refuse(503,'named_identity_unavailable');
    const b=req.body, provider=select(b?.provider), request=secret(), startedAt=now();
    // Spec 209 FR-028: every grant records when and from where it started, and its kind.
    const value={request,origin,installation:installation.installationId,kind,provider:provider.id,policyKey:provider.policyKey,startedAt,sourceAddress:address};
    // Spec 209 FR-030: a renewal keeps only the old session's hash, never its cookie.
    const renewal=async()=>{ value.oldSessionHash=(await authenticate(req)).state.session_hash; };
    if (kind==='browser') {
      if (!(exact(b,'provider') || exact(b,'provider','renew') && b.renew===true)) refuse(400);
      if (b.renew) await renewal();
      const binder=secret(); value.returnHash=hash(binder);
      await reserve(request,value,null,null,address);
      bindCookie(res,cookieKey('return',request),binder);
    } else {
      const renewFields = b.renew === true ? ['renew'] : [];
      if (kind==='mobile' ? !exact(b,'provider','client','challenge','state',...renewFields) || !token(b.state)
          : !['cli','editor'].includes(kind) || !exact(b,'provider','client','challenge',...renewFields)) refuse(400);
      if (!token(b.challenge)) refuse(400);
      if (b.renew) await renewal();
      value.challenge=b.challenge;
      if (kind!=='mobile') {
        const device=secret(), code=randomBytes(6).toString('hex').toUpperCase();
        value.expiresAt=startedAt+deviceGrantLifetime;
        await reserve(request,value,device,code,address);
        return res.json({deviceCode:device,userCode:code.slice(0,6)+'-'+code.slice(6),verificationUri:origin+WEB+'verify',
          expiresIn:deviceGrantLifetime/1000,interval:3,startedAt:utc(startedAt)});
      }
      value.state=b.state;
      await reserve(request,value,null,null,address);
    }
    res.json({authorizationUrl:origin+WEB+'launch?request='+request,expiresIn:timing});
  }
  post(API+'start',(req,res)=>start(req,res,'browser'));
  post(API+'device',(req,res)=>start(req,res,req.body?.client==='browser' ? '' : req.body?.client));
  get(WEB+'verify',(req,res)=>{
    if (!local(req)) refuse();
    // Browsers can send Origin: null on a form POST from a no-referrer document.
    res.set('Referrer-Policy','same-origin');
    html(res,'Approve your NetClaw sign-in','<p>Enter the code displayed in your own NetClaw CLI or VS Code window to sign that client in.</p><p><strong>Only continue if you started this sign-in yourself.</strong> Never enter a code that someone sent you.</p><form method="post"><label>Device code <input name="userCode" maxlength="13" required autocomplete="off"></label><button>Check this code</button></form>');
  });
  const details = v => '<dl><dt>Client</dt><dd>'+escape(clientLabel(v.kind))+'</dd><dt>Started</dt><dd>'+escape(utc(v.startedAt))+
    ' (UTC)</dd><dt>Started from</dt><dd>'+escape(v.sourceAddress)+'</dd></dl>';
  // Spec 209 FR-028 (HUD-07, CLI-05): the code is checked first, then the person confirms the
  // client, start time and address before the provider is reached.
  post(WEB+'verify',express.urlencoded({extended:false,limit:'256b',parameterLimit:2}),async(req,res)=>{
    limit(req);
    const b=req.body;
    if (!local(req) || !pin(req,'Origin',origin) || !(exact(b,'userCode') || exact(b,'userCode','confirm') && b.confirm==='continue') ||
        !/^[A-F0-9]{6}-?[A-F0-9]{6}$/.test(b.userCode)) refuse();
    const row=await grant('human',b.userCode.replace('-',''),'created');
    if (row.value.origin!==origin || !['cli','editor'].includes(row.value.kind) || !(row.value.expiresAt>now())) refuse();
    if (!b.confirm) {
      res.set('Referrer-Policy','same-origin');
      return html(res,'Confirm this NetClaw sign-in','<p>This code belongs to the sign-in below. Compare the start time with the one your own CLI or VS Code window shows.</p>'+
        details(row.value)+'<p><strong>Only continue if you started this sign-in yourself.</strong> If you did not, close this page.</p>'+
        '<form method="post"><input type="hidden" name="userCode" value="'+escape(b.userCode)+'"><input type="hidden" name="confirm" value="continue"><button>Continue to sign in</button></form>');
    }
    const ticket=secret(), binder=secret();
    await store.move(row,'launched',{...row.value,ticketHash:hash(ticket),approveHash:hash(binder)});
    bindCookie(res,cookieKey('approve',row.value.request),binder);
    // End the form navigation here. Its form-action policy also applies to redirects.
    const destination=loginOrigin+WEB+'authorize?request='+row.value.request+'&amp;ticket='+ticket;
    res.type('html').send('<!doctype html><meta charset=utf-8><meta http-equiv="refresh" content="0;url='+destination+'"><title>Continue to sign in</title><a href="'+destination+'">Continue to your identity provider</a>');
  });
  get(WEB+'launch',async(req,res)=>{
    const row=await grant('id',single(req,'request'),'created'), v=row.value;
    if (!local(req) || v.origin!==origin || !['browser','mobile','wizard'].includes(v.kind) ||
        ['browser','wizard'].includes(v.kind) && !cookieMatches(req,cookieKey('return',v.request),v.returnHash)) refuse();
    const ticket=secret();
    await store.move(row,'launched',{...v,ticketHash:hash(ticket)});
    res.redirect(303,loginOrigin+WEB+'authorize?request='+v.request+'&ticket='+ticket);
  });
  get(WEB+'authorize',async(req,res)=>{
    if (!canonical(req)) refuse();
    const row=await grant('id',single(req,'request'),'launched'), v=row.value;
    if (v.ticketHash!==hash(single(req,'ticket'))) refuse();
    const state=secret(), nonce=secret(), pkce=secret(), binder=secret();
    const url=await providerFor(row).authorize({state,nonce,verifier:pkce});
    await store.move(row,'awaiting',{...v,nonce,pkce,browserHash:hash(binder)},state);
    bindCookie(res,cookieKey('idp',v.request),binder);
    res.redirect(303,url);
  });
  get(WEB+'callback/:provider',async(req,res)=>{
    if (!canonical(req)) refuse();
    const row=await grant('upstream',single(req,'state'),'awaiting'), v=row.value;
    if (v.kind==='wizard') return wizardCallback(req,res,row);
    const provider=providerFor(row), key=cookieKey('idp',v.request), code=single(req,'code');
    const callbackIssuer=Object.hasOwn(req.query,'iss') ? single(req,'iss') : undefined;
    if (provider.id!==req.params.provider || !cookieMatches(req,key,v.browserHash) ||
        !provider.acceptsCallbackIssuer(callbackIssuer)) refuse();
    await store.move(row,'redeeming',{kind:v.kind,origin:v.origin,installation:v.installation,challenge:v.challenge ?? null}); // One attempt even if the upstream reply is lost.
    let identity;
    try { identity=await provider.exchange({code,nonce:v.nonce,verifier:v.pkce}); }
    catch (error) {
      if (error.message==='sso_policy_denied' && typeof error.subject==='string') {
        // Spec 209 FR-007: the provider verified this person and refused them, so the Border
        // suspends a linked account at once. A failed write still refuses this sign-in.
        await client.call('owner.sso_denied',{issuer:provider.issuer,client_id:provider.client_id,subject:error.subject}).catch(()=>{});
        refuse(403,'sso_admission_refused');
      }
      if (error.message==='sso_provider_denied' || error.message==='sso_policy_denied') {
        // Audit the refusal without an unverified subject. A failed audit write still refuses.
        await client.call('owner.sso_denied',{issuer:provider.issuer,client_id:provider.client_id}).catch(()=>{});
        refuse(403,'sso_admission_refused');
      }
      throw error;
    }
    const {nonce,pkce,browserHash,ticketHash,...kept}=v;
    const data={...kept,identity};
    const completion=v.kind==='mobile' ? secret() : null;
    // Spec 209 FR-028: a CLI or editor grant waits for an explicit approval after sign-in.
    const device=['cli','editor'].includes(v.kind);
    await store.move({...row,stage:'redeeming'},device ? 'awaiting_approval' : 'ready',data,null,completion);
    bindCookie(res,key,'',0);
    if (v.kind==='browser') return res.redirect(303,v.origin+WEB+'finish?request='+v.request);
    if (v.kind==='mobile') return res.redirect(303,'ca.automateyournetwork.netclaw.mobile:/sso/complete?code='+completion+'&state='+v.state);
    res.redirect(303,v.origin+WEB+'approve?request='+v.request);
  });
  // Spec 227: a wizard test sign-in runs the full exchange, then records the outcome for the draft.
  // It never issues a session and never reports a refusal to the Border (no account is suspended).
  async function wizardCallback(req,res,row) {
    const v=row.value, provider=providerFor(row), key=cookieKey('idp',v.request);
    const callbackIssuer=Object.hasOwn(req.query,'iss') ? single(req,'iss') : undefined;
    if (provider.id!==req.params.provider || !cookieMatches(req,key,v.browserHash) || !provider.acceptsCallbackIssuer(callbackIssuer)) refuse();
    await store.move(row,'redeeming',{kind:'wizard'});
    let outcome;
    const params=new URL(req.originalUrl,origin).searchParams;
    if (!params.has('code') && params.getAll('error').length===1) {
      // The provider's own OAuth error code and AADSTS number are kept; its free-text description is not.
      const error=params.get('error'), aadsts=(params.get('error_description')||'').match(/\bAADSTS\d{5,6}\b/)?.[0];
      outcome={ok:false,stage:'authorize',code:/^[a-z_]{1,64}$/.test(error) ? error : 'provider_error',...(aadsts ? {providerError:aadsts} : {})};
    } else {
      try { outcome={ok:true,identity:await provider.exchange({code:single(req,'code'),nonce:v.nonce,verifier:v.pkce})}; }
      catch (error) { outcome={ok:false,stage:error.stage,code:String(error.message).slice(0,64)}; }
    }
    await store.move({...row,stage:'redeeming'},'spent',{});
    bindCookie(res,key,'',0);
    await Promise.resolve(sso.wizard?.record({digest:v.digest,actor:v.actor,...outcome})).catch(()=>{});
    audit('sso_wizard_test_callback',{ok:outcome.ok,...(outcome.stage ? {stage:outcome.stage} : {})});
    html(res,'NetClaw test sign-in finished','<p>The result is saved in the Single sign-on wizard. Return to the HUD to see it. No NetClaw session was created.</p><a href="'+escape(v.origin)+'/">Return to the HUD</a>');
  }
  async function startWizardTest(req,res,provider,{digest,actor}) {
    const address=limit(req);
    const request=secret(), binder=secret();
    const value={request,origin,installation:installation.installationId,kind:'wizard',staged:true,provider:provider.id,
      policyKey:provider.policyKey,digest,actor,startedAt:now(),sourceAddress:address,returnHash:hash(binder)};
    await reserve(request,value,null,null,address);
    bindCookie(res,cookieKey('return',request),binder);
    return {authorizationUrl:origin+WEB+'launch?request='+request,expiresIn:timing};
  }
  // The approval binds to the browser that entered and confirmed the code (its `approve` cookie).
  const approval = async (req,request) => {
    const row=await grant('id',request,'awaiting_approval'), v=row.value;
    if (!local(req) || v.origin!==origin || !['cli','editor'].includes(v.kind) || !(v.expiresAt>now()) ||
        !cookieMatches(req,cookieKey('approve',v.request),v.approveHash)) refuse();
    return row;
  };
  get(WEB+'approve',async(req,res)=>{
    const row=await approval(req,single(req,'request')), v=row.value;
    res.set('Referrer-Policy','same-origin');
    html(res,'Approve sign-in for '+escape(clientLabel(v.kind)),'<p>You signed in as <strong>'+escape(v.identity?.displayName ?? '')+'</strong>. Approving gives the client below a NetClaw session as you.</p>'+
      details(v)+'<p><strong>Only approve if you started this sign-in yourself</strong> and the start time matches the one your own client shows.</p>'+
      '<form method="post"><input type="hidden" name="request" value="'+escape(v.request)+'"><button name="decision" value="approve">Approve sign-in for '+escape(clientLabel(v.kind))+'</button> '+
      '<button name="decision" value="deny">Deny</button></form>');
  });
  post(WEB+'approve',express.urlencoded({extended:false,limit:'256b',parameterLimit:2}),async(req,res)=>{
    const b=req.body;
    if (!pin(req,'Origin',origin) || !exact(b,'request','decision') || !['approve','deny'].includes(b.decision) || !token(b.request)) refuse();
    const row=await approval(req,b.request), {approveHash:_binder,...v}=row.value;
    bindCookie(res,cookieKey('approve',v.request),'',0);
    const detail={kind:v.kind,started_at_ms:v.startedAt,source_address:v.sourceAddress};
    // Spec 209 FR-028: the Border records the approval or denial; an approval it cannot record is refused.
    const p=providerFor(row);
    const border=outcome=>client.call('owner.sso_device_event',{issuer:p.issuer,client_id:p.client_id,outcome,...detail});
    if (b.decision==='deny') {
      await store.move(row,'spent',{});
      audit('sso_device_denied',detail);
      await border('denied').catch(()=>{});
      return html(res,'NetClaw sign-in denied','<p>The client was not signed in. You can close this page.</p>');
    }
    try { await border('completed'); }
    catch { await store.move(row,'spent',{}); return res.status(503).type('text/plain').send('sign-in could not be recorded'); }
    await store.move(row,'ready',{...v,approvedAt:now()});
    audit('sso_device_completed',{...detail,issuer:v.identity?.issuer});
    html(res,'NetClaw sign-in approved','<p>Return to your '+escape(clientLabel(v.kind))+' window to finish.</p>');
  });
  async function issue(row,res,browser) {
    const v=row.value, p=providerFor(row);
    if (v.origin!==origin || v.installation!==installation.installationId || v.identity?.issuer!==p.issuer || !(v.identity.validUntilMs>Date.now())) refuse();
    await store.move(row,'spent',{});
    const args={issuer:p.issuer,subject:v.identity.subject,display_name:v.identity.displayName,jit:p.jit,fresh_until_ms:v.identity.validUntilMs,
      ...(v.identity.entitlements ? {entitlements:v.identity.entitlements} : {}),
      ...(v.identity.client_id ? {client_id:v.identity.client_id,proof_issued_at_ms:v.identity.issuedAtMs} : {}),...(v.identity.sid ? {sid:v.identity.sid} : {})};
    if (Object.hasOwn(v,'oldCookie')) refuse();
    const result=v.oldSessionHash ? await client.call('owner.sso_refresh',{...args,session_hash:v.oldSessionHash}) : await client.call('owner.sso_login',args);
    if (!token(result?.cookie)) refuse(503);
    const state=await session(result.cookie);
    if (!state.reference_subject) refuse();
    setCookie(res,result.cookie,state.expires_ms);
    if (!browser) return res.json(await publicSession(state,result.cookie));
    bindCookie(res,cookieKey('return',v.request),'',0);
    // A fresh same-origin document ends the provider's cross-site redirect chain.
    res.type('html').send('<!doctype html><meta charset=utf-8><meta http-equiv="refresh" content="0;url=/"><title>Signed in to NetClaw</title><a href="/">Continue to the Border</a>');
  }
  post(WEB+'backchannel/:provider',express.urlencoded({extended:false,limit:'32kb',parameterLimit:16}),async(req,res)=>{
    if (!canonical(req) || req.originalUrl!==req.path || typeof req.body?.logout_token!=='string' || !req.is('application/x-www-form-urlencoded')) refuse(400);
    const p=select(req.params.provider);
    const event=await p.verifyLogoutToken(req.body.logout_token).catch(()=>refuse(400));
    if (event.issuer!==p.issuer || event.client_id!==p.clientId) refuse(400);
    const result=await client.call('owner.sso_logout_event',event);
    if (result?.revoked!==true) refuse(503);
    res.status(200).end();
  });
  get(WEB+'signed-out',(req,res)=>{
    if (!canonical(req) || req.originalUrl!==req.path) refuse(400);
    html(res,'Signed out','<p>You can close this page and return to your NetClaw Border.</p>');
  });
  get(WEB+'end',async(req,res)=>{
    const row=await grant('id',single(req,'request'),'created'), v=row.value, key=cookieKey('end',single(req,'request'));
    if (!local(req) || v.kind!=='logout' || v.origin!==origin || !cookieMatches(req,key,v.binder)) refuse();
    const p=providerFor(row);
    await store.move(row,'spent',{});
    bindCookie(res,key,'',0);
    const destination=await p.endSessionUrl();
    if (destination) return res.redirect(303,destination);
    html(res,'Signed out of NetClaw','<p>Your Border session has ended.</p><a href="/">Return to the Border</a>');
  });
  get(WEB+'finish',async(req,res)=>{
    const row=await grant('id',single(req,'request'),'ready'), v=row.value;
    if (!local(req) || v.kind!=='browser' || !cookieMatches(req,cookieKey('return',v.request),v.returnHash)) refuse();
    await issue(row,res,true);
  });
  const polls=new Map();
  post(API+'token',async(req,res)=>{
    const b=req.body, mobile=exact(b,'code','state','verifier');
    if (!verifier(b?.verifier) || (mobile ? !token(b.code) || !token(b.state) : !exact(b,'deviceCode','verifier') || !token(b.deviceCode))) refuse(400);
    const row=await grant('device',mobile?b.code:b.deviceCode), v=row.value;
    if ((mobile ? v.kind!=='mobile' || b.state!==v.state : !['cli','editor'].includes(v.kind)) ||
        v.origin!==origin || v.installation!==installation.installationId || hash(b.verifier)!==v.challenge) refuse();
    if (row.stage!=='ready') {
      if (mobile || !['created','launched','awaiting','redeeming','awaiting_approval'].includes(row.stage)) refuse();
      const at=Date.now(), last=polls.get(row.id) || 0;
      for (const [id,when] of polls) if (when<at-grantLifetime) polls.delete(id);
      polls.set(row.id,at);
      refuse(400,at-last<2750?'slow_down':'authorization_pending');
    }
    polls.delete(row.id);
    await issue(row,res,false);
  });
  router.use((error,req,res,_next)=>{
    const status=error instanceof ProtectedError ? error.status : error.message==='sso_grant_spent' ? 403 : 503;
    const throttled=error?.message==='sso_upstream_throttled';
    const code=error instanceof ProtectedError ? error.code : throttled ? 'sso_upstream_throttled' : status===403 ? 'sso_refused' : 'sso_unavailable';
    // Spec 209 T045: a throttled identity provider gets a 503 with Retry-After (default 30 s).
    retryAfterHeader(res,error);
    if (throttled) res.set('Retry-After', String(Number.isSafeInteger(error.retryAfter) && error.retryAfter > 0 ? Math.min(error.retryAfter, 3600) : 30));
    if (req.path.startsWith(WEB+'backchannel/')) {
      if (status===400) return res.status(400).json({error:'invalid_request'});
    } else if (req.path.startsWith(WEB)) {
      const message=status===503 ? 'The identity service is unavailable. Try signing in again from your Border.'
        : code==='sso_admission_refused' ? 'This Border could not approve access with that account. A Border administrator can check your account and its admission rules.'
        : 'This sign-in could not be completed. Start a fresh sign-in from your Border.';
      res.status(status || 503);
      return html(res,'NetClaw sign-in', '<p>'+message+'</p>'+(local(req)?'<a href="/">Return to the Border</a>':''));
    }
    res.status(status || 503).json({code});
  });
  app.use((req,res,next)=>req.path.startsWith(API) || req.path.startsWith(WEB) ? router(req,res,next) : next());
  return {sessionProvider,logoutContinuation,startWizardTest};
}
