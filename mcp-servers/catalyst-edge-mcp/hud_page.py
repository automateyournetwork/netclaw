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
a.gohud{background:#1f6feb;color:#fff;text-decoration:none;font-weight:600;padding:.45rem 1rem;border-radius:8px;font-size:.95rem;box-shadow:0 0 0 2px #1f6feb55}a.gohud:hover{background:#388bfd}a.gohud2,a.gohud3{background:#21262d;box-shadow:0 0 0 1px #30363d;margin-left:.3rem}a.gohud[hidden]{display:none}
.chip{padding:.1rem .55rem;border-radius:99px;border:1px solid var(--line);font-size:.8rem}
.ok{color:var(--ok);border-color:var(--ok)}.warn{color:var(--warn);border-color:var(--warn)}.bad{color:var(--bad);border-color:var(--bad)}
main{display:flex;flex-wrap:wrap;gap:1rem;padding:1rem 1.2rem;align-items:flex-start}
.card{background:var(--card);border:1px solid var(--line);border-radius:8px;padding:.8rem 1rem;min-width:0;flex:1 1 280px}
.card[hidden],[data-cap][hidden]{display:none!important}
button.chipbtn{padding:.15rem .6rem;border-radius:999px;font-size:.8rem}button.chipbtn.on{background:#1f6feb;color:#fff}tr.rose td{background:#ffb45422}th.srt{cursor:pointer;user-select:none}td.num,th.num{text-align:right}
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
.ltool{display:flex;gap:.5rem;align-items:center;padding:.5rem 1.2rem 0;flex-wrap:wrap}.ltool .mut{font-size:.8rem}.ltool button[aria-pressed=true]{border-color:var(--acc);color:var(--acc)}
.card{position:relative;overflow-x:auto;max-width:100%}.card table{max-width:100%}
/* narrow windows (about 900-1000 px): long cells wrap instead of being cut off, and the Security posture header never overlaps its filter chips */
.card td,.card th{overflow-wrap:anywhere}
#seccard h2{display:flex;flex-wrap:wrap;align-items:center;gap:.3rem .5rem}#seccard h2 button,#seccard h2 #sect{float:none!important;margin-left:0!important}#seccard h2 #sect{margin-left:auto!important}
#secf{display:flex;flex-wrap:wrap;gap:.3rem}.card pre,.card .mono{overflow-wrap:anywhere}.lctl{display:none;gap:.3rem;align-items:center;margin:-.3rem 0 .4rem;font-size:.75rem}.lctl button{padding:.05rem .4rem;font-size:.75rem}
main.unlocked .lctl{display:flex}main.unlocked .card{outline:1px dashed var(--line)}.lhandle{cursor:grab;user-select:none;color:var(--mut)}
main.dyn .lhandle,main.dyn .lmv,main.dyn .lsz{display:none}.card.dragover{outline:2px solid var(--acc)!important}.card.flash{box-shadow:0 0 0 2px var(--acc);transition:box-shadow .3s}
main.custom #protos .card{order:500}@media(prefers-reduced-motion:reduce){.card.flash{transition:none}}
.card>h2{padding-right:1.8rem}.cfold{position:absolute;top:.5rem;right:.55rem;z-index:1;padding:0 .4rem;font-size:.7rem;line-height:1.4;background:transparent;color:var(--mut);border:1px solid var(--line);border-radius:4px;cursor:pointer}.cfold:hover{color:var(--acc);border-color:var(--acc)}
.card.folded>*:not(h2):not(.cfold){display:none!important}.card.folded>h2{margin-bottom:0}.card.folded{padding-bottom:.55rem;overflow:hidden}

/* ---- side menu (spec 9000 UX): collapsible, remembered, an overlay on narrow screens; cards are filtered by CSS so cards redrawn by script stay filtered ---- */
.shell{display:flex;align-items:flex-start}#content{flex:1 1 auto;min-width:0}
#sidenav{flex:0 0 220px;position:sticky;top:0;height:100vh;overflow:auto;padding:.7rem .5rem 1.2rem;border-right:1px solid var(--line);background:#0f141a;z-index:30}
#sidenav ul{list-style:none;margin:0;padding:0}#sidenav .nsec{font-size:.68rem;text-transform:uppercase;letter-spacing:.07em;color:var(--mut);margin:.9rem .6rem .25rem}
#sidenav a{display:flex;gap:.55rem;align-items:center;padding:.42rem .6rem;border-radius:6px;color:var(--tx);text-decoration:none}
#sidenav a:hover{background:#1b222b}#sidenav a:focus-visible,#navtoggle:focus-visible{outline:2px solid var(--acc);outline-offset:1px}
#sidenav a[aria-current=page]{background:#1f6feb33;color:#fff;box-shadow:inset 3px 0 var(--acc)}#sidenav .ico{width:1.2rem;text-align:center}
#navtoggle{padding:.25rem .6rem;font-size:1rem;line-height:1.1}body.navoff #sidenav{display:none}#navback{display:none}
#sechead{padding:.8rem 1.2rem 0;display:flex;gap:.7rem;align-items:baseline;flex-wrap:wrap}#sechead h2{margin:0;font-size:1.15rem}
#secempty{margin:1rem 1.2rem;padding:.8rem 1rem;border:1px dashed var(--line);border-radius:8px}
body[data-sec]:not([data-sec=all]):not([data-sec=overview]) #ltool{display:none}
body[data-sec=overview] main .card:not([data-sec~=overview]){display:none!important}body[data-sec=routing] main .card:not([data-sec~=routing]){display:none!important}body[data-sec=security] main .card:not([data-sec~=security]){display:none!important}body[data-sec=interfaces] main .card:not([data-sec~=interfaces]){display:none!important}body[data-sec=telemetry] main .card:not([data-sec~=telemetry]){display:none!important}body[data-sec=members] main .card:not([data-sec~=members]){display:none!important}body[data-sec=change] main .card:not([data-sec~=change]){display:none!important}body[data-sec=model] main .card:not([data-sec~=model]){display:none!important}body[data-sec=timeline] main .card:not([data-sec~=timeline]){display:none!important}
@media(max-width:900px){#sidenav{display:none;position:fixed;left:0;top:0;width:260px;box-shadow:0 0 40px #000a}
 body.navoff #sidenav{display:none}body.navopen #sidenav{display:block}body.navopen #navback{display:block;position:fixed;inset:0;background:#0008;z-index:20}
 header{padding:.5rem .8rem}main{padding:.6rem .8rem}#sechead{padding:.6rem .8rem 0}.ltool{padding:.5rem .8rem 0}}
.chip.mut{color:var(--mut)}#gwbtn{padding:.1rem .6rem;border-radius:999px;font-size:.8rem}
.nomember{border-left:4px solid var(--mut);padding:.4rem .7rem;margin:.3rem 0;background:#0d1117;border-radius:4px;color:var(--mut)}
#encmd{white-space:pre-wrap;word-break:break-all;background:#0d1117;border:1px solid var(--line);border-radius:6px;padding:.5rem .7rem;margin:.4rem 0;max-height:12rem;overflow:auto}
.chip.where{color:var(--tx)}.big.nm{font-size:1.3rem}
/* ---- Timeline and explanations ---- */
button.whybtn{padding:.05rem .5rem;border-radius:999px;font-size:.72rem;font-weight:500;text-transform:none;letter-spacing:0;color:var(--acc);border-color:var(--acc);background:transparent;vertical-align:middle}
button.whybtn:hover{background:#1f6feb33}button.whybtn[hidden]{display:none}button:focus-visible,summary:focus-visible,select:focus-visible{outline:2px solid var(--acc);outline-offset:1px}
.tltool{gap:.6rem}.tltool .sevchips{display:flex;gap:.35rem;flex-wrap:wrap}.tlsev{cursor:pointer;background:transparent;font:inherit;font-size:.8rem}.tlsev[aria-pressed=false]{opacity:.45;text-decoration:line-through}
ol.tlist{list-style:none;margin:.4rem 0 0;padding:0;border-left:2px solid var(--line);margin-left:.4rem}ol.tlist ol.tlist{margin-top:.3rem;border-left-style:dotted}
li.tli{margin:.35rem 0 .35rem .7rem;padding:.25rem .6rem;border-left:4px solid var(--line);background:#0d1117;border-radius:4px;position:relative}
li.tli.critical{border-left-color:var(--bad)}li.tli.warning{border-left-color:var(--warn)}li.tli.info{border-left-color:var(--mut)}li.tli.ep{background:#111821}
li.tli summary{cursor:pointer;display:flex;gap:.5rem;flex-wrap:wrap;align-items:baseline}li.tli summary .tlt{color:var(--mut);font-size:.78rem;min-width:9rem}
li.tli .tlbody{margin:.3rem 0 .2rem 1rem}li.tli .tlbody ul{margin:.2rem 0;padding-left:1.1rem;color:var(--mut)}
#whyback{position:fixed;inset:0;background:#0009;z-index:60}
#whydrawer{position:fixed;top:0;right:0;height:100vh;width:min(100vw,460px);background:var(--card);border-left:1px solid var(--line);z-index:61;overflow:auto;padding:.8rem 1rem 1.5rem;box-shadow:0 0 40px #000a}
#whydrawer[hidden],#whyback[hidden]{display:none}#whydrawer .whyhd{display:flex;align-items:center;gap:.6rem}#whydrawer .whyhd h2{margin:0;flex:1;font-size:1.05rem;color:var(--tx);text-transform:none;letter-spacing:0}
#whydrawer h3{font-size:.78rem;text-transform:uppercase;letter-spacing:.06em;color:var(--mut);margin:.9rem 0 .3rem}#whydrawer ul{margin:.2rem 0;padding-left:1.1rem}
#whydrawer .wchk{margin:.3rem 0;padding:.3rem .5rem;border-left:3px solid var(--line);background:#0d1117;border-radius:4px}.wchk.ok{border-left-color:var(--ok)}.wchk.warn{border-left-color:var(--warn)}.wchk.bad{border-left-color:var(--bad)}
#whydrawer .wchk .how{font-size:.76rem;color:var(--mut);word-break:break-word}#whydrawer code{font-family:ui-monospace,Menlo,monospace;font-size:.78rem;word-break:break-word}
#whydrawer .askbox{margin-top:.4rem;padding:.5rem .6rem;border:1px solid var(--line);border-radius:6px;background:#0d1117}#whydrawer .askbox textarea{width:100%;box-sizing:border-box;min-height:3.2rem;resize:vertical;background:var(--bg);color:var(--tx);border:1px solid var(--line);border-radius:4px;padding:.3rem .4rem;font:inherit;margin:.4rem 0 .3rem}
#whydrawer .askbox>*{margin-top:.5rem}#whydrawer .askbox>*:first-child{margin-top:0}#whydrawer .askrow{display:flex;gap:.4rem;flex-wrap:wrap;align-items:center}#whydrawer .askstat{margin:.4rem 0;font-size:.82rem}#whydrawer .ans{margin:.5rem 0;padding:.4rem .6rem;border-left:3px solid var(--acc);background:#10161e;border-radius:4px;overflow-wrap:anywhere}
#whydrawer .ans p{margin:.3rem 0;white-space:pre-wrap}#whydrawer .ans.q{border-left-color:var(--line);color:var(--mut)}#whydrawer .ansft{font-size:.76rem;color:var(--mut);margin-top:.3rem}#whydrawer .wval{display:flex;gap:.5rem;font-size:.82rem;margin:.1rem 0}#whydrawer .wval b{min-width:8rem;font-weight:500;color:var(--mut)}#whydrawer .wval span{overflow-wrap:anywhere}
@media(max-width:600px){#whydrawer{width:100vw}li.tli summary .tlt{min-width:0;flex-basis:100%}.tltool{align-items:flex-start}}
.feedmore{margin-top:6px}</style>
<header><button type=button id=navtoggle aria-controls=sidenav aria-expanded=true aria-label="Hide the side menu" title="Show or hide the menu">&#9776;</button><h1>NetClaw Edge &middot; <span id=host>cat9300</span></h1><span id=who class=chip></span><span id=ccchip class=chip hidden role=status></span><button type=button class=whybtn id=ccwhy data-why=catclaw hidden aria-label="Why is the CatClaw this colour?">Why?</button><span id=mode class=chip></span><span id=gwchip class=chip hidden role=status aria-live=polite></span><button type=button id=gwbtn hidden></button>
<span id=egress class=chip data-cap=tunnel></span><span id=hk_auth class="chip ok" data-cap=auth></span><span class=sp></span><a class=gohud href=/chat data-cap=chat>&#128172; Chat</a><a class=gohud href=/chat/canvas data-cap=chat>&#127807; Canvas</a><a class="gohud gohud3" href=/edge/viz>&#128225; Live telemetry</a><a class="gohud gohud2" href=/hud/ data-cap=hud>&#9889; Go to the NetClaw HUD</a><span id=clock class=mut></span><a href=/auth/logout>Sign out</a></header>
<div class=shell><nav id=sidenav aria-label="Edge sections"><ul><li><a href="#overview" data-nav=overview><span class=ico aria-hidden=true>&#x1F3E0;</span>Overview</a></li><li><a href="#routing" data-nav=routing><span class=ico aria-hidden=true>&#x1F500;</span>Routing</a></li><li><a href="#security" data-nav=security><span class=ico aria-hidden=true>&#x1F6E1;</span>Security</a></li><li><a href="#interfaces" data-nav=interfaces><span class=ico aria-hidden=true>&#x1F50C;</span>Interfaces and counters</a></li><li><a href="#telemetry" data-nav=telemetry><span class=ico aria-hidden=true>&#x1F4E1;</span>Telemetry</a></li><li><a href="#members" data-nav=members><span class=ico aria-hidden=true>&#x1F465;</span>Members</a></li><li><a href="#change" data-nav=change><span class=ico aria-hidden=true>&#x1F4DD;</span>Change workflow</a></li><li><a href="#model" data-nav=model><span class=ico aria-hidden=true>&#x1F9E0;</span>Model</a></li><li><a href="#timeline" data-nav=timeline><span class=ico aria-hidden=true>&#x1F552;</span>Timeline</a></li></ul><div class=nsec>Everything</div><ul>
<li><a href="#all" data-nav=all><span class=ico aria-hidden=true>&#x1F4CB;</span>All cards</a></li></ul><div class=nsec>Open</div><ul>
<li><a href=/chat data-cap=chat><span class=ico aria-hidden=true>&#x1F4AC;</span>Chat</a></li>
<li><a href=/chat/canvas data-cap=chat><span class=ico aria-hidden=true>&#x1F33F;</span>Canvas</a></li>
<li><a href=/edge/viz><span class=ico aria-hidden=true>&#x1F4E1;</span>Live telemetry</a></li>
<li><a href=/edge/mobile><span class=ico aria-hidden=true>&#x1F4F1;</span>Mobile</a></li>
<li><a href=/hud/ data-cap=hud><span class=ico aria-hidden=true>&#9889;</span>NetClaw HUD</a></li></ul></nav><div id=navback></div>
<div id=content><div id=sechead><h2 id=sectitle>Overview</h2><span class=mut id=secsub></span></div>
<div class=ltool id=ltool role=toolbar aria-label="Dashboard layout"><button type=button id=lk aria-pressed=true>&#128274; Locked</button><button type=button id=dy aria-pressed=false title="Move the card whose data changed most recently to the first slot">Dynamic: off</button><button type=button id=lreset>Reset layout</button><span class=mut id=lmsg></span></div>
<main>
<div class="card c12" data-sec="overview routing" id=rhcard data-cap=routing><h2>Routing health <span class=mut id=rht></span></h2><div id=rhl></div></div>
<div class="card c3" data-sec="overview telemetry" data-cap=vitals.cpu data-nodyn=1><h2>CPU (5 min) <button type=button class=whybtn data-why=cpu aria-label="Why is CPU this status?">Why?</button></h2><div class=big id=cpu>-</div><div class=bar><i id=cpub style="width:0"></i></div><div class=mut id=cpus></div></div>
<div class="card c3" data-sec="overview telemetry" data-cap=vitals.memory data-nodyn=1><h2>Memory <button type=button class=whybtn data-why=memory aria-label="Why is memory this status?">Why?</button></h2><div class=big id=mem>-</div><div class=bar><i id=memb style="width:0"></i></div><div class=mut id=mems></div></div>
<div class="card c3" data-sec="overview telemetry" data-cap=vitals.temperature data-nodyn=1><h2>Temperature <button type=button class=whybtn data-why=temperature aria-label="Why is temperature this status?">Why?</button></h2><div class=big id=tmp>-</div><div class=mut id=tmps></div></div>
<div class="card c3" data-sec="overview telemetry" data-cap=feeds data-nodyn=1><h2>Feeds <button type=button class=whybtn data-why=feeds aria-label="Why are feeds this status?">Why?</button></h2><div id=feeds></div><div class=feedmore><span id=hk_snmpv3 class=chip data-cap=snmpv3></span></div></div>
<div class="card c4" data-sec=security id=psirtcard data-cap=psirt><h2>Security &middot; PSIRT advisories <button class=ondemand id=psirtrun style="float:right">Check now</button></h2>
 <div class=big id=psv>Checking&hellip;</div><div class=mut id=psm></div><div class=mut data-sched=psirt></div><div id=psl class=scroll style="max-height:150px"></div></div>
<div class="card c4" data-sec=security id=cvecard data-cap=cve><h2>Security &middot; CVE check <button class=ondemand id=cverun style="float:right">Check now</button></h2>
 <div class=big id=cvev>Checking&hellip;</div><div class=mut id=cvem></div><div class=mut data-sched=cve></div><div id=cvel class=scroll style="max-height:150px"></div></div>
<div class="card c8" data-sec=members id=nbcard data-cap=netbox><h2>NetBox <span id=nbbadge class=chip></span> <span class=mut id=nbtip tabindex=0 style="cursor:help;text-transform:none" title="Push switch state to NetBox: NetBox is updated to match the live switch (recommended). Pull NetBox intent to the switch: the NetBox value is applied to the device as a normal approved change with verification and rollback.">&#9432; Push vs Pull</span> <button class=ondemand id=nbrun style="float:right">Check now</button></h2>
 <div class="banner ok" id=nbpol>Switch wins: this switch is the authority. <b>Push</b> makes NetBox match the switch (recommended). <b>Pull</b> makes the switch match NetBox and is a device change through the approve-and-rollback change workflow. Nothing is ever deleted from NetBox automatically.</div>
 <div id=nbm class=mut>Checking&hellip;</div><div class=mut data-sched=netbox></div><div id=nbl class=scroll style="max-height:120px"></div>
 <div class=row id=nbfirstrow hidden><button class=p id=nbfirst>First-time sync: add this switch to NetBox</button><span class=mut>Use this when NetBox has no record of this switch at all. It reads the hostname, model and serial from the switch, you choose the Site and Role, and a privilege-15 user approves. Nothing is written until you approve.</span></div>
 <div id=nbcase></div>
 <div id=nbsync><h3 class=mut style="font-size:.8rem;margin:.6rem 0 .3rem">Drift: choose what to fix</h3>
  <div class=row><button id=nbsel>Select all recommended</button><span class=mut id=nbcount></span><span class=mut id=nbro></span></div>
  <div id=nbitems class=scroll style="max-height:300px"></div>
  <div class=row><button class=p id=nbprev>Preview changes (dry run)</button><span class=mut id=nbpmsg></span></div>
  <div id=nbprop></div></div></div>
<div class="card c4" data-sec=security id=testcard data-cap=tests><h2><span id=testtitle>Checks</span> &middot; on-demand tests</h2><div class=row style="gap:.4rem;flex-wrap:wrap"><label class=mut for=testsel>Run</label><select id=testsel aria-label="Choose a test to run"></select><button class=ondemand id=testrun>Run test</button></div><div id=testfilt class=row style="gap:.4rem;flex-wrap:wrap;margin:.4rem 0"></div><div id=tests class=scroll style="max-height:none;overflow:visible"></div><div class=mut id=testm></div><div class=mut data-sched=pyats></div></div>
<div class="card c4" data-sec=security id=testlast data-cap=tests><h2>Last test results</h2><div id=testsum class=row style="gap:.4rem;flex-wrap:wrap"></div><div id=testneeds class=scroll style="max-height:none;overflow:visible"></div><div class=mut id=testwhen></div></div>
<div class="card c6" data-sec="overview security" id=seccard data-cap=security><h2>Security posture <span id=secchip class=chip>-</span> <button type=button class=whybtn data-why=security aria-label="Why is the security posture this colour?">Why?</button> <button class=ondemand id=secrun style="float:right;margin-left:.5rem">Check now</button><span class=mut id=sect style="float:right"></span></h2><div id=secf class=row role=group aria-label="Filter security checks"></div><div id=secl class=scroll style="max-height:none;overflow:visible"></div></div>
<div id=protos style="display:contents"></div>
<!--EXT_CARDS-->
<div class="card c8" data-sec="overview telemetry" data-cap=events data-nodyn=1><h2>Events <span class=mut id=evn></span></h2>
 <div class=row><input id=q placeholder="search text" size=24><select id=sev><option value=7>all</option><option value=6>info+</option><option value=5 selected>notice+</option><option value=4>warning+</option><option value=3>error+</option></select></div>
 <div class=scroll><table><tbody id=evs></tbody></table></div></div>
<div class="card c4" data-sec=interfaces data-cap=interfaces data-nodyn=1><h2>Interfaces <span class=mut id=ifn></span></h2>
 <div class=row><input id=ifq placeholder="filter" size=14><label class=mut><input type=checkbox id=ifdown> down only</label><label class=mut><input type=checkbox id=ifup> Up only</label><span class=mut id=ifshown></span></div>
 <div class=scroll><table><tbody id=ifs></tbody></table></div></div>
<div class="card c6" data-sec=interfaces id=l3card data-cap=interfaces><h2>L3 interfaces <span id=l3b class=chip></span> <button class=ondemand id=l3run style="float:right">Check now</button></h2>
 <div class=row><label class=mut><input type=checkbox id=l3up checked> Up only</label><label class=mut><input type=checkbox id=l3un> Show unassigned</label><span class="mut nosig" id=l3t></span></div>
 <div id=l3m class=mut>Checking&hellip;</div><div class=scroll style="max-height:260px"><table aria-label="L3 interfaces"><thead><tr><th>Interface</th><th>IP address</th><th>Status</th><th>Protocol</th></tr></thead><tbody id=l3rows></tbody></table></div></div>
<div class="card c12" data-sec=interfaces id=ctrcard data-cap=interfaces data-nodyn=1><h2>Interface counters <span class="mut nosig" id=ctrt></span></h2>
 <div class=row><input id=ctrq placeholder="filter interfaces" size=18 aria-label="Filter interface counters"><label class=mut><input type=checkbox id=ctrup> Up only</label><span class=mut id=ctrn></span><span class=mut id=ctrm></span></div>
 <div class=scroll style="max-height:340px"><table aria-label="Interface counters"><thead id=ctrh></thead><tbody id=ctrrows></tbody></table></div></div>
<div class="card c6" data-sec="overview members" id=memcard data-cap=members.length><h2>Members on this box</h2><div id=mem2></div></div>
<div class="card c6" data-sec=members id=mobilecard data-cap=members_ui><h2>Phone: NetClaw Mobile <span class=mut>manage this Border over NCFED</span></h2>
 <p class=mut style="margin:.1rem 0 .5rem">Install NetClaw Mobile, then press the button: sign in with the switch login (privilege 15), mint a one-time code that lasts 5 minutes, and scan the QR with the app. The phone connects to this Border over an encrypted NCFED channel. It needs the same network path as this page (VPN or AnyConnect for a lab switch).</p>
 <div class=row><a class="btn p" href=/edge/mobile id=mobilego style="text-decoration:none;display:inline-block;padding:.35rem .8rem">Open the Mobile page &rarr;</a> <span class=mut>enrolled phones and revoke are on that page</span></div></div>
<div class="card c6" data-sec=members id=enrollcard data-cap=standalone_members><h2>Add a member <span class=mut>run it on your laptop or any host that can reach this Border</span></h2>
 <p class=mut style="margin:.1rem 0 .5rem">A member is a small agent (Jev, NetBox, pyATS, CVE, PSIRT or your own) that dials in to this Border, so it needs no memory on the switch. Pick one, press Enroll, then run the command it shows on the host.</p>
 <div class=row><label for=enkind>Member</label><select id=enkind aria-label="Member to enroll"><option value=jev>Jev (decision support, no device access)</option><option value=netbox>NetBox (source of truth)</option><option value=pyats>pyATS (live device checks)</option><option value=cve>CVE (NVD lookups)</option><option value=psirt>PSIRT (Cisco advisories)</option><option value=custom>Custom...</option></select>
  <input id=enname hidden maxlength=31 size=18 placeholder="name, e.g. lab-bot" aria-label="Name of the custom member" autocomplete=off spellcheck=false><button id=enbtn type=button class=p>Enroll</button></div>
 <div class=mut id=enmsg role=status aria-live=polite></div>
 <div id=enout hidden><div class="banner warn"><b>Shown once.</b> The token is single-use and expires in 60 minutes. It is not stored on this page after you clear it or leave.</div>
  <pre id=encmd class=mono tabindex=0 aria-label="Join command"></pre><div class=row><button id=encopy type=button>Copy command</button><button id=enclear type=button>Clear</button><span class=mut id=encopied role=status aria-live=polite></span></div>
  <div class=mut>Needs Python 3.10+, this repository (scripts/in2n-member.py) and L3 reachability to the endpoint above.</div></div></div>
<div class="card c12" data-sec=members id=rmemcard data-cap=standalone_members><h2>Enrolled with the Border <span class=mut id=rmemm></span></h2><div id=rmemb class=scroll style="max-height:260px"></div></div>
<div class="card c12" data-sec=members id=fedmemcard data-cap=members_ui><h2>Remote members via NCFED <span class=mut id=fedmm></span></h2>
<div class=mut style="margin-bottom:.4rem">What the Borders federated with this one offer. <b>Offered</b> means the peer is connected and lists the capability; the peer grants access skill by skill, so the first call confirms it (a refused call says so plainly). <b>Cannot use</b> means the peer is not connected or its list is out of date. Ask in the chat and the Border routes to it.</div>
<div id=fedmb></div></div>
<div class="card c6" data-sec=telemetry id=gnmicard data-cap=feeds><h2>gNMI telemetry <span id=gnmib class=chip></span> <button class=ondemand id=gnmirun style="float:right">Check now</button></h2>
 <div id=gnmim class=mut>Checking&hellip;</div><div class=mut id=gnmit></div><div id=gnmil class=scroll style="max-height:150px"></div></div>
<div class="card c6" data-sec=members id=fedcard data-cap=feeds><h2>Federation <span id=fedb class=chip></span> <button class=ondemand id=fedrun style="float:right">Check now</button></h2>
 <div id=fedm class=mut>Checking&hellip;</div><div class=mut id=fedt></div><div id=fedl class=scroll style="max-height:260px"></div></div>
<div class="card c6" data-sec=change data-cap=change_workflow><h2>Change workflow</h2><div id=cw></div>
 <div class=row><select id=op><option>create</option><option>update</option><option>delete</option></select>
 <select id=it><option>Loopback</option><option>GigabitEthernet</option></select>
 <input id=inm placeholder="name, e.g. 9000 or 1/0/37" size=16><input id=idesc placeholder="description" size=22></div>
 <div class=row><button class=p id=prop>Propose</button><span class=mut id=pmsg></span></div>
 <div class="banner warn" id=dsrow hidden><b>NETCONF candidate datastore: not enabled on this switch.</b>
  <div class=mut>The candidate datastore is a scratch copy of the switch configuration. A change is staged there, checked, and committed with a timer, so the switch undoes it by itself if it is not confirmed. Without it, Loopback changes still work: CatClaw applies them by CLI after taking a snapshot and undoes only that change if the check fails, but there is no timer on that path.</div>
  <div class=mut>Enabling it is a switch-wide setting (<span class=mono>netconf-yang feature candidate-datastore</span>) and the NETCONF service restarts. It goes through this card's normal workflow: Propose, then a privilege-15 user approves with the elevated (protected-setting) approval, then Apply.</div>
  <div class=row><button id=dsprop>Propose enabling the candidate datastore</button><span class=mut id=dsmsg></span></div></div>
 <div class=scroll><table><tbody id=chs></tbody></table></div></div>
<div class="card c12" data-sec=model id=modelcard data-cap=model.border><h2>Model <span class=mut>the LLM behind the Border and each member</span></h2>
 <div class=scroll style="max-height:260px"><table aria-label="Model in use by role"><thead><tr><th>Role</th><th>Provider</th><th>Model</th><th>Source of the setting</th><th>Live state</th><th>Last known call</th></tr></thead><tbody id=mrows></tbody></table></div>
 <div class=mut id=mnote></div>
 <section id=tuncard class=banner aria-labelledby=mph><h3 id=mph style="margin:.1rem 0;font-size:.85rem">Model path</h3><div id=tunm class=mut></div><div id=mallow class=mut></div>
  <p class=mut style="margin:.3rem 0 0">Model access runs through the operator's reverse tunnel. If it is down, the switch, feeds and changes keep working.</p></section>
 <div id=mro class=mut hidden>Read-only: your switch privilege does not allow viewing or changing the model configuration.</div>
 <details id=mcfgd hidden><summary><b>Configure the model</b> <span class=mut>(privilege 15)</span></summary>
  <div id=qbox hidden>
   <div class=row><label for=qt style="min-width:8rem">Apply to</label><select id=qt aria-label="Which model to change"></select><span class=mut>Border and members are set separately.</span></div>
   <div class=row><label for=qp style="min-width:8rem">Provider</label><select id=qp aria-label="Provider"></select><span class=mut id=qhost></span></div>
   <div class=row><label for=qk style="min-width:8rem">API key</label><input id=qk type=password autocomplete=new-password spellcheck=false size=34 maxlength=256 placeholder="leave blank to keep the stored key"><span class=mut id=qks></span></div>
   <div class=row><label for=qm style="min-width:8rem">Model</label><input id=qm list=qsug size=34 maxlength=100 autocomplete=off spellcheck=false placeholder="model id"><datalist id=qsug></datalist></div>
   <div class=row><button id=qtest type=button>Test</button><button id=qapply type=button class=p>Apply</button><label><input type=checkbox id=qnt> apply without test</label><button id=qrevert type=button hidden>Revert</button></div>
   <div class=mut id=qmsg role=status aria-live=polite></div>
  </div>
  <div id=mold>
  <div class="banner bad" role=alert><b>This is destructive.</b> It changes the underlying LLM that answers every question, can break the Border chat and every member if the model id or key is wrong, and is billed to the provider key. Nothing changes until it is proposed, approved, and you type the new model exactly.</div>
  <div id=mmode class=mut></div><div class=feedmore><span id=hk_cr class=chip></span></div>
  <div id=mform></div>
  <div class=row><button id=mtest type=button>Test connection</button><button id=mprop type=button class=p>Propose change</button><span class=mut id=mmsg role=status aria-live=polite></span></div>
  <div id=mprops></div>
  <div id=mrb></div>
  </div>
 </details></div>
<div class="card c12" data-sec=timeline id=tlcard data-cap=timeline><h2>Timeline <span class=mut>what changed, newest first</span> <button type=button id=tlrefresh style="float:right">Refresh</button></h2>
 <div id=tlhead class="banner mut" role=status aria-live=polite>Loading the timeline&hellip;</div>
 <div class="row tltool"><label for=tlwin class=mut>Window</label><select id=tlwin aria-label="Time window"><option value=1h>Last hour</option><option value=6h>Last 6 hours</option><option value=24h>Last 24 hours</option><option value=7d>Last 7 days</option></select>
  <label for=tlsort class=mut>Order</label><select id=tlsort aria-label="Order"><option value=time>Newest first</option><option value=severity>Most severe first</option></select>
  <span id=tlsev class=sevchips role=group aria-label="Filter by severity"></span></div>
 <div id=tlnotes class=mut></div><ol id=tllist class=tlist aria-label="Timeline"></ol><div id=tlempty class=mut hidden></div></div>
</main><div id=whyback hidden></div><aside id=whydrawer role=dialog aria-modal=true aria-labelledby=whytitle tabindex=-1 hidden><div class=whyhd><h2 id=whytitle>Why?</h2><button type=button id=whyclose aria-label="Close the explanation">Close</button></div><div id=whybody aria-live=polite></div></aside><div id=secempty class=mut hidden>Nothing in this section is available on this device yet.</div></div></div>
<script>
const $=id=>document.getElementById(id);let ST={};
// While the app is still settling (edge_ready.py, shown by the strip) a card that has not been read yet says "loading", not "unavailable".
const WARM=()=>!!(window.NC_WARM&&window.NC_WARM());
const PREF=(k,d)=>{try{const v=localStorage.getItem('nc.edge.'+k);return v==null?d:v}catch(e){return d}};const setPref=(k,v)=>{try{localStorage.setItem('nc.edge.'+k,String(v))}catch(e){}};
const esc=s=>String(s==null?'':s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
async function J(u,o){const r=await fetch(u,o);if(r.status==401){location='/';return {}}return r.json()}
const CAP_LOADERS={};let CAPS={};const CAP_ON={};
function capv(p){return p.split('.').reduce((o,k)=>o==null?o:o[k],CAPS)}
function capOn(p){const v=capv(p);return Array.isArray(v)?v.length>0:!!v}
function ago(t){if(!t)return 'never';const a=Math.max(0,Math.round(Date.now()/1000-t));return a<90?a+'s':a<5400?Math.round(a/60)+' min':Math.round(a/3600)+' h'}
function applyCaps(c){CAPS=c||{};document.querySelectorAll('[data-cap]').forEach(e=>{const on=capOn(e.dataset.cap);e.hidden=!on;
  if(on&&!CAP_ON[e.dataset.cap]){CAP_ON[e.dataset.cap]=1;const f=CAP_LOADERS[e.dataset.cap];if(f)f()}if(!on)CAP_ON[e.dataset.cap]=0});
 const sc=CAPS.schedules||{};document.querySelectorAll('[data-sched]').forEach(e=>{const x=sc[e.dataset.sched];
  const lr=Math.max(x&&x.last_run_at||0,MANUAL[e.dataset.sched]||0);e.textContent=x?(lr?'last run '+new Date(lr*1000).toLocaleTimeString()+(MANUAL[e.dataset.sched]&&MANUAL[e.dataset.sched]>=(x.last_run_at||0)?' (manual)':'')+' \u00b7 result '+ago(lr)+(x.status&&!(MANUAL[e.dataset.sched]&&MANUAL[e.dataset.sched]>(x.last_run_at||0))?' \u00b7 '+x.status:'')+(x.stale?' \u00b7 stale':''):'not run yet')+' \u00b7 every '+Math.round(x.interval_s/60)+' min':''});
 $('testtitle').textContent=CAPS.tests_engine=='pyats'?'pyATS':'Built-in checks';
 $('hk_auth').textContent=CAPS.auth=='tacacs'?'TACACS+ sign-in':CAPS.auth=='radius'?'RADIUS sign-in':'';
}
function gateChips(s){
 const v=s.snmpv3||{},a=$('hk_snmpv3');
 if(a){if(v.listening){const n=v.received||0;a.textContent='SNMPv3 traps: '+(n?n+' received':'listening, none yet');a.className='chip '+(n?'ok':'');
   a.title='The Border is listening for authenticated, encrypted SNMPv3 traps from the switch ('+n+' received'+(v.dropped?', '+v.dropped+' rejected':'')+'). None yet is normal on a quiet switch: link events also arrive by syslog.'}
  else{a.textContent='SNMPv3 traps: off';a.className='chip';a.title='No SNMPv3 trap listener is running'+(v.note?' ('+v.note+')':'')+'. Link events still arrive by syslog and RESTCONF.'}}
 const g=s.change_gate||{},c=$('hk_cr');
 if(c){const t=g.state=='external-approval'?['Changes need change-request approval','ok','Production mode: applying a change also needs your change-request system (for example ServiceNow) to approve that exact change.']:
   g.state=='blocked'?['Changes blocked: no approver','bad','Production mode but no change-request hook is configured, so changes are refused.']:
   ['Lab mode: changes need no external approval','warn','Lab mode: a privilege-15 user can propose, approve and apply a change here without an outside change-request system. Use production mode with a hook for real networks.'];
  c.textContent=t[0];c.className='chip '+t[1];c.title=t[2]}
}
function gauge(v,warn,bad){return v==null?'':v>=bad?'var(--bad)':v>=warn?'var(--warn)':'var(--ok)'}
window._pend={};
/* Member answers are Markdown. Show **bold** as bold and "- " lines as bullets instead of raw asterisks (input is escaped first). */
function mdLite(t){return esc(String(t)).replace(/\*\*([^*\n]+)\*\*/g,'<b>$1</b>').replace(/(^|\n)- /g,'$1\u2022 ').replace(/`([^`\n]+)`/g,'<span class=mono>$1</span>')}
window._dsAt=0;
async function dsCheck(){if(Date.now()-window._dsAt<60000||!ST||!ST.user)return;window._dsAt=Date.now();
 try{const r=await fetch('/edge/api/change/datastore',{method:'POST',headers:{'content-type':'application/json'},body:'{}'});if(r.status!=200)return;const d=await r.json();const el=$('dsrow');if(el)el.hidden=d.candidate!==false}catch(e){}}

/* A change just proposed or acted on is shown at once from the server's reply; the cached state list catches up later and then replaces it. */
function mergeChg(list){const out=(list||[]).slice(),have={};out.forEach(c=>have[c.id]=1);Object.keys(window._pend).forEach(id=>{const e=window._pend[id];if(have[id]){if(Date.now()-e.t>1500)delete window._pend[id];else{const i=out.findIndex(c=>c.id==id);out[i]=e.c}}else if(Date.now()-e.t<120000)out.push(e.c);else delete window._pend[id]});return out}
function evHtml(c){const ev=c.evidence;if(!ev||typeof ev!='object')return esc(ev||'');
 const pk=n=>n+' packet'+(n==1?'':'s');
 if(ev.summary||ev.result||ev.read_on_switch){let o='<b>'+esc(ev.summary||ev.result||'')+'</b>';
  if(ev.note)o+='<br>'+esc(ev.note);if(ev.cleanup)o+='<br><span class="'+(ev.capture_point_gone===false||ev.file_gone===false?'bad':'ok')+'">'+esc(ev.cleanup)+'</span>';
  if(ev.decoded_by_switch)o+='<details data-evid="'+esc(c.id)+'"'+((window._chOpen||{})[c.id]?' open':'')+'><summary>'+esc(ev.fold_title||'Decoded by the switch')+'</summary><pre style="white-space:pre-wrap;overflow-wrap:anywhere">'+esc(ev.decoded_by_switch)+(ev.decoded_detail?'\n\n'+esc(ev.decoded_detail):'')+'</pre></details>';
  return o}
 if(ev.reason!=null){return esc(ev.reason)+(ev.packets_in_buffer!=null?' ('+pk(ev.packets_in_buffer)+' were in the capture buffer.)':'')}
 const parts=Object.keys(ev).filter(k=>ev[k]==null||typeof ev[k]!='object').map(k=>k.replace(/_/g,' ')+': '+String(ev[k]).slice(0,200));return esc(parts.join(' \u00b7 '))}
function pendChg(c){if(c&&c.id)window._pend[c.id]={c:c,t:Date.now()}}
function drawChs(s){
$('chs').innerHTML=mergeChg(s.changes).slice().reverse().map(c=>{const b=[];
  if(s.role=='approver'){if(c.state=='proposed')b.push(['approve','Approve']);if(c.state=='approved')b.push(['apply','Apply']);if(c.state=='verified'&&!c.restored&&c.kind!='capture'&&c.kind!='tdr'&&c.kind!='latency')b.push(['rollback','Roll back'])}
  return '<tr><td class=mono style="white-space:nowrap">'+esc(c.id)+'</td><td><span class=tag>'+esc(c.state)+'</span> '+esc(c.operation)+' '+esc(c.target)+'<div class="mut mono" style="overflow-wrap:anywhere">'+esc((c.diff||'').slice(0,2500))+'</div>'+(c.method?'<div class=mut>'+esc(c.method)+'</div>':'')+(c.restored?'<div class=mut><b>Restored from the audit log:</b> the plan text and snapshot name were not kept, so this entry is read-only and cannot be rolled back here.</div>':'')+(c.state=='rolled_back'&&c.rolled_back_at?'<div class=ok><b>Rolled back</b> by '+esc(c.rolled_back_by||'operator')+' at '+esc(new Date(c.rolled_back_at*1000).toLocaleTimeString())+'. The configuration from before this change is back.'+(c.rollback_note?' ('+esc(c.rollback_note)+')':'')+'</div>':c.state=='rolled_back'&&c.rollback_note?'<div class=ok>'+esc(c.rollback_note)+'</div>':(c.reason?'<div class="'+(c.state=='failed'?'bad':'mut')+'"><b>'+esc(c.state=='rolled_back'?'Rolled back':'Failed')+':</b> '+esc(c.reason)+' '+(c.state=='rolled_back'?'':c.switch_changed===false?'<b>Nothing was changed on the switch.</b>':c.switch_changed===null?'<b>The switch may have changed: check it.</b>':'')+'</div>':''))+(c.rollback_check?'<div class="'+(c.rollback_check.ok===false?'bad':'mut')+'">'+esc(c.rollback_check.text)+'</div>':'')+(c.evidence&&c.state!='rolled_back'?'<div class=mut>'+(Array.isArray(c.evidence.missing)&&Array.isArray(c.evidence.unexpected)?(c.evidence.missing.length||c.evidence.unexpected.length?'Check failed: '+(c.evidence.missing.length?'missing from the running configuration: '+esc(c.evidence.missing.join(', '))+'. ':'')+(c.evidence.unexpected.length?'still present but should be gone: '+esc(c.evidence.unexpected.join(', '))+'.':''):'Checked: the expected state is in the running configuration.'):evHtml(c))+'</div>':'')+'</td><td style="white-space:nowrap">'+b.map(x=>'<button style="white-space:nowrap" data-a='+x[0]+' data-id='+esc(c.id)+'>'+x[1]+'</button>').join(' ')+'</td></tr>'}).join('')||'<tr><td class=mut>No changes yet.</td></tr>';}
async function state(){const s=await J('/edge/api/state');ST=s;if(!s.user)return;try{const sg=(s.changes||[]).filter(c=>c.kind=='latency'||c.kind=='capture'||c.kind=='tdr').map(c=>c.id+':'+c.state).join('|');if(window._kindSig!==undefined&&window._kindSig!==sg&&typeof loadExt=='function')loadExt(true);window._kindSig=sg}catch(e){}dsCheck();applyCaps(s.capabilities);ccChip(s.catclaw);gateChips(s);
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
 const upo=$('ifup').checked;const rows=Object.entries(ifs).filter(([n,v])=>n.toLowerCase().includes(fq)&&(!dn||!v.oper.includes('ready'))&&(!upo||v.oper.includes('ready'))).sort();
 $('ifshown').textContent=rows.length+' of '+Object.keys(ifs).length+' shown';
 $('ifn').textContent='('+Object.values(ifs).filter(v=>v.oper.includes('ready')).length+'/'+Object.keys(ifs).length+' up)';
 $('ifs').innerHTML=rows.map(([n,v])=>'<tr><td class=mono>'+esc(n)+'</td><td class="'+(v.oper.includes('ready')?'ok':v.admin.includes('down')?'mut':'bad')+'">'+(v.oper.includes('ready')?'up':v.admin.includes('down')?'admin down':'down')+'</td></tr>').join('');
 drawChs(s);
 $('prop').disabled=s.role!='approver';$('pmsg').textContent=s.role=='approver'?'':'Read-only: your switch privilege does not allow changes.';
 renderMembers();renderModel();
 renderTests();renderProtocols();renderSecurity();$('clock').textContent=new Date().toLocaleTimeString();loadGnmi();loadFed();loadCtr();layoutTick()}
const MANUAL={};const sleep=ms=>new Promise(r=>setTimeout(r,ms));
/* busy(btn,true,label) shows a spinner and the elapsed seconds on the button until busy(btn,false); aria-busy for assistive tech */
/* ONE on-demand run at a time: while any .ondemand button is busy the others are disabled (the server enforces it too: 409 busy_other) */
function lockOthers(on,except){document.querySelectorAll('button.ondemand').forEach(b=>{if(b===except)return;
 if(on){if(b.dataset.locked)return;b.dataset.locked='1';b.dataset.wasdis=b.disabled?'1':'';b.disabled=true;b.title='Another check is running; one at a time protects the box from running out of memory'}   /* idempotent: a 2nd lock must not record our own disable as the original state */
 else{if(!b.dataset.locked)return;b.disabled=b.dataset.wasdis=='1';b.title='';delete b.dataset.wasdis;delete b.dataset.locked}})}
function busy(btn,on,label){if(!btn)return;if(on&&btn._t)return;if(btn.classList.contains('ondemand'))lockOthers(on,btn);if(on){btn.dataset.l=btn.textContent;btn.disabled=true;btn.classList.add('busy');btn.setAttribute('aria-busy','true');const t0=Date.now();const paint=()=>{btn.textContent=(label||'Running')+'\u2026 '+Math.round((Date.now()-t0)/1000)+'s'};paint();btn._t=setInterval(paint,1000)}
 else{clearInterval(btn._t);btn._t=null;btn.disabled=false;btn.classList.remove('busy');btn.removeAttribute('aria-busy');btn.textContent=btn.dataset.l||btn.textContent;const cd=btn.closest('.card');if(cd&&window.layoutTouch)layoutTouch(cd)}}
/* A member check: ask once; for a user-pressed button keep asking (the same job, no force) until the member answers or 4 minutes pass,
   show progress in the card, then refresh the whole page state so every card and 'last run' stamp is current. */
async function memberCall(name,action,body,force,msgId,btnId){const url='/edge/api/member/'+name+'/'+action,btn=btnId?$(btnId):null,msg=msgId?$(msgId):null;
 const post=f=>J(url,{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(Object.assign({},body,{force:!!f}))});
 if(force)busy(btn,true,'Checking');
 try{let d=await post(force);const t0=Date.now();
  if(d&&d.code=='busy_other'){if(msg)msg.textContent=d.message;return d}
  while(force&&d&&d.pending&&Date.now()-t0<240000){if(msg)msg.textContent=(window.STEPPFX&&name=='netbox'?window.STEPPFX+' \u00b7 ':'')+(d.message||'Working')+' \u00b7 waiting for the member';await sleep(3000);d=await post(false)}
  if(force){MANUAL[name]=Date.now()/1000;if(d&&d.pending&&msg)msg.textContent='Still working after 4 minutes; it will appear here when the member finishes.'}
  if(d&&d.checked_at&&!d.pending&&d.checked_at>(MANUAL[name]||0))MANUAL[name]=d.checked_at;   /* any answer newer than the scheduled run hides that run's older status ('fail' beside a good result) */
  return d}
 finally{if(force){busy(btn,false);try{await state()}catch(e){}}}}
function ltTry(d){return d&&d.latest_try&&d.latest_try.at?' \u00b7 latest try at '+new Date(d.latest_try.at*1000).toLocaleTimeString()+" didn't get an answer: "+String(d.latest_try.reason||'no reason recorded').slice(0,140)+'. This is the last real result, not a new one.':''}
async function psirt(force){const d=await memberCall('psirt','check',{},force,'psm',force?'psirtrun':null);if(showNoMember('PSIRT',d,{big:$('psv'),msg:$('psm'),list:$('psl')}))return;if(!d||!d.member)return;
 const st=d.status||'unknown';window._psirtOk=(st=='healthy'||st=='attention');$('psv').textContent=st=='healthy'?'\u2705 Healthy':st=='attention'?'\u26a0\ufe0f Attention':'? Unknown';$('psv').className='big '+(st=='healthy'?'ok':st=='attention'?'warn':'mut');$('psv').style.border='0';
 $('psm').textContent=(d.verdict||d.message||'')+' \u00b7 source: PSIRT member via the Border'+(d.checked_at?' \u00b7 checked '+new Date(d.checked_at*1000).toLocaleTimeString()+(d.cached?' (cached)':''):'')+ltTry(d);
 $('psl').innerHTML=(d.advisories&&d.advisories.length?'':(d.text?'<div class="mut mono" style="white-space:pre-wrap">'+mdLite(String(d.text).slice(0,1200))+'</div>':''))+(d.advisories||[]).slice(0,12).map(a=>'<div class=mut mono>'+esc(a.severity||'?')+' '+(a.cvss||'')+' \u00b7 '+esc(a.id||'')+' \u00b7 fixed in '+esc((a.first_fixed||[]).slice(0,3).join(', ')||'n/a')+'<br>'+esc((a.title||'').slice(0,80))+'</div>').join('')}
$('psirtrun').onclick=()=>psirt(true);
async function cve(force){const d=await memberCall('cve','check',{},force,'cvem',force?'cverun':null);if(showNoMember('CVE',d,{big:$('cvev'),msg:$('cvem'),list:$('cvel')}))return;if(!d||!d.member)return;
 const st=d.status||'unknown';$('cvev').textContent=st=='healthy'?'\u2705 Healthy':st=='attention'?'\u26a0\ufe0f Attention':'? Unknown';$('cvev').className='big '+(st=='healthy'?'ok':st=='attention'?'bad':'warn');$('cvev').style.border='0';
 $('cvem').textContent=(window._psirtOk?'Cisco PSIRT is authoritative for IOS XE advisories; this NVD/CISA view is supplementary. ':'')+(d.verdict||d.message||'')+(d.checked_at?' \u00b7 checked '+new Date(d.checked_at*1000).toLocaleTimeString()+(d.cached?' (cached)':''):'')+ltTry(d);
 $('cvel').innerHTML=(d.text&&!(d.cves||[]).length?'<div class="mut mono" style="white-space:pre-wrap">'+mdLite(String(d.text).slice(0,1200))+'</div>':'')+(d.known_exploited||[]).filter(x=>x.affects_this_release).map(x=>'<div class=bad>'+esc(x.id)+' \u00b7 '+esc(x.name)+'</div>').join('')+(d.cves||[]).map(c=>'<div class=mut mono>'+esc(c.id)+' \u00b7 '+esc(c.severity||'')+' '+(c.score||'')+' \u00b7 '+esc(c.summary.slice(0,90))+'</div>').join('')+((d.notes||[]).map(n=>'<div class=mut>'+esc(n)+'</div>').join(''))}
$('cverun').onclick=()=>cve(true);$('nbrun').onclick=()=>netbox(true);
$('secrun').onclick=async()=>{const b=$('secrun');busy(b,true,'Checking');try{const d=await J('/edge/api/security/run',{method:'POST',headers:{'content-type':'application/json'},body:'{}'});if(d&&d.ok===false&&d.code!='already_running')$('sect').textContent=d.message||'could not run';MANUAL.security=Date.now()/1000;await state()}finally{busy(b,false)}};
async function netbox(force){await nbSync(force);if(force)window.STEPPFX='Step 2 of 2: comparing with the switch';let d;try{d=await memberCall('netbox','drift',{name:ST.hostname||'cat9300'},force,'nbm',force?'nbrun':null)}finally{window.STEPPFX=''}if(showNoMember('NetBox',d,{badge:$('nbbadge'),msg:$('nbm'),list:$('nbl')}))return;if(!d||!d.member)return;
 const b=$('nbbadge');let st,txt='';
 if(d.pending){st=['warn','working'];txt=d.message||''}
 else if(!d.ok){st=['warn',WARM()?'loading':'unavailable'];txt=WARM()?'The first read is still in progress.':(d.message||'')}
 else if(d.source&&d.source.indexOf('member')==0){st=d.status=='healthy'?['ok','in sync']:d.status=='attention'?['bad','out of sync']:['warn','unknown'];txt=(d.verdict||d.message||'')}
 else if(!d.interfaces_intended){st=['warn','not in NetBox'];txt='This switch has no interfaces in NetBox yet, so there is nothing to compare. Add it in NetBox and this card turns green when it matches.'}
 else if(d.in_sync){st=['ok','in sync'];txt=d.interfaces_intended+' interfaces in NetBox match the switch.'}
 else{st=['bad','out of sync'];txt=d.interfaces_intended+' in NetBox, '+d.interfaces_live+' on the switch.'}
 const kc=(NB.view||{}).case;if(kc&&!['not_checked','device_found','member_error','interfaces_missing'].includes(kc.code)){st=[kc.level=='bad'?'bad':'warn',kc.code=='device_missing'?'not in NetBox':kc.code=='device_renamed'?'other name':kc.code=='device_multiple'?'ambiguous':kc.code=='token_missing'||kc.code=='token_invalid'?'token':'NetBox down'];txt=kc.title+'. '+kc.next}
 /* The badge follows the NEWEST comparison. The code-computed drift list (read right after a push) can be newer than the member's narrative; when it is, it decides. */
 const vw=NB.view||{};if(vw.have_snapshot&&vw.device_in_netbox&&vw.checked_at&&(!d.checked_at||vw.checked_at>d.checked_at)){const n=(vw.items||[]).length;st=n?['bad','out of sync']:['ok','in sync'];txt=n?n+' drift item(s) in the newest comparison.':'No drift: NetBox matches the switch (checked '+new Date(vw.checked_at*1000).toLocaleTimeString()+').'}
 if(st[1]=='in sync'||st[1]=='out of sync'){NB.seenDevice=true;nbFirstRow(NB.view)}   /* a comparison exists only if the switch is in NetBox */
 b.textContent=st[1];b.className='chip '+st[0];$('nbm').textContent=txt;
 const nc=(NB.view||{}).counts,old=NB.pushedAt&&(!d.checked_at||d.checked_at*1000<NB.pushedAt);
 $('nbl').innerHTML=(nc&&nc.switch_interfaces!=null?'<div class=mut>Counted by code from the last read: '+esc(nc.switch_interfaces)+' interfaces on the switch'+(nc.netbox_interfaces!=null?', '+esc(nc.netbox_interfaces)+' in NetBox':'')+'. Numbers in the text below were written by the NetBox member and may differ.</div>':'')+(old?'<div class=warn>The text below was written before the push at '+new Date(NB.pushedAt).toLocaleTimeString()+' and is out of date. Press Check now to read NetBox again.</div>':'')+(d.text?'<div class="mut mono" style="white-space:pre-wrap">'+mdLite(String(d.text).slice(0,1200))+'</div>':'')+[['missing on switch',d.missing_on_switch],['not in NetBox',d.not_in_netbox],['state mismatch',d.state_mismatch]].filter(x=>x[1]&&x[1].length).map(x=>'<div class=mut>'+x[0]+':</div>'+x[1].slice(0,8).map(i=>'<div class=mono>'+esc(i)+'</div>').join('')).join('')}
/* ---- NetBox sync (switch wins): select drift -> dry run -> typed confirmation -> apply -> per-item result -> refresh ---- */
const NB={view:null,sel:{},prop:null,res:null};
const nbH={'x-edge-action':'netbox'};
const nbPost=(a,b)=>J('/edge/api/netbox/'+a,{method:'POST',headers:Object.assign({'content-type':'application/json'},nbH),body:JSON.stringify(b||{})});
async function nbGet(){const d=await J('/edge/api/netbox',{headers:nbH});NB.view=d;nbRender();if(NB.pushedAt&&!NB._re){NB._re=1;try{await netbox(false)}finally{NB._re=0}}}
async function nbSnap(){window.STEPPFX='Step 1 of 2: reading NetBox';let r;try{r=await memberCall('netbox','snapshot',{name:ST.hostname||'cat9300'},true,'nbm','nbrun')}finally{window.STEPPFX=''}
 /* a failed snapshot used to be dropped silently, so the sync buttons looked dead: say why, in both places the user looks */
 if(r&&r.ok===false&&r.code!='busy_other'){const why='NetBox could not be read, so there is nothing to sync: '+(r.message||r.code||'the NetBox member did not answer')+' Press Check now to try again.';$('nbpmsg').textContent=why;NB.snapFail=why}else NB.snapFail=''}
async function nbSync(force){if(force){await nbSnap()}await nbGet()}
const nbVal=v=>v==null?'(none)':typeof v=='object'?JSON.stringify(v):String(v);
NB.ob={site:'',role:''};
function nbFirstRow(v){const k=(v||{}).case,r=$('nbfirstrow');if(!r)return;if(NB.seenDevice===true||(v||{}).device_in_netbox){r.hidden=true;return}r.hidden=!((NB.snapFail&&!NB.seenDevice)||!k||['device_missing','not_checked'].includes(k.code))}
function nbCase(v){if(v&&v.case&&v.case.code=='device_found')NB.seenDevice=true;else if(v&&v.case&&v.case.code=='device_missing')NB.seenDevice=false;nbFirstRow(v);const k=v.case,el=$('nbcase');if(!k||['not_checked','device_found'].includes(k.code)){el.innerHTML='';return}
 let h='<div class="banner '+(k.level=='ok'?'ok':k.level=='bad'?'bad':'warn')+'" id=nbcasebox data-case='+esc(k.code)+'><b>'+esc(k.title)+'</b><div>'+esc(k.message)+'</div><div class=mut>Next: '+esc(k.next)+'</div></div>';
 if(k.matches&&k.matches.length)h+='<div class=mut>NetBox has these (nothing was chosen for you):</div>'+k.matches.map(m=>'<div class=mono>#'+esc(m.id)+' '+esc(m.name)+(m.serial?' &middot; serial '+esc(m.serial):'')+(m.site?' &middot; site '+esc(m.site):'')+'</div>').join('');
 const o=v.onboard;
 if(o){const f=o.facts||{};h+='<div class=mut>From the live switch: hostname <span class=mono>'+esc(f.hostname||'?')+'</span> &middot; model <span class=mono>'+esc(f.model||'?')+'</span> &middot; serial <span class=mono>'+esc(f.serial||'?')+'</span></div>';
  if(o.problem)h+='<div class=bad>Cannot plan: '+esc(o.problem)+'. Names come from the switch and are never invented.</div>';
  else{h+='<div class=mut>First-time onboarding would create, in this order (existing objects are reused, never changed):</div><ol class=mono>'+(o.preview||[]).map(x=>'<li>'+esc(x.verb)+' '+esc(x.field)+' '+esc(x.object)+'</li>').join('')+'</ol>';
   const ch=o.choices||{};h+='<div class=row><label class=mut for=nbobsite>Site</label><input id=nbobsite list=nbsites size=18 autocomplete=off value="'+esc(NB.ob.site)+'"><datalist id=nbsites>'+(ch.sites||[]).map(x=>'<option value="'+esc(x)+'">').join('')+'</datalist>'
    +'<label class=mut for=nbobrole>Role</label><input id=nbobrole list=nbroles size=18 autocomplete=off value="'+esc(NB.ob.role)+'"><datalist id=nbroles>'+(ch.roles||[]).map(x=>'<option value="'+esc(x)+'">').join('')+'</datalist>'
    +'<button class=p id=nbob>Propose onboarding plan</button></div><div class=mut>Anyone signed in can propose; only a privilege-15 user can approve and apply.</div>'}}
 el.innerHTML=h}
$('nbcase').oninput=e=>{if(e.target.id=='nbobsite')NB.ob.site=e.target.value;if(e.target.id=='nbobrole')NB.ob.role=e.target.value};
$('nbcase').onclick=async e=>{if(e.target.id!='nbob')return;const b=e.target;if(!NB.ob.site.trim()||!NB.ob.role.trim()){$('nbpmsg').textContent='Choose a site and a role for the new device.';return}
 busy(b,true,'Planning');try{const r=await nbPost('onboard',{site:NB.ob.site.trim(),role:NB.ob.role.trim()});$('nbpmsg').textContent=r.ok?'Onboarding plan ready: nothing has been created yet.':(r.message||'refused');if(r.ok)nbShow(r.proposal)}finally{busy(b,false)}};
function nbRender(){const v=NB.view||{};nbCase(v);if(!v.items)return;const ro=ST.role!='approver';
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
$('nbfirst').onclick=async()=>{const m=$('nbpmsg'),go=()=>{const f=$('nbobsite');if(f){f.scrollIntoView({behavior:'smooth',block:'center'});f.focus();m.textContent='Choose a Site and a Role, then press Propose onboarding plan. That shows a dry run; nothing is written yet.';return true}return false};
 if(go())return;m.textContent='Reading NetBox and the switch\u2026';await netbox(true);if(!go()){const k=(NB.view||{}).case||{};m.textContent=NB.snapFail||(k.code=='device_found'?'This switch is already in NetBox, so there is nothing to onboard. Use the drift list below to sync differences.':k.title?k.title+'. '+(k.next||''):'NetBox did not report that this switch is missing. Press Check now and read the message above.')}};
$('nbsel').onclick=()=>{const v=NB.view||{},its=(v.items||[]);let n=0;let skipped=0;its.forEach(i=>{if(i.recommended=='push'){NB.sel[i.id]={on:true,dir:'push',c2:false};n++}else if(i.push.available&&i.push.second_confirm)skipped++});window._nbSkipped=skipped;nbRender();
 $('nbpmsg').textContent=!its.length?(NB.snapFail||'No drift items to select yet. Press Check now: it reads NetBox first, then lists what differs.'):n?n+' recommended item(s) selected'+(window._nbSkipped?' ('+window._nbSkipped+' item(s) that would mark an interface offline in NetBox were left out on purpose: select them yourself if you want that)':'')+'. Press Preview to see exactly what would change (a dry run; nothing is changed).':'None of the '+its.length+' item(s) can be pushed automatically.'};
function nbPropHtml(p){const pv=(p.preview||[]).map(x=>'<tr><td><span class=tag>'+esc(x.direction)+'</span></td><td class=mono>'+esc(x.side)+' '+esc(x.verb)+' '+esc(x.object_type)+(x.id!=null?' #'+esc(x.id):'')+'</td><td class=mono>'+esc(x.object)+' '+esc(x.field)+'</td><td class=mono>'+esc(nbVal(x.before))+' &rarr; '+esc(nbVal(x.after))+'</td></tr>').join('');
 const sk=(p.skipped||[]).map(x=>'<div class=mut>skipped '+esc(x.object)+': '+esc(x.reason)+'</div>').join('');
 const allFailed=(p.results||[]).length>0&&(p.results||[]).every(r=>r.status=='failed'),sameWhy=allFailed&&new Set(p.results.map(r=>r.detail)).size==1;
 const rs=allFailed&&sameWhy?'<div class=bad><b>Nothing was written to NetBox.</b> '+esc(p.results[0].detail)+' <span class=mut>(same reason for all '+p.results.length+' items)</span></div>':(p.results||[]).map(r=>'<div class="'+(r.status=='ok'?'ok':r.status=='failed'?'bad':'mut')+'">'+esc(r.status)+' &middot; '+esc(r.object)+' ('+esc(r.direction)+'): '+esc(r.detail)+(r.change_id?' ['+esc(r.change_id)+']':'')+'</div>').join('');
 let act='';const ob=p.kind=='onboard';
 if((p.state=='proposed'||p.state=='approved')&&ST.role!='approver')act='<div class=mut>Waiting for a privilege-15 user to approve. Proposing does not change NetBox.</div>';
 else if(p.state=='proposed'||p.state=='approved'){act='<div class=row><label class=mut for=nbconf>Type the number of items ('+esc(p.confirm_expected)+') to confirm</label><input id=nbconf size=6 autocomplete=off><button class=p id=nbapply>Approve and apply '+esc(p.confirm_expected)+' item(s)</button></div>'}
 if(p.state=='applied'&&p.rollback_available&&ST.role=='approver')act='<div class=row><button id=nbrb>'+(ob?'Roll back (deletes only the objects this plan created)':'Roll back this sync')+'</button></div>';
 return '<div class=banner><b>'+(ob?'First-time onboarding plan':'Dry run')+'</b> '+esc(p.id)+' &middot; <span class=tag>'+esc(p.outcome=='nothing_written'?'apply failed, nothing written':p.state)+'</span> &middot; plan '+esc((p.plan_hash||'').slice(0,12))+'<table><tbody>'+pv+'</tbody></table>'+sk+'</div>'+act+(rs?'<div class=banner>'+rs+'</div>':'')}
function nbShow(p){NB.prop=p;const box=$('nbprop'),html=nbPropHtml(p);
 /* Re-render only when the proposal actually changed, and keep the scroll position and the typed confirmation: a refresh that moved the Approve button under the pointer made it easy to click the wrong thing. */
 const keyOf=h=>h.replace(/measured [^<]*/g,'');
 if(box._k!==keyOf(html)){const y=window.scrollY,typed=($('nbconf')||{}).value;box.innerHTML=html;box._k=keyOf(html);if($('nbconf')&&typed)$('nbconf').value=typed;window.scrollTo(0,y)}
 const a=$('nbapply');if(a)a.onclick=nbApply;const r=$('nbrb');if(r)r.onclick=nbRollback}
$('nbprev').onclick=async()=>{const items=Object.entries(NB.sel).filter(x=>x[1].on).map(x=>({id:x[0],direction:x[1].dir||'push',confirm2:!!x[1].c2}));
 if(!items.length){$('nbpmsg').textContent=(NB.view&&(NB.view.items||[]).length)?'Select at least one drift item first (or press Select all recommended).':(NB.snapFail||'Nothing to preview yet. Press Check now first: it reads NetBox, then lists what differs.');return}
 const b=$('nbprev');busy(b,true,'Planning');try{const r=await nbPost('propose',{items});$('nbpmsg').textContent=r.ok?'Dry run ready: nothing has been changed yet.':(r.message||'refused');if(r.ok)nbShow(r.proposal)}finally{busy(b,false)}};
async function nbApply(){const p=NB.prop,b=$('nbapply'),c=$('nbconf').value;if(!p)return;busy(b,true,'Applying '+(p.confirm_expected||'')+' item(s), about '+Math.max(1,Math.round((+p.confirm_expected||1)*14/60))+' min');
 try{let r=await nbPost('approve',{id:p.id});if(!r.ok){$('nbpmsg').textContent=r.message||'refused';return}
  r=await nbPost('apply',{id:p.id,confirm:c});if(!r.ok){$('nbpmsg').textContent=r.message||'refused';return}
  nbShow(r.proposal);NB.pushedAt=Date.now();{const bd=$('nbbadge');bd.textContent='re-checking';bd.className='chip warn';$('nbm').textContent='Applied. Reading NetBox again to confirm; the old comparison no longer applies.'}$('nbpmsg').textContent='Done. Refreshing the drift from NetBox\u2026';NB.sel={};
  await memberCall('netbox','snapshot',{name:ST.hostname||'cat9300'},true,'nbpmsg',null);await nbGet();$('nbpmsg').textContent='Applied; drift refreshed.'}
 finally{busy(b,false)}}
async function nbRollback(){const p=NB.prop,b=$('nbrb');if(!p||!confirm(p.kind=='onboard'?'Delete ONLY the NetBox objects this onboarding created (by recorded id)?':'Roll back this NetBox sync using the recorded old values?'))return;busy(b,true,'Rolling back');
 try{const r=await nbPost('rollback',{id:p.id,confirm:'rollback'});$('nbpmsg').textContent=r.ok?'Rolled back.':(r.message||'refused');if(r.ok){nbShow(r.proposal);await memberCall('netbox','snapshot',{name:ST.hostname||'cat9300'},true,'nbpmsg',null);await nbGet()}}
 finally{busy(b,false)}}
async function runTests(ids){$('testm').textContent='Running\u2026';busy($('testrun'),true,'Running');
 try{const d=await J('/edge/api/tests',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({tests:ids})});
 if(!d.results||d.ok===false){$('testm').textContent=d.message||'No result';return}
 const at=d.ran_at||Date.now()/1000;(ST.tests||[]).forEach(t=>{const v=d.results[t.id];if(v)t.last={status:v.status,detail:v.detail,at:at}});renderTests(true);
 $('testm').textContent='Engine: '+d.engine+' \u00b7 '+new Date(at*1000).toLocaleTimeString()+(d.note?' \u00b7 '+d.note:'')}
 finally{busy($('testrun'),false);MANUAL.pyats=Date.now()/1000;try{await state()}catch(e){}}}
function ago(t){const s=Math.max(0,Math.round(Date.now()/1000-t));return s<90?s+'s ago':s<5400?Math.round(s/60)+' min ago':Math.round(s/3600)+' h ago'}
function renderTests(force){const T=ST.tests||[],sel=$('testsel');renderLastTests();
 if(sel.dataset.n!=T.length){const keep=sel.value;sel.dataset.n=T.length;sel.innerHTML='<option value="">All tests ('+T.length+')</option>'+T.map(t=>'<option value="'+esc(t.id)+'">'+esc(t.title)+'</option>').join('');sel.value=keep||''}
 const TV=TF?T.filter(t=>tstat(t)==TF):T;
 $('testfilt').innerHTML=tfChips();
 $('tests').innerHTML=(TF?'<div class=mut style="margin-bottom:.3rem">Showing '+esc(TF=='none'?'not run':TF)+' only ('+TV.length+'). Click the chip again to show all.</div>':'')+'<table><tbody>'+TV.map(t=>{const l=t.last,c=!l?'':l.status=='pass'?'ok':l.status=='warn'?'warn':l.status=='unknown'?'mut':'bad';
  return '<tr><td>'+esc(t.title)+'</td><td>'+(l?'<span class="chip '+c+'">'+esc(l.status)+'</span>':'<span class="chip mut">not run yet</span>')+'</td><td class=mut>'+(l?esc(l.detail||'')+' \u00b7 '+ago(l.at)+(l.baseline?' \u00b7 baseline at start':''):'')+'</td></tr>'}).join('')+'</tbody></table>'}
let TF='';
let TN={pass:0,warn:0,fail:0,unknown:0,none:0},TT=0;
function tfChips(){const n=TN,T={length:TT};return [['pass','ok'],['warn','warn'],['fail','bad'],['unknown','mut'],['none','mut']].map(a=>'<button type=button class="chip '+a[1]+'" data-tf="'+a[0]+'" aria-pressed="'+(TF==a[0])+'" title="Show only '+(a[0]=='none'?'not run':a[0])+' tests" style="cursor:pointer;border:0;font:inherit;'+(TF==a[0]?'outline:2px solid currentColor;':TF?'opacity:.55;':'')+'">'+(a[0]=='none'?'not run':a[0])+' '+n[a[0]]+'</button>').join('')+'<span class=mut>of '+T.length+' tests</span>'}
function tstat(t){return t.last?(['pass','warn','fail'].includes(t.last.status)?t.last.status:'unknown'):'none'}
function gpath(p){const o=(p&&typeof p=='object')?p:{path:p},raw=String(o.path||o.xpath||o.name||'').replace(/^rfc7951:/,''),iv=o.interval_s||o.interval;
 const L=[['interfaces-oper','Interface counters'],['process-cpu','CPU load'],['memory-oper','Memory use'],['environment','Temperature and power sensors'],['platform','Hardware platform'],['bgp','BGP'],['ospf','OSPF'],['isis','IS-IS'],['arp','ARP table'],['cdp','CDP neighbours'],['lldp','LLDP neighbours'],['stp','Spanning tree'],['mac','MAC table']].find(a=>raw.toLowerCase().includes(a[0]));
 const name=L?L[1]:(raw.split('/').filter(Boolean).pop()||'path');
 return '<div style="margin:.15rem 0"><b>'+esc(name)+'</b>'+(iv?' <span class=mut>every '+esc(iv)+'s</span>':'')+'<div class="mut mono" style="font-size:.78em;word-break:break-all">'+esc(raw)+'</div></div>'}
function renderLastTests(){const T=ST.tests||[],n={pass:0,warn:0,fail:0,unknown:0,none:0};let last=0;
 T.forEach(t=>{const l=t.last;if(!l){n.none++;return}n[l.status in n?l.status:'unknown']++;if(l.at>last)last=l.at});
 TN=n;TT=T.length;$('testsum').innerHTML=tfChips();
 const rank={fail:0,warn:1,unknown:2,pass:4};const bad=(TF?T.filter(t=>tstat(t)==TF):T.filter(t=>t.last&&t.last.status!='pass')).sort((a,b)=>(rank[a.last.status]??3)-(rank[b.last.status]??3));
 $('testneeds').innerHTML=bad.length?'<table><tbody>'+bad.map(t=>{const L=t.last||{status:'not run',detail:''};return '<tr><td>'+esc(t.title)+'</td><td><span class="chip '+(L.status=='pass'?'ok':L.status=='warn'?'warn':L.status=='fail'?'bad':'mut')+'">'+esc(L.status)+'</span></td><td class=mut>'+esc(L.detail||'')+'</td></tr>'}).join('')+'</tbody></table>':(last?'<div class=mut>Nothing needs attention in the last results.</div>':'<div class=mut>No results yet: the first full run starts about 30 seconds after the app starts.</div>');
 $('testwhen').textContent=last?'Most recent result '+ago(last):''}
const tfClick=e=>{const b=e.target.closest&&e.target.closest('[data-tf]');if(!b)return;TF=TF==b.dataset.tf?'':b.dataset.tf;renderTests()};$('testsum').onclick=tfClick;$('testfilt').onclick=tfClick;
$('testrun').onclick=()=>{const v=$('testsel').value;runTests(v?[v]:null)};
function renderMembers(){const sc=(CAPS.schedules||{});
 $('mem2').innerHTML='<table><tbody>'+(CAPS.members||[]).map(m=>{const x=sc[m.name]||{};const ok=m.state=='ready'||m.state=='running';const bad=m.state=='failed';
  return '<tr><td><b>'+esc(m.name)+'</b></td><td>'+(m.mode?'<span class=tag>'+esc(m.mode)+'</span>':'')+'</td><td><span class="chip '+(bad?'bad':ok?'ok':'warn')+'">'+esc(m.state)+'</span></td><td class=mut>'+esc(m.last_result||x.summary||'')+(x.last_run_at?' \u00b7 '+ago(x.last_run_at):'')+'</td><td class="mut mono">'+(m.rss_mb!=null?esc(m.rss_mb)+' MB':'')+'</td><td>'+(/^(cve|psirt|netbox|pyats)$/.test(m.name)?'<button type=button class=whybtn data-why="'+esc(m.name)+'" aria-label="Why is '+esc(m.name)+' '+esc(m.state)+'?">Why?</button>':'')+'</td></tr>'}).join('')+'</tbody></table>'}
function renderSecurity(){const x=ST.security||{};const c=x.chip||'amber';const e=$('secchip');
 e.textContent=({green:'green \u00b7 all pass',amber:'amber',red:'red'}[c]||c)+(x.counts?' \u00b7 '+['fail','warn','unknown'].filter(k=>x.counts[k]).map(k=>x.counts[k]+' '+k).join(', '):'');
 e.className='chip '+(c=='green'?'ok':c=='red'?'bad':'warn');
 $('sect').textContent=x.last_run?'last run '+new Date(x.last_run*1000).toLocaleTimeString():(x.note||'not run yet');
 const ck=x.checks||[],SF=['all','fail','warn','unknown','pass'],cnt=f=>f=='all'?ck.length:ck.filter(k=>k.status==f).length;let cf=PREF('secfilter','all');if(!SF.includes(cf))cf='all';
 $('secf').innerHTML=SF.map(f=>'<button type=button class="chipbtn'+(f==cf?' on':'')+'" data-sf='+f+' aria-pressed='+(f==cf)+'>'+f[0].toUpperCase()+f.slice(1)+' ('+cnt(f)+')</button>').join('');
 $('secl').innerHTML=ck.filter(k=>cf=='all'||k.status==cf).map(k=>'<div class=row><span class="chip '+(k.status=='pass'?'ok':k.status=='fail'?'bad':'warn')+'">'+esc(k.status)+'</span><b>'+esc(k.title)+'</b><div class=mut style="flex-basis:100%">'+esc(k.evidence)+'</div></div>').join('')||'<div class=mut>No checks match this filter.</div>'}
$('secf').onclick=e=>{const b=e.target.closest('button[data-sf]');if(!b)return;setPref('secfilter',b.dataset.sf);renderSecurity()};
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
  if(r)return '<div class="card c12" data-cap="protocols.'+k+'"><h2>'+PN[k]+' <span class="chip '+VC[r.verdict]+'">'+esc(r.verdict)+'</span> <button type=button class=whybtn data-why="routing:'+esc(k)+'" aria-label="Why is '+esc(PN[k])+' '+esc(r.verdict)+'?">Why?</button></h2><div class="banner '+VC[r.verdict]+'">'+esc(r.reason)+'</div>'+
   '<div class=cols><div class=col><h3>NEIGHBOUR VIEW \u00b7 what NetClaw learns as a neighbour</h3>'+rview(r.neighbour_view)+'</div><div class=col><h3>INTERNAL VIEW \u00b7 the switch\'s own tables</h3>'+rview(r.internal_view)+'</div></div>'+
   '<h3 class=mut style="font-size:.8rem;margin:.6rem 0 .2rem">WHAT DISAGREES OR IS BAD</h3>'+rfinds(r.findings)+'</div>';
  const v=p[k];if(!v)return '';const bad=v.total-v.up;
  return '<div class="card c4" data-cap="protocols.'+k+'"><h2>'+PN[k]+' <span class="chip '+(v.total&&!bad?'ok':v.total?'bad':'warn')+'">'+v.up+'/'+v.total+' neighbours up</span> <button type=button class=whybtn data-why="routing:'+esc(k)+'" aria-label="Why? Explain the '+esc(PN[k])+' card and ask NetClaw about it">Why?</button></h2>'+
  (v.neighbors.length?'<table><tbody>'+v.neighbors.map(n=>'<tr><td class=mono>'+esc(n.id)+'</td><td class="'+(n.up?'ok':'bad')+'">'+esc(n.state)+'</td><td class=mut>'+esc(n.detail||'')+'</td></tr>').join('')+'</tbody></table>':'<div class=mut>Configured, no neighbours yet.</div>')+'</div>'}).join('');
 if($('protos').dataset.h!==h){$('protos').dataset.h=h;$('protos').innerHTML=h;$('protos').querySelectorAll('.card').forEach(c=>c.dataset.sec='routing')}
 const ks=Object.keys(PN).filter(k=>R[k]&&capOn('protocols.'+k));
 $('rhl').innerHTML=ks.map(k=>'<div class=row><span class="chip '+VC[R[k].verdict]+'" style="min-width:5.5rem;text-align:center">'+PN[k]+'</span><b class="'+VC[R[k].verdict]+'">'+esc(R[k].verdict)+'</b><span class=mut>'+esc(R[k].reason)+'</span><button type=button class=whybtn data-why="routing:'+esc(k)+'" aria-label="Why is '+esc(PN[k])+' '+esc(R[k].verdict)+'?">Why?</button></div>').join('');
 const t=ks.map(k=>R[k].checked_at).filter(Boolean);$('rht').textContent=t.length?'checked '+new Date(Math.max(...t)*1000).toLocaleTimeString():''}
async function events(){const d=await J('/edge/api/events?n=80&sev='+$('sev').value+($('q').value?'&q='+encodeURIComponent($('q').value):''));if(!d.events)return;
 $('evn').textContent='('+d.stats.stored+' stored, 24h)';
 $('evs').innerHTML=d.events.slice().reverse().map(e=>'<tr><td class=mut mono>'+new Date(e.received_at*1000).toLocaleTimeString()+'</td><td class=sev-'+esc(e.severity_name)+'>'+esc(e.severity_name)+'</td><td class=mut>'+esc(e.source_feed)+'</td><td class=mono>'+esc(e.message.slice(0,170))+'</td></tr>').join('')}
const xml=(op,t,n,d)=>'<config xmlns="urn:ietf:params:xml:ns:netconf:base:1.0"><native xmlns="http://cisco.com/ns/yang/Cisco-IOS-XE-native"><interface><'+t+(op=='delete'?' xmlns:nc="urn:ietf:params:xml:ns:netconf:base:1.0" nc:operation="delete"':'')+'><name>'+n+'</name>'+(op=='delete'?'':'<description>'+d.replace(/&/g,'&amp;').replace(/</g,'&lt;')+'</description>')+'</'+t+'></interface></native></config>';
$('prop').onclick=async()=>{const op=$('op').value,t=$('it').value,n=$('inm').value.trim(),d=$('idesc').value||'netclaw-edge';if(!n){$('pmsg').textContent='Enter an interface name.';return}
 const target='interface '+t+n;const body={operation:op,target,diff:op+' '+target+(op=='delete'?'':' description "'+d+'"'),netconf:xml(op,t,n,d),
  expect_present:op=='delete'?[]:[target],expect_absent:op=='delete'?[target]:[]};
 const r=await J('/edge/api/change/propose',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(body)});
 if(r.ok)pendChg(r.change);$('pmsg').textContent=r.ok?'Proposed '+r.change.id+(r.change.protected?' (protected: needs elevated approval)':''):(r.message||'refused');if(r.ok&&ST)ST.changes=mergeChg(ST.changes);state()};
$('dsprop').onclick=async()=>{const b=$('dsprop');b.disabled=true;try{const r=await J('/edge/api/change/datastore_propose',{method:'POST',headers:{'content-type':'application/json'},body:'{}'});if(r.ok){pendChg(r.change);$('dsmsg').textContent='Proposed '+r.change.id+'. Approve and apply it in the list below.';if(ST)ST.changes=mergeChg(ST.changes);state()}else $('dsmsg').textContent=r.message||'refused'}finally{b.disabled=false}};
$('chs').addEventListener('toggle',e=>{const d=e.target;if(d&&d.dataset&&d.dataset.evid){window._chOpen=window._chOpen||{};window._chOpen[d.dataset.evid]=d.open}},true);
$('chs').onclick=async e=>{const b=e.target.closest('button');if(!b)return;b.disabled=true;
 const ch=mergeChg(ST&&ST.changes).find(c=>c.id==b.dataset.id)||{},body={id:b.dataset.id};
 if(b.dataset.a=='approve'&&ch.protected){if(!confirm('This changes a protected setting ('+ch.target+'). Approve it with elevated approval?')){b.disabled=false;return}body.elevated=true}
 let r=await J('/edge/api/change/'+b.dataset.a,{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(body)});
 if(!r.ok&&b.dataset.a=='rollback'&&/ALSO undo/.test(r.message||'')){if(confirm(r.message)){body.acknowledge=true;r=await J('/edge/api/change/rollback',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(body)})}}
 if(r.ok){pendChg(r.change);window._dsAt=0}$('pmsg').textContent=r.ok?b.dataset.a+' → '+r.change.state:(r.message||'refused');if(r.ok&&ST){ST.changes=mergeChg(ST.changes);drawChs(ST)}state()};
['q','sev'].forEach(i=>$(i).oninput=events);$('ifup').checked=PREF('ifup','0')=='1';$('ifup').onchange=()=>setPref('ifup',$('ifup').checked?1:0);['ifq','ifdown','ifup'].forEach(i=>$(i).oninput=state);

/* ---- Model card ---- */
function renderModel(){const M=CAPS.model;if(!M||!M.border)return;
 const rows=[M.border].concat(M.members||[]);
 $('mrows').innerHTML=rows.map(r=>{const eff=r.in_effect;const lt=r.last_test;
  const live=r.role=='border'?r.state:(r.state+(r.mode?' \u00b7 '+r.mode:''));const okc=['running','ready'].includes(r.state)?'ok':(r.state=='failed'||r.state=='not running')?'bad':'warn';
  return '<tr><td><b>'+esc(r.role=='border'?'Border':'Member '+r.name)+'</b></td><td>'+esc(r.provider_label)+'</td><td class=mono>'+esc(r.model)+'</td>'+
  '<td class=mut>'+esc(r.source)+'</td><td><span class="chip '+okc+'">'+esc(live)+'</span> '+(eff===false?'<span class="chip warn" title="'+esc('Running with '+(r.staged||'unknown')+'; waiting for a restart')+'">pending restart</span>':eff===true?'<span class="chip ok">in effect</span>':'<span class="chip">not staged yet</span>')+'</td>'+
  '<td class=mut>'+(lt?esc((lt.ok?'test passed ':'test failed ')+ago(lt.at)):'no test recorded')+(r.last_run_at?'<br>member ran '+esc(ago(r.last_run_at)):'')+'</td></tr>'}).join('');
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
 ids.forEach(i=>{fillSug(i);$('mp_'+i).onchange=()=>fillSug(i)});renderProps();renderQuick()}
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

/* one-step box (lab, privilege 15): provider + write-only key + model, Test, Apply, Revert */
function qfill(){const p=$('qp').value,P=(MC.quick.providers||{})[p]||{},k=P.key||{};$('qsug').innerHTML=((MC.suggestions||{})[p]||[]).map(x=>'<option value="'+esc(x)+'">').join('');
 $('qhost').innerHTML=P.allowed===false?'<span class=warn>'+esc(P.host)+' is NOT on the egress allow-list; the owner must allow it on the workstation and in edge.env.</span>':esc(P.host||'');
 $('qks').textContent=k.set?'key stored':'no key'}
function qselt(){const F=MC.facts,t=$('qt').value;const cur=t=='border'?F.border.model:t=='member_default'?F.shared_default.model:(F.members.find(m=>m.name==t)||{}).model||'';const [p,i]=splitM(cur);if(MC.quick.providers[p])$('qp').value=p;$('qm').value=i;qfill()}
function renderQuick(){const q=MC.quick,F=MC.facts;const on=q&&q.enabled;$('qbox').hidden=!on;$('mold').hidden=!!on;if(!on)return;
 const keep=$('qt').value;$('qt').innerHTML='<option value=border>Border</option><option value=member_default>Shared member default</option>'+F.members.map(m=>'<option value="'+esc(m.name)+'">Member '+esc(m.name)+'</option>').join('');if(keep)$('qt').value=keep;
 $('qp').innerHTML=Object.keys(q.providers).map(p=>'<option value="'+p+'">'+esc(p)+'</option>').join('');qselt();
 $('qrevert').hidden=!q.revert;if(q.revert)$('qrevert').textContent='Revert '+q.revert.target+' to '+q.revert.from}
function qbody(){return {target:$('qt').value,provider:$('qp').value,model:$('qm').value.trim(),api_key:$('qk').value||undefined,without_test:$('qnt').checked}}
$('qt').onchange=()=>{if(MC)qselt()};$('qp').onchange=()=>{if(MC)qfill()};
$('qtest').onclick=async()=>{if(!MC)return;$('qmsg').textContent='Testing (one tiny call)\u2026';const d=await MH('/edge/api/model/qtest',qbody());
 $('qmsg').textContent=d.ok?(d.test.ok?'PASS':'FAIL')+' \u2014 '+d.test.detail+' ('+d.test.latency_ms+' ms)'+(d.test.warning?' \u26a0 '+d.test.warning:''):(d.message||'refused')};
$('qapply').onclick=async()=>{if(!MC)return;$('qmsg').textContent='Applying\u2026';const d=await MH('/edge/api/model/qapply',qbody());$('qk').value='';
 $('qmsg').textContent=d.ok?'Applied '+d.change.target+': '+d.change.from+' \u2192 '+d.change.to+'. '+d.change.restart.detail:(d.message||'refused');if(d.ok){await loadModelCfg();state()}};
$('qrevert').onclick=async()=>{const d=await MH('/edge/api/model/qrevert',{});$('qmsg').textContent=d.ok?'Reverted. '+d.change.restart.detail:(d.message||'refused');if(d.ok){await loadModelCfg();state()}};
CAP_LOADERS.model=()=>{if(ST.role=='approver')loadModelCfg();else $('mmsg').textContent='You are signed in as '+(ST.user||'a read-only user')+' (not privilege 15). Changing the model needs a privilege-15 sign-in; in lab mode that sign-in gets the one-step box (Test, Apply, Revert) instead of this gated flow.'};
CAP_LOADERS.psirt=psirt;CAP_LOADERS.cve=cve;CAP_LOADERS.netbox=netbox;
setInterval(()=>{if(capOn('netbox'))netbox()},30000);setInterval(()=>{if(capOn('psirt'))psirt()},3600000);setInterval(()=>{if(capOn('cve'))cve()},3600000);
function hintScrolls(){document.querySelectorAll('.scroll').forEach(e=>{let h=e.nextElementSibling;if(!h||!h.classList||!h.classList.contains('morehint')){h=document.createElement('div');h.className='morehint';h.hidden=true;e.after(h);h.onclick=()=>{e.scrollBy({top:e.clientHeight*.8,behavior:'smooth'})};e.addEventListener('scroll',hintScrolls,{passive:true})}
 const below=e.scrollHeight-e.clientHeight-e.scrollTop,above=e.scrollTop,more=e.scrollHeight>e.clientHeight+4;
 h.hidden=!more;if(more){const n=Math.max(0,Math.round(below/24));h.textContent=(above>8?'\u2191 earlier above \u00b7 ':'')+(below>8?'\u2193 more below'+(n?' (about '+n+' more rows)':'')+' \u00b7 click or scroll':'end of list')}})}
/* ---- gNMI and Federation cards (read-only; no data is shown as 'no data: reason', never invented) ---- */
const fmtT=t=>t?new Date(t*1000).toLocaleTimeString():'never';
function stampCard(id){const c=$(id);if(c)c.dataset.updatedAt=Date.now()}
let _gn=0,_fd=0;
async function loadGnmi(force){if(!force&&Date.now()-_gn<10000)return;_gn=Date.now();let d;try{d=await J('/edge/api/gnmi')}catch(e){d={available:false,reason:'the Edge service did not answer'}}
 const b=$('gnmib');
 if(!d||!d.available){b.textContent=WARM()?'loading':'no data';b.className='chip warn';$('gnmim').textContent=WARM()?'Warming up: the first read is still in progress.':'no data: '+((d&&d.reason)||'unknown');$('gnmil').innerHTML=d&&d.paths?'<div class=mut>Subscription paths (not streaming):</div>'+d.paths.map(p=>'<div class="mut mono">'+esc(p)+'</div>').join(''):''}
 else{const okf=d.feed_status=='ok';b.textContent=d.last_update?(okf?'streaming':(d.feed_status||'stale')):'no data';b.className='chip '+(okf?'ok':'warn');
  $('gnmim').innerHTML=d.last_update?esc(d.interfaces_streaming)+' interface(s) streaming \u00b7 '+esc(d.paths_with_data)+' path(s) with data \u00b7 last update '+esc(fmtT(d.last_update))+' ('+esc(Math.round(d.age_s))+'s ago)'+(d.gaps?' \u00b7 '+esc(d.gaps)+' gaps':''):'no data: '+esc(d.reason||'no sample received yet');
  $('gnmil').innerHTML=(d.last_error?'<div class=bad>last error: '+esc(d.last_error)+'</div>':'')+'<div class=mut>Subscribed paths'+(d.interval_s?' (every '+esc(d.interval_s)+'s)':'')+':</div>'+(d.paths||[]).map(gpath).join('')}
 $('gnmit').textContent='last run '+new Date().toLocaleTimeString();stampCard('gnmicard')}
async function loadFed(force){if(!force&&Date.now()-_fd<15000)return;_fd=Date.now();let d;try{d=await J('/edge/api/federation')}catch(e){d={available:false,reason:'the Edge service did not answer'}}
 const b=$('fedb');
 if(!d||!d.available){b.textContent=WARM()?'loading':'no data';b.className='chip warn';$('fedm').textContent=WARM()?'Warming up: the first read is still in progress.':'no data: '+((d&&(d.reason||d.error))||'unknown');$('fedl').innerHTML=''}
 else{const ps=d.peers||[],up=ps.filter(p=>p.channel_state=='up').length;b.textContent=up+'/'+ps.length+' channels up';b.className='chip '+(ps.length&&up==ps.length?'ok':ps.length?'warn':'');
  $('fedm').innerHTML='Identity <span class=mono>'+esc(d.identity||'unknown')+'</span> \u00b7 certificate mode <b>'+esc(d.cert_mode||'unknown')+'</b>';
  $('fedl').innerHTML=ps.length?'<table><thead><tr><th>Peer</th><th>State</th><th>Channel</th><th>Trust</th><th>Granted</th></tr></thead><tbody>'+ps.map(p=>{const g=p.granted||[];
   return '<tr><td><b>'+esc(p.display_name||p.identity)+'</b><div class="mut mono">'+esc(p.identity||'')+'</div></td><td>'+esc(p.state||'?')+'</td><td><span class="chip '+(p.channel_state=='up'?'ok':'bad')+'">'+esc(p.channel_state||'?')+'</span>'+(p.channel_state!='up'&&p.last_cause?'<div class=mut>'+esc(p.last_cause)+'</div>':'')+'</td><td>'+esc(p.trust_model||'?')+'<div class=mut>verify: '+esc(p.verify_state||'?')+'</div></td><td class="mut mono">'+(g.length?g.map(esc).join(', '):'none')+'</td></tr>'}).join('')+'</tbody></table>':'<div class=mut>No peers.</div>'}
 $('fedt').textContent='last run '+new Date().toLocaleTimeString();stampCard('fedcard')}
async function cardCheck(id,fn){const b=$(id);busy(b,true,'Checking');try{await fn(true)}finally{busy(b,false)}}
$('gnmirun').onclick=()=>cardCheck('gnmirun',loadGnmi);$('fedrun').onclick=()=>cardCheck('fedrun',loadFed);

/* ---- L3 interfaces (show ip interface brief) and Interface counters; read-only ---- */
let L3D=null,_l3=0;
function renderL3(){const d=L3D,b=$('l3b');if(!d)return;
 if(!d.available){b.textContent=WARM()?'loading':'no data';b.className='chip warn';$('l3m').textContent=WARM()?'Warming up: the first read is still in progress.':'no data: '+(d.reason||'unknown');$('l3rows').innerHTML='';return}
 const upo=$('l3up').checked,un=$('l3un').checked;const rs=(d.rows||[]).filter(r=>(un||r.ip!='unassigned')&&(!upo||r.up));
 b.textContent=(d.assigned||0)+' with an IP';b.className='chip ok';
 $('l3m').textContent=rs.length+' of '+(un?d.total:d.assigned)+' shown';
 $('l3rows').innerHTML=rs.map(r=>'<tr><td class=mono>'+esc(r.interface)+'</td><td class=mono>'+esc(r.ip)+'</td><td class="'+(r.up?'ok':/administratively/.test(r.status)?'mut':'bad')+'">'+esc(r.status)+'</td><td class="'+(r.protocol=='up'?'ok':'bad')+'">'+esc(r.protocol)+'</td></tr>').join('')||'<tr><td class=mut colspan=4>Nothing to show with these filters.</td></tr>'}
async function loadL3(force){if(!force&&Date.now()-_l3<60000)return;_l3=Date.now();try{L3D=await J('/edge/api/l3interfaces')}catch(e){L3D={available:false,reason:'the Edge service did not answer'}}
 renderL3();$('l3t').textContent='last run '+new Date().toLocaleTimeString();stampCard('l3card')}
$('l3up').checked=PREF('l3up','1')=='1';$('l3un').checked=PREF('l3un','0')=='1';
$('l3up').onchange=()=>{setPref('l3up',$('l3up').checked?1:0);renderL3()};$('l3un').onchange=()=>{setPref('l3un',$('l3un').checked?1:0);renderL3()};
$('l3run').onclick=()=>cardCheck('l3run',loadL3);CAP_LOADERS.interfaces=()=>loadL3(true);
const fmtB=n=>{if(n==null||n==='')return '-';n=Number(n);if(!isFinite(n))return '-';const u=['B','KiB','MiB','GiB','TiB','PiB'];let i=0;while(n>=1024&&i<u.length-1){n/=1024;i++}return (i?n.toFixed(n>=100?0:n>=10?1:2):n)+' '+u[i]};
const fmtN=n=>n==null?'-':Number(n).toLocaleString();
const CCOLS=[['name','Interface',0],['state','State',0],['in-octets','In octets',1],['out-octets','Out octets',1],['in-errors','In errors',2],['out-errors','Out errors',2],['in-discards','In discards',2],['out-discards','Out discards',2]];
let CTR=null,_ct=0,CPREV={},CROSE={},CSORT=(()=>{try{const x=JSON.parse(PREF('ctrsort','null'));if(x&&typeof x.k=='string')return x}catch(e){}return {k:'name',d:1}})(),CAT=0;
function ctrVal(r,k){return k=='name'?r.name:k=='state'?(r.up?'up':'down'):(r.counters||{})[k]}
function renderCtr(){const d=CTR;if(!d)return;$('ctrh').innerHTML='<tr>'+CCOLS.map(c=>'<th class="srt'+(c[2]?' num':'')+'" data-k="'+c[0]+'" tabindex=0 aria-sort="'+(CSORT.k==c[0]?(CSORT.d>0?'ascending':'descending'):'none')+'">'+c[1]+(CSORT.k==c[0]?(CSORT.d>0?' \u25b2':' \u25bc'):'')+'</th>').join('')+'</tr>';
 if(!d.available){$('ctrm').textContent=WARM()?'Warming up: the first read is still in progress.':'no data: '+(d.reason||'unknown');$('ctrrows').innerHTML='';$('ctrn').textContent='';return}
 $('ctrm').textContent='source: '+(d.source||'?');
 const q=$('ctrq').value.toLowerCase(),upo=$('ctrup').checked;const all=d.rows||[];
 const rs=all.filter(r=>r.name.toLowerCase().includes(q)&&(!upo||r.up)).sort((a,b)=>{const x=ctrVal(a,CSORT.k),y=ctrVal(b,CSORT.k);const nx=x==null,ny=y==null;if(nx||ny)return nx&&ny?0:nx?1:-1;
  const c=(typeof x=='string'&&isNaN(+x)||CSORT.k=='name'||CSORT.k=='state')?String(x).localeCompare(String(y),undefined,{numeric:true}):(Number(x)<Number(y)?-1:Number(x)>Number(y)?1:0);return c*CSORT.d});
 $('ctrn').textContent=rs.length+' of '+all.length+' shown';
 $('ctrrows').innerHTML=rs.map(r=>{const c=r.counters||{};return '<tr'+(CROSE[r.name]?' class=rose title="errors or discards rose since the previous refresh"':'')+'><td class=mono>'+esc(r.name)+'</td><td class="'+(r.up?'ok':'mut')+'">'+(r.up?'up':'down')+'</td><td class="num mono" title="'+esc(fmtN(c['in-octets']))+' octets">'+fmtB(c['in-octets'])+'</td><td class="num mono" title="'+esc(fmtN(c['out-octets']))+' octets">'+fmtB(c['out-octets'])+'</td>'+['in-errors','out-errors','in-discards','out-discards'].map(k=>'<td class="num mono">'+fmtN(c[k])+'</td>').join('')+'</tr>'}).join('')||'<tr><td class=mut colspan=8>Nothing to show with these filters.</td></tr>'}
function ctrDeltas(d){const rose={};(d.rows||[]).forEach(r=>{const c=r.counters||{},p=CPREV[r.name];if(p&&['in-errors','out-errors','in-discards','out-discards'].some(k=>c[k]!=null&&p[k]!=null&&Number(c[k])>Number(p[k])))rose[r.name]=1;CPREV[r.name]=Object.assign({},c)});CROSE=rose}
async function loadCtr(force){if(!capOn('interfaces'))return;if(!force&&Date.now()-_ct<15000)return;_ct=Date.now();let d;try{d=await J('/edge/api/ifcounters')}catch(e){d={available:false,reason:'the Edge service did not answer'}}
 if(d&&d.available&&d.at!==CAT){CAT=d.at;ctrDeltas(d)}CTR=d;renderCtr();$('ctrt').textContent=d&&d.at?'as of '+new Date(d.at*1000).toLocaleTimeString():''}
$('ctrup').checked=PREF('ctrup','0')=='1';$('ctrup').onchange=()=>{setPref('ctrup',$('ctrup').checked?1:0);renderCtr()};$('ctrq').oninput=renderCtr;
$('ctrh').onclick=e=>{const t=e.target.closest('th[data-k]');if(!t)return;const k=t.dataset.k;CSORT=CSORT.k==k?{k,d:-CSORT.d}:{k,d:(k=='name'||k=='state')?1:-1};setPref('ctrsort',JSON.stringify(CSORT));renderCtr()};
$('ctrh').onkeydown=e=>{if(e.key=='Enter'||e.key==' '){e.preventDefault();e.target.click()}};

/* ---- Dashboard layout: lock, dynamic, drag/move, size; client-side only, localStorage key nc.edge.layout.v1 ---- */
const LKEY='nc.edge.layout.v1',SPANS=['c4','c6','c8','c12'],ALLSP=['c3','c4','c6','c8','c12'];
let LAY={locked:true,dynamic:false,order:[],sizes:{}};
try{const x=JSON.parse(localStorage.getItem(LKEY)||'null');if(x&&typeof x=='object'){LAY.locked=x.locked!==false;LAY.dynamic=!!x.dynamic;LAY.order=Array.isArray(x.order)?x.order.filter(i=>typeof i=='string'):[];LAY.sizes=x.sizes&&typeof x.sizes=='object'?x.sizes:{}}}catch(e){}
function laySave(){try{localStorage.setItem(LKEY,JSON.stringify(LAY))}catch(e){}}
const cardsAll=()=>Array.from(document.querySelectorAll('main > .card'));
const cardsVis=()=>cardsAll().filter(c=>!c.hidden);
let DYN=[],_h={},_top=null;
function layInit(){cardsAll().forEach((c,i)=>{if(!c.id)c.id='card'+i;c.dataset.defspan=ALLSP.find(x=>c.classList.contains(x))||'c4';c.dataset.updatedAt=Date.now();
  const h=c.querySelector('h2'),t=h?(h.firstChild?h.textContent.split(/[\u00b7(]/)[0].trim():c.id):c.id;
  const ctl=document.createElement('div');ctl.className='lctl';ctl.innerHTML='<span class=lhandle title="Drag to reorder" aria-hidden=true>\u283f</span><button type=button class=lmv data-mv=-1 aria-label="Move '+esc(t)+' earlier">&larr;</button><button type=button class=lmv data-mv=1 aria-label="Move '+esc(t)+' later">&rarr;</button><button type=button class=lsz aria-label="Change size of '+esc(t)+'" title="Cycle width">size</button>';
  c.insertBefore(ctl,c.firstChild);
  const hd=ctl.querySelector('.lhandle');hd.onpointerdown=()=>{if(canManual())c.draggable=true};c.addEventListener('dragend',()=>{c.draggable=false;cardsAll().forEach(x=>x.classList.remove('dragover'))});
  c.addEventListener('dragstart',e=>{if(!canManual()){e.preventDefault();return}try{e.dataTransfer.setData('text/plain',c.id);e.dataTransfer.effectAllowed='move'}catch(x){}window._drag=c.id});
  c.addEventListener('dragover',e=>{if(canManual()&&window._drag&&window._drag!=c.id){e.preventDefault();c.classList.add('dragover')}});c.addEventListener('dragleave',()=>c.classList.remove('dragover'));
  c.addEventListener('drop',e=>{e.preventDefault();c.classList.remove('dragover');if(canManual())dropOn(window._drag,c.id);window._drag=null});
  ctl.onclick=e=>{const b=e.target.closest('button');if(!b||!canManual())return;if(b.dataset.mv)moveCard(c.id,+b.dataset.mv);else if(b.classList.contains('lsz'))cycleSize(c.id)}})}
const canManual=()=>!LAY.locked&&!LAY.dynamic;
function curOrder(){const ids=cardsAll().map(c=>c.id);const o=LAY.order.filter(i=>ids.includes(i));ids.forEach(i=>{if(!o.includes(i))o.push(i)});return o}
function layApply(){const m=document.querySelector('main');const custom=(LAY.dynamic&&!LAY.locked)||LAY.order.length>0;m.classList.toggle('custom',custom);m.classList.toggle('unlocked',!LAY.locked);m.classList.toggle('dyn',LAY.dynamic&&!LAY.locked);
 const ord=LAY.dynamic&&!LAY.locked&&DYN.length?DYN:curOrder();
 cardsAll().forEach(c=>{const i=ord.indexOf(c.id);c.style.order=custom&&i>=0?i+1:'';
  const want=LAY.sizes[c.id]&&SPANS.includes(LAY.sizes[c.id])?LAY.sizes[c.id]:c.dataset.defspan;if(!c.classList.contains(want)){ALLSP.forEach(x=>c.classList.remove(x));c.classList.add(want)}
  const lc=c.querySelector('.lctl');if(lc)lc.querySelectorAll('button').forEach(b=>b.disabled=!canManual());const z=c.querySelector('.lsz');if(z)z.textContent='size '+(c.className.match(/\bc(\d+)\b/)||[,''])[1]+'/12'});
 const lk=$('lk');lk.setAttribute('aria-pressed',LAY.locked?'true':'false');lk.innerHTML=LAY.locked?'&#128274; Locked':'&#128275; Unlocked';
 const dy=$('dy');dy.setAttribute('aria-pressed',LAY.dynamic?'true':'false');dy.textContent='Dynamic: '+(LAY.dynamic?'on':'off');dy.disabled=LAY.locked;
 $('lmsg').textContent=LAY.locked?'':LAY.dynamic?'Dynamic: the most recently updated card moves first; drag is off.':'Drag a card by its handle, or use the arrow buttons.'}
function moveCard(id,dir){const vis=cardsVis().map(c=>c.id),o=curOrder(),i=vis.indexOf(id),j=i+dir;if(i<0||j<0||j>=vis.length)return;
 const a=o.indexOf(id),b=o.indexOf(vis[j]);o.splice(a,1);o.splice(o.indexOf(vis[j])+(dir>0?1:0),0,id);LAY.order=o;laySave();layApply();const f=$(id).querySelector('.lmv[data-mv="'+dir+'"]');if(f&&!f.disabled)f.focus()}
function dropOn(from,to){if(!from||from==to)return;const o=curOrder().filter(i=>i!=from);const k=o.indexOf(to);if(k<0)return;o.splice(k,0,from);LAY.order=o;laySave();layApply()}
function cycleSize(id){const c=$(id);const cur=ALLSP.find(x=>c.classList.contains(x))||'c4';const n=SPANS[(SPANS.indexOf(cur)+1)%SPANS.length];LAY.sizes[id]=n;laySave();layApply()}
window.layoutTouch=c=>{c.dataset.updatedAt=Date.now()};
function cardSig(c){const k=c.cloneNode(true);k.querySelectorAll('[data-sched],.morehint,.lctl,button.busy,.nosig').forEach(x=>x.remove());return k.textContent}
function layoutTick(){cardsAll().forEach(c=>{if(c.dataset.nodyn)return;const s=cardSig(c);if(_h[c.id]!==undefined&&_h[c.id]!==s)c.dataset.updatedAt=Date.now();_h[c.id]=s});
 if(!LAY.dynamic||LAY.locked){return}
 const vis=cardsAll().filter(c=>!c.hidden);const base=curOrder();
 DYN=vis.slice().sort((a,b)=>(+b.dataset.updatedAt-+a.dataset.updatedAt)||(base.indexOf(a.id)-base.indexOf(b.id))).map(c=>c.id).concat(cardsAll().filter(c=>c.hidden).map(c=>c.id));
 layApply();if(DYN[0]&&DYN[0]!==_top){if(_top!==null){const c=$(DYN[0]);c.classList.add('flash');setTimeout(()=>c.classList.remove('flash'),1500)}_top=DYN[0]}}
$('lk').onclick=()=>{LAY.locked=!LAY.locked;laySave();layApply()};
$('dy').onclick=()=>{if(LAY.locked)return;LAY.dynamic=!LAY.dynamic;DYN=[];_top=null;laySave();layApply();layoutTick()};
$('lreset').onclick=()=>{LAY={locked:LAY.locked,dynamic:false,order:[],sizes:{}};DYN=[];laySave();layApply()};
layInit();layApply();
/*EXT_JS*/
state();events();setInterval(state,5000);setInterval(events,4000);setInterval(hintScrolls,1000);

/* ---- side menu, sections, gateway chip, Members tab (spec 9000 UX) ---- */
const SECN=['overview','routing','security','interfaces','telemetry','members','change','model','timeline','all'];
const SECT={overview:['Overview','Everything at a glance'],routing:['Routing','BGP, OSPF, IS-IS and LLDP as this switch sees them'],security:['Security','Advisories, CVEs, posture and on-demand checks'],
 interfaces:['Interfaces and counters','Ports, L3, counters, spanning tree, CDP and hardware'],telemetry:['Telemetry','Feeds, events, gNMI, flows and captures'],
 members:['Members','Who works with this Border, and how to add one'],change:['Change workflow','Propose, approve, apply and roll back'],model:['Model','The LLM behind the Border and each member'],timeline:['Timeline','What changed, and why each verdict is what it is'],all:['All cards','Every card on one page']};
let CURSEC='overview';const NARROW=()=>window.matchMedia('(max-width:900px)').matches;
function setSection(sec,push){if(!SECN.includes(sec))sec='overview';CURSEC=sec;document.body.dataset.sec=sec;setPref('nav.sec',sec);
 document.querySelectorAll('#sidenav a[data-nav]').forEach(a=>{if(a.dataset.nav==sec)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current')});
 $('sectitle').textContent=SECT[sec][0];$('secsub').textContent=SECT[sec][1];document.title='NetClaw Edge \u00b7 '+SECT[sec][0];
 if(push!==false&&location.hash!=='#'+sec)history.replaceState(null,'','#'+sec);
 if(NARROW())navOpen(false);if(sec=='members'||sec=='all')rmem();if(sec=='timeline'||sec=='all')tlLoad();secEmpty()}
function secEmpty(){const n=[...document.querySelectorAll('main .card')].filter(c=>c.offsetParent!==null).length;$('secempty').hidden=n>0}
function navRoute(){const h=decodeURIComponent((location.hash||'').slice(1));
 if(SECN.includes(h))return setSection(h,false);
 const el=h&&document.getElementById(h);if(el&&el.closest('.card')){const c=el.closest('.card');const ss=(c.dataset.sec||'all').split(/\s+/).filter(x=>x!='overview');setSection(ss[0]||'all',false);el.scrollIntoView();return}
 setSection(PREF('nav.sec','overview'),false)}
function navOpen(on){document.body.classList.toggle('navopen',!!on);$('navtoggle').setAttribute('aria-expanded',String(NARROW()?!!on:!document.body.classList.contains('navoff')))}
$('navtoggle').onclick=()=>{if(NARROW()){navOpen(!document.body.classList.contains('navopen'));if(document.body.classList.contains('navopen')){const a=document.querySelector('#sidenav a[aria-current=page]')||document.querySelector('#sidenav a');if(a)a.focus()}}
 else{const off=!document.body.classList.contains('navoff');document.body.classList.toggle('navoff',off);setPref('nav.off',off?'1':'0');
  $('navtoggle').setAttribute('aria-expanded',String(!off));$('navtoggle').setAttribute('aria-label',off?'Show the side menu':'Hide the side menu')}};
$('navback').onclick=()=>navOpen(false);
document.addEventListener('keydown',e=>{if(e.key=='Escape'&&document.body.classList.contains('navopen')){navOpen(false);$('navtoggle').focus()}});
if(PREF('nav.off','0')=='1'&&!NARROW()){document.body.classList.add('navoff');$('navtoggle').setAttribute('aria-expanded','false');$('navtoggle').setAttribute('aria-label','Show the side menu')}
window.addEventListener('hashchange',navRoute);setInterval(secEmpty,2500);
/* ---- Timeline and explanations: built with DOM nodes and textContent only (no HTML string is ever assembled from data) ---- */
function el(tag,attrs,kids){const n=document.createElement(tag);for(const k in (attrs||{})){const v=attrs[k];if(v==null||v===false)continue;if(k=='text')n.textContent=v;else if(k=='class')n.className=v;else n.setAttribute(k,v===true?'':v)}
 (kids||[]).forEach(c=>{if(c!=null&&c!==false)n.appendChild(typeof c=='string'?document.createTextNode(c):c)});return n}
const TONEC={ok:'ok',warn:'warn',bad:'bad',mut:'mut'};
function ccChip(c){const e=$('ccchip'),b=$('ccwhy');if(!c||!c.status){e.hidden=true;b.hidden=true;return}
 const m={green:'ok',yellow:'warn',red:'bad'}[c.status]||'mut';e.hidden=false;b.hidden=false;e.className='chip '+m;e.textContent='CatClaw '+c.status;e.title=c.reason||''}
let WHY_OPENER=null;
function whyClose(){if(ASK.tm){clearInterval(ASK.tm);ASK.tm=null}$('whydrawer').hidden=true;$('whyback').hidden=true;if(WHY_OPENER&&document.contains(WHY_OPENER))WHY_OPENER.focus();WHY_OPENER=null}
function whyList(items){return el('ul',{},(items||[]).map(t=>el('li',{text:String(t)})))}
function whyRender(d){const b=$('whybody');b.textContent='';
 if(!d||d.ok===false){b.appendChild(el('p',{class:'mut',text:(d&&d.message)||'No explanation is available.'}));return}
 $('whytitle').textContent=d.title||'Why?';
 b.appendChild(el('div',{class:'banner '+(TONEC[d.tone]||'mut')},[el('span',{class:'chip '+(TONEC[d.tone]||'mut'),text:String(d.verdict)}),' ',d.reason||'']));
 b.appendChild(el('div',{class:'mut',text:d.measured||''}));
 if((d.checks||[]).length){b.appendChild(el('h3',{text:'The evidence'}));
  d.checks.forEach(c=>b.appendChild(el('div',{class:'wchk '+(TONEC[c.tone]||'mut')},[el('span',{class:'chip '+(TONEC[c.tone]||'mut'),text:String(c.status)}),' ',el('b',{text:c.headline||c.id}),
   c.value?el('div',{class:'mono',text:String(c.value)}):null,(c.how&&c.how.length)?el('div',{class:'how',text:'From: '+c.how.join('; ')}):null])))}
 if((d.values||[]).length){b.appendChild(el('h3',{text:'The real values'}));d.values.forEach(v=>b.appendChild(el('div',{class:'wval'},[el('b',{text:String(v.label)}),el('span',{class:'mono',text:String(v.value)})])))}
 if((d.findings||[]).length){b.appendChild(el('h3',{text:'Findings'}));d.findings.forEach(f=>{const t={critical:'bad',warning:'warn',ok:'ok'}[f.severity]||'mut';b.appendChild(el('div',{class:'wchk '+t},[el('span',{class:'chip '+t,text:String(f.severity)}),' ',el('b',{text:String(f.text)}),f.evidence?el('div',{class:'mono',text:String(f.evidence)}):null]))})}
 if((d.commands||[]).length){b.appendChild(el('h3',{text:'What was read'}));b.appendChild(el('ul',{},d.commands.map(x=>el('li',{},[el('code',{text:String(x)})]))))}
 b.appendChild(el('h3',{text:'What would change this'}));b.appendChild(whyList(d.would_change&&d.would_change.length?d.would_change:['Nothing is needed; it stays like this while the readings stay the same.']));
 askRender(b,d)}
async function openWhy(card,opener){WHY_OPENER=opener||null;$('whytitle').textContent='Why?';$('whybody').textContent='Loading the evidence\u2026';$('whydrawer').hidden=false;$('whyback').hidden=false;$('whyclose').focus();
 let d=null;try{d=await J('/edge/api/explain?card='+encodeURIComponent(card))}catch(e){}whyRender(d)}
/* ---- Ask NetClaw: the evidence is rebuilt on the server from the card id; the browser only sends the card id and an optional question ---- */
const ASK={card:null,busy:false,tm:null,inst:null};
const sleepMs=ms=>new Promise(r=>setTimeout(r,ms));
async function askInst(){if(ASK.inst)return ASK.inst;try{const r=await fetch('/api/runtime',{credentials:'omit'});const j=await r.json();ASK.inst=j.installationId||''}catch(e){ASK.inst=''}return ASK.inst}
function askPara(box,text){String(text).split(/\n{2,}/).forEach(t=>{if(t.trim())box.appendChild(el('p',{text:t.trim()}))})}
function askRender(b,d){ASK.card=d.card;ASK.busy=false;
 b.appendChild(el('h3',{text:'Ask NetClaw'}));
 const go=el('button',{type:'button',id:'askgo',text:'Ask NetClaw to explain this'}),snd=el('button',{type:'button',id:'asksend',text:'Ask'});
 const q=el('textarea',{id:'askq',maxlength:'500',rows:'2','aria-label':'A follow-up question for NetClaw about this card',placeholder:'Ask a follow-up about this card (optional)'});
 const stat=el('div',{class:'askstat mut',id:'askstat',role:'status','aria-live':'polite'}),out=el('div',{id:'askout'});
 b.appendChild(el('div',{class:'askbox'},[el('div',{class:'mut',text:'NetClaw explains the evidence above in plain words. It is read-only: it cannot change anything from here.'}),
  el('div',{class:'askrow'},[go]),q,el('div',{class:'askrow'},[snd]),stat,out]));
 const gate=()=>{const warm=!!(window.NC_WARM&&window.NC_WARM());[go,snd].forEach(x=>x.disabled=warm||ASK.busy);go.textContent=warm?'NetClaw is still getting ready':'Ask NetClaw to explain this';
  if(warm&&!ASK.busy)stat.textContent='NetClaw is still getting ready; the evidence above is already available.'};
 ASK.gate=gate;gate();if(ASK.tm)clearInterval(ASK.tm);ASK.tm=setInterval(()=>{if(!ASK.busy&&ASK.gate===gate){const was=go.disabled;gate();if(was&&!go.disabled&&/getting ready/.test(stat.textContent))stat.textContent=''}},2000);
 go.onclick=()=>askRun('',out,stat,gate,q);snd.onclick=()=>{const t=q.value.trim();if(t)askRun(t,out,stat,gate,q);else q.focus()};
 q.addEventListener('keydown',e=>{if(e.key=='Enter'&&(e.ctrlKey||e.metaKey)){e.preventDefault();snd.click()}})}
async function askRun(question,out,stat,gate,q){if(ASK.busy)return;ASK.busy=true;gate();const card=ASK.card;
 if(question)out.appendChild(el('div',{class:'ans q'},[el('p',{text:'You asked: '+question})]));
 const t0=Date.now();let phase='thinking';const tick=()=>{stat.textContent=phase=='waking'?'NetClaw is waking up ('+Math.round((Date.now()-t0)/1000)+' s)':'NetClaw is reading the evidence ('+Math.round((Date.now()-t0)/1000)+' s)'};tick();const tk=setInterval(tick,1000);
 try{
  let g=null;try{g=await J('/api/chat/gateway')}catch(e){}
  if(g&&(g.state=='asleep'||g.state=='waking')){phase='waking';try{await J('/api/chat/gateway/wake',{method:'POST',headers:{'content-type':'application/json'},body:'{}'})}catch(e){}
   const w0=Date.now();while(Date.now()-w0<130000){await sleepMs(1500);let s2=null;try{s2=await J('/api/chat/gateway')}catch(e){}if(!s2||s2.state=='ready'||s2.state==null)break}phase='thinking'}
  const inst=await askInst();let r,d=null;
  try{r=await fetch('/edge/api/explain/ask',{method:'POST',headers:{'content-type':'application/json','x-edge-action':'explain','x-netclaw-installation':inst},body:JSON.stringify(question?{card,question}:{card})});if(r.status==401){location='/';return}d=await r.json()}catch(e){d=null}
  clearInterval(tk);
  if(ASK.card!==card)return;
  if(d&&d.ok){stat.textContent='';const box=el('div',{class:'ans',tabindex:'-1'});askPara(box,d.answer);
   const cp=el('button',{type:'button',text:'Copy'});cp.onclick=async()=>{try{await navigator.clipboard.writeText(d.answer);cp.textContent='Copied'}catch(e){const ta=el('textarea',{});ta.value=d.answer;document.body.appendChild(ta);ta.select();try{document.execCommand('copy');cp.textContent='Copied'}catch(e2){cp.textContent='Copy failed'}ta.remove()}setTimeout(()=>cp.textContent='Copy',2000)};
   box.appendChild(el('div',{class:'ansft'},['Answered by NetClaw (model: '+(d.model||'unknown')+'), read-only ',cp,' ',el('a',{href:'/chat?thread='+encodeURIComponent(d.thread||'')+'&card='+encodeURIComponent(card),target:'_blank',rel:'noopener',text:'Continue in chat'})]));
   out.appendChild(box);box.focus();if(q)q.value=''}
  else{const m=(d&&d.message)||'NetClaw could not be reached.';stat.textContent=(d&&d.unreachable||!d)?'NetClaw could not be reached right now: '+m+' The evidence above is still current.':m}
 }finally{clearInterval(tk);ASK.busy=false;gate()}}
function whyKey(c){const id=c.id||'';if(id.indexOf('ext_')==0)return id.slice(4);if(id)return id;const cap=c.dataset.cap||'',m=/^protocols\.(\w+)$/.exec(cap);if(m)return 'routing:'+m[1];if(cap)return cap.replace(/\./g,'_');
 const h=c.querySelector('h2');return ((h&&h.textContent)||'card').toLowerCase().replace(/[^a-z0-9]+/g,'_').replace(/^_|_$/g,'').slice(0,40)||'card'}
/* structural guard: any card (drawn now or later by script) without a Why? button gets one */
function whyEnsure(){document.querySelectorAll('.card').forEach(c=>{if(c.querySelector('button[data-why]'))return;const h=c.querySelector(':scope > h2');const t=((h?h.textContent:c.id)||'this').replace(/\s*(Why\?|Check now|Refresh)\s*/g,' ').trim().slice(0,60);
  const b=document.createElement('button');b.type='button';b.className='whybtn';b.dataset.why=whyKey(c);b.textContent='Why?';b.setAttribute('aria-label','Why? Explain the '+t+' card and ask NetClaw about it');
  if(h){h.appendChild(document.createTextNode(' '));h.appendChild(b)}else{c.insertBefore(b,c.firstChild)}})}
let _wePend=false;const _weRun=()=>{_wePend=false;whyEnsure()};
whyEnsure();new MutationObserver(()=>{if(!_wePend){_wePend=true;requestAnimationFrame(_weRun)}}).observe(document.querySelector('main')||document.body,{childList:true,subtree:true});
document.addEventListener('click',e=>{const b=e.target.closest&&e.target.closest('button[data-why]');if(b){e.preventDefault();openWhy(b.dataset.why,b)}});
$('whyclose').onclick=whyClose;$('whyback').onclick=whyClose;
$('whydrawer').addEventListener('keydown',e=>{if(e.key=='Escape'){e.stopPropagation();whyClose();return}
 if(e.key=='Tab'){const f=[...$('whydrawer').querySelectorAll('button,a[href],summary,[tabindex="0"]')].filter(x=>!x.disabled&&x.offsetParent!==null);if(!f.length)return;
  const a=f[0],z=f[f.length-1];if(e.shiftKey&&document.activeElement===a){e.preventDefault();z.focus()}else if(!e.shiftKey&&document.activeElement===z){e.preventDefault();a.focus()}}});
const TL={win:PREF('tl.win','6h'),sort:PREF('tl.sort','time'),off:new Set(),open:new Set(),data:null,busy:false};
const SEVT={critical:'bad',warning:'warn',info:'mut'};
function tlWhen(t){const d=new Date(t*1000),a=Math.max(0,Date.now()/1000-t);return (a>43200?d.toLocaleDateString()+' ':'')+d.toLocaleTimeString()+' ('+dur(a)+' ago)'}
function tlLink(h){return typeof h=='string'&&/^#[a-z]{3,20}$/.test(h)?h:null}
function tlItem(it){const link=tlLink(it.link);
 const body=el('div',{class:'tlbody'},[it.detail?el('div',{text:it.detail}):null,(it.evidence||[]).length?el('ul',{},it.evidence.map(x=>el('li',{class:'mono',text:String(x)}))):null,
  el('div',{class:'mut'},['Source: '+(it.source||'unknown')+' \u00b7 '+(it.kind||''),link?' \u00b7 ':null,link?el('a',{href:link,text:'open the card'}):null])]);
 const d=el('details',{'data-id':it.id,open:TL.open.has(it.id)},[el('summary',{},[el('span',{class:'tlt',text:tlWhen(it.t)}),el('span',{class:'chip '+(SEVT[it.severity]||'mut'),text:it.severity}),el('b',{text:it.title})]),body]);
 return el('li',{class:'tli '+it.severity},[d])}
function tlEntry(e){if(e.type=='item')return tlItem(e.item);
 const d=el('details',{'data-id':e.id,open:TL.open.has(e.id)},[el('summary',{},[el('span',{class:'tlt',text:tlWhen(e.t)}),el('span',{class:'chip '+(SEVT[e.severity]||'mut'),text:e.severity}),
   el('b',{text:e.summary}),el('span',{class:'mut',text:' ('+e.items.length+' events)'})]),el('ol',{class:'tlist','aria-label':'Events in this episode'},e.items.map(tlItem))]);
 return el('li',{class:'tli ep '+e.severity},[d])}
const SEVR={critical:2,warning:1,info:0};
function tlRender(){const d=TL.data;if(!d)return;
 $('tlhead').textContent=d.headline||'';$('tlhead').className='banner '+(d.counts&&d.counts.critical?'bad':d.counts&&d.counts.warnings?'warn':'ok');
 $('tlnotes').textContent=(d.notes||[]).join(' ');
 const all=[];(d.entries||[]).forEach(e=>(e.type=='episode'?e.items:[e.item]).forEach(i=>all.push(i)));
 const sv=$('tlsev');sv.textContent='';['critical','warning','info'].forEach(k=>sv.appendChild(el('button',{type:'button',class:'chip tlsev '+SEVT[k],'data-sv':k,'aria-pressed':String(!TL.off.has(k)),title:'Show or hide '+k+' items',text:k+' '+all.filter(i=>i.severity==k).length})));
 const L=$('tllist');L.textContent='';let shown=0;
 (d.entries||[]).forEach(e=>{
  if(e.type=='item'){if(TL.off.has(e.item.severity))return;L.appendChild(tlEntry(e));shown++;return}
  const keep=e.items.filter(i=>!TL.off.has(i.severity));if(!keep.length)return;
  L.appendChild(tlEntry(keep.length==e.items.length?e:Object.assign({},e,{items:keep,severity:keep.reduce((m,i)=>SEVR[i.severity]>SEVR[m]?i.severity:m,'info')})));shown++});
 const E=$('tlempty');E.hidden=shown>0;E.textContent=shown>0?'':(all.length?'Every item is hidden by the severity filter. Press a severity chip to show it again.':'Nothing has changed in this window, or nothing has been recorded yet. The recorder samples the verdicts every 30 seconds.')}
async function tlLoad(){if(TL.busy)return;TL.busy=true;
 try{const d=await J('/edge/api/timeline?window='+encodeURIComponent(TL.win)+'&sort='+encodeURIComponent(TL.sort)+'&min_severity=info');
  if(d&&d.ok){TL.data=d;tlRender()}else $('tlhead').textContent=(d&&d.message)||'The timeline could not be read.'}
 catch(e){$('tlhead').textContent='The timeline could not be read.'}finally{TL.busy=false}}
CAP_LOADERS.timeline=()=>{$('tlwin').value=TL.win;$('tlsort').value=TL.sort;tlLoad()};
$('tlwin').onchange=()=>{TL.win=$('tlwin').value;setPref('tl.win',TL.win);tlLoad()};$('tlsort').onchange=()=>{TL.sort=$('tlsort').value;setPref('tl.sort',TL.sort);tlLoad()};
$('tlrefresh').onclick=tlLoad;
$('tlsev').onclick=e=>{const b=e.target.closest&&e.target.closest('button[data-sv]');if(!b)return;const k=b.dataset.sv;if(TL.off.has(k))TL.off.delete(k);else TL.off.add(k);tlRender()};
$('tllist').addEventListener('toggle',e=>{const d=e.target;if(!d||!d.dataset||!d.dataset.id)return;if(d.open)TL.open.add(d.dataset.id);else TL.open.delete(d.dataset.id)},true);
setInterval(()=>{if((CURSEC=='timeline'||CURSEC=='all')&&!document.hidden)tlLoad()},15000);
/* gateway chip: the same asleep / waking / ready as /chat */
let _gwT=null;
async function gwPoll(){clearTimeout(_gwT);let d=null;try{d=await J('/edge/api/gateway')}catch(e){}
 const c=$('gwchip'),b=$('gwbtn');if(!d||!d.state){c.hidden=true;b.hidden=true;_gwT=setTimeout(gwPoll,15000);return}
 c.hidden=false;let cls='chip',t='',act=null;c.title='';
 if(d.state=='asleep'){cls+=' mut';t='agent asleep';act=['Wake','wake']}
 else if(d.state=='waking'){cls+=' warn';t='agent waking up'+(d.waking_for_s!=null?' ('+Math.round(d.waking_for_s)+' s)':'')+'\u2026'}
 else if(d.warn){cls+=' warn';t='going to sleep in '+Math.max(0,d.sleep_in_s||0)+' s';act=['Stay awake','stay']}
 else{cls+=' ok';t='agent ready';if(d.mode=='cold'&&d.sleep_in_s!=null)c.title='Sleeps after '+Math.round((d.idle_limit_s||300)/60)+' min idle ('+Math.floor(d.sleep_in_s/60)+':'+('0'+d.sleep_in_s%60).slice(-2)+' left)'}
 const q=d.process;if(q){c.title=(c.title?c.title+'\n':'')+'gateway: '+q.lifecycle+(q.pid?' \u00b7 pid '+q.pid+' \u00b7 up '+Math.round((q.uptime_s||0)/60)+' min \u00b7 '+q.rss_mb+' MB RSS ('+q.processes+' processes)':'')+' \u00b7 restarts '+q.restarts+(q.orphans?' \u00b7 orphans '+q.orphans:'')+(q.circuit!='closed'?' \u00b7 circuit '+q.circuit+(q.retry_in_s?' (retry in '+q.retry_in_s+' s)':''):'')+(d.error?'\n'+d.error:'');if(q.lifecycle=='circuit-open'){cls='chip warn';t='agent stopped: too many failed starts'}}
 c.className=cls;c.textContent=t;b.hidden=!act;if(act){b.textContent=act[0];b.dataset.act=act[1];b.disabled=false}
 _gwT=setTimeout(gwPoll,d.state=='waking'||d.warn?2000:10000)}
$('gwbtn').onclick=async()=>{const b=$('gwbtn');b.disabled=true;try{await J('/edge/api/gateway/'+b.dataset.act,{method:'POST',headers:{'content-type':'application/json','x-edge-action':'members'},body:'{}'})}catch(e){}gwPoll()};
gwPoll();
/* Members tab */
const XM={'x-edge-action':'members'};
const age=x=>x==null?'never':x<90?Math.round(x)+' s ago':x<5400?Math.round(x/60)+' min ago':Math.round(x/3600)+' h ago';
async function rmem(){let d=null;try{d=await J('/edge/api/members/remote',{headers:XM})}catch(e){}
 const box=$('rmemb');if(!d||d.ok===false){$('rmemm').textContent=(d&&d.message)||'Could not read the member list from the Border.';box.textContent='';return}
 const M=d.members||[];$('rmemm').textContent=M.length?'':'No members are enrolled yet. Add one with the panel on the left.';
 const W={on_box:['on this box',''],remote:['remote','ok'],edge:['phone','']};
 box.innerHTML=M.length?'<table><thead><tr><th>Member</th><th>Where</th><th>Status</th><th>Last seen</th><th>Profile</th><th>Skills</th></tr></thead><tbody>'+M.map(m=>{const w=W[m.where]||[m.where,''];
  return '<tr><td class=mono>'+esc(m.name)+'</td><td><span class="chip where">'+esc(w[0])+'</span></td><td><span class="chip '+(m.live?'ok':'mut')+'">'+(m.live?'live':'offline')+'</span> <span class=mut>'+esc(m.state||'')+'</span></td><td class=mut>'+esc(age(m.last_seen_s))+'</td><td>'+esc(m.profile||'')+'</td><td class=mut>'+esc((m.skills||[]).length)+'</td></tr>'}).join('')+'</tbody></table>':''}
setInterval(()=>{if(CURSEC=='members'||CURSEC=='all')rmem()},10000);
/* Remote members via NCFED: peers' published capabilities and whether they can be used now */
function fedPeer(p){const up=p.channel_state=='up',cls=up&&!p.stale?'ok':up?'warn':'bad',st=up?(p.stale?'connected, list out of date':'connected'):'not connected';
  const rows=(p.skills||[]).map(k=>'<tr><td class=mono>'+esc(k.name)+'</td><td><span class="chip '+(k.usable?'ok':'mut')+'">'+(k.usable?'offered':'cannot use')+'</span></td><td class=mut>'+esc(k.usable?k.description:(k.reason+(k.description?' \u2014 '+k.description:'')))+'</td></tr>').join('');
  return '<details '+(p.usable?'open':'')+' style="margin:.3rem 0"><summary><b>'+esc(p.display_name)+'</b> <span class=mono>'+esc(p.identity)+'</span> <span class="chip '+cls+'">'+st+'</span> <span class=mut>'+p.usable+' of '+p.total+' usable'+(p.llm?' \u00b7 model '+esc(p.llm):'')+'</span></summary>'
  +(rows?'<div class=scroll style="max-height:240px"><table><thead><tr><th>Capability</th><th>Status</th><th>What it does / why not</th></tr></thead><tbody>'+rows+'</tbody></table></div>':'<div class=mut>This peer has published no capabilities.</div>')+'</details>'}
async function fmem(){let d=null;try{d=await J('/edge/api/members/federated',{headers:XM})}catch(e){}
 const box=$('fedmb');if(!d||d.ok===false){$('fedmm').textContent=(d&&d.message)||'Could not read the federation peers.';box.textContent='';return}
 const P=d.peers||[];$('fedmm').textContent=P.length?'':'No federated peers yet. Connect a Border with Federation.';
 box.innerHTML=P.map(fedPeer).join('')}
fmem();setInterval(()=>{if(CURSEC=='members'||CURSEC=='all')fmem()},20000);
function enKind(){$('enname').hidden=$('enkind').value!='custom'}$('enkind').onchange=enKind;enKind();
function enClear(){$('encmd').textContent='';$('enout').hidden=true;$('encopied').textContent=''}
$('enclear').onclick=enClear;window.addEventListener('pagehide',enClear);
$('encopy').onclick=async()=>{const t=$('encmd').textContent;let ok=false;try{await navigator.clipboard.writeText(t);ok=true}catch(e){const r=document.createRange();r.selectNodeContents($('encmd'));const sl=getSelection();sl.removeAllRanges();sl.addRange(r);try{ok=document.execCommand('copy')}catch(e2){}}
 $('encopied').textContent=ok?'Copied.':'Press Ctrl/Cmd+C to copy the selected text.'};
$('enbtn').onclick=async()=>{const k=$('enkind').value,nm=(k=='custom'?$('enname').value:k).trim().toLowerCase(),b=$('enbtn'),m=$('enmsg');enClear();
 if(ST.role&&ST.role!='approver'){m.textContent='Read-only: your switch privilege does not allow enrolling members.';return}
 if(!nm){m.textContent='Give the member a name.';return}
 b.disabled=true;m.textContent='Enrolling '+nm+'\u2026';let d=null;try{d=await J('/edge/api/members/enroll',{method:'POST',headers:{'content-type':'application/json','x-edge-action':'members'},body:JSON.stringify({name:nm,profile:k})})}catch(e){}
 b.disabled=false;if(!d||d.ok!==true){m.textContent=(d&&d.message)||'Enrollment failed.';return}
 m.textContent=d.member_id+' is provisioned. Run this where the member should live:';$('encmd').textContent=d.command;$('enout').hidden=false;rmem()};
/* a member-backed card with no member enrolled is a calm 'needs a member', not a red failure */
const NOMEM=/No\s+([A-Za-z0-9-]+)\s+member is enrolled/i;
function noMemberFor(d){if(!d)return null;if(d.code=='unknown_member'||d.error=='unknown_member')return d.member||'';
 const m=NOMEM.exec([d.message,d.verdict,d.text,d.detail,d.summary].filter(Boolean).join(' '));return m?m[1]:null}
function showNoMember(name,d,ids){if(noMemberFor(d)==null)return false;
 if(ids.big){ids.big.textContent='Needs a member';ids.big.className='big mut nm';ids.big.style.border='0'}
 if(ids.badge){ids.badge.textContent='needs a member';ids.badge.className='chip mut'}
 ids.msg.textContent='No '+name+' member is enrolled. This Border runs on a small switch, so members live elsewhere: enroll one and this card fills in.';
 if(ids.list)ids.list.innerHTML='<div class=nomember><a href="#members">Enroll a '+name+' member</a></div>';return true}
/* ---- Collapse / expand each card to its title row (title, chips and Why? stay visible); remembered per browser ---- */
const FKEY='nc.edge.fold.v1';let FOLD={};try{FOLD=JSON.parse(localStorage.getItem(FKEY)||'{}')||{}}catch(e){FOLD={}}
function foldKey(c){if(c.id)return c.id;return 'c'+[].slice.call(document.querySelectorAll('.card')).indexOf(c)}
function foldSet(c,on){c.classList.toggle('folded',on);const b=c.querySelector(':scope>.cfold');if(!b)return;b.textContent=String.fromCharCode(on?9660:9650);b.setAttribute('aria-expanded',on?'false':'true');b.title=on?'Open this card':'Collapse this card to its title';b.setAttribute('aria-label',b.title)}
function foldInit(){document.querySelectorAll('.card').forEach(c=>{if(!c.querySelector(':scope>h2')||c.querySelector(':scope>.cfold'))return;const b=document.createElement('button');b.type='button';b.className='cfold';c.appendChild(b);foldSet(c,!!FOLD[foldKey(c)])})}
document.addEventListener('click',e=>{const b=e.target&&e.target.closest?e.target.closest('.cfold'):null;if(!b)return;const c=b.parentNode,on=!c.classList.contains('folded'),k=foldKey(c);foldSet(c,on);if(on)FOLD[k]=1;else delete FOLD[k];try{localStorage.setItem(FKEY,JSON.stringify(FOLD))}catch(x){}});
foldInit();let foldT=0;new MutationObserver(()=>{clearTimeout(foldT);foldT=setTimeout(foldInit,250)}).observe(document.querySelector('main')||document.body,{childList:true,subtree:true});
navRoute();   /* last: it may call rmem(), which needs everything above defined */
</script>"""
