"""Stripped-down on-box HUD for the Edge Border (spec 9000): one page, no build step, no extra services.

Live view of this switch (feeds, CPU/memory/temperature, interfaces, events) and the approval-gated change workflow
(propose with exact diff, approve, apply, roll back). Everything it shows comes from the Border's own stores; nothing here
talks to the switch directly.
"""
PAGE = r"""<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>NetClaw Edge HUD</title>
<style>
:root{--bg:#0d1117;--card:#161b22;--line:#2a3139;--tx:#e6edf3;--mut:#8b949e;--ok:#3fb950;--warn:#d29922;--bad:#f85149;--acc:#58a6ff}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--tx);font:14px/1.45 system-ui,sans-serif}
header{display:flex;gap:1rem;align-items:center;padding:.7rem 1.2rem;border-bottom:1px solid var(--line);flex-wrap:wrap}
header h1{font-size:1.05rem;margin:0;font-weight:600}header .sp{flex:1}a{color:var(--acc)}
a.gohud{background:#1f6feb;color:#fff;text-decoration:none;font-weight:600;padding:.45rem 1rem;border-radius:8px;font-size:.95rem;box-shadow:0 0 0 2px #1f6feb55}a.gohud:hover{background:#388bfd}a.gohud2{background:#21262d;box-shadow:0 0 0 1px #30363d;margin-left:.3rem}a.gohud[hidden]{display:none}
.chip{padding:.1rem .55rem;border-radius:99px;border:1px solid var(--line);font-size:.8rem}
.ok{color:var(--ok);border-color:var(--ok)}.warn{color:var(--warn);border-color:var(--warn)}.bad{color:var(--bad);border-color:var(--bad)}
main{display:flex;flex-wrap:wrap;gap:1rem;padding:1rem 1.2rem;align-items:stretch}
.card{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:.8rem 1rem;min-width:0;flex:1 1 280px}
.card[hidden],[data-cap][hidden]{display:none!important}
.card h2{font-size:.78rem;text-transform:uppercase;letter-spacing:.06em;color:var(--mut);margin:0 0 .6rem}
.c3{flex-basis:200px}.c4{flex-basis:300px}.c6{flex-basis:440px}.c8{flex:2 1 560px}.c12{flex-basis:100%}
.big{font-size:2rem;font-weight:600}.bar{height:6px;background:var(--line);border-radius:3px;margin-top:.4rem}
.bar i{display:block;height:100%;border-radius:3px;background:var(--ok)}
table{border-collapse:collapse;width:100%}td,th{padding:.25rem .5rem;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
th{color:var(--mut);font-weight:500}.scroll{max-height:340px;overflow:auto;scrollbar-gutter:stable}
/* Scrollbars are ALWAYS visible (macOS hides them by default) so a card that holds more than it shows says so. */
.scroll::-webkit-scrollbar{width:12px;height:12px}.scroll::-webkit-scrollbar-track{background:#0d1117;border-radius:6px}
.scroll::-webkit-scrollbar-thumb{background:var(--acc);border-radius:6px;border:2px solid #0d1117}
@supports not selector(::-webkit-scrollbar){.scroll{scrollbar-width:auto;scrollbar-color:var(--acc) #0d1117}}
.morehint{font-size:.72rem;color:var(--acc);text-align:right;margin-top:.2rem;cursor:pointer;user-select:none}.morehint[hidden]{display:none}
button.busy{cursor:progress;opacity:.85}button.busy::before{content:"";display:inline-block;width:.8em;height:.8em;margin-right:.45em;border:2px solid currentColor;border-right-color:transparent;border-radius:50%;vertical-align:-.1em;animation:spin .8s linear infinite}
@keyframes spin{to{transform:rotate(360deg)}}@media(prefers-reduced-motion:reduce){button.busy::before{animation:none}}
.mono{font-family:ui-monospace,Menlo,monospace;font-size:.82rem}.mut{color:var(--mut)}
input,select,textarea,button{font:inherit;background:#0d1117;color:var(--tx);border:1px solid var(--line);border-radius:6px;padding:.35rem .55rem}
button{cursor:pointer;background:#21262d}button.p{background:#1f6feb;border-color:#1f6feb}button:disabled{opacity:.4;cursor:default}
.row{display:flex;gap:.5rem;flex-wrap:wrap;align-items:center;margin:.3rem 0}.tag{font-size:.75rem;padding:0 .4rem;border-radius:4px;background:#21262d}
.banner{border-left:4px solid var(--line);padding:.35rem .7rem;margin:.2rem 0 .6rem;border-radius:4px;background:#0d1117}
.banner.ok{border-left-color:var(--ok)}.banner.warn{border-left-color:var(--warn)}.banner.bad{border-left-color:var(--bad)}.banner.mut{border-left-color:var(--mut)}
.cols{display:flex;gap:1rem;flex-wrap:wrap}.col{flex:1 1 320px;min-width:0}.col h3{font-size:.8rem;margin:.1rem 0 .4rem;color:var(--mut);font-weight:600}
.find{margin:.15rem 0;padding:.2rem .5rem;border-left:3px solid var(--line)}.find.critical{border-left-color:var(--bad)}.find.warning{border-left-color:var(--warn)}.find.unknown{border-left-color:var(--mut)}
.sev-emerg,.sev-alert,.sev-crit,.sev-err{color:var(--bad)}.sev-warning{color:var(--warn)}.sev-notice{color:var(--tx)}.sev-info,.sev-debug{color:var(--mut)}
</style>
<header><h1>NetClaw Edge &middot; <span id=host>cat9300</span></h1><span id=who class=chip></span><span id=mode class=chip></span>
<span id=egress class=chip data-cap=tunnel></span><span id=hk_snmpv3 class="chip ok" data-cap=snmpv3>SNMPv3</span><span id=hk_auth class="chip ok" data-cap=auth></span><span id=hk_cr class="chip ok" data-cap=cr_hook>change-request hook</span><span class=sp></span><a class=gohud href=/chat data-cap=chat>&#128172; Chat</a><a class=gohud href=/chat/canvas data-cap=chat>&#127807; Canvas</a><a class="gohud gohud2" href=/hud/ data-cap=hud>&#9889; Go to the NetClaw HUD</a><span id=clock class=mut></span><a href=/auth/logout>Sign out</a></header>
<main>
<div class="card c12" id=rhcard data-cap=routing><h2>Routing health <span class=mut id=rht></span></h2><div id=rhl></div></div>
<div class="card c3" data-cap=vitals.cpu><h2>CPU (5 min)</h2><div class=big id=cpu>-</div><div class=bar><i id=cpub style="width:0"></i></div><div class=mut id=cpus></div></div>
<div class="card c3" data-cap=vitals.memory><h2>Memory</h2><div class=big id=mem>-</div><div class=bar><i id=memb style="width:0"></i></div><div class=mut id=mems></div></div>
<div class="card c3" data-cap=vitals.temperature><h2>Temperature</h2><div class=big id=tmp>-</div><div class=mut id=tmps></div></div>
<div class="card c3" data-cap=feeds><h2>Feeds</h2><div id=feeds></div></div>
<div class="card c4" id=psirtcard data-cap=psirt><h2>Security &middot; PSIRT advisories <button class=ondemand id=psirtrun style="float:right">Check now</button></h2>
 <div class=big id=psv>Checking&hellip;</div><div class=mut id=psm></div><div class=mut data-sched=psirt></div><div id=psl class=scroll style="max-height:150px"></div></div>
<div class="card c4" id=cvecard data-cap=cve><h2>Security &middot; CVE check <button class=ondemand id=cverun style="float:right">Check now</button></h2>
 <div class=big id=cvev>Checking&hellip;</div><div class=mut id=cvem></div><div class=mut data-sched=cve></div><div id=cvel class=scroll style="max-height:150px"></div></div>
<div class="card c8" id=nbcard data-cap=netbox><h2>NetBox <span id=nbbadge class=chip></span> <span class=mut id=nbtip tabindex=0 style="cursor:help;text-transform:none" title="Push switch state to NetBox: NetBox is updated to match the live switch (recommended). Pull NetBox intent to the switch: the NetBox value is applied to the device as a normal approved change with verification and rollback.">&#9432; Push vs Pull</span> <button class=ondemand id=nbrun style="float:right">Check now</button></h2>
 <div class="banner ok" id=nbpol>Switch wins: this switch is the authority. <b>Push</b> makes NetBox match the switch (recommended). <b>Pull</b> makes the switch match NetBox and is a device change through the approve-and-rollback change workflow. Nothing is ever deleted from NetBox automatically.</div>
 <div id=nbm class=mut>Checking&hellip;</div><div class=mut data-sched=netbox></div><div id=nbl class=scroll style="max-height:120px"></div>
 <div id=nbsync><h3 class=mut style="font-size:.8rem;margin:.6rem 0 .3rem">Drift: choose what to fix</h3>
  <div class=row><button id=nbsel>Select all recommended</button><span class=mut id=nbcount></span><span class=mut id=nbro></span></div>
  <div id=nbitems class=scroll style="max-height:300px"></div>
  <div class=row><button class=p id=nbprev>Preview changes (dry run)</button><span class=mut id=nbpmsg></span></div>
  <div id=nbprop></div></div></div>
<div class="card c4" id=testcard data-cap=tests><h2><span id=testtitle>Checks</span> &middot; on-demand tests</h2><div class=row style="gap:.4rem;flex-wrap:wrap"><label class=mut for=testsel>Run</label><select id=testsel aria-label="Choose a test to run"></select><button class=ondemand id=testrun>Run test</button></div><div id=tests class=scroll style="max-height:none;overflow:visible"></div><div class=mut id=testm></div><div class=mut data-sched=pyats></div></div>
<div class="card c6" id=seccard data-cap=security><h2>Security posture <span id=secchip class=chip>-</span> <button class=ondemand id=secrun style="float:right;margin-left:.5rem">Check now</button><span class=mut id=sect style="float:right"></span></h2><div id=secl class=scroll style="max-height:none;overflow:visible"></div></div>
<div id=protos style="display:contents"></div>
<div class="card c8" data-cap=events><h2>Events <span class=mut id=evn></span></h2>
 <div class=row><input id=q placeholder="search text" size=24><select id=sev><option value=7>all</option><option value=6>info+</option><option value=5 selected>notice+</option><option value=4>warning+</option><option value=3>error+</option></select></div>
 <div class=scroll><table><tbody id=evs></tbody></table></div></div>
<div class="card c4" data-cap=interfaces><h2>Interfaces <span class=mut id=ifn></span></h2>
 <div class=row><input id=ifq placeholder="filter" size=14><label class=mut><input type=checkbox id=ifdown> down only</label></div>
 <div class=scroll><table><tbody id=ifs></tbody></table></div></div>
<div class="card c6" data-cap=change_workflow><h2>Change workflow</h2><div id=cw></div>
 <div class=row><select id=op><option>create</option><option>update</option><option>delete</option></select>
 <select id=it><option>Loopback</option><option>GigabitEthernet</option></select>
 <input id=inm placeholder="name, e.g. 9000 or 1/0/37" size=16><input id=idesc placeholder="description" size=22></div>
 <div class=row><button class=p id=prop>Propose</button><span class=mut id=pmsg></span></div>
 <div class=scroll><table><tbody id=chs></tbody></table></div></div>
<div class="card c6" id=memcard data-cap=members.length><h2>Members</h2><div id=mem2></div></div>
<div class="card c12" id=modelcard data-cap=model.border><h2>Model <span class=mut>the LLM behind the Border and each member</span></h2>
 <div class=scroll style="max-height:260px"><table aria-label="Model in use by role"><thead><tr><th>Role</th><th>Provider</th><th>Model</th><th>Source of the setting</th><th>Live state</th><th>Last known call</th></tr></thead><tbody id=mrows></tbody></table></div>
 <div class=mut id=mnote></div>
 <section id=tuncard class=banner aria-labelledby=mph><h3 id=mph style="margin:.1rem 0;font-size:.85rem">Model path</h3><div id=tunm class=mut></div><div id=mallow class=mut></div>
  <p class=mut style="margin:.3rem 0 0">Model access runs through the operator's reverse tunnel. If it is down, the switch, feeds and changes keep working.</p></section>
 <div id=mro class=mut hidden>Read-only: your switch privilege does not allow viewing or changing the model configuration.</div>
 <details id=mcfgd hidden><summary><b>Configure the model</b> <span class=mut>(approver only)</span></summary>
  <div class="banner bad" role=alert><b>This is destructive.</b> It changes the underlying LLM that answers every question, can break the Border chat and every member if the model id or key is wrong, and is billed to the provider key. Nothing changes until it is proposed, approved, and you type the new model exactly.</div>
  <div id=mmode class=mut></div>
  <div id=mform></div>
  <div class=row><button id=mtest type=button>Test connection</button><button id=mprop type=button class=p>Propose change</button><span class=mut id=mmsg role=status aria-live=polite></span></div>
  <div id=mprops></div>
  <div id=mrb></div>
 </details></div>
</main>
<script>
const $=id=>document.getElementById(id);let ST={};
const esc=s=>String(s==null?'':s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
async function J(u,o){const r=await fetch(u,o);if(r.status==401){location='/';return {}}return r.json()}
const CAP_LOADERS={};let CAPS={};const CAP_ON={};
function capv(p){return p.split('.').reduce((o,k)=>o==null?o:o[k],CAPS)}
function capOn(p){const v=capv(p);return Array.isArray(v)?v.length>0:!!v}
function ago(t){if(!t)return 'never';const a=Math.max(0,Math.round(Date.now()/1000-t));return a<90?a+'s':a<5400?Math.round(a/60)+' min':Math.round(a/3600)+' h'}
function applyCaps(c){CAPS=c||{};document.querySelectorAll('[data-cap]').forEach(e=>{const on=capOn(e.dataset.cap);e.hidden=!on;
  if(on&&!CAP_ON[e.dataset.cap]){CAP_ON[e.dataset.cap]=1;const f=CAP_LOADERS[e.dataset.cap];if(f)f()}if(!on)CAP_ON[e.dataset.cap]=0});
 const sc=CAPS.schedules||{};document.querySelectorAll('[data-sched]').forEach(e=>{const x=sc[e.dataset.sched];
  const lr=Math.max(x&&x.last_run_at||0,MANUAL[e.dataset.sched]||0);e.textContent=x?(lr?'last run '+new Date(lr*1000).toLocaleTimeString()+(MANUAL[e.dataset.sched]&&MANUAL[e.dataset.sched]>=(x.last_run_at||0)?' (manual)':'')+' \u00b7 result '+ago(lr)+' old'+(x.status?' \u00b7 '+x.status:'')+(x.stale?' \u00b7 stale':''):'not run yet')+' \u00b7 every '+Math.round(x.interval_s/60)+' min':''});
 $('testtitle').textContent=CAPS.tests_engine=='pyats'?'pyATS':'Built-in checks';
 $('hk_auth').textContent=CAPS.auth=='tacacs'?'TACACS+ sign-in':CAPS.auth=='radius'?'RADIUS sign-in':'';
}
function gauge(v,warn,bad){return v==null?'':v>=bad?'var(--bad)':v>=warn?'var(--warn)':'var(--ok)'}
async function state(){const s=await J('/edge/api/state');ST=s;if(!s.user)return;applyCaps(s.capabilities);
 $('who').textContent=s.user+' · priv '+s.privilege+' · '+s.role;$('mode').textContent=s.mode+' mode';$('mode').className='chip '+(s.mode=='lab'?'warn':'ok');
 const e=$('egress');e.textContent='model path '+s.egress;e.className='chip '+(s.egress=='up'?'ok':s.egress=='off'?'':'bad');
 const c=(s.restconf.cpu||{});const cp=c['five-minutes'];$('cpu').textContent=cp==null?'-':cp+'%';$('cpub').style.width=(cp||0)+'%';$('cpub').style.background=gauge(cp,50,80);
 $('cpus').textContent=c['five-seconds']==null?'':'5s '+c['five-seconds']+'% · 1m '+c['one-minute']+'%';
 const m=s.restconf.memory||{};$('mem').textContent=m.used_pct==null?'-':m.used_pct+'%';$('memb').style.width=(m.used_pct||0)+'%';$('memb').style.background=gauge(m.used_pct,70,85);
 $('mems').textContent=m.total?Math.round(m.used/1048576)+' / '+Math.round(m.total/1048576)+' MB':'';
 const t=(s.restconf.temperature||[]);const top=t.slice().sort((a,b)=>b.reading-a.reading)[0];
 $('tmp').textContent=top?top.reading+'°C':'-';$('tmps').textContent=top?top.name+' · '+top.state:'';
 $('feeds').innerHTML=Object.entries(s.feeds).map(([k,v])=>'<div class=row><span class="chip '+(v.status=='ok'?'ok':'warn')+'">'+esc(k)+'</span><span class=mut>'+esc(v.status)+(v.gaps?' · '+v.gaps+' gaps':'')+'</span></div>').join('');
 const ifs=s.restconf.interfaces||{};const fq=$('ifq').value.toLowerCase(),dn=$('ifdown').checked;
 const rows=Object.entries(ifs).filter(([n,v])=>n.toLowerCase().includes(fq)&&(!dn||!v.oper.includes('ready'))).sort();
 $('ifn').textContent='('+Object.values(ifs).filter(v=>v.oper.includes('ready')).length+'/'+Object.keys(ifs).length+' up)';
 $('ifs').innerHTML=rows.map(([n,v])=>'<tr><td class=mono>'+esc(n)+'</td><td class="'+(v.oper.includes('ready')?'ok':v.admin.includes('down')?'mut':'bad')+'">'+(v.oper.includes('ready')?'up':v.admin.includes('down')?'admin down':'down')+'</td></tr>').join('');
 $('chs').innerHTML=(s.changes||[]).slice().reverse().map(c=>{const b=[];
  if(s.role=='approver'){if(c.state=='proposed')b.push(['approve','Approve']);if(c.state=='approved')b.push(['apply','Apply']);if(c.state=='verified')b.push(['rollback','Roll back'])}
  return '<tr><td class=mono>'+esc(c.id)+'</td><td><span class=tag>'+esc(c.state)+'</span> '+esc(c.operation)+' '+esc(c.target)+'<div class="mut mono">'+esc((c.diff||'').slice(0,160))+'</div>'+(c.evidence?'<div class=mut>'+esc(JSON.stringify(c.evidence))+'</div>':'')+'</td><td>'+b.map(x=>'<button data-a='+x[0]+' data-id='+esc(c.id)+'>'+x[1]+'</button>').join(' ')+'</td></tr>'}).join('')||'<tr><td class=mut>No changes yet.</td></tr>';
 $('prop').disabled=s.role!='approver';$('pmsg').textContent=s.role=='approver'?'':'Read-only: your switch privilege does not allow changes.';
 renderMembers();renderModel();
 renderTests();renderProtocols();renderSecurity();$('clock').textContent=new Date().toLocaleTimeString()}
const MANUAL={};const sleep=ms=>new Promise(r=>setTimeout(r,ms));
/* busy(btn,true,label) shows a spinner and the elapsed seconds on the button until busy(btn,false); aria-busy for assistive tech */
/* ONE on-demand run at a time: while any .ondemand button is busy the others are disabled (the server enforces it too: 409 busy_other) */
function lockOthers(on,except){document.querySelectorAll('button.ondemand').forEach(b=>{if(b===except)return;if(on){b.dataset.wasdis=b.disabled?'1':'';b.disabled=true;b.title='Another check is running; one at a time protects the box from running out of memory'}else{b.disabled=b.dataset.wasdis=='1';b.title='';delete b.dataset.wasdis}})}
function busy(btn,on,label){if(!btn)return;if(btn.classList.contains('ondemand'))lockOthers(on,btn);if(on){if(btn._t)return;btn.dataset.l=btn.textContent;btn.disabled=true;btn.classList.add('busy');btn.setAttribute('aria-busy','true');const t0=Date.now();const paint=()=>{btn.textContent=(label||'Running')+'\u2026 '+Math.round((Date.now()-t0)/1000)+'s'};paint();btn._t=setInterval(paint,1000)}
 else{clearInterval(btn._t);btn._t=null;btn.disabled=false;btn.classList.remove('busy');btn.removeAttribute('aria-busy');btn.textContent=btn.dataset.l||btn.textContent}}
/* A member check: ask once; for a user-pressed button keep asking (the same job, no force) until the member answers or 4 minutes pass,
   show progress in the card, then refresh the whole page state so every card and 'last run' stamp is current. */
async function memberCall(name,action,body,force,msgId,btnId){const url='/edge/api/member/'+name+'/'+action,btn=btnId?$(btnId):null,msg=msgId?$(msgId):null;
 const post=f=>J(url,{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(Object.assign({},body,{force:!!f}))});
 if(force)busy(btn,true,'Checking');
 try{let d=await post(force);const t0=Date.now();
  if(d&&d.code=='busy_other'){if(msg)msg.textContent=d.message;return d}
  while(force&&d&&d.pending&&Date.now()-t0<240000){if(msg)msg.textContent=(d.message||'Working')+' \u00b7 waiting for the member';await sleep(3000);d=await post(false)}
  if(force){MANUAL[name]=Date.now()/1000;if(d&&d.pending&&msg)msg.textContent='Still working after 4 minutes; it will appear here when the member finishes.'}
  return d}
 finally{if(force){busy(btn,false);try{await state()}catch(e){}}}}
async function psirt(force){const d=await memberCall('psirt','check',{},force,'psm',force?'psirtrun':null);if(!d||!d.member)return;
 const st=d.status||'unknown';window._psirtOk=(st=='healthy'||st=='attention');$('psv').textContent=st=='healthy'?'\u2705 Healthy':st=='attention'?'\u26a0\ufe0f Attention':'? Unknown';$('psv').className='big '+(st=='healthy'?'ok':st=='attention'?'warn':'mut');$('psv').style.border='0';
 $('psm').textContent=(d.verdict||d.message||'')+' \u00b7 source: PSIRT member via the Border'+(d.checked_at?' \u00b7 checked '+new Date(d.checked_at*1000).toLocaleTimeString()+(d.cached?' (cached)':''):'');
 $('psl').innerHTML=(d.advisories&&d.advisories.length?'':(d.text?'<div class="mut mono" style="white-space:pre-wrap">'+esc(String(d.text).slice(0,1200))+'</div>':''))+(d.advisories||[]).slice(0,12).map(a=>'<div class=mut mono>'+esc(a.severity||'?')+' '+(a.cvss||'')+' \u00b7 '+esc(a.id||'')+' \u00b7 fixed in '+esc((a.first_fixed||[]).slice(0,3).join(', ')||'n/a')+'<br>'+esc((a.title||'').slice(0,80))+'</div>').join('')}
$('psirtrun').onclick=()=>psirt(true);
async function cve(force){const d=await memberCall('cve','check',{},force,'cvem',force?'cverun':null);if(!d||!d.member)return;
 const st=d.status||'unknown';$('cvev').textContent=st=='healthy'?'\u2705 Healthy':st=='attention'?'\u26a0\ufe0f Attention':'? Unknown';$('cvev').className='big '+(st=='healthy'?'ok':st=='attention'?'bad':'warn');$('cvev').style.border='0';
 $('cvem').textContent=(window._psirtOk?'Cisco PSIRT is authoritative for IOS XE advisories; this NVD/CISA view is supplementary. ':'')+(d.verdict||d.message||'')+(d.checked_at?' \u00b7 checked '+new Date(d.checked_at*1000).toLocaleTimeString()+(d.cached?' (cached)':''):'');
 $('cvel').innerHTML=(d.text&&!(d.cves||[]).length?'<div class="mut mono" style="white-space:pre-wrap">'+esc(String(d.text).slice(0,1200))+'</div>':'')+(d.known_exploited||[]).filter(x=>x.affects_this_release).map(x=>'<div class=bad>'+esc(x.id)+' \u00b7 '+esc(x.name)+'</div>').join('')+(d.cves||[]).map(c=>'<div class=mut mono>'+esc(c.id)+' \u00b7 '+esc(c.severity||'')+' '+(c.score||'')+' \u00b7 '+esc(c.summary.slice(0,90))+'</div>').join('')+((d.notes||[]).map(n=>'<div class=mut>'+esc(n)+'</div>').join(''))}
$('cverun').onclick=()=>cve(true);$('nbrun').onclick=()=>netbox(true);
$('secrun').onclick=async()=>{const b=$('secrun');busy(b,true,'Checking');try{const d=await J('/edge/api/security/run',{method:'POST',headers:{'content-type':'application/json'},body:'{}'});if(d&&d.ok===false&&d.code!='already_running')$('sect').textContent=d.message||'could not run';MANUAL.security=Date.now()/1000;await state()}finally{busy(b,false)}};
async function netbox(force){await nbSync(force);const d=await memberCall('netbox','drift',{name:ST.hostname||'cat9300'},force,'nbm',force?'nbrun':null);if(!d||!d.member)return;
 const b=$('nbbadge');let st,txt='';
 if(d.pending){st=['warn','working'];txt=d.message||''}
 else if(!d.ok){st=['warn','unavailable'];txt=d.message||''}
 else if(d.source&&d.source.indexOf('member')==0){st=d.status=='healthy'?['ok','in sync']:d.status=='attention'?['bad','out of sync']:['warn','unknown'];txt=(d.verdict||d.message||'')}
 else if(!d.interfaces_intended){st=['warn','not in NetBox'];txt='This switch has no interfaces in NetBox yet, so there is nothing to compare. Add it in NetBox and this card turns green when it matches.'}
 else if(d.in_sync){st=['ok','in sync'];txt=d.interfaces_intended+' interfaces in NetBox match the switch.'}
 else{st=['bad','out of sync'];txt=d.interfaces_intended+' in NetBox, '+d.interfaces_live+' on the switch.'}
 b.textContent=st[1];b.className='chip '+st[0];$('nbm').textContent=txt;
 $('nbl').innerHTML=(d.text?'<div class="mut mono" style="white-space:pre-wrap">'+esc(String(d.text).slice(0,1200))+'</div>':'')+[['missing on switch',d.missing_on_switch],['not in NetBox',d.not_in_netbox],['state mismatch',d.state_mismatch]].filter(x=>x[1]&&x[1].length).map(x=>'<div class=mut>'+x[0]+':</div>'+x[1].slice(0,8).map(i=>'<div class=mono>'+esc(i)+'</div>').join('')).join('')}
/* ---- NetBox sync (switch wins): select drift -> dry run -> typed confirmation -> apply -> per-item result -> refresh ---- */
const NB={view:null,sel:{},prop:null,res:null};
const nbH={'x-edge-action':'netbox'};
const nbPost=(a,b)=>J('/edge/api/netbox/'+a,{method:'POST',headers:Object.assign({'content-type':'application/json'},nbH),body:JSON.stringify(b||{})});
async function nbGet(){const d=await J('/edge/api/netbox',{headers:nbH});NB.view=d;nbRender()}
async function nbSync(force){if(force){await memberCall('netbox','snapshot',{name:ST.hostname||'cat9300'},true,'nbm','nbrun')}await nbGet()}
const nbVal=v=>v==null?'(none)':typeof v=='object'?JSON.stringify(v):String(v);
function nbRender(){const v=NB.view||{};if(!v.items)return;const ro=ST.role!='approver';
 $('nbro').textContent=ro?'Read-only: your switch privilege does not allow NetBox changes.':'';
 if(v.error&&!v.have_snapshot){$('nbitems').innerHTML='<div class=mut>'+esc(v.error)+'</div>';return}
 if(!v.have_snapshot){$('nbitems').innerHTML='<div class=mut>Press Check now to compare this switch with NetBox.</div>';return}
 if(!v.items.length){$('nbitems').innerHTML='<div class="banner ok">No drift: NetBox matches the switch'+(v.checked_at?' (checked '+new Date(v.checked_at*1000).toLocaleTimeString()+')':'')+'.</div>';$('nbcount').textContent='';return}
 $('nbcount').textContent=v.items.length+' drift item(s)';
 $('nbitems').innerHTML=v.items.map(i=>{const s=NB.sel[i.id]||{};const pu=i.push,pl=i.pull;
  const dirs='<select data-nbdir='+i.id+' aria-label="Direction for '+esc(i.object)+'"'+(ro?' disabled':'')+'><option value=push'+(s.dir!='pull'?' selected':'')+(pu.available?'':' disabled')+'>Push switch state to NetBox'+(pu.available?' (recommended)':' (unavailable)')+'</option><option value=pull'+(s.dir=='pull'?' selected':'')+(pl.kind=='engine'?'':' disabled')+'>Pull NetBox intent to the switch'+(pl.kind=='engine'?'':' (manual)')+'</option></select>';
  const c2=pu.second_confirm?'<label class=mut><input type=checkbox data-nbc2='+i.id+(s.c2?' checked':'')+(ro?' disabled':'')+'> second confirmation: mark offline (never deleted)</label>':'';
  const man=pl.kind!='engine'&&pl.cli&&pl.cli.length?'<div class="mut mono" title="read-only text, never executed">'+esc(pl.reason||'')+'<br>'+pl.cli.map(esc).join('<br>')+'</div>':'';
  return '<div class=find'+(s.on?'':'')+'><label><input type=checkbox data-nbsel='+i.id+(s.on?' checked':'')+((ro||(!pu.available&&pl.kind!='engine'))?' disabled':'')+'> <b>'+esc(i.title)+'</b> <span class=mono>'+esc(i.object)+'</span></label>'
   +'<div class=mut>switch: <span class=mono>'+esc(nbVal(i.switch))+'</span> &middot; NetBox: <span class=mono>'+esc(nbVal(i.netbox))+'</span></div>'
   +'<div class=row>'+dirs+c2+'</div>'+(pu.available?'':'<div class=mut>push: '+esc(pu.reason||'')+'</div>')+man+'</div>'}).join('')}
$('nbitems').onchange=e=>{const t=e.target,id=t.dataset.nbsel||t.dataset.nbdir||t.dataset.nbc2;if(!id)return;const s=NB.sel[id]=NB.sel[id]||{dir:'push'};
 if(t.dataset.nbsel)s.on=t.checked;if(t.dataset.nbdir)s.dir=t.value;if(t.dataset.nbc2)s.c2=t.checked;nbRender()};
$('nbsel').onclick=()=>{const v=NB.view||{};(v.items||[]).forEach(i=>{if(i.push.available)NB.sel[i.id]={on:true,dir:'push',c2:false}});nbRender()};
function nbPropHtml(p){const pv=(p.preview||[]).map(x=>'<tr><td><span class=tag>'+esc(x.direction)+'</span></td><td class=mono>'+esc(x.side)+' '+esc(x.verb)+' '+esc(x.object_type)+(x.id!=null?' #'+esc(x.id):'')+'</td><td class=mono>'+esc(x.object)+' '+esc(x.field)+'</td><td class=mono>'+esc(nbVal(x.before))+' &rarr; '+esc(nbVal(x.after))+'</td></tr>').join('');
 const sk=(p.skipped||[]).map(x=>'<div class=mut>skipped '+esc(x.object)+': '+esc(x.reason)+'</div>').join('');
 const rs=(p.results||[]).map(r=>'<div class="'+(r.status=='ok'?'ok':r.status=='failed'?'bad':'mut')+'">'+esc(r.status)+' &middot; '+esc(r.object)+' ('+esc(r.direction)+'): '+esc(r.detail)+(r.change_id?' ['+esc(r.change_id)+']':'')+'</div>').join('');
 let act='';if(p.state=='proposed'||p.state=='approved'){act='<div class=row><label class=mut for=nbconf>Type the number of items ('+esc(p.confirm_expected)+') to confirm</label><input id=nbconf size=6 autocomplete=off><button class=p id=nbapply>Approve and apply '+esc(p.confirm_expected)+' item(s)</button></div>'}
 if(p.state=='applied'&&p.rollback_available)act='<div class=row><button id=nbrb>Roll back this sync</button></div>';
 return '<div class=banner><b>Dry run</b> '+esc(p.id)+' &middot; <span class=tag>'+esc(p.state)+'</span> &middot; plan '+esc((p.plan_hash||'').slice(0,12))+'<table><tbody>'+pv+'</tbody></table>'+sk+'</div>'+act+(rs?'<div class=banner>'+rs+'</div>':'')}
function nbShow(p){NB.prop=p;$('nbprop').innerHTML=nbPropHtml(p);const a=$('nbapply');if(a)a.onclick=nbApply;const r=$('nbrb');if(r)r.onclick=nbRollback}
$('nbprev').onclick=async()=>{const items=Object.entries(NB.sel).filter(x=>x[1].on).map(x=>({id:x[0],direction:x[1].dir||'push',confirm2:!!x[1].c2}));
 if(!items.length){$('nbpmsg').textContent='Select at least one drift item.';return}
 const b=$('nbprev');busy(b,true,'Planning');try{const r=await nbPost('propose',{items});$('nbpmsg').textContent=r.ok?'Dry run ready: nothing has been changed yet.':(r.message||'refused');if(r.ok)nbShow(r.proposal)}finally{busy(b,false)}};
async function nbApply(){const p=NB.prop,b=$('nbapply'),c=$('nbconf').value;if(!p)return;busy(b,true,'Applying');
 try{let r=await nbPost('approve',{id:p.id});if(!r.ok){$('nbpmsg').textContent=r.message||'refused';return}
  r=await nbPost('apply',{id:p.id,confirm:c});if(!r.ok){$('nbpmsg').textContent=r.message||'refused';return}
  nbShow(r.proposal);$('nbpmsg').textContent='Done. Refreshing the drift from NetBox\u2026';NB.sel={};
  await memberCall('netbox','snapshot',{name:ST.hostname||'cat9300'},true,'nbpmsg',null);await nbGet();$('nbpmsg').textContent='Applied; drift refreshed.'}
 finally{busy(b,false)}}
async function nbRollback(){const p=NB.prop,b=$('nbrb');if(!p||!confirm('Roll back this NetBox sync using the recorded old values?'))return;busy(b,true,'Rolling back');
 try{const r=await nbPost('rollback',{id:p.id,confirm:'rollback'});$('nbpmsg').textContent=r.ok?'Rolled back.':(r.message||'refused');if(r.ok){nbShow(r.proposal);await memberCall('netbox','snapshot',{name:ST.hostname||'cat9300'},true,'nbpmsg',null);await nbGet()}}
 finally{busy(b,false)}}
async function runTests(ids){$('testm').textContent='Running\u2026';busy($('testrun'),true,'Running');
 try{const d=await J('/edge/api/tests',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({tests:ids})});
 if(!d.results||d.ok===false){$('testm').textContent=d.message||'No result';return}
 const at=d.ran_at||Date.now()/1000;(ST.tests||[]).forEach(t=>{const v=d.results[t.id];if(v)t.last={status:v.status,detail:v.detail,at:at}});renderTests(true);
 $('testm').textContent='Engine: '+d.engine+' \u00b7 '+new Date(at*1000).toLocaleTimeString()+(d.note?' \u00b7 '+d.note:'')}
 finally{busy($('testrun'),false);MANUAL.pyats=Date.now()/1000;try{await state()}catch(e){}}}
function ago(t){const s=Math.max(0,Math.round(Date.now()/1000-t));return s<90?s+'s ago':s<5400?Math.round(s/60)+' min ago':Math.round(s/3600)+' h ago'}
function renderTests(force){const T=ST.tests||[],sel=$('testsel');
 if(sel.dataset.n!=T.length){const keep=sel.value;sel.dataset.n=T.length;sel.innerHTML='<option value="">All tests ('+T.length+')</option>'+T.map(t=>'<option value="'+esc(t.id)+'">'+esc(t.title)+'</option>').join('');sel.value=keep||''}
 $('tests').innerHTML='<table><tbody>'+T.map(t=>{const l=t.last,c=!l?'':l.status=='pass'?'ok':l.status=='warn'?'warn':l.status=='unknown'?'mut':'bad';
  return '<tr><td>'+esc(t.title)+'</td><td>'+(l?'<span class="chip '+c+'">'+esc(l.status)+'</span>':'<span class="chip mut">not run yet</span>')+'</td><td class=mut>'+(l?esc(l.detail||'')+' \u00b7 '+ago(l.at):'')+'</td></tr>'}).join('')+'</tbody></table>'}
$('testrun').onclick=()=>{const v=$('testsel').value;runTests(v?[v]:null)};
function renderMembers(){const sc=(CAPS.schedules||{});
 $('mem2').innerHTML='<table><tbody>'+(CAPS.members||[]).map(m=>{const x=sc[m.name]||{};const ok=m.state=='ready'||m.state=='running';const bad=m.state=='failed';
  return '<tr><td><b>'+esc(m.name)+'</b></td><td>'+(m.mode?'<span class=tag>'+esc(m.mode)+'</span>':'')+'</td><td><span class="chip '+(bad?'bad':ok?'ok':'warn')+'">'+esc(m.state)+'</span></td><td class=mut>'+esc(m.last_result||x.summary||'')+(x.last_run_at?' \u00b7 '+ago(x.last_run_at)+' ago':'')+'</td><td class="mut mono">'+(m.rss_mb!=null?esc(m.rss_mb)+' MB':'')+'</td></tr>'}).join('')+'</tbody></table>'}
function renderSecurity(){const x=ST.security||{};const c=x.chip||'amber';const e=$('secchip');
 e.textContent=({green:'green \u00b7 all pass',amber:'amber',red:'red'}[c]||c)+(x.counts?' \u00b7 '+['fail','warn','unknown'].filter(k=>x.counts[k]).map(k=>x.counts[k]+' '+k).join(', '):'');
 e.className='chip '+(c=='green'?'ok':c=='red'?'bad':'warn');
 $('sect').textContent=x.last_run?'last run '+new Date(x.last_run*1000).toLocaleTimeString():(x.note||'not run yet');
 $('secl').innerHTML=(x.checks||[]).map(k=>'<div class=row><span class="chip '+(k.status=='pass'?'ok':k.status=='fail'?'bad':'warn')+'">'+esc(k.status)+'</span><b>'+esc(k.title)+'</b><div class=mut style="flex-basis:100%">'+esc(k.evidence)+'</div></div>').join('')}
const PN={bgp:'BGP',ospf:'OSPF',isis:'IS-IS',eigrp:'EIGRP',evpn:'EVPN-VXLAN'};
const VC={healthy:'ok',warning:'warn',critical:'bad',unknown:'mut'};
function dur(s){s=Math.round(s);return s<90?s+'s':s<5400?Math.round(s/60)+' min':s<172800?Math.round(s/3600)+' h':Math.round(s/86400)+' d'}
function rcounts(v){const t=[];const r=v.routes;if(r&&r.count!=null)t.push(r.count+' routes');if(v.fib&&v.fib.checked)t.push(v.fib.missing_count+' in RIB not FIB');
 if(v.advertised_to_netclaw_count!=null)t.push(v.advertised_to_netclaw_count+' advertised to NetClaw');if(v.mac_count!=null)t.push(v.mac_count+' MACs');if(v.mac_ip_count!=null)t.push(v.mac_ip_count+' MAC/IP');
 return t.length?'<div class=mut>'+t.join(' \u00b7 ')+'</div>':''}
function rview(v){if(!v)return '<div class=mut>No data.</div>';if(v.applicable===false)return '<div class=mut>'+esc(v.reason||'Not applicable')+'</div>';
 if(!v.available)return '<div class=bad>Unavailable: '+esc(v.reason||'')+'</div>';
 return (v.neighbours.length?'<table><tbody>'+v.neighbours.map(n=>'<tr><td class=mono>'+esc(n.id)+'</td><td class="'+(n.up?'ok':'bad')+'">'+esc(n.state)+'</td><td class=mut>'+(n.uptime_s!=null?'up '+dur(n.uptime_s)+' \u00b7 ':'')+(n.state_since?'since '+new Date(n.state_since*1000).toLocaleTimeString():'')+'</td></tr>').join('')+'</tbody></table>':'<div class=mut>No neighbours.</div>')+rcounts(v)}
function rfinds(fs){return (fs||[]).length?(fs||[]).map(f=>'<div class="find '+esc(f.severity)+'" title="'+esc(f.detail)+'"><span class="chip '+VC[f.severity]+'">'+esc(f.severity)+'</span> <span class=tag>'+esc(f.view)+'</span> '+esc(f.summary)+(f.detail?'<div class=mut>'+esc(f.detail)+'</div>':'')+'</div>').join(''):'<div class=mut>Nothing disagrees; nothing is bad.</div>'}
function renderProtocols(){const R=ST.routing||{};const p=ST.protocols||{};
 const keys=Object.keys(PN).filter(k=>capOn('protocols.'+k));
 const h=keys.map(k=>{const r=R[k];
  if(r)return '<div class="card c12" data-cap="protocols.'+k+'"><h2>'+PN[k]+' <span class="chip '+VC[r.verdict]+'">'+esc(r.verdict)+'</span></h2><div class="banner '+VC[r.verdict]+'">'+esc(r.reason)+'</div>'+
   '<div class=cols><div class=col><h3>NEIGHBOUR VIEW \u00b7 what NetClaw learns as a neighbour</h3>'+rview(r.neighbour_view)+'</div><div class=col><h3>INTERNAL VIEW \u00b7 the switch\'s own tables</h3>'+rview(r.internal_view)+'</div></div>'+
   '<h3 class=mut style="font-size:.8rem;margin:.6rem 0 .2rem">WHAT DISAGREES OR IS BAD</h3>'+rfinds(r.findings)+'</div>';
  const v=p[k];if(!v)return '';const bad=v.total-v.up;
  return '<div class="card c4" data-cap="protocols.'+k+'"><h2>'+PN[k]+' <span class="chip '+(v.total&&!bad?'ok':v.total?'bad':'warn')+'">'+v.up+'/'+v.total+' neighbours up</span></h2>'+
  (v.neighbors.length?'<table><tbody>'+v.neighbors.map(n=>'<tr><td class=mono>'+esc(n.id)+'</td><td class="'+(n.up?'ok':'bad')+'">'+esc(n.state)+'</td><td class=mut>'+esc(n.detail||'')+'</td></tr>').join('')+'</tbody></table>':'<div class=mut>Configured, no neighbours yet.</div>')+'</div>'}).join('');
 if($('protos').dataset.h!==h){$('protos').dataset.h=h;$('protos').innerHTML=h}
 const ks=Object.keys(PN).filter(k=>R[k]&&capOn('protocols.'+k));
 $('rhl').innerHTML=ks.map(k=>'<div class=row><span class="chip '+VC[R[k].verdict]+'" style="min-width:5.5rem;text-align:center">'+PN[k]+'</span><b class="'+VC[R[k].verdict]+'">'+esc(R[k].verdict)+'</b><span class=mut>'+esc(R[k].reason)+'</span></div>').join('');
 const t=ks.map(k=>R[k].checked_at).filter(Boolean);$('rht').textContent=t.length?'checked '+new Date(Math.max(...t)*1000).toLocaleTimeString():''}
async function events(){const d=await J('/edge/api/events?n=80&sev='+$('sev').value+($('q').value?'&q='+encodeURIComponent($('q').value):''));if(!d.events)return;
 $('evn').textContent='('+d.stats.stored+' stored, 24h)';
 $('evs').innerHTML=d.events.slice().reverse().map(e=>'<tr><td class=mut mono>'+new Date(e.received_at*1000).toLocaleTimeString()+'</td><td class=sev-'+esc(e.severity_name)+'>'+esc(e.severity_name)+'</td><td class=mut>'+esc(e.source_feed)+'</td><td class=mono>'+esc(e.message.slice(0,170))+'</td></tr>').join('')}
const xml=(op,t,n,d)=>'<config xmlns="urn:ietf:params:xml:ns:netconf:base:1.0"><native xmlns="http://cisco.com/ns/yang/Cisco-IOS-XE-native"><interface><'+t+(op=='delete'?' xmlns:nc="urn:ietf:params:xml:ns:netconf:base:1.0" nc:operation="delete"':'')+'><name>'+n+'</name>'+(op=='delete'?'':'<description>'+d.replace(/&/g,'&amp;').replace(/</g,'&lt;')+'</description>')+'</'+t+'></interface></native></config>';
$('prop').onclick=async()=>{const op=$('op').value,t=$('it').value,n=$('inm').value.trim(),d=$('idesc').value||'netclaw-edge';if(!n){$('pmsg').textContent='Enter an interface name.';return}
 const target='interface '+t+n;const body={operation:op,target,diff:op+' '+target+(op=='delete'?'':' description "'+d+'"'),netconf:xml(op,t,n,d),
  expect_present:op=='delete'?[]:[target],expect_absent:op=='delete'?[target]:[]};
 const r=await J('/edge/api/change/propose',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(body)});
 $('pmsg').textContent=r.ok?'Proposed '+r.change.id+(r.change.protected?' (protected: needs elevated approval)':''):(r.message||'refused');state()};
$('chs').onclick=async e=>{const b=e.target.closest('button');if(!b)return;b.disabled=true;
 const r=await J('/edge/api/change/'+b.dataset.a,{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({id:b.dataset.id})});
 $('pmsg').textContent=r.ok?b.dataset.a+' → '+r.change.state:(r.message||'refused');state()};
['q','sev'].forEach(i=>$(i).oninput=events);['ifq','ifdown'].forEach(i=>$(i).oninput=state);

/* ---- Model card ---- */
function renderModel(){const M=CAPS.model;if(!M||!M.border)return;
 const rows=[M.border].concat(M.members||[]);
 $('mrows').innerHTML=rows.map(r=>{const eff=r.in_effect;const lt=r.last_test;
  const live=r.role=='border'?r.state:(r.state+(r.mode?' \u00b7 '+r.mode:''));const okc=['running','ready'].includes(r.state)?'ok':(r.state=='failed'||r.state=='not running')?'bad':'warn';
  return '<tr><td><b>'+esc(r.role=='border'?'Border':'Member '+r.name)+'</b></td><td>'+esc(r.provider_label)+'</td><td class=mono>'+esc(r.model)+'</td>'+
  '<td class=mut>'+esc(r.source)+'</td><td><span class="chip '+okc+'">'+esc(live)+'</span> '+(eff===false?'<span class="chip warn" title="'+esc('Running with '+(r.staged||'unknown')+'; waiting for a restart')+'">pending restart</span>':eff===true?'<span class="chip ok">in effect</span>':'<span class="chip">not staged yet</span>')+'</td>'+
  '<td class=mut>'+(lt?esc((lt.ok?'test passed ':'test failed ')+ago(lt.at)+' ago'):'no test recorded')+(r.last_run_at?'<br>member ran '+esc(ago(r.last_run_at))+' ago':'')+'</td></tr>'}).join('');
 $('mnote').textContent='Shared member default: '+M.shared_default.model+' ('+M.shared_default.source+'). The last known call is the last connection test and, for members, their last run; this page does not see every model call.';
 const e=M.egress||{};$('tunm').textContent='model path '+(e.tunnel||ST.egress||'off');
 $('mallow').textContent='Allowed on this Edge: '+((e.allow||[]).join(', ')||'none')+'. '+(e.workstation||'');
 const isA=ST.role=='approver';$('mcfgd').hidden=!isA;$('mro').hidden=isA}
function MH(u,b){return fetch(u,{method:b?'POST':'GET',headers:{'content-type':'application/json','x-edge-action':'model'},body:b?JSON.stringify(b):undefined}).then(r=>{if(r.status==401){location='/';return {}}return r.json()})}
let MC=null;
function provOpts(sel){return MC.facts.providers.map(p=>'<option value="'+p.id+'"'+(p.id==sel?' selected':'')+(p.allowed?'':' disabled')+'>'+esc(p.label)+(p.allowed?'':' (blocked by egress policy)')+'</option>').join('')}
function splitM(m){const i=(m||'').indexOf('/');return i<0?['anthropic',m||'']:[m.slice(0,i),m.slice(i+1)]}
function mline(id,label,cur,optional){const [p,i]=splitM(cur);return '<div class=row><label for=mp_'+id+' style="min-width:11rem">'+esc(label)+'</label><select id=mp_'+id+' aria-label="'+esc(label)+' provider">'+(optional?'<option value="">(use shared default)</option>':'')+provOpts(optional?'':p)+'</select>'+
 '<input id=mi_'+id+' list=msug_'+id+' size=34 maxlength=100 autocomplete=off spellcheck=false aria-label="'+esc(label)+' model id" value="'+esc(optional?'':i)+'" placeholder="model id"><datalist id=msug_'+id+'></datalist></div>'}
function fillSug(id){const p=$('mp_'+id).value;$('msug_'+id).innerHTML=((MC.suggestions||{})[p]||[]).map(x=>'<option value="'+esc(x)+'">').join('')}
async function loadModelCfg(){const d=await MH('/edge/api/model');if(!d.ok){$('mmsg').textContent=d.message||'refused';return}MC=d;
 const F=d.facts;const blocked=F.providers.filter(p=>!p.allowed);
 $('mmode').innerHTML='Mode: <b>'+esc(d.mode)+'</b>'+(d.mode=='production'?(d.cr_hook_configured?' \u00b7 applying also needs the change-request system to approve this exact change':' \u00b7 <span class=bad>no change-request hook configured: changes are refused</span>'):'')+
  (d.restart_supported?'':'<div class=warn>The supervisor installed on this box does not read the saved model yet: a change is saved but needs the owner to deliver the update and restart: <span class=mono>'+esc(d.owner_command)+'</span></div>')+
  (blocked.length?'<div class=warn>'+blocked.map(p=>esc(p.label)+' ('+esc(p.host)+')').join(', ')+' cannot be chosen: it is not on the egress allow-list. The OWNER must allow it on the workstation (edge_egress_proxy.py --allow-host) and in NETCLAW_EDGE_EGRESS_ALLOW. This page never widens egress.</div>':'');
 const ids=['border','default'].concat(F.members.map(m=>'m_'+m.name));
 $('mform').innerHTML=mline('border','Border model',F.border.model)+mline('default','Shared member default',F.shared_default.model)+
  F.members.map(m=>mline('m_'+m.name,'Member '+m.name+' override',(F.overrides.members||{})[m.name]||'',true)).join('')+
  '<h3 class=mut style="font-size:.8rem;margin:.6rem 0 .2rem">API KEYS (write-only: never shown, never logged)</h3>'+
  F.providers.map(p=>{const k=p.key||{};return '<div class=row><label for=mk_'+p.id+' style="min-width:11rem">'+esc(p.label)+' key</label><input id=mk_'+p.id+' type=password autocomplete=off spellcheck=false size=34 maxlength=256 placeholder="leave empty to keep the current key"> <span class=mut>'+(k.set?'set'+(k.last4?' ('+esc(k.last4)+')':'')+' \u00b7 '+esc(k.where):'not set')+'</span></div>'}).join('');
 ids.forEach(i=>{fillSug(i);$('mp_'+i).onchange=()=>fillSug(i)});renderProps()}
function mval(id,optional){const p=$('mp_'+id).value,i=$('mi_'+id).value.trim();return (!p&&optional)||(!i&&optional)?'':(i?p+'/'+i:'')}
function mbody(){const F=MC.facts,b={members:{}};const bo=mval('border'),df=mval('default');
 if(bo&&bo!=F.border.model)b.border=bo;if(df&&df!=F.shared_default.model)b.member_default=df;
 F.members.forEach(m=>{const v=mval('m_'+m.name,true),cur=(F.overrides.members||{})[m.name]||'';if(v!=cur)b.members[m.name]=v});
 b.api_keys={};F.providers.forEach(p=>{const v=$('mk_'+p.id).value;if(v)b.api_keys[p.id]=v});return b}
$('mprop').onclick=async()=>{if(!MC)return;$('mmsg').textContent='Proposing\u2026';const d=await MH('/edge/api/model/propose',mbody());
 $('mmsg').textContent=d.ok?'Proposed '+d.change.id+'. Review the impact below.':(d.message||'refused');if(d.ok)await loadModelCfg()};
$('mtest').onclick=async()=>{if(!MC)return;const b=mbody(),F=MC.facts;const ms=[...new Set([b.border||F.border.model,b.member_default||F.shared_default.model].concat(Object.values(b.members).filter(Boolean)))];
 $('mmsg').textContent='Testing '+ms[0]+' through the tunnel\u2026 (one tiny call each)';const out=[];
 for(const m of ms.slice(0,3)){const pv=m.split('/')[0];const d=await MH('/edge/api/model/test',{model:m,api_key:(b.api_keys||{})[pv]||undefined});out.push(d.ok?m+': '+(d.test.ok?'PASS':'FAIL')+' \u2014 '+d.test.detail:m+': '+(d.message||'refused'))}
 $('mmsg').textContent=out.join(' | ');state()};
function renderProps(){const ps=(MC.proposals||[]).slice().reverse();
 $('mprops').innerHTML=ps.map(p=>{const im=p.impact||{};const live=p.state=='proposed'||p.state=='approved';
  return '<div class=banner style="border-left-color:var(--'+(live?'warn':'line')+')"><div><span class=tag>'+esc(p.state)+'</span> <span class=mono>'+esc(p.id)+'</span> by '+esc(p.operator)+(p.approver?', approved by '+esc(p.approver):'')+'</div>'+
  '<pre class=mono style="margin:.3rem 0;white-space:pre-wrap">'+esc(p.diff)+'</pre>'+
  (live?'<div class=mut>'+esc(im.what)+'</div><div><b>Restarts:</b> '+(im.processes||[]).map(esc).join('; ')+'</div><div><b>Downtime:</b> '+esc(im.downtime)+'</div><div><b>Rollback:</b> '+esc(im.rollback)+'</div><div class=mut>'+esc(im.restart)+'</div>'+((im.warnings||[]).map(w=>'<div class=warn>'+esc(w)+'</div>').join(''))+
   (p.state=='proposed'?'<div class=row><button data-ma=approve data-id="'+esc(p.id)+'" class=p>Approve (destructive)</button></div>':'')+
   (p.state=='approved'?'<div class=row><label for=mc_'+esc(p.id)+'>Type exactly <b class=mono>'+esc(p.confirm_expected)+'</b> to apply</label><input id=mc_'+esc(p.id)+' size=40 maxlength=300 autocomplete=off spellcheck=false><button data-ma=apply data-id="'+esc(p.id)+'" class=p>Apply</button></div>':''):'')+
  (p.restart?'<div class="'+(p.restart.restarted?'ok':'warn')+'">'+esc(p.restart.detail)+(p.restart.owner_command?' Owner command: <span class=mono>'+esc(p.restart.owner_command)+'</span>':'')+'</div>':'')+'</div>'}).join('');
 const rb=MC.rollback;$('mrb').innerHTML=rb?'<div class=row><button data-ma=rollback data-id="'+esc(rb.change_id)+'">Roll back the last change ('+esc(rb.change_id)+')</button><span class=mut>restores the previous settings and restarts again</span></div>':''}
function mclick(e){const b=e.target.closest('button[data-ma]');if(!b)return;const a=b.dataset.ma,id=b.dataset.id;b.disabled=true;
 const body={id};if(a=='approve')body.elevated=true;if(a=='apply'){const c=$('mc_'+id);body.confirm=c?c.value:''}
 MH('/edge/api/model/'+a,body).then(async d=>{$('mmsg').textContent=d.ok?a+' \u2192 '+((d.change||{}).state||'done'):(d.message||'refused');await loadModelCfg();state()})}
$('mprops').onclick=mclick;$('mrb').onclick=mclick;
CAP_LOADERS.model=()=>{if(ST.role=='approver')loadModelCfg()};
CAP_LOADERS.psirt=psirt;CAP_LOADERS.cve=cve;CAP_LOADERS.netbox=netbox;
setInterval(()=>{if(capOn('netbox'))netbox()},30000);setInterval(()=>{if(capOn('psirt'))psirt()},3600000);setInterval(()=>{if(capOn('cve'))cve()},3600000);
function hintScrolls(){document.querySelectorAll('.scroll').forEach(e=>{let h=e.nextElementSibling;if(!h||!h.classList||!h.classList.contains('morehint')){h=document.createElement('div');h.className='morehint';h.hidden=true;e.after(h);h.onclick=()=>{e.scrollBy({top:e.clientHeight*.8,behavior:'smooth'})};e.addEventListener('scroll',hintScrolls,{passive:true})}
 const below=e.scrollHeight-e.clientHeight-e.scrollTop,above=e.scrollTop,more=e.scrollHeight>e.clientHeight+4;
 h.hidden=!more;if(more){const n=Math.max(0,Math.round(below/24));h.textContent=(above>8?'\u2191 earlier above \u00b7 ':'')+(below>8?'\u2193 more below'+(n?' (about '+n+' more rows)':'')+' \u00b7 click or scroll':'end of list')}})}
state();events();setInterval(state,5000);setInterval(events,4000);setInterval(hintScrolls,1000);
</script>"""
