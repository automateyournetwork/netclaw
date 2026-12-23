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
a.gohud{background:#1f6feb;color:#fff;text-decoration:none;font-weight:600;padding:.45rem 1rem;border-radius:8px;font-size:.95rem;box-shadow:0 0 0 2px #1f6feb55}a.gohud:hover{background:#388bfd}
.chip{padding:.1rem .55rem;border-radius:99px;border:1px solid var(--line);font-size:.8rem}
.ok{color:var(--ok);border-color:var(--ok)}.warn{color:var(--warn);border-color:var(--warn)}.bad{color:var(--bad);border-color:var(--bad)}
main{display:grid;grid-template-columns:repeat(12,1fr);gap:1rem;padding:1rem 1.2rem}
.card{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:.8rem 1rem;min-width:0}
.card h2{font-size:.78rem;text-transform:uppercase;letter-spacing:.06em;color:var(--mut);margin:0 0 .6rem}
.c3{grid-column:span 3}.c4{grid-column:span 4}.c6{grid-column:span 6}.c8{grid-column:span 8}.c12{grid-column:span 12}
@media(max-width:1000px){.c3,.c4,.c6,.c8{grid-column:span 12}}
.big{font-size:2rem;font-weight:600}.bar{height:6px;background:var(--line);border-radius:3px;margin-top:.4rem}
.bar i{display:block;height:100%;border-radius:3px;background:var(--ok)}
table{border-collapse:collapse;width:100%}td,th{padding:.25rem .5rem;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
th{color:var(--mut);font-weight:500}.scroll{max-height:340px;overflow:auto}
.mono{font-family:ui-monospace,Menlo,monospace;font-size:.82rem}.mut{color:var(--mut)}
input,select,textarea,button{font:inherit;background:#0d1117;color:var(--tx);border:1px solid var(--line);border-radius:6px;padding:.35rem .55rem}
button{cursor:pointer;background:#21262d}button.p{background:#1f6feb;border-color:#1f6feb}button:disabled{opacity:.4;cursor:default}
.row{display:flex;gap:.5rem;flex-wrap:wrap;align-items:center;margin:.3rem 0}.tag{font-size:.75rem;padding:0 .4rem;border-radius:4px;background:#21262d}
.sev-emerg,.sev-alert,.sev-crit,.sev-err{color:var(--bad)}.sev-warning{color:var(--warn)}.sev-notice{color:var(--tx)}.sev-info,.sev-debug{color:var(--mut)}
</style>
<header><h1>NetClaw Edge &middot; <span id=host>cat9300</span></h1><span id=who class=chip></span><span id=mode class=chip></span>
<span id=egress class=chip></span><span class=sp></span><a class=gohud href=/hud/>&#9889; Go to the NetClaw HUD</a><span id=clock class=mut></span><a href=/auth/logout>Sign out</a></header>
<main>
<div class="card c3"><h2>CPU (5 min)</h2><div class=big id=cpu>-</div><div class=bar><i id=cpub style="width:0"></i></div><div class=mut id=cpus></div></div>
<div class="card c3"><h2>Memory</h2><div class=big id=mem>-</div><div class=bar><i id=memb style="width:0"></i></div><div class=mut id=mems></div></div>
<div class="card c3"><h2>Temperature</h2><div class=big id=tmp>-</div><div class=mut id=tmps></div></div>
<div class="card c3"><h2>Feeds</h2><div id=feeds></div></div>
<div class="card c4" id=psirtcard><h2>Security &middot; PSIRT advisories <button id=psirtrun style="float:right">Check now</button></h2>
 <div class=big id=psv>Checking&hellip;</div><div class=mut id=psm></div><div id=psl class=scroll style="max-height:150px"></div></div>
<div class="card c4" id=cvecard><h2>Security &middot; CVE check <button id=cverun style="float:right">Check now</button></h2>
 <div class=big id=cvev>Checking&hellip;</div><div class=mut id=cvem></div><div id=cvel class=scroll style="max-height:150px"></div></div>
<div class="card c4" id=nbcard><h2>NetBox <span id=nbbadge class=chip></span></h2><div id=nbm class=mut>Checking&hellip;</div><div id=nbl class=scroll style="max-height:140px"></div></div>
<div class="card c4" id=testcard><h2>pyATS &middot; on-demand tests <button id=runall style="float:right">Run all</button></h2><div id=tests></div><div class=mut id=testm></div></div>
<div class="card c6" id=seccard><h2>Security posture <span id=secchip class=chip>-</span><span class=mut id=sect style="float:right"></span></h2><div id=secl class=scroll style="max-height:260px"></div></div>
<div id=protos style="display:contents"></div>
<div class="card c8"><h2>Events <span class=mut id=evn></span></h2>
 <div class=row><input id=q placeholder="search text" size=24><select id=sev><option value=7>all</option><option value=6>info+</option><option value=5 selected>notice+</option><option value=4>warning+</option><option value=3>error+</option></select></div>
 <div class=scroll><table><tbody id=evs></tbody></table></div></div>
<div class="card c4"><h2>Interfaces <span class=mut id=ifn></span></h2>
 <div class=row><input id=ifq placeholder="filter" size=14><label class=mut><input type=checkbox id=ifdown> down only</label></div>
 <div class=scroll><table><tbody id=ifs></tbody></table></div></div>
<div class="card c6"><h2>Change workflow</h2><div id=cw></div>
 <div class=row><select id=op><option>create</option><option>update</option><option>delete</option></select>
 <select id=it><option>Loopback</option><option>GigabitEthernet</option></select>
 <input id=inm placeholder="name, e.g. 9000 or 1/0/37" size=16><input id=idesc placeholder="description" size=22></div>
 <div class=row><button class=p id=prop>Propose</button><span class=mut id=pmsg></span></div>
 <div class=scroll><table><tbody id=chs></tbody></table></div></div>
<div class="card c6"><h2>Members &amp; links</h2><div id=mem2 class=mut>Loading</div>
 <p class=mut>Model access runs through the operator's reverse tunnel. If it is down, the switch, feeds and changes keep working.</p></div>
</main>
<script>
const $=id=>document.getElementById(id);let ST={};
const esc=s=>String(s==null?'':s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
async function J(u,o){const r=await fetch(u,o);if(r.status==401){location='/';return {}}return r.json()}
function gauge(v,warn,bad){return v==null?'':v>=bad?'var(--bad)':v>=warn?'var(--warn)':'var(--ok)'}
async function state(){const s=await J('/edge/api/state');ST=s;if(!s.user)return;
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
 $('mem2').innerHTML=(s.members||[]).map(x=>'<div class=row><span class="chip '+(x.ok?'ok':'warn')+'">'+esc(x.name)+'</span><span class=mut>'+esc(x.note)+'</span></div>').join('')||'No members enabled.';
 renderTests();renderProtocols();renderSecurity();$('clock').textContent=new Date().toLocaleTimeString()}
async function psirt(force){const d=await J('/edge/api/member/psirt/check',{method:'POST',headers:{'content-type':'application/json'},body:'{}'});if(!d||!d.member)return;
 const st=d.status||'unknown';window._psirtOk=(st=='healthy'||st=='attention');$('psv').textContent=st=='healthy'?'\u2705 Healthy':st=='attention'?'\u26a0\ufe0f Attention':'? Unknown';$('psv').className='big '+(st=='healthy'?'ok':st=='attention'?'warn':'mut');$('psv').style.border='0';
 $('psm').textContent=(d.verdict||d.message||'')+' \u00b7 source: Cisco PSIRT openVuln'+(d.checked_at?' \u00b7 checked '+new Date(d.checked_at*1000).toLocaleTimeString()+(d.cached?' (cached)':''):'');
 $('psl').innerHTML=(d.advisories||[]).slice(0,12).map(a=>'<div class=mut mono>'+esc(a.severity||'?')+' '+(a.cvss||'')+' \u00b7 '+esc(a.id||'')+' \u00b7 fixed in '+esc((a.first_fixed||[]).slice(0,3).join(', ')||'n/a')+'<br>'+esc((a.title||'').slice(0,80))+'</div>').join('')}
$('psirtrun').onclick=()=>psirt();
async function cve(force){const d=await J('/edge/api/member/cve/check',{method:'POST',headers:{'content-type':'application/json'},body:'{}'});if(!d||!d.member)return;
 const st=d.status||'unknown';$('cvev').textContent=st=='healthy'?'\u2705 Healthy':st=='attention'?'\u26a0\ufe0f Attention':'? Unknown';$('cvev').className='big '+(st=='healthy'?'ok':st=='attention'?'bad':'warn');$('cvev').style.border='0';
 $('cvem').textContent=(window._psirtOk?'Cisco PSIRT is authoritative for IOS XE advisories; this NVD/CISA view is supplementary. ':'')+(d.verdict||d.message||'')+(d.checked_at?' \u00b7 checked '+new Date(d.checked_at*1000).toLocaleTimeString()+(d.cached?' (cached)':''):'');
 $('cvel').innerHTML=(d.known_exploited||[]).filter(x=>x.affects_this_release).map(x=>'<div class=bad>'+esc(x.id)+' \u00b7 '+esc(x.name)+'</div>').join('')+(d.cves||[]).map(c=>'<div class=mut mono>'+esc(c.id)+' \u00b7 '+esc(c.severity||'')+' '+(c.score||'')+' \u00b7 '+esc(c.summary.slice(0,90))+'</div>').join('')+((d.notes||[]).map(n=>'<div class=mut>'+esc(n)+'</div>').join(''))}
$('cverun').onclick=()=>cve();
async function netbox(){const d=await J('/edge/api/member/netbox/drift',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({name:ST.hostname||'cat9300'})});if(!d||!d.member)return;
 const b=$('nbbadge');let st,txt='';
 if(!d.ok){st=['warn','unreachable'];txt=d.message||''}
 else if(!d.interfaces_intended){st=['warn','not in NetBox'];txt='This switch has no interfaces in NetBox yet, so there is nothing to compare. Add it in NetBox and this card turns green when it matches.'}
 else if(d.in_sync){st=['ok','in sync'];txt=d.interfaces_intended+' interfaces in NetBox match the switch.'}
 else{st=['bad','out of sync'];txt=d.interfaces_intended+' in NetBox, '+d.interfaces_live+' on the switch.'}
 b.textContent=st[1];b.className='chip '+st[0];$('nbm').textContent=txt;
 $('nbl').innerHTML=[['missing on switch',d.missing_on_switch],['not in NetBox',d.not_in_netbox],['state mismatch',d.state_mismatch]].filter(x=>x[1]&&x[1].length).map(x=>'<div class=mut>'+x[0]+':</div>'+x[1].slice(0,8).map(i=>'<div class=mono>'+esc(i)+'</div>').join('')).join('')}
async function runTests(ids){$('testm').textContent='Running\u2026';const d=await J('/edge/api/tests',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({tests:ids})});
 if(!d.results)return;Object.entries(d.results).forEach(([k,v])=>{const e=$('t_'+k);if(e)e.innerHTML='<span class="chip '+(v.status=='pass'?'ok':v.status=='warn'?'warn':'bad')+'">'+v.status+'</span> <span class=mut>'+esc(v.detail)+'</span>'});
 $('testm').textContent='Engine: '+d.engine+' \u00b7 '+new Date(d.ran_at*1000).toLocaleTimeString()}
function renderTests(){if($('tests').dataset.n==(ST.tests||[]).length)return;$('tests').dataset.n=(ST.tests||[]).length;
 $('tests').innerHTML=(ST.tests||[]).map(t=>'<div class=row><button data-t='+t.id+'>Run</button> '+esc(t.title)+'<div id=t_'+t.id+' style="flex-basis:100%"></div></div>').join('')}
$('tests').onclick=e=>{const b=e.target.closest('button');if(b)runTests([b.dataset.t])};$('runall').onclick=()=>runTests(null);
function renderSecurity(){const x=ST.security||{};const c=x.chip||'amber';const e=$('secchip');
 e.textContent=({green:'green \u00b7 all pass',amber:'amber',red:'red'}[c]||c)+(x.counts?' \u00b7 '+['fail','warn','unknown'].filter(k=>x.counts[k]).map(k=>x.counts[k]+' '+k).join(', '):'');
 e.className='chip '+(c=='green'?'ok':c=='red'?'bad':'warn');
 $('sect').textContent=x.last_run?'last run '+new Date(x.last_run*1000).toLocaleTimeString():(x.note||'not run yet');
 $('secl').innerHTML=(x.checks||[]).map(k=>'<div class=row><span class="chip '+(k.status=='pass'?'ok':k.status=='fail'?'bad':'warn')+'">'+esc(k.status)+'</span><b>'+esc(k.title)+'</b><div class=mut style="flex-basis:100%">'+esc(k.evidence)+'</div></div>').join('')}
const PN={bgp:'BGP',ospf:'OSPF',isis:'IS-IS',eigrp:'EIGRP'};
function renderProtocols(){const p=ST.protocols||{};const h=Object.entries(p).filter(([k])=>PN[k]).map(([k,v])=>{const bad=v.total-v.up;
 return '<div class="card c4"><h2>'+PN[k]+' <span class="chip '+(v.total&&!bad?'ok':v.total?'bad':'warn')+'">'+v.up+'/'+v.total+' neighbours up</span></h2>'+
 (v.neighbors.length?'<table><tbody>'+v.neighbors.map(n=>'<tr><td class=mono>'+esc(n.id)+'</td><td class="'+(n.up?'ok':'bad')+'">'+esc(n.state)+'</td><td class=mut>'+esc(n.detail||'')+'</td></tr>').join('')+'</tbody></table>':'<div class=mut>Configured, no neighbours yet.</div>')+'</div>'}).join('');
 if($('protos').dataset.h!==h){$('protos').dataset.h=h;$('protos').innerHTML=h}}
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
state();events();psirt().then(cve,cve);setTimeout(netbox,1500);setInterval(netbox,30000);setInterval(psirt,3600000);setInterval(cve,3600000);setInterval(state,5000);setInterval(events,4000);
</script>"""
