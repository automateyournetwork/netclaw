const __vite__mapDeps=(i,m=__vite__mapDeps,d=(m.f||(m.f=["assets/stpscene-CqOra-Dq.js","assets/OrbitControls-D42YGUSN.js","assets/faceplate-B03KAfJn.js","assets/ribbons-B-tF80tx.js"])))=>i.map(i=>d[i]);
(function(){const e=document.createElement("link").relList;if(e&&e.supports&&e.supports("modulepreload"))return;for(const s of document.querySelectorAll('link[rel="modulepreload"]'))i(s);new MutationObserver(s=>{for(const r of s)if(r.type==="childList")for(const a of r.addedNodes)a.tagName==="LINK"&&a.rel==="modulepreload"&&i(a)}).observe(document,{childList:!0,subtree:!0});function t(s){const r={};return s.integrity&&(r.integrity=s.integrity),s.referrerPolicy&&(r.referrerPolicy=s.referrerPolicy),s.crossOrigin==="use-credentials"?r.credentials="include":s.crossOrigin==="anonymous"?r.credentials="omit":r.credentials="same-origin",r}function i(s){if(s.ep)return;s.ep=!0;const r=t(s);fetch(s.href,r)}})();const _f="modulepreload",vf=function(n){return"/edge/viz/"+n},Bc={},Ms=function(e,t,i){let s=Promise.resolve();if(t&&t.length>0){let a=function(c){return Promise.all(c.map(d=>Promise.resolve(d).then(f=>({status:"fulfilled",value:f}),f=>({status:"rejected",reason:f}))))};document.getElementsByTagName("link");const o=document.querySelector("meta[property=csp-nonce]"),l=(o==null?void 0:o.nonce)||(o==null?void 0:o.getAttribute("nonce"));s=a(t.map(c=>{if(c=vf(c),c in Bc)return;Bc[c]=!0;const d=c.endsWith(".css"),f=d?'[rel="stylesheet"]':"";if(document.querySelector(`link[href="${c}"]${f}`))return;const u=document.createElement("link");if(u.rel=d?"stylesheet":_f,d||(u.as="script"),u.crossOrigin="",u.href=c,l&&u.setAttribute("nonce",l),document.head.appendChild(u),d)return new Promise((g,p)=>{u.addEventListener("load",g),u.addEventListener("error",()=>p(new Error(`Unable to preload CSS for ${c}`)))})}))}function r(a){const o=new Event("vite:preloadError",{cancelable:!0});if(o.payload=a,window.dispatchEvent(o),!o.defaultPrevented)throw a}return s.then(a=>{for(const o of a||[])o.status==="rejected"&&r(o.reason);return e().catch(r)})},Fu="netclaw.edge.viz.nav.v1",qa=[["c-hero","Visual overview"],["c-river","NetFlow flow river"],["c-nfv","NetFlow talkers and history"],["c-qosv","QoS visuals"],["c-topo","Topology map"],["c-stp","Spanning-tree tree"],["c-trend","Trends"],["c-clock","Clocks"],["c-health","Health rings"],["c-face","Faceplate"],["c-ports","Ports"],["c-rib","CPU, memory, temperature"],["c-flow","Busiest ports"],["c-ev","Event rate"],["c-nf","NetFlow"],["c-qos","QoS"],["c-mem","Box memory"],["c-fed","Federation"],["c-proto","Protocol neighbours"],["c-hw","Hardware"],["c-tok","Tokenomics"],["c-mon","Traps and monitors"],["c-src","Where this data comes from"]],jl=qa.map(n=>n[0]);function xf(){return{v:1,off:!1,hidden:[]}}function bf(n){const e=xf();let t=null;try{t=n&&n.getItem(Fu)}catch{t=null}if(!t)return e;try{const i=JSON.parse(t);if(!i||i.v!==1)return e;e.off=i.off===!0,Array.isArray(i.hidden)&&(e.hidden=[...new Set(i.hidden.filter(s=>jl.includes(s)))])}catch{}return e}function yf(n,e){if(!n)return!1;try{return n.setItem(Fu,JSON.stringify({v:1,off:!!e.off,hidden:e.hidden})),!0}catch{return!1}}function ku(n,e,t){if(!jl.includes(e))return n.slice();const i=n.filter(s=>s!==e);return t?[...i,e]:i}function Mf(n,e,t=!1,i=0){if(!n.length)return null;if(t&&i){const r=n.filter(a=>a.top<i-40&&a.bottom>0);if(r.length)return r[r.length-1].id}let s=n[0].id;for(const r of n)if(r.top<=e&&(s=r.id),r.bottom>e&&r.top<=e)return r.id;return s}function zc(n){let e=String(n||"").replace(/^#/,"");try{e=decodeURIComponent(e)}catch{return null}return jl.includes(e)?e:null}const $t=n=>document.getElementById(n),Ta=()=>window.matchMedia("(max-width:900px)").matches,Gc=()=>window.matchMedia("(prefers-reduced-motion: reduce)").matches||$t("reduced")&&$t("reduced").checked;let Ss=null;try{Ss=window.localStorage,Ss&&Ss.getItem("x")}catch{Ss=null}const Mn=bf(Ss),Aa=()=>yf(Ss,Mn);function ua(){const n=$t("navtoggle");if(!n)return;const e=Ta()?document.body.classList.contains("navopen"):!document.body.classList.contains("navoff");n.setAttribute("aria-expanded",String(e)),n.setAttribute("aria-label",e?"Hide the side menu":"Show the side menu")}function ha(n){document.body.classList.toggle("navopen",!!n),ua()}function Sf(){const n=$t("navtoggle");n&&(Mn.off&&!Ta()&&document.body.classList.add("navoff"),ua(),n.addEventListener("click",()=>{if(Ta()){if(ha(!document.body.classList.contains("navopen")),document.body.classList.contains("navopen")){const e=document.querySelector("#sidenav a[aria-current]")||document.querySelector("#sidenav a");e&&e.focus()}}else{const e=!document.body.classList.contains("navoff");document.body.classList.toggle("navoff",e),Mn.off=e,Aa(),ua(),window.dispatchEvent(new Event("resize"))}}),$t("navback").addEventListener("click",()=>{ha(!1),n.focus()}),document.addEventListener("keydown",e=>{e.key==="Escape"&&document.body.classList.contains("navopen")&&(ha(!1),n.focus())}),window.matchMedia("(max-width:900px)").addEventListener("change",()=>{document.body.classList.remove("navopen"),ua()}))}const ec=()=>[...document.querySelectorAll("#sidenav a[data-card]")];function wf(n){Mn.hidden.includes(n)&&(Mn.hidden=ku(Mn.hidden,n,!1),Aa(),pa())}function no(n,e){const t=$t(n);if(!t)return;wf(n),t.scrollIntoView({behavior:Gc()?"auto":"smooth",block:"start"});const i=t.querySelector("h2");i&&(i.setAttribute("tabindex","-1"),i.focus({preventScroll:!0})),t.classList.remove("flash"),t.offsetWidth,t.classList.add("flash"),setTimeout(()=>t.classList.remove("flash"),1600),e!==!1&&location.hash!=="#"+n&&history.replaceState(null,"","#"+n),Ou(n),Bu=performance.now()+(Gc()?300:1300),Ta()&&ha(!1)}function Ou(n){for(const e of ec())e.dataset.card===n?e.setAttribute("aria-current","location"):e.removeAttribute("aria-current")}function Ef(){return qa.map(n=>$t(n[0])).filter(n=>n&&n.offsetParent!==null)}let io=!1,Bu=0;function fa(){io||(io=!0,requestAnimationFrame(()=>{if(io=!1,performance.now()<Bu)return;const n=Ef().map(i=>{const s=i.getBoundingClientRect();return{id:i.id,top:s.top,bottom:s.bottom}}).sort((i,s)=>i.top-s.top),e=window.scrollY+window.innerHeight>=document.documentElement.scrollHeight-2,t=Mf(n,Math.max(80,window.innerHeight*.25),e,window.innerHeight);t&&Ou(t)}))}function Tf(){for(const e of ec())e.addEventListener("click",t=>{t.preventDefault(),no(e.dataset.card)});window.addEventListener("scroll",fa,{passive:!0}),window.addEventListener("resize",fa),window.addEventListener("hashchange",()=>{const e=zc(location.hash);e&&no(e,!1)});const n=zc(location.hash);n?setTimeout(()=>no(n,!1),400):fa()}function pa(){for(const[n]of qa){const e=$t(n);e&&e.classList.toggle("navhid",Mn.hidden.includes(n))}for(const n of document.querySelectorAll("#navshow input[data-show]"))n.checked=!Mn.hidden.includes(n.dataset.show);for(const n of ec()){const e=n.closest("li");e&&e.classList.toggle("navoffcard",Mn.hidden.includes(n.dataset.card))}window.dispatchEvent(new Event("resize")),fa()}function Af(){const n=$t("navshow");if(n){for(const[e,t]of qa){const i=document.createElement("li"),s=document.createElement("label"),r=document.createElement("input");r.type="checkbox",r.dataset.show=e,r.addEventListener("change",()=>{Mn.hidden=ku(Mn.hidden,e,!r.checked),Aa(),pa()}),s.append(r," "+t),i.append(s),n.append(i)}$t("nav-showall").addEventListener("click",()=>{Mn.hidden=[],Aa(),pa()}),pa()}}const tc=[],$c=()=>tc.forEach(n=>n());function Vc(n,e){const t=[...document.querySelectorAll(`input[name=${n}]`)],i=[...document.querySelectorAll(`input[name=${e}]`)];if(!t.length||!i.length)return;const s=()=>{const r=i.find(a=>a.checked);for(const a of t)a.checked=!!r&&a.value===r.value};for(const r of t)r.addEventListener("change",()=>{const a=i.find(o=>o.value===r.value);a&&!a.checked&&a.click()});for(const r of i)r.addEventListener("change",s);tc.push(s),s()}function so(n,e,t){const i=$t(n),s=$t(e);if(!i||!s)return;const r=()=>{i.checked=t?s.getAttribute("aria-pressed")==="true":s.checked};i.addEventListener("change",()=>{(t||s.checked!==i.checked)&&s.click()}),s.addEventListener(t?"click":"change",()=>setTimeout(r,0)),t&&new MutationObserver(r).observe(s,{attributes:!0,attributeFilter:["aria-pressed"]}),tc.push(r),r()}function Cf(){!$t("pause")||!$t("units")||(Vc("navwin","win"),Vc("navov","ov"),so("nav-pause","pause",!0),so("nav-reduced","reduced"),so("nav-onlyup","onlyup"),$t("navctl").hidden=!1,setTimeout($c,1500),$t("sidenav").addEventListener("focusin",$c))}function Rf(){const n=$t("detail"),e=$t("navsel");if(!n||!e)return;let t=!1;const i=()=>{t=!1;const s=[...n.childNodes].map(r=>r.cloneNode(!0));for(const r of s)r.querySelectorAll&&(r.removeAttribute&&r.removeAttribute("id"),r.querySelectorAll("[id]").forEach(a=>a.removeAttribute("id")));e.replaceChildren(...s)};new MutationObserver(()=>{t||(t=!0,requestAnimationFrame(i))}).observe(n,{childList:!0,subtree:!0,characterData:!0,attributes:!0}),i()}function Hc(){Sf(),Tf(),Af(),Cf(),Rf()}typeof document<"u"&&(document.readyState==="loading"?document.addEventListener("DOMContentLoaded",Hc):Hc());const _t={blue:"#338ced",orange:"#e76624",aqua:"#00a888",magenta:"#e24d8b",violet:"#9887ef",critical:"#dc3c3d",muted:"#8b949e"},Pf={crit:"#dc3c3d",err:"#e76624",warn:"#d28e05",notice:"#338ced",info:"#8b949e"},Lf={crit:"critical",err:"error",warn:"warning",notice:"notice",info:"info"},es=[[0,[23,39,62]],[.25,[32,84,150]],[.55,[51,140,237]],[.8,[140,200,250]],[1,[235,246,255]]];function an(n){const e=Math.min(1,Math.max(0,Number.isFinite(n)?n:0)),t=Math.sqrt(e);for(let i=1;i<es.length;i++)if(t<=es[i][0]){const[s,r]=es[i-1],[a,o]=es[i],l=(t-s)/(a-s);return r.map((c,d)=>(c+(o[d]-c)*l)/255)}return es[es.length-1][1].map(i=>i/255)}const Df=n=>`rgb(${an(n).map(e=>Math.round(e*255)).join(",")})`,If=n=>n==null||!(n>0)?0:Math.min(1,Math.log10(1+n)/10);function rn(n,e="bps"){if(n==null||!Number.isFinite(n))return"no data";const t=e==="Bps"?n/8:n,i=e==="Bps"?"B/s":"bit/s",s=[[1e12,"T"],[1e9,"G"],[1e6,"M"],[1e3,"k"]];for(const[r,a]of s)if(t>=r)return`${(t/r).toFixed(t/r>=100?0:t/r>=10?1:2)} ${a}${i}`;return`${t.toFixed(t>=10?0:1)} ${i}`}function Ko(n,e){return n==null||!Number.isFinite(n)?"no data":`${n>=1e3?`${(n/1e3).toFixed(2)}k`:n>=10?n.toFixed(0):n.toFixed(2)} ${e}/s`}const Ts=n=>n==null||!Number.isFinite(n)?"no data":`${n.toFixed(n>=10?0:1)}%`,yr=n=>n==null||!Number.isFinite(n)?"no data":`${n>=100?n.toFixed(0):n.toFixed(1)} MB`,Zo=n=>n==null?"no data":/^\d+$/.test(String(n))?String(n).replace(/\B(?=(\d{3})+(?!\d))/g,","):String(n);function nc(n){const e=/^[A-Za-z-]+(\d+)\/(\d+)\/(\d+)$/.exec(n);return e?{member:+e[1],slot:+e[2],port:+e[3]}:null}const Vi=n=>n.replace("TwentyFiveGigE","Twe").replace("TenGigabitEthernet","Te").replace("FortyGigabitEthernet","Fo").replace("HundredGigE","Hu").replace("GigabitEthernet","Gi").replace("AppGigabitEthernet","Ap").replace("Port-channel","Po");function zy(n){const e=[],t=[],s=new Map,r=[];for(const l of n){const c=nc(l);if(!c){r.push(l);continue}const d=`${c.member}:${c.slot===0?"down":"up"+c.slot}`;s.has(d)||s.set(d,{member:c.member,slot:c.slot,items:[]}),s.get(d).items.push({n:l,p:c})}const a=[...new Set([...s.values()].map(l=>l.member))].sort((l,c)=>l-c);let o=0;for(const l of a){let c=0;const d=s.get(`${l}:down`);if(d){const f=Math.ceil(Math.max(...d.items.map(u=>u.p.port))/2);for(const{n:u,p:g}of d.items){const p=Math.floor((g.port-1)/2),_=(g.port-1)%2;e.push({name:u,x:(p+Math.floor(p/12)*.6)*1,z:o+_*1,group:`Switch ${l} downlinks`})}t.push({label:`Switch ${l} · downlinks`,x:0,z:o-1.2}),c=(f+Math.floor((f-1)/12)*.6)*1+1.6}for(const f of[...s.values()].filter(u=>u.member===l&&u.slot>0).sort((u,g)=>u.slot-g.slot)){const u=Math.ceil(f.items.length/2);f.items.sort((g,p)=>g.p.port-p.p.port).forEach(({n:g},p)=>e.push({name:g,x:c+Math.floor(p/2)*1,z:o+p%2*1,group:`Switch ${l} uplinks`})),t.push({label:`Switch ${l} · uplinks`,x:c,z:o-1.2}),c+=u*1+1.6}o+=4.2}return r.sort(),r.forEach((l,c)=>e.push({name:l,x:c*1,z:o+.4,group:"management / other"})),r.length&&t.push({label:"management / other",x:0,z:o-.8}),{placed:e,groups:t}}const Jo=["cpu_5s","cpu_1m","cpu_5m","mem_pct","temp_max","box_mem_mb","ev_crit","ev_err","ev_warn","ev_notice","ev_info"];class Nf{constructor(e=760){this.cap=e,this.clear()}clear(){this.lastPort=new Map,this.pushes=0,this.t=[],this.rx=new Map,this.tx=new Map,this.sys=new Map}load(e,t,i,s){this.clear(),this.t=e.slice(-this.cap);const r=a=>(a||[]).slice(-this.cap);for(const[a,o]of Object.entries(t||{}))this.rx.set(a,r(o));for(const[a,o]of Object.entries(i||{}))this.tx.set(a,r(o));for(const[a,o]of Object.entries(s||{}))this.sys.set(a,r(o));this._align()}_align(){for(const e of[this.rx,this.tx,this.sys])for(const[t,i]of e){for(;i.length<this.t.length;)i.unshift(null);i.length>this.t.length&&e.set(t,i.slice(-this.t.length))}}push(e){if(this.t.length&&e.t<=this.t[this.t.length-1])return!1;this.t.push(e.t),this.pushes++;const t=new Set(e.interfaces.map(a=>a.name));for(const a of t)this.lastPort.set(a,this.pushes);for(const a of e.interfaces)for(const[o,l]of[[this.rx,"rx_bps"],[this.tx,"tx_bps"]])o.has(a.name)||o.set(a.name,new Array(this.t.length-1).fill(null)),o.get(a.name).push(a.rates[l]);for(const a of[this.rx,this.tx])for(const[o,l]of a)t.has(o)||(this.pushes-(this.lastPort.get(o)||0)>=this.cap?(a.delete(o),this.lastPort.delete(o)):l.push(null));const i=e.vitals||{},s=e.events&&e.events.rate||null,r={cpu_5s:(i.cpu||{})["five-seconds"],cpu_1m:(i.cpu||{})["one-minute"],cpu_5m:(i.cpu||{})["five-minutes"],mem_pct:(i.memory||{}).used_pct,temp_max:(i.temperature||{}).max,box_mem_mb:(e.box||{}).used_mb};for(const a of["crit","err","warn","notice","info"])r[`ev_${a}`]=s?s[a]:null;for(const a of Jo)this.sys.has(a)||this.sys.set(a,new Array(this.t.length-1).fill(null)),this.sys.get(a).push(r[a]==null?null:r[a]);if(this.t.length>this.cap){this.t.shift();for(const a of[this.rx,this.tx,this.sys])for(const o of a.values())o.shift()}return!0}from(e){if(!this.t.length)return 0;const t=this.t[this.t.length-1]-e;let i=0;for(;i<this.t.length&&this.t[i]<t;)i++;return i}total(e){const t=this.rx.get(e)||[],i=this.tx.get(e)||[];return t.map((s,r)=>s==null&&i[r]==null?null:(s||0)+(i[r]||0))}}function Uf(n,e,t,i,s,r){const a=[];let o=[];if(n.length-t<2)return a;const c=n[t],d=Math.max(1e-9,n[n.length-1]-c),f=r>0?r:1;for(let u=t;u<n.length;u++){if(e[u]==null){o.length&&a.push(o),o=[];continue}o.push([(n[u]-c)/d*i,s-1-Math.min(1,e[u]/f)*(s-2)])}return o.length&&a.push(o),a.map(u=>u.length===1?`M${u[0][0].toFixed(1)},${u[0][1].toFixed(1)}h0.01`:"M"+u.map(g=>`${g[0].toFixed(1)},${g[1].toFixed(1)}`).join("L"))}function Ff(n,e=8){return(n.interfaces||[]).filter(t=>t.rates.rx_bps!=null||t.rates.tx_bps!=null).map(t=>({i:t,total:(t.rates.rx_bps||0)+(t.rates.tx_bps||0)})).sort((t,i)=>i.total-t.total).slice(0,e).map(t=>t.i)}function kf(n){const e=(n.channel_state||"").toLowerCase();return e==="up"||e==="connected"||e==="open"?"up":e?"down":"unknown"}/**
 * @license
 * Copyright 2010-2026 Three.js Authors
 * SPDX-License-Identifier: MIT
 */const ic="185",Gy={ROTATE:0,DOLLY:1,PAN:2},$y={ROTATE:0,PAN:1,DOLLY_PAN:2,DOLLY_ROTATE:3},Of=0,Wc=1,Bf=2,ma=1,zf=2,rr=3,Ai=0,ln=1,jn=2,ii=0,As=1,Xc=2,qc=3,Yc=4,Gf=5,Bi=100,$f=101,Vf=102,Hf=103,Wf=104,Xf=200,qf=201,Yf=202,Kf=203,Qo=204,jo=205,Zf=206,Jf=207,Qf=208,jf=209,ep=210,tp=211,np=212,ip=213,sp=214,el=0,tl=1,nl=2,Os=3,il=4,sl=5,rl=6,al=7,zu=0,rp=1,ap=2,Hn=0,Gu=1,$u=2,Vu=3,Hu=4,Wu=5,Xu=6,qu=7,Yu=300,qi=301,Bs=302,ro=303,ao=304,Ya=306,ol=1e3,ei=1001,ll=1002,Wt=1003,op=1004,Mr=1005,Zt=1006,oo=1007,Hi=1008,fn=1009,Ku=1010,Zu=1011,dr=1012,sc=1013,Xn=1014,Ln=1015,ai=1016,rc=1017,ac=1018,ur=1020,Ju=35902,Qu=35899,ju=1021,eh=1022,Dn=1023,oi=1026,Wi=1027,oc=1028,lc=1029,Yi=1030,cc=1031,dc=1033,ga=33776,_a=33777,va=33778,xa=33779,cl=35840,dl=35841,ul=35842,hl=35843,fl=36196,pl=37492,ml=37496,gl=37488,_l=37489,Ca=37490,vl=37491,xl=37808,bl=37809,yl=37810,Ml=37811,Sl=37812,wl=37813,El=37814,Tl=37815,Al=37816,Cl=37817,Rl=37818,Pl=37819,Ll=37820,Dl=37821,Il=36492,Nl=36494,Ul=36495,Fl=36283,kl=36284,Ra=36285,Ol=36286,lp=3200,Bl=0,cp=1,Mi="",bn="srgb",Pa="srgb-linear",La="linear",mt="srgb",ts=7680,Kc=519,dp=512,up=513,hp=514,uc=515,fp=516,pp=517,hc=518,mp=519,zl=35044,Vy=35048,Zc="300 es",Vn=2e3,hr=2001;function gp(n){for(let e=n.length-1;e>=0;--e)if(n[e]>=65535)return!0;return!1}function Da(n){return document.createElementNS("http://www.w3.org/1999/xhtml",n)}function _p(){const n=Da("canvas");return n.style.display="block",n}const Jc={};function Ia(...n){const e="THREE."+n.shift();console.log(e,...n)}function th(n){const e=n[0];if(typeof e=="string"&&e.startsWith("TSL:")){const t=n[1];t&&t.isStackTrace?n[0]+=" "+t.getLocation():n[1]='Stack trace not available. Enable "THREE.Node.captureStackTrace" to capture stack traces.'}return n}function Ve(...n){n=th(n);const e="THREE."+n.shift();{const t=n[0];t&&t.isStackTrace?console.warn(t.getError(e)):console.warn(e,...n)}}function st(...n){n=th(n);const e="THREE."+n.shift();{const t=n[0];t&&t.isStackTrace?console.error(t.getError(e)):console.error(e,...n)}}function Cs(...n){const e=n.join(" ");e in Jc||(Jc[e]=!0,Ve(...n))}function vp(n,e,t){return new Promise(function(i,s){function r(){switch(n.clientWaitSync(e,n.SYNC_FLUSH_COMMANDS_BIT,0)){case n.WAIT_FAILED:s();break;case n.TIMEOUT_EXPIRED:setTimeout(r,t);break;default:i()}}setTimeout(r,t)})}const xp={[el]:tl,[nl]:rl,[il]:al,[Os]:sl,[tl]:el,[rl]:nl,[al]:il,[sl]:Os};class Ri{addEventListener(e,t){this._listeners===void 0&&(this._listeners={});const i=this._listeners;i[e]===void 0&&(i[e]=[]),i[e].indexOf(t)===-1&&i[e].push(t)}hasEventListener(e,t){const i=this._listeners;return i===void 0?!1:i[e]!==void 0&&i[e].indexOf(t)!==-1}removeEventListener(e,t){const i=this._listeners;if(i===void 0)return;const s=i[e];if(s!==void 0){const r=s.indexOf(t);r!==-1&&s.splice(r,1)}}dispatchEvent(e){const t=this._listeners;if(t===void 0)return;const i=t[e.type];if(i!==void 0){e.target=this;const s=i.slice(0);for(let r=0,a=s.length;r<a;r++)s[r].call(this,e);e.target=null}}}const Yt=["00","01","02","03","04","05","06","07","08","09","0a","0b","0c","0d","0e","0f","10","11","12","13","14","15","16","17","18","19","1a","1b","1c","1d","1e","1f","20","21","22","23","24","25","26","27","28","29","2a","2b","2c","2d","2e","2f","30","31","32","33","34","35","36","37","38","39","3a","3b","3c","3d","3e","3f","40","41","42","43","44","45","46","47","48","49","4a","4b","4c","4d","4e","4f","50","51","52","53","54","55","56","57","58","59","5a","5b","5c","5d","5e","5f","60","61","62","63","64","65","66","67","68","69","6a","6b","6c","6d","6e","6f","70","71","72","73","74","75","76","77","78","79","7a","7b","7c","7d","7e","7f","80","81","82","83","84","85","86","87","88","89","8a","8b","8c","8d","8e","8f","90","91","92","93","94","95","96","97","98","99","9a","9b","9c","9d","9e","9f","a0","a1","a2","a3","a4","a5","a6","a7","a8","a9","aa","ab","ac","ad","ae","af","b0","b1","b2","b3","b4","b5","b6","b7","b8","b9","ba","bb","bc","bd","be","bf","c0","c1","c2","c3","c4","c5","c6","c7","c8","c9","ca","cb","cc","cd","ce","cf","d0","d1","d2","d3","d4","d5","d6","d7","d8","d9","da","db","dc","dd","de","df","e0","e1","e2","e3","e4","e5","e6","e7","e8","e9","ea","eb","ec","ed","ee","ef","f0","f1","f2","f3","f4","f5","f6","f7","f8","f9","fa","fb","fc","fd","fe","ff"];let Qc=1234567;const Rs=Math.PI/180,fr=180/Math.PI;function si(){const n=Math.random()*4294967295|0,e=Math.random()*4294967295|0,t=Math.random()*4294967295|0,i=Math.random()*4294967295|0;return(Yt[n&255]+Yt[n>>8&255]+Yt[n>>16&255]+Yt[n>>24&255]+"-"+Yt[e&255]+Yt[e>>8&255]+"-"+Yt[e>>16&15|64]+Yt[e>>24&255]+"-"+Yt[t&63|128]+Yt[t>>8&255]+"-"+Yt[t>>16&255]+Yt[t>>24&255]+Yt[i&255]+Yt[i>>8&255]+Yt[i>>16&255]+Yt[i>>24&255]).toLowerCase()}function nt(n,e,t){return Math.max(e,Math.min(t,n))}function fc(n,e){return(n%e+e)%e}function bp(n,e,t,i,s){return i+(n-e)*(s-i)/(t-e)}function yp(n,e,t){return n!==e?(t-n)/(e-n):0}function lr(n,e,t){return(1-t)*n+t*e}function Mp(n,e,t,i){return lr(n,e,1-Math.exp(-t*i))}function Sp(n,e=1){return e-Math.abs(fc(n,e*2)-e)}function wp(n,e,t){return n<=e?0:n>=t?1:(n=(n-e)/(t-e),n*n*(3-2*n))}function Ep(n,e,t){return n<=e?0:n>=t?1:(n=(n-e)/(t-e),n*n*n*(n*(n*6-15)+10))}function Tp(n,e){return n+Math.floor(Math.random()*(e-n+1))}function Ap(n,e){return n+Math.random()*(e-n)}function Cp(n){return n*(.5-Math.random())}function Rp(n){n!==void 0&&(Qc=n);let e=Qc+=1831565813;return e=Math.imul(e^e>>>15,e|1),e^=e+Math.imul(e^e>>>7,e|61),((e^e>>>14)>>>0)/4294967296}function Pp(n){return n*Rs}function Lp(n){return n*fr}function Dp(n){return(n&n-1)===0&&n!==0}function Ip(n){return Math.pow(2,Math.ceil(Math.log(n)/Math.LN2))}function Np(n){return Math.pow(2,Math.floor(Math.log(n)/Math.LN2))}function Up(n,e,t,i,s){const r=Math.cos,a=Math.sin,o=r(t/2),l=a(t/2),c=r((e+i)/2),d=a((e+i)/2),f=r((e-i)/2),u=a((e-i)/2),g=r((i-e)/2),p=a((i-e)/2);switch(s){case"XYX":n.set(o*d,l*f,l*u,o*c);break;case"YZY":n.set(l*u,o*d,l*f,o*c);break;case"ZXZ":n.set(l*f,l*u,o*d,o*c);break;case"XZX":n.set(o*d,l*p,l*g,o*c);break;case"YXY":n.set(l*g,o*d,l*p,o*c);break;case"ZYZ":n.set(l*p,l*g,o*d,o*c);break;default:Ve("MathUtils: .setQuaternionFromProperEuler() encountered an unknown order: "+s)}}function Pn(n,e){switch(e.constructor){case Float32Array:return n;case Uint32Array:return n/4294967295;case Uint16Array:return n/65535;case Uint8Array:return n/255;case Int32Array:return Math.max(n/2147483647,-1);case Int16Array:return Math.max(n/32767,-1);case Int8Array:return Math.max(n/127,-1);default:throw new Error("THREE.MathUtils: Invalid component type.")}}function gt(n,e){switch(e.constructor){case Float32Array:return n;case Uint32Array:return Math.round(n*4294967295);case Uint16Array:return Math.round(n*65535);case Uint8Array:return Math.round(n*255);case Int32Array:return Math.round(n*2147483647);case Int16Array:return Math.round(n*32767);case Int8Array:return Math.round(n*127);default:throw new Error("THREE.MathUtils: Invalid component type.")}}const Hy={DEG2RAD:Rs,RAD2DEG:fr,generateUUID:si,clamp:nt,euclideanModulo:fc,mapLinear:bp,inverseLerp:yp,lerp:lr,damp:Mp,pingpong:Sp,smoothstep:wp,smootherstep:Ep,randInt:Tp,randFloat:Ap,randFloatSpread:Cp,seededRandom:Rp,degToRad:Pp,radToDeg:Lp,isPowerOfTwo:Dp,ceilPowerOfTwo:Ip,floorPowerOfTwo:Np,setQuaternionFromProperEuler:Up,normalize:gt,denormalize:Pn},Ec=class Ec{constructor(e=0,t=0){this.x=e,this.y=t}get width(){return this.x}set width(e){this.x=e}get height(){return this.y}set height(e){this.y=e}set(e,t){return this.x=e,this.y=t,this}setScalar(e){return this.x=e,this.y=e,this}setX(e){return this.x=e,this}setY(e){return this.y=e,this}setComponent(e,t){switch(e){case 0:this.x=t;break;case 1:this.y=t;break;default:throw new Error("THREE.Vector2: index is out of range: "+e)}return this}getComponent(e){switch(e){case 0:return this.x;case 1:return this.y;default:throw new Error("THREE.Vector2: index is out of range: "+e)}}clone(){return new this.constructor(this.x,this.y)}copy(e){return this.x=e.x,this.y=e.y,this}add(e){return this.x+=e.x,this.y+=e.y,this}addScalar(e){return this.x+=e,this.y+=e,this}addVectors(e,t){return this.x=e.x+t.x,this.y=e.y+t.y,this}addScaledVector(e,t){return this.x+=e.x*t,this.y+=e.y*t,this}sub(e){return this.x-=e.x,this.y-=e.y,this}subScalar(e){return this.x-=e,this.y-=e,this}subVectors(e,t){return this.x=e.x-t.x,this.y=e.y-t.y,this}multiply(e){return this.x*=e.x,this.y*=e.y,this}multiplyScalar(e){return this.x*=e,this.y*=e,this}divide(e){return this.x/=e.x,this.y/=e.y,this}divideScalar(e){return this.multiplyScalar(1/e)}applyMatrix3(e){const t=this.x,i=this.y,s=e.elements;return this.x=s[0]*t+s[3]*i+s[6],this.y=s[1]*t+s[4]*i+s[7],this}min(e){return this.x=Math.min(this.x,e.x),this.y=Math.min(this.y,e.y),this}max(e){return this.x=Math.max(this.x,e.x),this.y=Math.max(this.y,e.y),this}clamp(e,t){return this.x=nt(this.x,e.x,t.x),this.y=nt(this.y,e.y,t.y),this}clampScalar(e,t){return this.x=nt(this.x,e,t),this.y=nt(this.y,e,t),this}clampLength(e,t){const i=this.length();return this.divideScalar(i||1).multiplyScalar(nt(i,e,t))}floor(){return this.x=Math.floor(this.x),this.y=Math.floor(this.y),this}ceil(){return this.x=Math.ceil(this.x),this.y=Math.ceil(this.y),this}round(){return this.x=Math.round(this.x),this.y=Math.round(this.y),this}roundToZero(){return this.x=Math.trunc(this.x),this.y=Math.trunc(this.y),this}negate(){return this.x=-this.x,this.y=-this.y,this}dot(e){return this.x*e.x+this.y*e.y}cross(e){return this.x*e.y-this.y*e.x}lengthSq(){return this.x*this.x+this.y*this.y}length(){return Math.sqrt(this.x*this.x+this.y*this.y)}manhattanLength(){return Math.abs(this.x)+Math.abs(this.y)}normalize(){return this.divideScalar(this.length()||1)}angle(){return Math.atan2(-this.y,-this.x)+Math.PI}angleTo(e){const t=Math.sqrt(this.lengthSq()*e.lengthSq());if(t===0)return Math.PI/2;const i=this.dot(e)/t;return Math.acos(nt(i,-1,1))}distanceTo(e){return Math.sqrt(this.distanceToSquared(e))}distanceToSquared(e){const t=this.x-e.x,i=this.y-e.y;return t*t+i*i}manhattanDistanceTo(e){return Math.abs(this.x-e.x)+Math.abs(this.y-e.y)}setLength(e){return this.normalize().multiplyScalar(e)}lerp(e,t){return this.x+=(e.x-this.x)*t,this.y+=(e.y-this.y)*t,this}lerpVectors(e,t,i){return this.x=e.x+(t.x-e.x)*i,this.y=e.y+(t.y-e.y)*i,this}equals(e){return e.x===this.x&&e.y===this.y}fromArray(e,t=0){return this.x=e[t],this.y=e[t+1],this}toArray(e=[],t=0){return e[t]=this.x,e[t+1]=this.y,e}fromBufferAttribute(e,t){return this.x=e.getX(t),this.y=e.getY(t),this}rotateAround(e,t){const i=Math.cos(t),s=Math.sin(t),r=this.x-e.x,a=this.y-e.y;return this.x=r*i-a*s+e.x,this.y=r*s+a*i+e.y,this}random(){return this.x=Math.random(),this.y=Math.random(),this}*[Symbol.iterator](){yield this.x,yield this.y}};Ec.prototype.isVector2=!0;let Ye=Ec;class Ws{constructor(e=0,t=0,i=0,s=1){this.isQuaternion=!0,this._x=e,this._y=t,this._z=i,this._w=s}static slerpFlat(e,t,i,s,r,a,o){let l=i[s+0],c=i[s+1],d=i[s+2],f=i[s+3],u=r[a+0],g=r[a+1],p=r[a+2],_=r[a+3];if(f!==_||l!==u||c!==g||d!==p){let m=l*u+c*g+d*p+f*_;m<0&&(u=-u,g=-g,p=-p,_=-_,m=-m);let h=1-o;if(m<.9995){const S=Math.acos(m),M=Math.sin(S);h=Math.sin(h*S)/M,o=Math.sin(o*S)/M,l=l*h+u*o,c=c*h+g*o,d=d*h+p*o,f=f*h+_*o}else{l=l*h+u*o,c=c*h+g*o,d=d*h+p*o,f=f*h+_*o;const S=1/Math.sqrt(l*l+c*c+d*d+f*f);l*=S,c*=S,d*=S,f*=S}}e[t]=l,e[t+1]=c,e[t+2]=d,e[t+3]=f}static multiplyQuaternionsFlat(e,t,i,s,r,a){const o=i[s],l=i[s+1],c=i[s+2],d=i[s+3],f=r[a],u=r[a+1],g=r[a+2],p=r[a+3];return e[t]=o*p+d*f+l*g-c*u,e[t+1]=l*p+d*u+c*f-o*g,e[t+2]=c*p+d*g+o*u-l*f,e[t+3]=d*p-o*f-l*u-c*g,e}get x(){return this._x}set x(e){this._x=e,this._onChangeCallback()}get y(){return this._y}set y(e){this._y=e,this._onChangeCallback()}get z(){return this._z}set z(e){this._z=e,this._onChangeCallback()}get w(){return this._w}set w(e){this._w=e,this._onChangeCallback()}set(e,t,i,s){return this._x=e,this._y=t,this._z=i,this._w=s,this._onChangeCallback(),this}clone(){return new this.constructor(this._x,this._y,this._z,this._w)}copy(e){return this._x=e.x,this._y=e.y,this._z=e.z,this._w=e.w,this._onChangeCallback(),this}setFromEuler(e,t=!0){const i=e._x,s=e._y,r=e._z,a=e._order,o=Math.cos,l=Math.sin,c=o(i/2),d=o(s/2),f=o(r/2),u=l(i/2),g=l(s/2),p=l(r/2);switch(a){case"XYZ":this._x=u*d*f+c*g*p,this._y=c*g*f-u*d*p,this._z=c*d*p+u*g*f,this._w=c*d*f-u*g*p;break;case"YXZ":this._x=u*d*f+c*g*p,this._y=c*g*f-u*d*p,this._z=c*d*p-u*g*f,this._w=c*d*f+u*g*p;break;case"ZXY":this._x=u*d*f-c*g*p,this._y=c*g*f+u*d*p,this._z=c*d*p+u*g*f,this._w=c*d*f-u*g*p;break;case"ZYX":this._x=u*d*f-c*g*p,this._y=c*g*f+u*d*p,this._z=c*d*p-u*g*f,this._w=c*d*f+u*g*p;break;case"YZX":this._x=u*d*f+c*g*p,this._y=c*g*f+u*d*p,this._z=c*d*p-u*g*f,this._w=c*d*f-u*g*p;break;case"XZY":this._x=u*d*f-c*g*p,this._y=c*g*f-u*d*p,this._z=c*d*p+u*g*f,this._w=c*d*f+u*g*p;break;default:Ve("Quaternion: .setFromEuler() encountered an unknown order: "+a)}return t===!0&&this._onChangeCallback(),this}setFromAxisAngle(e,t){const i=t/2,s=Math.sin(i);return this._x=e.x*s,this._y=e.y*s,this._z=e.z*s,this._w=Math.cos(i),this._onChangeCallback(),this}setFromRotationMatrix(e){const t=e.elements,i=t[0],s=t[4],r=t[8],a=t[1],o=t[5],l=t[9],c=t[2],d=t[6],f=t[10],u=i+o+f;if(u>0){const g=.5/Math.sqrt(u+1);this._w=.25/g,this._x=(d-l)*g,this._y=(r-c)*g,this._z=(a-s)*g}else if(i>o&&i>f){const g=2*Math.sqrt(1+i-o-f);this._w=(d-l)/g,this._x=.25*g,this._y=(s+a)/g,this._z=(r+c)/g}else if(o>f){const g=2*Math.sqrt(1+o-i-f);this._w=(r-c)/g,this._x=(s+a)/g,this._y=.25*g,this._z=(l+d)/g}else{const g=2*Math.sqrt(1+f-i-o);this._w=(a-s)/g,this._x=(r+c)/g,this._y=(l+d)/g,this._z=.25*g}return this._onChangeCallback(),this}setFromUnitVectors(e,t){let i=e.dot(t)+1;return i<1e-8?(i=0,Math.abs(e.x)>Math.abs(e.z)?(this._x=-e.y,this._y=e.x,this._z=0,this._w=i):(this._x=0,this._y=-e.z,this._z=e.y,this._w=i)):(this._x=e.y*t.z-e.z*t.y,this._y=e.z*t.x-e.x*t.z,this._z=e.x*t.y-e.y*t.x,this._w=i),this.normalize()}angleTo(e){return 2*Math.acos(Math.abs(nt(this.dot(e),-1,1)))}rotateTowards(e,t){const i=this.angleTo(e);if(i===0)return this;const s=Math.min(1,t/i);return this.slerp(e,s),this}identity(){return this.set(0,0,0,1)}invert(){return this.conjugate()}conjugate(){return this._x*=-1,this._y*=-1,this._z*=-1,this._onChangeCallback(),this}dot(e){return this._x*e._x+this._y*e._y+this._z*e._z+this._w*e._w}lengthSq(){return this._x*this._x+this._y*this._y+this._z*this._z+this._w*this._w}length(){return Math.sqrt(this._x*this._x+this._y*this._y+this._z*this._z+this._w*this._w)}normalize(){let e=this.length();return e===0?(this._x=0,this._y=0,this._z=0,this._w=1):(e=1/e,this._x=this._x*e,this._y=this._y*e,this._z=this._z*e,this._w=this._w*e),this._onChangeCallback(),this}multiply(e){return this.multiplyQuaternions(this,e)}premultiply(e){return this.multiplyQuaternions(e,this)}multiplyQuaternions(e,t){const i=e._x,s=e._y,r=e._z,a=e._w,o=t._x,l=t._y,c=t._z,d=t._w;return this._x=i*d+a*o+s*c-r*l,this._y=s*d+a*l+r*o-i*c,this._z=r*d+a*c+i*l-s*o,this._w=a*d-i*o-s*l-r*c,this._onChangeCallback(),this}slerp(e,t){let i=e._x,s=e._y,r=e._z,a=e._w,o=this.dot(e);o<0&&(i=-i,s=-s,r=-r,a=-a,o=-o);let l=1-t;if(o<.9995){const c=Math.acos(o),d=Math.sin(c);l=Math.sin(l*c)/d,t=Math.sin(t*c)/d,this._x=this._x*l+i*t,this._y=this._y*l+s*t,this._z=this._z*l+r*t,this._w=this._w*l+a*t,this._onChangeCallback()}else this._x=this._x*l+i*t,this._y=this._y*l+s*t,this._z=this._z*l+r*t,this._w=this._w*l+a*t,this.normalize();return this}slerpQuaternions(e,t,i){return this.copy(e).slerp(t,i)}random(){const e=2*Math.PI*Math.random(),t=2*Math.PI*Math.random(),i=Math.random(),s=Math.sqrt(1-i),r=Math.sqrt(i);return this.set(s*Math.sin(e),s*Math.cos(e),r*Math.sin(t),r*Math.cos(t))}equals(e){return e._x===this._x&&e._y===this._y&&e._z===this._z&&e._w===this._w}fromArray(e,t=0){return this._x=e[t],this._y=e[t+1],this._z=e[t+2],this._w=e[t+3],this._onChangeCallback(),this}toArray(e=[],t=0){return e[t]=this._x,e[t+1]=this._y,e[t+2]=this._z,e[t+3]=this._w,e}fromBufferAttribute(e,t){return this._x=e.getX(t),this._y=e.getY(t),this._z=e.getZ(t),this._w=e.getW(t),this._onChangeCallback(),this}toJSON(){return this.toArray()}_onChange(e){return this._onChangeCallback=e,this}_onChangeCallback(){}*[Symbol.iterator](){yield this._x,yield this._y,yield this._z,yield this._w}}const Tc=class Tc{constructor(e=0,t=0,i=0){this.x=e,this.y=t,this.z=i}set(e,t,i){return i===void 0&&(i=this.z),this.x=e,this.y=t,this.z=i,this}setScalar(e){return this.x=e,this.y=e,this.z=e,this}setX(e){return this.x=e,this}setY(e){return this.y=e,this}setZ(e){return this.z=e,this}setComponent(e,t){switch(e){case 0:this.x=t;break;case 1:this.y=t;break;case 2:this.z=t;break;default:throw new Error("THREE.Vector3: index is out of range: "+e)}return this}getComponent(e){switch(e){case 0:return this.x;case 1:return this.y;case 2:return this.z;default:throw new Error("THREE.Vector3: index is out of range: "+e)}}clone(){return new this.constructor(this.x,this.y,this.z)}copy(e){return this.x=e.x,this.y=e.y,this.z=e.z,this}add(e){return this.x+=e.x,this.y+=e.y,this.z+=e.z,this}addScalar(e){return this.x+=e,this.y+=e,this.z+=e,this}addVectors(e,t){return this.x=e.x+t.x,this.y=e.y+t.y,this.z=e.z+t.z,this}addScaledVector(e,t){return this.x+=e.x*t,this.y+=e.y*t,this.z+=e.z*t,this}sub(e){return this.x-=e.x,this.y-=e.y,this.z-=e.z,this}subScalar(e){return this.x-=e,this.y-=e,this.z-=e,this}subVectors(e,t){return this.x=e.x-t.x,this.y=e.y-t.y,this.z=e.z-t.z,this}multiply(e){return this.x*=e.x,this.y*=e.y,this.z*=e.z,this}multiplyScalar(e){return this.x*=e,this.y*=e,this.z*=e,this}multiplyVectors(e,t){return this.x=e.x*t.x,this.y=e.y*t.y,this.z=e.z*t.z,this}applyEuler(e){return this.applyQuaternion(jc.setFromEuler(e))}applyAxisAngle(e,t){return this.applyQuaternion(jc.setFromAxisAngle(e,t))}applyMatrix3(e){const t=this.x,i=this.y,s=this.z,r=e.elements;return this.x=r[0]*t+r[3]*i+r[6]*s,this.y=r[1]*t+r[4]*i+r[7]*s,this.z=r[2]*t+r[5]*i+r[8]*s,this}applyNormalMatrix(e){return this.applyMatrix3(e).normalize()}applyMatrix4(e){const t=this.x,i=this.y,s=this.z,r=e.elements,a=1/(r[3]*t+r[7]*i+r[11]*s+r[15]);return this.x=(r[0]*t+r[4]*i+r[8]*s+r[12])*a,this.y=(r[1]*t+r[5]*i+r[9]*s+r[13])*a,this.z=(r[2]*t+r[6]*i+r[10]*s+r[14])*a,this}applyQuaternion(e){const t=this.x,i=this.y,s=this.z,r=e.x,a=e.y,o=e.z,l=e.w,c=2*(a*s-o*i),d=2*(o*t-r*s),f=2*(r*i-a*t);return this.x=t+l*c+a*f-o*d,this.y=i+l*d+o*c-r*f,this.z=s+l*f+r*d-a*c,this}project(e){return this.applyMatrix4(e.matrixWorldInverse).applyMatrix4(e.projectionMatrix)}unproject(e){return this.applyMatrix4(e.projectionMatrixInverse).applyMatrix4(e.matrixWorld)}transformDirection(e){const t=this.x,i=this.y,s=this.z,r=e.elements;return this.x=r[0]*t+r[4]*i+r[8]*s,this.y=r[1]*t+r[5]*i+r[9]*s,this.z=r[2]*t+r[6]*i+r[10]*s,this.normalize()}divide(e){return this.x/=e.x,this.y/=e.y,this.z/=e.z,this}divideScalar(e){return this.multiplyScalar(1/e)}min(e){return this.x=Math.min(this.x,e.x),this.y=Math.min(this.y,e.y),this.z=Math.min(this.z,e.z),this}max(e){return this.x=Math.max(this.x,e.x),this.y=Math.max(this.y,e.y),this.z=Math.max(this.z,e.z),this}clamp(e,t){return this.x=nt(this.x,e.x,t.x),this.y=nt(this.y,e.y,t.y),this.z=nt(this.z,e.z,t.z),this}clampScalar(e,t){return this.x=nt(this.x,e,t),this.y=nt(this.y,e,t),this.z=nt(this.z,e,t),this}clampLength(e,t){const i=this.length();return this.divideScalar(i||1).multiplyScalar(nt(i,e,t))}floor(){return this.x=Math.floor(this.x),this.y=Math.floor(this.y),this.z=Math.floor(this.z),this}ceil(){return this.x=Math.ceil(this.x),this.y=Math.ceil(this.y),this.z=Math.ceil(this.z),this}round(){return this.x=Math.round(this.x),this.y=Math.round(this.y),this.z=Math.round(this.z),this}roundToZero(){return this.x=Math.trunc(this.x),this.y=Math.trunc(this.y),this.z=Math.trunc(this.z),this}negate(){return this.x=-this.x,this.y=-this.y,this.z=-this.z,this}dot(e){return this.x*e.x+this.y*e.y+this.z*e.z}lengthSq(){return this.x*this.x+this.y*this.y+this.z*this.z}length(){return Math.sqrt(this.x*this.x+this.y*this.y+this.z*this.z)}manhattanLength(){return Math.abs(this.x)+Math.abs(this.y)+Math.abs(this.z)}normalize(){return this.divideScalar(this.length()||1)}setLength(e){return this.normalize().multiplyScalar(e)}lerp(e,t){return this.x+=(e.x-this.x)*t,this.y+=(e.y-this.y)*t,this.z+=(e.z-this.z)*t,this}lerpVectors(e,t,i){return this.x=e.x+(t.x-e.x)*i,this.y=e.y+(t.y-e.y)*i,this.z=e.z+(t.z-e.z)*i,this}cross(e){return this.crossVectors(this,e)}crossVectors(e,t){const i=e.x,s=e.y,r=e.z,a=t.x,o=t.y,l=t.z;return this.x=s*l-r*o,this.y=r*a-i*l,this.z=i*o-s*a,this}projectOnVector(e){const t=e.lengthSq();if(t===0)return this.set(0,0,0);const i=e.dot(this)/t;return this.copy(e).multiplyScalar(i)}projectOnPlane(e){return lo.copy(this).projectOnVector(e),this.sub(lo)}reflect(e){return this.sub(lo.copy(e).multiplyScalar(2*this.dot(e)))}angleTo(e){const t=Math.sqrt(this.lengthSq()*e.lengthSq());if(t===0)return Math.PI/2;const i=this.dot(e)/t;return Math.acos(nt(i,-1,1))}distanceTo(e){return Math.sqrt(this.distanceToSquared(e))}distanceToSquared(e){const t=this.x-e.x,i=this.y-e.y,s=this.z-e.z;return t*t+i*i+s*s}manhattanDistanceTo(e){return Math.abs(this.x-e.x)+Math.abs(this.y-e.y)+Math.abs(this.z-e.z)}setFromSpherical(e){return this.setFromSphericalCoords(e.radius,e.phi,e.theta)}setFromSphericalCoords(e,t,i){const s=Math.sin(t)*e;return this.x=s*Math.sin(i),this.y=Math.cos(t)*e,this.z=s*Math.cos(i),this}setFromCylindrical(e){return this.setFromCylindricalCoords(e.radius,e.theta,e.y)}setFromCylindricalCoords(e,t,i){return this.x=e*Math.sin(t),this.y=i,this.z=e*Math.cos(t),this}setFromMatrixPosition(e){const t=e.elements;return this.x=t[12],this.y=t[13],this.z=t[14],this}setFromMatrixScale(e){const t=this.setFromMatrixColumn(e,0).length(),i=this.setFromMatrixColumn(e,1).length(),s=this.setFromMatrixColumn(e,2).length();return this.x=t,this.y=i,this.z=s,this}setFromMatrixColumn(e,t){return this.fromArray(e.elements,t*4)}setFromMatrix3Column(e,t){return this.fromArray(e.elements,t*3)}setFromEuler(e){return this.x=e._x,this.y=e._y,this.z=e._z,this}setFromColor(e){return this.x=e.r,this.y=e.g,this.z=e.b,this}equals(e){return e.x===this.x&&e.y===this.y&&e.z===this.z}fromArray(e,t=0){return this.x=e[t],this.y=e[t+1],this.z=e[t+2],this}toArray(e=[],t=0){return e[t]=this.x,e[t+1]=this.y,e[t+2]=this.z,e}fromBufferAttribute(e,t){return this.x=e.getX(t),this.y=e.getY(t),this.z=e.getZ(t),this}random(){return this.x=Math.random(),this.y=Math.random(),this.z=Math.random(),this}randomDirection(){const e=Math.random()*Math.PI*2,t=Math.random()*2-1,i=Math.sqrt(1-t*t);return this.x=i*Math.cos(e),this.y=t,this.z=i*Math.sin(e),this}*[Symbol.iterator](){yield this.x,yield this.y,yield this.z}};Tc.prototype.isVector3=!0;let U=Tc;const lo=new U,jc=new Ws,Ac=class Ac{constructor(e,t,i,s,r,a,o,l,c){this.elements=[1,0,0,0,1,0,0,0,1],e!==void 0&&this.set(e,t,i,s,r,a,o,l,c)}set(e,t,i,s,r,a,o,l,c){const d=this.elements;return d[0]=e,d[1]=s,d[2]=o,d[3]=t,d[4]=r,d[5]=l,d[6]=i,d[7]=a,d[8]=c,this}identity(){return this.set(1,0,0,0,1,0,0,0,1),this}copy(e){const t=this.elements,i=e.elements;return t[0]=i[0],t[1]=i[1],t[2]=i[2],t[3]=i[3],t[4]=i[4],t[5]=i[5],t[6]=i[6],t[7]=i[7],t[8]=i[8],this}extractBasis(e,t,i){return e.setFromMatrix3Column(this,0),t.setFromMatrix3Column(this,1),i.setFromMatrix3Column(this,2),this}setFromMatrix4(e){const t=e.elements;return this.set(t[0],t[4],t[8],t[1],t[5],t[9],t[2],t[6],t[10]),this}multiply(e){return this.multiplyMatrices(this,e)}premultiply(e){return this.multiplyMatrices(e,this)}multiplyMatrices(e,t){const i=e.elements,s=t.elements,r=this.elements,a=i[0],o=i[3],l=i[6],c=i[1],d=i[4],f=i[7],u=i[2],g=i[5],p=i[8],_=s[0],m=s[3],h=s[6],S=s[1],M=s[4],b=s[7],E=s[2],y=s[5],C=s[8];return r[0]=a*_+o*S+l*E,r[3]=a*m+o*M+l*y,r[6]=a*h+o*b+l*C,r[1]=c*_+d*S+f*E,r[4]=c*m+d*M+f*y,r[7]=c*h+d*b+f*C,r[2]=u*_+g*S+p*E,r[5]=u*m+g*M+p*y,r[8]=u*h+g*b+p*C,this}multiplyScalar(e){const t=this.elements;return t[0]*=e,t[3]*=e,t[6]*=e,t[1]*=e,t[4]*=e,t[7]*=e,t[2]*=e,t[5]*=e,t[8]*=e,this}determinant(){const e=this.elements,t=e[0],i=e[1],s=e[2],r=e[3],a=e[4],o=e[5],l=e[6],c=e[7],d=e[8];return t*a*d-t*o*c-i*r*d+i*o*l+s*r*c-s*a*l}invert(){const e=this.elements,t=e[0],i=e[1],s=e[2],r=e[3],a=e[4],o=e[5],l=e[6],c=e[7],d=e[8],f=d*a-o*c,u=o*l-d*r,g=c*r-a*l,p=t*f+i*u+s*g;if(p===0)return this.set(0,0,0,0,0,0,0,0,0);const _=1/p;return e[0]=f*_,e[1]=(s*c-d*i)*_,e[2]=(o*i-s*a)*_,e[3]=u*_,e[4]=(d*t-s*l)*_,e[5]=(s*r-o*t)*_,e[6]=g*_,e[7]=(i*l-c*t)*_,e[8]=(a*t-i*r)*_,this}transpose(){let e;const t=this.elements;return e=t[1],t[1]=t[3],t[3]=e,e=t[2],t[2]=t[6],t[6]=e,e=t[5],t[5]=t[7],t[7]=e,this}getNormalMatrix(e){return this.setFromMatrix4(e).invert().transpose()}transposeIntoArray(e){const t=this.elements;return e[0]=t[0],e[1]=t[3],e[2]=t[6],e[3]=t[1],e[4]=t[4],e[5]=t[7],e[6]=t[2],e[7]=t[5],e[8]=t[8],this}setUvTransform(e,t,i,s,r,a,o){const l=Math.cos(r),c=Math.sin(r);return this.set(i*l,i*c,-i*(l*a+c*o)+a+e,-s*c,s*l,-s*(-c*a+l*o)+o+t,0,0,1),this}scale(e,t){return Cs("Matrix3: .scale() is deprecated. Use .makeScale() instead."),this.premultiply(co.makeScale(e,t)),this}rotate(e){return Cs("Matrix3: .rotate() is deprecated. Use .makeRotation() instead."),this.premultiply(co.makeRotation(-e)),this}translate(e,t){return Cs("Matrix3: .translate() is deprecated. Use .makeTranslation() instead."),this.premultiply(co.makeTranslation(e,t)),this}makeTranslation(e,t){return e.isVector2?this.set(1,0,e.x,0,1,e.y,0,0,1):this.set(1,0,e,0,1,t,0,0,1),this}makeRotation(e){const t=Math.cos(e),i=Math.sin(e);return this.set(t,-i,0,i,t,0,0,0,1),this}makeScale(e,t){return this.set(e,0,0,0,t,0,0,0,1),this}equals(e){const t=this.elements,i=e.elements;for(let s=0;s<9;s++)if(t[s]!==i[s])return!1;return!0}fromArray(e,t=0){for(let i=0;i<9;i++)this.elements[i]=e[i+t];return this}toArray(e=[],t=0){const i=this.elements;return e[t]=i[0],e[t+1]=i[1],e[t+2]=i[2],e[t+3]=i[3],e[t+4]=i[4],e[t+5]=i[5],e[t+6]=i[6],e[t+7]=i[7],e[t+8]=i[8],e}clone(){return new this.constructor().fromArray(this.elements)}};Ac.prototype.isMatrix3=!0;let Xe=Ac;const co=new Xe,ed=new Xe().set(.4123908,.3575843,.1804808,.212639,.7151687,.0721923,.0193308,.1191948,.9505322),td=new Xe().set(3.2409699,-1.5373832,-.4986108,-.9692436,1.8759675,.0415551,.0556301,-.203977,1.0569715);function Fp(){const n={enabled:!0,workingColorSpace:Pa,spaces:{},convert:function(s,r,a){return this.enabled===!1||r===a||!r||!a||(this.spaces[r].transfer===mt&&(s.r=ri(s.r),s.g=ri(s.g),s.b=ri(s.b)),this.spaces[r].primaries!==this.spaces[a].primaries&&(s.applyMatrix3(this.spaces[r].toXYZ),s.applyMatrix3(this.spaces[a].fromXYZ)),this.spaces[a].transfer===mt&&(s.r=Ps(s.r),s.g=Ps(s.g),s.b=Ps(s.b))),s},workingToColorSpace:function(s,r){return this.convert(s,this.workingColorSpace,r)},colorSpaceToWorking:function(s,r){return this.convert(s,r,this.workingColorSpace)},getPrimaries:function(s){return this.spaces[s].primaries},getTransfer:function(s){return s===Mi?La:this.spaces[s].transfer},getToneMappingMode:function(s){return this.spaces[s].outputColorSpaceConfig.toneMappingMode||"standard"},getLuminanceCoefficients:function(s,r=this.workingColorSpace){return s.fromArray(this.spaces[r].luminanceCoefficients)},define:function(s){Object.assign(this.spaces,s)},_getMatrix:function(s,r,a){return s.copy(this.spaces[r].toXYZ).multiply(this.spaces[a].fromXYZ)},_getDrawingBufferColorSpace:function(s){return this.spaces[s].outputColorSpaceConfig.drawingBufferColorSpace},_getUnpackColorSpace:function(s=this.workingColorSpace){return this.spaces[s].workingColorSpaceConfig.unpackColorSpace},fromWorkingColorSpace:function(s,r){return Cs("ColorManagement: .fromWorkingColorSpace() has been renamed to .workingToColorSpace()."),n.workingToColorSpace(s,r)},toWorkingColorSpace:function(s,r){return Cs("ColorManagement: .toWorkingColorSpace() has been renamed to .colorSpaceToWorking()."),n.colorSpaceToWorking(s,r)}},e=[.64,.33,.3,.6,.15,.06],t=[.2126,.7152,.0722],i=[.3127,.329];return n.define({[Pa]:{primaries:e,whitePoint:i,transfer:La,toXYZ:ed,fromXYZ:td,luminanceCoefficients:t,workingColorSpaceConfig:{unpackColorSpace:bn},outputColorSpaceConfig:{drawingBufferColorSpace:bn}},[bn]:{primaries:e,whitePoint:i,transfer:mt,toXYZ:ed,fromXYZ:td,luminanceCoefficients:t,outputColorSpaceConfig:{drawingBufferColorSpace:bn}}}),n}const rt=Fp();function ri(n){return n<.04045?n*.0773993808:Math.pow(n*.9478672986+.0521327014,2.4)}function Ps(n){return n<.0031308?n*12.92:1.055*Math.pow(n,.41666)-.055}let ns;class kp{static getDataURL(e,t="image/png"){if(/^data:/i.test(e.src)||typeof HTMLCanvasElement>"u")return e.src;let i;if(e instanceof HTMLCanvasElement)i=e;else{ns===void 0&&(ns=Da("canvas")),ns.width=e.width,ns.height=e.height;const s=ns.getContext("2d");e instanceof ImageData?s.putImageData(e,0,0):s.drawImage(e,0,0,e.width,e.height),i=ns}return i.toDataURL(t)}static sRGBToLinear(e){if(typeof HTMLImageElement<"u"&&e instanceof HTMLImageElement||typeof HTMLCanvasElement<"u"&&e instanceof HTMLCanvasElement||typeof ImageBitmap<"u"&&e instanceof ImageBitmap){const t=Da("canvas");t.width=e.width,t.height=e.height;const i=t.getContext("2d");i.drawImage(e,0,0,e.width,e.height);const s=i.getImageData(0,0,e.width,e.height),r=s.data;for(let a=0;a<r.length;a++)r[a]=ri(r[a]/255)*255;return i.putImageData(s,0,0),t}else if(e.data){const t=e.data.slice(0);for(let i=0;i<t.length;i++)t instanceof Uint8Array||t instanceof Uint8ClampedArray?t[i]=Math.floor(ri(t[i]/255)*255):t[i]=ri(t[i]);return{data:t,width:e.width,height:e.height}}else return Ve("ImageUtils.sRGBToLinear(): Unsupported image type. No color space conversion applied."),e}}let Op=0;class pc{constructor(e=null){this.isSource=!0,Object.defineProperty(this,"id",{value:Op++}),this.uuid=si(),this.data=e,this.dataReady=!0,this.version=0}getSize(e){const t=this.data;return typeof HTMLVideoElement<"u"&&t instanceof HTMLVideoElement?e.set(t.videoWidth,t.videoHeight,0):typeof VideoFrame<"u"&&t instanceof VideoFrame?e.set(t.displayWidth,t.displayHeight,0):t!==null?e.set(t.width,t.height,t.depth||0):e.set(0,0,0),e}set needsUpdate(e){e===!0&&this.version++}toJSON(e){const t=e===void 0||typeof e=="string";if(!t&&e.images[this.uuid]!==void 0)return e.images[this.uuid];const i={uuid:this.uuid,url:""},s=this.data;if(s!==null){let r;if(Array.isArray(s)){r=[];for(let a=0,o=s.length;a<o;a++)s[a].isDataTexture?r.push(uo(s[a].image)):r.push(uo(s[a]))}else r=uo(s);i.url=r}return t||(e.images[this.uuid]=i),i}}function uo(n){return typeof HTMLImageElement<"u"&&n instanceof HTMLImageElement||typeof HTMLCanvasElement<"u"&&n instanceof HTMLCanvasElement||typeof ImageBitmap<"u"&&n instanceof ImageBitmap?kp.getDataURL(n):n.data?{data:Array.from(n.data),width:n.width,height:n.height,type:n.data.constructor.name}:(Ve("Texture: Unable to serialize Texture."),{})}let Bp=0;const ho=new U;class Jt extends Ri{constructor(e=Jt.DEFAULT_IMAGE,t=Jt.DEFAULT_MAPPING,i=ei,s=ei,r=Zt,a=Hi,o=Dn,l=fn,c=Jt.DEFAULT_ANISOTROPY,d=Mi){super(),this.isTexture=!0,Object.defineProperty(this,"id",{value:Bp++}),this.uuid=si(),this.name="",this.source=new pc(e),this.mipmaps=[],this.mapping=t,this.channel=0,this.wrapS=i,this.wrapT=s,this.magFilter=r,this.minFilter=a,this.anisotropy=c,this.format=o,this.internalFormat=null,this.type=l,this.offset=new Ye(0,0),this.repeat=new Ye(1,1),this.center=new Ye(0,0),this.rotation=0,this.matrixAutoUpdate=!0,this.matrix=new Xe,this.generateMipmaps=!0,this.premultiplyAlpha=!1,this.flipY=!0,this.unpackAlignment=4,this.colorSpace=d,this.userData={},this.updateRanges=[],this.version=0,this.onUpdate=null,this.renderTarget=null,this.isRenderTargetTexture=!1,this.isArrayTexture=!!(e&&e.depth&&e.depth>1),this.pmremVersion=0,this.normalized=!1}get width(){return this.source.getSize(ho).x}get height(){return this.source.getSize(ho).y}get depth(){return this.source.getSize(ho).z}get image(){return this.source.data}set image(e){this.source.data=e}updateMatrix(){this.matrix.setUvTransform(this.offset.x,this.offset.y,this.repeat.x,this.repeat.y,this.rotation,this.center.x,this.center.y)}addUpdateRange(e,t){this.updateRanges.push({start:e,count:t})}clearUpdateRanges(){this.updateRanges.length=0}clone(){return new this.constructor().copy(this)}copy(e){return this.name=e.name,this.source=e.source,this.mipmaps=e.mipmaps.slice(0),this.mapping=e.mapping,this.channel=e.channel,this.wrapS=e.wrapS,this.wrapT=e.wrapT,this.magFilter=e.magFilter,this.minFilter=e.minFilter,this.anisotropy=e.anisotropy,this.format=e.format,this.internalFormat=e.internalFormat,this.type=e.type,this.normalized=e.normalized,this.offset.copy(e.offset),this.repeat.copy(e.repeat),this.center.copy(e.center),this.rotation=e.rotation,this.matrixAutoUpdate=e.matrixAutoUpdate,this.matrix.copy(e.matrix),this.generateMipmaps=e.generateMipmaps,this.premultiplyAlpha=e.premultiplyAlpha,this.flipY=e.flipY,this.unpackAlignment=e.unpackAlignment,this.colorSpace=e.colorSpace,this.renderTarget=e.renderTarget,this.isRenderTargetTexture=e.isRenderTargetTexture,this.isArrayTexture=e.isArrayTexture,this.userData=JSON.parse(JSON.stringify(e.userData)),this.needsUpdate=!0,this}setValues(e){for(const t in e){const i=e[t];if(i===void 0){Ve(`Texture.setValues(): parameter '${t}' has value of undefined.`);continue}const s=this[t];if(s===void 0){Ve(`Texture.setValues(): property '${t}' does not exist.`);continue}s&&i&&s.isVector2&&i.isVector2||s&&i&&s.isVector3&&i.isVector3||s&&i&&s.isMatrix3&&i.isMatrix3?s.copy(i):this[t]=i}}toJSON(e){const t=e===void 0||typeof e=="string";if(!t&&e.textures[this.uuid]!==void 0)return e.textures[this.uuid];const i={metadata:{version:4.7,type:"Texture",generator:"Texture.toJSON"},uuid:this.uuid,name:this.name,image:this.source.toJSON(e).uuid,mapping:this.mapping,channel:this.channel,repeat:[this.repeat.x,this.repeat.y],offset:[this.offset.x,this.offset.y],center:[this.center.x,this.center.y],rotation:this.rotation,wrap:[this.wrapS,this.wrapT],format:this.format,internalFormat:this.internalFormat,type:this.type,normalized:this.normalized,colorSpace:this.colorSpace,minFilter:this.minFilter,magFilter:this.magFilter,anisotropy:this.anisotropy,flipY:this.flipY,generateMipmaps:this.generateMipmaps,premultiplyAlpha:this.premultiplyAlpha,unpackAlignment:this.unpackAlignment};return Object.keys(this.userData).length>0&&(i.userData=this.userData),t||(e.textures[this.uuid]=i),i}dispose(){this.dispatchEvent({type:"dispose"})}transformUv(e){if(this.mapping!==Yu)return e;if(e.applyMatrix3(this.matrix),e.x<0||e.x>1)switch(this.wrapS){case ol:e.x=e.x-Math.floor(e.x);break;case ei:e.x=e.x<0?0:1;break;case ll:Math.abs(Math.floor(e.x)%2)===1?e.x=Math.ceil(e.x)-e.x:e.x=e.x-Math.floor(e.x);break}if(e.y<0||e.y>1)switch(this.wrapT){case ol:e.y=e.y-Math.floor(e.y);break;case ei:e.y=e.y<0?0:1;break;case ll:Math.abs(Math.floor(e.y)%2)===1?e.y=Math.ceil(e.y)-e.y:e.y=e.y-Math.floor(e.y);break}return this.flipY&&(e.y=1-e.y),e}set needsUpdate(e){e===!0&&(this.version++,this.source.needsUpdate=!0)}set needsPMREMUpdate(e){e===!0&&this.pmremVersion++}}Jt.DEFAULT_IMAGE=null;Jt.DEFAULT_MAPPING=Yu;Jt.DEFAULT_ANISOTROPY=1;const Cc=class Cc{constructor(e=0,t=0,i=0,s=1){this.x=e,this.y=t,this.z=i,this.w=s}get width(){return this.z}set width(e){this.z=e}get height(){return this.w}set height(e){this.w=e}set(e,t,i,s){return this.x=e,this.y=t,this.z=i,this.w=s,this}setScalar(e){return this.x=e,this.y=e,this.z=e,this.w=e,this}setX(e){return this.x=e,this}setY(e){return this.y=e,this}setZ(e){return this.z=e,this}setW(e){return this.w=e,this}setComponent(e,t){switch(e){case 0:this.x=t;break;case 1:this.y=t;break;case 2:this.z=t;break;case 3:this.w=t;break;default:throw new Error("THREE.Vector4: index is out of range: "+e)}return this}getComponent(e){switch(e){case 0:return this.x;case 1:return this.y;case 2:return this.z;case 3:return this.w;default:throw new Error("THREE.Vector4: index is out of range: "+e)}}clone(){return new this.constructor(this.x,this.y,this.z,this.w)}copy(e){return this.x=e.x,this.y=e.y,this.z=e.z,this.w=e.w!==void 0?e.w:1,this}add(e){return this.x+=e.x,this.y+=e.y,this.z+=e.z,this.w+=e.w,this}addScalar(e){return this.x+=e,this.y+=e,this.z+=e,this.w+=e,this}addVectors(e,t){return this.x=e.x+t.x,this.y=e.y+t.y,this.z=e.z+t.z,this.w=e.w+t.w,this}addScaledVector(e,t){return this.x+=e.x*t,this.y+=e.y*t,this.z+=e.z*t,this.w+=e.w*t,this}sub(e){return this.x-=e.x,this.y-=e.y,this.z-=e.z,this.w-=e.w,this}subScalar(e){return this.x-=e,this.y-=e,this.z-=e,this.w-=e,this}subVectors(e,t){return this.x=e.x-t.x,this.y=e.y-t.y,this.z=e.z-t.z,this.w=e.w-t.w,this}multiply(e){return this.x*=e.x,this.y*=e.y,this.z*=e.z,this.w*=e.w,this}multiplyScalar(e){return this.x*=e,this.y*=e,this.z*=e,this.w*=e,this}applyMatrix4(e){const t=this.x,i=this.y,s=this.z,r=this.w,a=e.elements;return this.x=a[0]*t+a[4]*i+a[8]*s+a[12]*r,this.y=a[1]*t+a[5]*i+a[9]*s+a[13]*r,this.z=a[2]*t+a[6]*i+a[10]*s+a[14]*r,this.w=a[3]*t+a[7]*i+a[11]*s+a[15]*r,this}divide(e){return this.x/=e.x,this.y/=e.y,this.z/=e.z,this.w/=e.w,this}divideScalar(e){return this.multiplyScalar(1/e)}setAxisAngleFromQuaternion(e){this.w=2*Math.acos(e.w);const t=Math.sqrt(1-e.w*e.w);return t<1e-4?(this.x=1,this.y=0,this.z=0):(this.x=e.x/t,this.y=e.y/t,this.z=e.z/t),this}setAxisAngleFromRotationMatrix(e){let t,i,s,r;const l=e.elements,c=l[0],d=l[4],f=l[8],u=l[1],g=l[5],p=l[9],_=l[2],m=l[6],h=l[10];if(Math.abs(d-u)<.01&&Math.abs(f-_)<.01&&Math.abs(p-m)<.01){if(Math.abs(d+u)<.1&&Math.abs(f+_)<.1&&Math.abs(p+m)<.1&&Math.abs(c+g+h-3)<.1)return this.set(1,0,0,0),this;t=Math.PI;const M=(c+1)/2,b=(g+1)/2,E=(h+1)/2,y=(d+u)/4,C=(f+_)/4,x=(p+m)/4;return M>b&&M>E?M<.01?(i=0,s=.707106781,r=.707106781):(i=Math.sqrt(M),s=y/i,r=C/i):b>E?b<.01?(i=.707106781,s=0,r=.707106781):(s=Math.sqrt(b),i=y/s,r=x/s):E<.01?(i=.707106781,s=.707106781,r=0):(r=Math.sqrt(E),i=C/r,s=x/r),this.set(i,s,r,t),this}let S=Math.sqrt((m-p)*(m-p)+(f-_)*(f-_)+(u-d)*(u-d));return Math.abs(S)<.001&&(S=1),this.x=(m-p)/S,this.y=(f-_)/S,this.z=(u-d)/S,this.w=Math.acos((c+g+h-1)/2),this}setFromMatrixPosition(e){const t=e.elements;return this.x=t[12],this.y=t[13],this.z=t[14],this.w=t[15],this}min(e){return this.x=Math.min(this.x,e.x),this.y=Math.min(this.y,e.y),this.z=Math.min(this.z,e.z),this.w=Math.min(this.w,e.w),this}max(e){return this.x=Math.max(this.x,e.x),this.y=Math.max(this.y,e.y),this.z=Math.max(this.z,e.z),this.w=Math.max(this.w,e.w),this}clamp(e,t){return this.x=nt(this.x,e.x,t.x),this.y=nt(this.y,e.y,t.y),this.z=nt(this.z,e.z,t.z),this.w=nt(this.w,e.w,t.w),this}clampScalar(e,t){return this.x=nt(this.x,e,t),this.y=nt(this.y,e,t),this.z=nt(this.z,e,t),this.w=nt(this.w,e,t),this}clampLength(e,t){const i=this.length();return this.divideScalar(i||1).multiplyScalar(nt(i,e,t))}floor(){return this.x=Math.floor(this.x),this.y=Math.floor(this.y),this.z=Math.floor(this.z),this.w=Math.floor(this.w),this}ceil(){return this.x=Math.ceil(this.x),this.y=Math.ceil(this.y),this.z=Math.ceil(this.z),this.w=Math.ceil(this.w),this}round(){return this.x=Math.round(this.x),this.y=Math.round(this.y),this.z=Math.round(this.z),this.w=Math.round(this.w),this}roundToZero(){return this.x=Math.trunc(this.x),this.y=Math.trunc(this.y),this.z=Math.trunc(this.z),this.w=Math.trunc(this.w),this}negate(){return this.x=-this.x,this.y=-this.y,this.z=-this.z,this.w=-this.w,this}dot(e){return this.x*e.x+this.y*e.y+this.z*e.z+this.w*e.w}lengthSq(){return this.x*this.x+this.y*this.y+this.z*this.z+this.w*this.w}length(){return Math.sqrt(this.x*this.x+this.y*this.y+this.z*this.z+this.w*this.w)}manhattanLength(){return Math.abs(this.x)+Math.abs(this.y)+Math.abs(this.z)+Math.abs(this.w)}normalize(){return this.divideScalar(this.length()||1)}setLength(e){return this.normalize().multiplyScalar(e)}lerp(e,t){return this.x+=(e.x-this.x)*t,this.y+=(e.y-this.y)*t,this.z+=(e.z-this.z)*t,this.w+=(e.w-this.w)*t,this}lerpVectors(e,t,i){return this.x=e.x+(t.x-e.x)*i,this.y=e.y+(t.y-e.y)*i,this.z=e.z+(t.z-e.z)*i,this.w=e.w+(t.w-e.w)*i,this}equals(e){return e.x===this.x&&e.y===this.y&&e.z===this.z&&e.w===this.w}fromArray(e,t=0){return this.x=e[t],this.y=e[t+1],this.z=e[t+2],this.w=e[t+3],this}toArray(e=[],t=0){return e[t]=this.x,e[t+1]=this.y,e[t+2]=this.z,e[t+3]=this.w,e}fromBufferAttribute(e,t){return this.x=e.getX(t),this.y=e.getY(t),this.z=e.getZ(t),this.w=e.getW(t),this}random(){return this.x=Math.random(),this.y=Math.random(),this.z=Math.random(),this.w=Math.random(),this}*[Symbol.iterator](){yield this.x,yield this.y,yield this.z,yield this.w}};Cc.prototype.isVector4=!0;let Pt=Cc;class zp extends Ri{constructor(e=1,t=1,i={}){super(),i=Object.assign({generateMipmaps:!1,internalFormat:null,minFilter:Zt,depthBuffer:!0,stencilBuffer:!1,resolveDepthBuffer:!0,resolveStencilBuffer:!0,depthTexture:null,samples:0,count:1,depth:1,multiview:!1,useArrayDepthTexture:!1},i),this.isRenderTarget=!0,this.width=e,this.height=t,this.depth=i.depth,this.scissor=new Pt(0,0,e,t),this.scissorTest=!1,this.viewport=new Pt(0,0,e,t),this.textures=[];const s={width:e,height:t,depth:i.depth},r=new Jt(s),a=i.count;for(let o=0;o<a;o++)this.textures[o]=r.clone(),this.textures[o].isRenderTargetTexture=!0,this.textures[o].renderTarget=this;this._setTextureOptions(i),this.depthBuffer=i.depthBuffer,this.stencilBuffer=i.stencilBuffer,this.resolveDepthBuffer=i.resolveDepthBuffer,this.resolveStencilBuffer=i.resolveStencilBuffer,this._depthTexture=null,this.depthTexture=i.depthTexture,this.samples=i.samples,this.multiview=i.multiview,this.useArrayDepthTexture=i.useArrayDepthTexture}_setTextureOptions(e={}){const t={minFilter:Zt,generateMipmaps:!1,flipY:!1,internalFormat:null};e.mapping!==void 0&&(t.mapping=e.mapping),e.wrapS!==void 0&&(t.wrapS=e.wrapS),e.wrapT!==void 0&&(t.wrapT=e.wrapT),e.wrapR!==void 0&&(t.wrapR=e.wrapR),e.magFilter!==void 0&&(t.magFilter=e.magFilter),e.minFilter!==void 0&&(t.minFilter=e.minFilter),e.format!==void 0&&(t.format=e.format),e.type!==void 0&&(t.type=e.type),e.anisotropy!==void 0&&(t.anisotropy=e.anisotropy),e.colorSpace!==void 0&&(t.colorSpace=e.colorSpace),e.flipY!==void 0&&(t.flipY=e.flipY),e.generateMipmaps!==void 0&&(t.generateMipmaps=e.generateMipmaps),e.internalFormat!==void 0&&(t.internalFormat=e.internalFormat);for(let i=0;i<this.textures.length;i++)this.textures[i].setValues(t)}get texture(){return this.textures[0]}set texture(e){this.textures[0]=e}set depthTexture(e){this._depthTexture!==null&&(this._depthTexture.renderTarget=null),e!==null&&(e.renderTarget=this),this._depthTexture=e}get depthTexture(){return this._depthTexture}setSize(e,t,i=1){if(this.width!==e||this.height!==t||this.depth!==i){this.width=e,this.height=t,this.depth=i;for(let s=0,r=this.textures.length;s<r;s++)this.textures[s].image.width=e,this.textures[s].image.height=t,this.textures[s].image.depth=i,this.textures[s].isData3DTexture!==!0&&(this.textures[s].isArrayTexture=this.textures[s].image.depth>1);this.dispose()}this.viewport.set(0,0,e,t),this.scissor.set(0,0,e,t)}clone(){return new this.constructor().copy(this)}copy(e){this.width=e.width,this.height=e.height,this.depth=e.depth,this.scissor.copy(e.scissor),this.scissorTest=e.scissorTest,this.viewport.copy(e.viewport),this.textures.length=0;for(let t=0,i=e.textures.length;t<i;t++){this.textures[t]=e.textures[t].clone(),this.textures[t].isRenderTargetTexture=!0,this.textures[t].renderTarget=this;const s=Object.assign({},e.textures[t].image);this.textures[t].source=new pc(s)}return this.depthBuffer=e.depthBuffer,this.stencilBuffer=e.stencilBuffer,this.resolveDepthBuffer=e.resolveDepthBuffer,this.resolveStencilBuffer=e.resolveStencilBuffer,e.depthTexture!==null&&(this.depthTexture=e.depthTexture.clone()),this.samples=e.samples,this.multiview=e.multiview,this.useArrayDepthTexture=e.useArrayDepthTexture,this}dispose(){this.dispatchEvent({type:"dispose"})}}class Wn extends zp{constructor(e=1,t=1,i={}){super(e,t,i),this.isWebGLRenderTarget=!0}}class nh extends Jt{constructor(e=null,t=1,i=1,s=1){super(null),this.isDataArrayTexture=!0,this.image={data:e,width:t,height:i,depth:s},this.magFilter=Wt,this.minFilter=Wt,this.wrapR=ei,this.generateMipmaps=!1,this.flipY=!1,this.unpackAlignment=1,this.layerUpdates=new Set}addLayerUpdate(e){this.layerUpdates.add(e)}clearLayerUpdates(){this.layerUpdates.clear()}}class Gp extends Jt{constructor(e=null,t=1,i=1,s=1){super(null),this.isData3DTexture=!0,this.image={data:e,width:t,height:i,depth:s},this.magFilter=Wt,this.minFilter=Wt,this.wrapR=ei,this.generateMipmaps=!1,this.flipY=!1,this.unpackAlignment=1}}const Xa=class Xa{constructor(e,t,i,s,r,a,o,l,c,d,f,u,g,p,_,m){this.elements=[1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1],e!==void 0&&this.set(e,t,i,s,r,a,o,l,c,d,f,u,g,p,_,m)}set(e,t,i,s,r,a,o,l,c,d,f,u,g,p,_,m){const h=this.elements;return h[0]=e,h[4]=t,h[8]=i,h[12]=s,h[1]=r,h[5]=a,h[9]=o,h[13]=l,h[2]=c,h[6]=d,h[10]=f,h[14]=u,h[3]=g,h[7]=p,h[11]=_,h[15]=m,this}identity(){return this.set(1,0,0,0,0,1,0,0,0,0,1,0,0,0,0,1),this}clone(){return new Xa().fromArray(this.elements)}copy(e){const t=this.elements,i=e.elements;return t[0]=i[0],t[1]=i[1],t[2]=i[2],t[3]=i[3],t[4]=i[4],t[5]=i[5],t[6]=i[6],t[7]=i[7],t[8]=i[8],t[9]=i[9],t[10]=i[10],t[11]=i[11],t[12]=i[12],t[13]=i[13],t[14]=i[14],t[15]=i[15],this}copyPosition(e){const t=this.elements,i=e.elements;return t[12]=i[12],t[13]=i[13],t[14]=i[14],this}setFromMatrix3(e){const t=e.elements;return this.set(t[0],t[3],t[6],0,t[1],t[4],t[7],0,t[2],t[5],t[8],0,0,0,0,1),this}extractBasis(e,t,i){return this.determinantAffine()===0?(e.set(1,0,0),t.set(0,1,0),i.set(0,0,1),this):(e.setFromMatrixColumn(this,0),t.setFromMatrixColumn(this,1),i.setFromMatrixColumn(this,2),this)}makeBasis(e,t,i){return this.set(e.x,t.x,i.x,0,e.y,t.y,i.y,0,e.z,t.z,i.z,0,0,0,0,1),this}extractRotation(e){if(e.determinantAffine()===0)return this.identity();const t=this.elements,i=e.elements,s=1/is.setFromMatrixColumn(e,0).length(),r=1/is.setFromMatrixColumn(e,1).length(),a=1/is.setFromMatrixColumn(e,2).length();return t[0]=i[0]*s,t[1]=i[1]*s,t[2]=i[2]*s,t[3]=0,t[4]=i[4]*r,t[5]=i[5]*r,t[6]=i[6]*r,t[7]=0,t[8]=i[8]*a,t[9]=i[9]*a,t[10]=i[10]*a,t[11]=0,t[12]=0,t[13]=0,t[14]=0,t[15]=1,this}makeRotationFromEuler(e){const t=this.elements,i=e.x,s=e.y,r=e.z,a=Math.cos(i),o=Math.sin(i),l=Math.cos(s),c=Math.sin(s),d=Math.cos(r),f=Math.sin(r);if(e.order==="XYZ"){const u=a*d,g=a*f,p=o*d,_=o*f;t[0]=l*d,t[4]=-l*f,t[8]=c,t[1]=g+p*c,t[5]=u-_*c,t[9]=-o*l,t[2]=_-u*c,t[6]=p+g*c,t[10]=a*l}else if(e.order==="YXZ"){const u=l*d,g=l*f,p=c*d,_=c*f;t[0]=u+_*o,t[4]=p*o-g,t[8]=a*c,t[1]=a*f,t[5]=a*d,t[9]=-o,t[2]=g*o-p,t[6]=_+u*o,t[10]=a*l}else if(e.order==="ZXY"){const u=l*d,g=l*f,p=c*d,_=c*f;t[0]=u-_*o,t[4]=-a*f,t[8]=p+g*o,t[1]=g+p*o,t[5]=a*d,t[9]=_-u*o,t[2]=-a*c,t[6]=o,t[10]=a*l}else if(e.order==="ZYX"){const u=a*d,g=a*f,p=o*d,_=o*f;t[0]=l*d,t[4]=p*c-g,t[8]=u*c+_,t[1]=l*f,t[5]=_*c+u,t[9]=g*c-p,t[2]=-c,t[6]=o*l,t[10]=a*l}else if(e.order==="YZX"){const u=a*l,g=a*c,p=o*l,_=o*c;t[0]=l*d,t[4]=_-u*f,t[8]=p*f+g,t[1]=f,t[5]=a*d,t[9]=-o*d,t[2]=-c*d,t[6]=g*f+p,t[10]=u-_*f}else if(e.order==="XZY"){const u=a*l,g=a*c,p=o*l,_=o*c;t[0]=l*d,t[4]=-f,t[8]=c*d,t[1]=u*f+_,t[5]=a*d,t[9]=g*f-p,t[2]=p*f-g,t[6]=o*d,t[10]=_*f+u}return t[3]=0,t[7]=0,t[11]=0,t[12]=0,t[13]=0,t[14]=0,t[15]=1,this}makeRotationFromQuaternion(e){return this.compose($p,e,Vp)}lookAt(e,t,i){const s=this.elements;return dn.subVectors(e,t),dn.lengthSq()===0&&(dn.z=1),dn.normalize(),ui.crossVectors(i,dn),ui.lengthSq()===0&&(Math.abs(i.z)===1?dn.x+=1e-4:dn.z+=1e-4,dn.normalize(),ui.crossVectors(i,dn)),ui.normalize(),Sr.crossVectors(dn,ui),s[0]=ui.x,s[4]=Sr.x,s[8]=dn.x,s[1]=ui.y,s[5]=Sr.y,s[9]=dn.y,s[2]=ui.z,s[6]=Sr.z,s[10]=dn.z,this}multiply(e){return this.multiplyMatrices(this,e)}premultiply(e){return this.multiplyMatrices(e,this)}multiplyMatrices(e,t){const i=e.elements,s=t.elements,r=this.elements,a=i[0],o=i[4],l=i[8],c=i[12],d=i[1],f=i[5],u=i[9],g=i[13],p=i[2],_=i[6],m=i[10],h=i[14],S=i[3],M=i[7],b=i[11],E=i[15],y=s[0],C=s[4],x=s[8],T=s[12],R=s[1],P=s[5],L=s[9],B=s[13],q=s[2],O=s[6],Y=s[10],K=s[14],ne=s[3],re=s[7],xe=s[11],Se=s[15];return r[0]=a*y+o*R+l*q+c*ne,r[4]=a*C+o*P+l*O+c*re,r[8]=a*x+o*L+l*Y+c*xe,r[12]=a*T+o*B+l*K+c*Se,r[1]=d*y+f*R+u*q+g*ne,r[5]=d*C+f*P+u*O+g*re,r[9]=d*x+f*L+u*Y+g*xe,r[13]=d*T+f*B+u*K+g*Se,r[2]=p*y+_*R+m*q+h*ne,r[6]=p*C+_*P+m*O+h*re,r[10]=p*x+_*L+m*Y+h*xe,r[14]=p*T+_*B+m*K+h*Se,r[3]=S*y+M*R+b*q+E*ne,r[7]=S*C+M*P+b*O+E*re,r[11]=S*x+M*L+b*Y+E*xe,r[15]=S*T+M*B+b*K+E*Se,this}multiplyScalar(e){const t=this.elements;return t[0]*=e,t[4]*=e,t[8]*=e,t[12]*=e,t[1]*=e,t[5]*=e,t[9]*=e,t[13]*=e,t[2]*=e,t[6]*=e,t[10]*=e,t[14]*=e,t[3]*=e,t[7]*=e,t[11]*=e,t[15]*=e,this}determinant(){const e=this.elements,t=e[0],i=e[4],s=e[8],r=e[12],a=e[1],o=e[5],l=e[9],c=e[13],d=e[2],f=e[6],u=e[10],g=e[14],p=e[3],_=e[7],m=e[11],h=e[15],S=l*g-c*u,M=o*g-c*f,b=o*u-l*f,E=a*g-c*d,y=a*u-l*d,C=a*f-o*d;return t*(_*S-m*M+h*b)-i*(p*S-m*E+h*y)+s*(p*M-_*E+h*C)-r*(p*b-_*y+m*C)}determinantAffine(){const e=this.elements,t=e[0],i=e[4],s=e[8],r=e[1],a=e[5],o=e[9],l=e[2],c=e[6],d=e[10];return t*(a*d-o*c)-i*(r*d-o*l)+s*(r*c-a*l)}transpose(){const e=this.elements;let t;return t=e[1],e[1]=e[4],e[4]=t,t=e[2],e[2]=e[8],e[8]=t,t=e[6],e[6]=e[9],e[9]=t,t=e[3],e[3]=e[12],e[12]=t,t=e[7],e[7]=e[13],e[13]=t,t=e[11],e[11]=e[14],e[14]=t,this}setPosition(e,t,i){const s=this.elements;return e.isVector3?(s[12]=e.x,s[13]=e.y,s[14]=e.z):(s[12]=e,s[13]=t,s[14]=i),this}invert(){const e=this.elements,t=e[0],i=e[1],s=e[2],r=e[3],a=e[4],o=e[5],l=e[6],c=e[7],d=e[8],f=e[9],u=e[10],g=e[11],p=e[12],_=e[13],m=e[14],h=e[15],S=t*o-i*a,M=t*l-s*a,b=t*c-r*a,E=i*l-s*o,y=i*c-r*o,C=s*c-r*l,x=d*_-f*p,T=d*m-u*p,R=d*h-g*p,P=f*m-u*_,L=f*h-g*_,B=u*h-g*m,q=S*B-M*L+b*P+E*R-y*T+C*x;if(q===0)return this.set(0,0,0,0,0,0,0,0,0,0,0,0,0,0,0,0);const O=1/q;return e[0]=(o*B-l*L+c*P)*O,e[1]=(s*L-i*B-r*P)*O,e[2]=(_*C-m*y+h*E)*O,e[3]=(u*y-f*C-g*E)*O,e[4]=(l*R-a*B-c*T)*O,e[5]=(t*B-s*R+r*T)*O,e[6]=(m*b-p*C-h*M)*O,e[7]=(d*C-u*b+g*M)*O,e[8]=(a*L-o*R+c*x)*O,e[9]=(i*R-t*L-r*x)*O,e[10]=(p*y-_*b+h*S)*O,e[11]=(f*b-d*y-g*S)*O,e[12]=(o*T-a*P-l*x)*O,e[13]=(t*P-i*T+s*x)*O,e[14]=(_*M-p*E-m*S)*O,e[15]=(d*E-f*M+u*S)*O,this}scale(e){const t=this.elements,i=e.x,s=e.y,r=e.z;return t[0]*=i,t[4]*=s,t[8]*=r,t[1]*=i,t[5]*=s,t[9]*=r,t[2]*=i,t[6]*=s,t[10]*=r,t[3]*=i,t[7]*=s,t[11]*=r,this}getMaxScaleOnAxis(){const e=this.elements,t=e[0]*e[0]+e[1]*e[1]+e[2]*e[2],i=e[4]*e[4]+e[5]*e[5]+e[6]*e[6],s=e[8]*e[8]+e[9]*e[9]+e[10]*e[10];return Math.sqrt(Math.max(t,i,s))}makeTranslation(e,t,i){return e.isVector3?this.set(1,0,0,e.x,0,1,0,e.y,0,0,1,e.z,0,0,0,1):this.set(1,0,0,e,0,1,0,t,0,0,1,i,0,0,0,1),this}makeRotationX(e){const t=Math.cos(e),i=Math.sin(e);return this.set(1,0,0,0,0,t,-i,0,0,i,t,0,0,0,0,1),this}makeRotationY(e){const t=Math.cos(e),i=Math.sin(e);return this.set(t,0,i,0,0,1,0,0,-i,0,t,0,0,0,0,1),this}makeRotationZ(e){const t=Math.cos(e),i=Math.sin(e);return this.set(t,-i,0,0,i,t,0,0,0,0,1,0,0,0,0,1),this}makeRotationAxis(e,t){const i=Math.cos(t),s=Math.sin(t),r=1-i,a=e.x,o=e.y,l=e.z,c=r*a,d=r*o;return this.set(c*a+i,c*o-s*l,c*l+s*o,0,c*o+s*l,d*o+i,d*l-s*a,0,c*l-s*o,d*l+s*a,r*l*l+i,0,0,0,0,1),this}makeScale(e,t,i){return this.set(e,0,0,0,0,t,0,0,0,0,i,0,0,0,0,1),this}makeShear(e,t,i,s,r,a){return this.set(1,i,r,0,e,1,a,0,t,s,1,0,0,0,0,1),this}compose(e,t,i){const s=this.elements,r=t._x,a=t._y,o=t._z,l=t._w,c=r+r,d=a+a,f=o+o,u=r*c,g=r*d,p=r*f,_=a*d,m=a*f,h=o*f,S=l*c,M=l*d,b=l*f,E=i.x,y=i.y,C=i.z;return s[0]=(1-(_+h))*E,s[1]=(g+b)*E,s[2]=(p-M)*E,s[3]=0,s[4]=(g-b)*y,s[5]=(1-(u+h))*y,s[6]=(m+S)*y,s[7]=0,s[8]=(p+M)*C,s[9]=(m-S)*C,s[10]=(1-(u+_))*C,s[11]=0,s[12]=e.x,s[13]=e.y,s[14]=e.z,s[15]=1,this}decompose(e,t,i){const s=this.elements;e.x=s[12],e.y=s[13],e.z=s[14];const r=this.determinantAffine();if(r===0)return i.set(1,1,1),t.identity(),this;let a=is.set(s[0],s[1],s[2]).length();const o=is.set(s[4],s[5],s[6]).length(),l=is.set(s[8],s[9],s[10]).length();r<0&&(a=-a),En.copy(this);const c=1/a,d=1/o,f=1/l;return En.elements[0]*=c,En.elements[1]*=c,En.elements[2]*=c,En.elements[4]*=d,En.elements[5]*=d,En.elements[6]*=d,En.elements[8]*=f,En.elements[9]*=f,En.elements[10]*=f,t.setFromRotationMatrix(En),i.x=a,i.y=o,i.z=l,this}makePerspective(e,t,i,s,r,a,o=Vn,l=!1){const c=this.elements,d=2*r/(t-e),f=2*r/(i-s),u=(t+e)/(t-e),g=(i+s)/(i-s);let p,_;if(l)p=r/(a-r),_=a*r/(a-r);else if(o===Vn)p=-(a+r)/(a-r),_=-2*a*r/(a-r);else if(o===hr)p=-a/(a-r),_=-a*r/(a-r);else throw new Error("THREE.Matrix4.makePerspective(): Invalid coordinate system: "+o);return c[0]=d,c[4]=0,c[8]=u,c[12]=0,c[1]=0,c[5]=f,c[9]=g,c[13]=0,c[2]=0,c[6]=0,c[10]=p,c[14]=_,c[3]=0,c[7]=0,c[11]=-1,c[15]=0,this}makeOrthographic(e,t,i,s,r,a,o=Vn,l=!1){const c=this.elements,d=2/(t-e),f=2/(i-s),u=-(t+e)/(t-e),g=-(i+s)/(i-s);let p,_;if(l)p=1/(a-r),_=a/(a-r);else if(o===Vn)p=-2/(a-r),_=-(a+r)/(a-r);else if(o===hr)p=-1/(a-r),_=-r/(a-r);else throw new Error("THREE.Matrix4.makeOrthographic(): Invalid coordinate system: "+o);return c[0]=d,c[4]=0,c[8]=0,c[12]=u,c[1]=0,c[5]=f,c[9]=0,c[13]=g,c[2]=0,c[6]=0,c[10]=p,c[14]=_,c[3]=0,c[7]=0,c[11]=0,c[15]=1,this}equals(e){const t=this.elements,i=e.elements;for(let s=0;s<16;s++)if(t[s]!==i[s])return!1;return!0}fromArray(e,t=0){for(let i=0;i<16;i++)this.elements[i]=e[i+t];return this}toArray(e=[],t=0){const i=this.elements;return e[t]=i[0],e[t+1]=i[1],e[t+2]=i[2],e[t+3]=i[3],e[t+4]=i[4],e[t+5]=i[5],e[t+6]=i[6],e[t+7]=i[7],e[t+8]=i[8],e[t+9]=i[9],e[t+10]=i[10],e[t+11]=i[11],e[t+12]=i[12],e[t+13]=i[13],e[t+14]=i[14],e[t+15]=i[15],e}};Xa.prototype.isMatrix4=!0;let vt=Xa;const is=new U,En=new vt,$p=new U(0,0,0),Vp=new U(1,1,1),ui=new U,Sr=new U,dn=new U,nd=new vt,id=new Ws;class Ci{constructor(e=0,t=0,i=0,s=Ci.DEFAULT_ORDER){this.isEuler=!0,this._x=e,this._y=t,this._z=i,this._order=s}get x(){return this._x}set x(e){this._x=e,this._onChangeCallback()}get y(){return this._y}set y(e){this._y=e,this._onChangeCallback()}get z(){return this._z}set z(e){this._z=e,this._onChangeCallback()}get order(){return this._order}set order(e){this._order=e,this._onChangeCallback()}set(e,t,i,s=this._order){return this._x=e,this._y=t,this._z=i,this._order=s,this._onChangeCallback(),this}clone(){return new this.constructor(this._x,this._y,this._z,this._order)}copy(e){return this._x=e._x,this._y=e._y,this._z=e._z,this._order=e._order,this._onChangeCallback(),this}setFromRotationMatrix(e,t=this._order,i=!0){const s=e.elements,r=s[0],a=s[4],o=s[8],l=s[1],c=s[5],d=s[9],f=s[2],u=s[6],g=s[10];switch(t){case"XYZ":this._y=Math.asin(nt(o,-1,1)),Math.abs(o)<.9999999?(this._x=Math.atan2(-d,g),this._z=Math.atan2(-a,r)):(this._x=Math.atan2(u,c),this._z=0);break;case"YXZ":this._x=Math.asin(-nt(d,-1,1)),Math.abs(d)<.9999999?(this._y=Math.atan2(o,g),this._z=Math.atan2(l,c)):(this._y=Math.atan2(-f,r),this._z=0);break;case"ZXY":this._x=Math.asin(nt(u,-1,1)),Math.abs(u)<.9999999?(this._y=Math.atan2(-f,g),this._z=Math.atan2(-a,c)):(this._y=0,this._z=Math.atan2(l,r));break;case"ZYX":this._y=Math.asin(-nt(f,-1,1)),Math.abs(f)<.9999999?(this._x=Math.atan2(u,g),this._z=Math.atan2(l,r)):(this._x=0,this._z=Math.atan2(-a,c));break;case"YZX":this._z=Math.asin(nt(l,-1,1)),Math.abs(l)<.9999999?(this._x=Math.atan2(-d,c),this._y=Math.atan2(-f,r)):(this._x=0,this._y=Math.atan2(o,g));break;case"XZY":this._z=Math.asin(-nt(a,-1,1)),Math.abs(a)<.9999999?(this._x=Math.atan2(u,c),this._y=Math.atan2(o,r)):(this._x=Math.atan2(-d,g),this._y=0);break;default:Ve("Euler: .setFromRotationMatrix() encountered an unknown order: "+t)}return this._order=t,i===!0&&this._onChangeCallback(),this}setFromQuaternion(e,t,i){return nd.makeRotationFromQuaternion(e),this.setFromRotationMatrix(nd,t,i)}setFromVector3(e,t=this._order){return this.set(e.x,e.y,e.z,t)}reorder(e){return id.setFromEuler(this),this.setFromQuaternion(id,e)}equals(e){return e._x===this._x&&e._y===this._y&&e._z===this._z&&e._order===this._order}fromArray(e){return this._x=e[0],this._y=e[1],this._z=e[2],e[3]!==void 0&&(this._order=e[3]),this._onChangeCallback(),this}toArray(e=[],t=0){return e[t]=this._x,e[t+1]=this._y,e[t+2]=this._z,e[t+3]=this._order,e}_onChange(e){return this._onChangeCallback=e,this}_onChangeCallback(){}*[Symbol.iterator](){yield this._x,yield this._y,yield this._z,yield this._order}}Ci.DEFAULT_ORDER="XYZ";class mc{constructor(){this.mask=1}set(e){this.mask=(1<<e|0)>>>0}enable(e){this.mask|=1<<e|0}enableAll(){this.mask=-1}toggle(e){this.mask^=1<<e|0}disable(e){this.mask&=~(1<<e|0)}disableAll(){this.mask=0}test(e){return(this.mask&e.mask)!==0}isEnabled(e){return(this.mask&(1<<e|0))!==0}}let Hp=0;const sd=new U,ss=new Ws,Yn=new vt,wr=new U,qs=new U,Wp=new U,Xp=new Ws,rd=new U(1,0,0),ad=new U(0,1,0),od=new U(0,0,1),ld={type:"added"},qp={type:"removed"},rs={type:"childadded",child:null},fo={type:"childremoved",child:null};class kt extends Ri{constructor(){super(),this.isObject3D=!0,Object.defineProperty(this,"id",{value:Hp++}),this.uuid=si(),this.name="",this.type="Object3D",this.parent=null,this.children=[],this.up=kt.DEFAULT_UP.clone();const e=new U,t=new Ci,i=new Ws,s=new U(1,1,1);function r(){i.setFromEuler(t,!1)}function a(){t.setFromQuaternion(i,void 0,!1)}t._onChange(r),i._onChange(a),Object.defineProperties(this,{position:{configurable:!0,enumerable:!0,value:e},rotation:{configurable:!0,enumerable:!0,value:t},quaternion:{configurable:!0,enumerable:!0,value:i},scale:{configurable:!0,enumerable:!0,value:s},modelViewMatrix:{value:new vt},normalMatrix:{value:new Xe}}),this.matrix=new vt,this.matrixWorld=new vt,this.matrixAutoUpdate=kt.DEFAULT_MATRIX_AUTO_UPDATE,this.matrixWorldAutoUpdate=kt.DEFAULT_MATRIX_WORLD_AUTO_UPDATE,this.matrixWorldNeedsUpdate=!1,this.layers=new mc,this.visible=!0,this.castShadow=!1,this.receiveShadow=!1,this.frustumCulled=!0,this.renderOrder=0,this.animations=[],this.customDepthMaterial=void 0,this.customDistanceMaterial=void 0,this.static=!1,this.userData={},this.pivot=null}onBeforeShadow(){}onAfterShadow(){}onBeforeRender(){}onAfterRender(){}applyMatrix4(e){this.matrixAutoUpdate&&this.updateMatrix(),this.matrix.premultiply(e),this.matrix.decompose(this.position,this.quaternion,this.scale)}applyQuaternion(e){return this.quaternion.premultiply(e),this}setRotationFromAxisAngle(e,t){this.quaternion.setFromAxisAngle(e,t)}setRotationFromEuler(e){this.quaternion.setFromEuler(e,!0)}setRotationFromMatrix(e){this.quaternion.setFromRotationMatrix(e)}setRotationFromQuaternion(e){this.quaternion.copy(e)}rotateOnAxis(e,t){return ss.setFromAxisAngle(e,t),this.quaternion.multiply(ss),this}rotateOnWorldAxis(e,t){return ss.setFromAxisAngle(e,t),this.quaternion.premultiply(ss),this}rotateX(e){return this.rotateOnAxis(rd,e)}rotateY(e){return this.rotateOnAxis(ad,e)}rotateZ(e){return this.rotateOnAxis(od,e)}translateOnAxis(e,t){return sd.copy(e).applyQuaternion(this.quaternion),this.position.add(sd.multiplyScalar(t)),this}translateX(e){return this.translateOnAxis(rd,e)}translateY(e){return this.translateOnAxis(ad,e)}translateZ(e){return this.translateOnAxis(od,e)}localToWorld(e){return this.updateWorldMatrix(!0,!1),e.applyMatrix4(this.matrixWorld)}worldToLocal(e){return this.updateWorldMatrix(!0,!1),e.applyMatrix4(Yn.copy(this.matrixWorld).invert())}lookAt(e,t,i){e.isVector3?wr.copy(e):wr.set(e,t,i);const s=this.parent;this.updateWorldMatrix(!0,!1),qs.setFromMatrixPosition(this.matrixWorld),this.isCamera||this.isLight?Yn.lookAt(qs,wr,this.up):Yn.lookAt(wr,qs,this.up),this.quaternion.setFromRotationMatrix(Yn),s&&(Yn.extractRotation(s.matrixWorld),ss.setFromRotationMatrix(Yn),this.quaternion.premultiply(ss.invert()))}add(e){if(arguments.length>1){for(let t=0;t<arguments.length;t++)this.add(arguments[t]);return this}return e===this?(st("Object3D.add: object can't be added as a child of itself.",e),this):(e&&e.isObject3D?(e.removeFromParent(),e.parent=this,this.children.push(e),e.dispatchEvent(ld),rs.child=e,this.dispatchEvent(rs),rs.child=null):st("Object3D.add: object not an instance of THREE.Object3D.",e),this)}remove(e){if(arguments.length>1){for(let i=0;i<arguments.length;i++)this.remove(arguments[i]);return this}const t=this.children.indexOf(e);return t!==-1&&(e.parent=null,this.children.splice(t,1),e.dispatchEvent(qp),fo.child=e,this.dispatchEvent(fo),fo.child=null),this}removeFromParent(){const e=this.parent;return e!==null&&e.remove(this),this}clear(){return this.remove(...this.children)}attach(e){return this.updateWorldMatrix(!0,!1),Yn.copy(this.matrixWorld).invert(),e.parent!==null&&(e.parent.updateWorldMatrix(!0,!1),Yn.multiply(e.parent.matrixWorld)),e.applyMatrix4(Yn),e.removeFromParent(),e.parent=this,this.children.push(e),e.updateWorldMatrix(!1,!0),e.dispatchEvent(ld),rs.child=e,this.dispatchEvent(rs),rs.child=null,this}getObjectById(e){return this.getObjectByProperty("id",e)}getObjectByName(e){return this.getObjectByProperty("name",e)}getObjectByProperty(e,t){if(this[e]===t)return this;for(let i=0,s=this.children.length;i<s;i++){const a=this.children[i].getObjectByProperty(e,t);if(a!==void 0)return a}}getObjectsByProperty(e,t,i=[]){this[e]===t&&i.push(this);const s=this.children;for(let r=0,a=s.length;r<a;r++)s[r].getObjectsByProperty(e,t,i);return i}getWorldPosition(e){return this.updateWorldMatrix(!0,!1),e.setFromMatrixPosition(this.matrixWorld)}getWorldQuaternion(e){return this.updateWorldMatrix(!0,!1),this.matrixWorld.decompose(qs,e,Wp),e}getWorldScale(e){return this.updateWorldMatrix(!0,!1),this.matrixWorld.decompose(qs,Xp,e),e}getWorldDirection(e){this.updateWorldMatrix(!0,!1);const t=this.matrixWorld.elements;return e.set(t[8],t[9],t[10]).normalize()}raycast(){}traverse(e){e(this);const t=this.children;for(let i=0,s=t.length;i<s;i++)t[i].traverse(e)}traverseVisible(e){if(this.visible===!1)return;e(this);const t=this.children;for(let i=0,s=t.length;i<s;i++)t[i].traverseVisible(e)}traverseAncestors(e){const t=this.parent;t!==null&&(e(t),t.traverseAncestors(e))}updateMatrix(){this.matrix.compose(this.position,this.quaternion,this.scale);const e=this.pivot;if(e!==null){const t=e.x,i=e.y,s=e.z,r=this.matrix.elements;r[12]+=t-r[0]*t-r[4]*i-r[8]*s,r[13]+=i-r[1]*t-r[5]*i-r[9]*s,r[14]+=s-r[2]*t-r[6]*i-r[10]*s}this.matrixWorldNeedsUpdate=!0}updateMatrixWorld(e){this.matrixAutoUpdate&&this.updateMatrix(),(this.matrixWorldNeedsUpdate||e)&&(this.matrixWorldAutoUpdate===!0&&(this.parent===null?this.matrixWorld.copy(this.matrix):this.matrixWorld.multiplyMatrices(this.parent.matrixWorld,this.matrix)),this.matrixWorldNeedsUpdate=!1,e=!0);const t=this.children;for(let i=0,s=t.length;i<s;i++)t[i].updateMatrixWorld(e)}updateWorldMatrix(e,t,i=!1){const s=this.parent;if(e===!0&&s!==null&&s.updateWorldMatrix(!0,!1),this.matrixAutoUpdate&&this.updateMatrix(),(this.matrixWorldNeedsUpdate||i)&&(this.matrixWorldAutoUpdate===!0&&(this.parent===null?this.matrixWorld.copy(this.matrix):this.matrixWorld.multiplyMatrices(this.parent.matrixWorld,this.matrix)),this.matrixWorldNeedsUpdate=!1,i=!0),t===!0){const r=this.children;for(let a=0,o=r.length;a<o;a++)r[a].updateWorldMatrix(!1,!0,i)}}toJSON(e){const t=e===void 0||typeof e=="string",i={};t&&(e={geometries:{},materials:{},textures:{},images:{},shapes:{},skeletons:{},animations:{},nodes:{}},i.metadata={version:4.7,type:"Object",generator:"Object3D.toJSON"});const s={};s.uuid=this.uuid,s.type=this.type,this.name!==""&&(s.name=this.name),this.castShadow===!0&&(s.castShadow=!0),this.receiveShadow===!0&&(s.receiveShadow=!0),this.visible===!1&&(s.visible=!1),this.frustumCulled===!1&&(s.frustumCulled=!1),this.renderOrder!==0&&(s.renderOrder=this.renderOrder),this.static!==!1&&(s.static=this.static),Object.keys(this.userData).length>0&&(s.userData=this.userData),s.layers=this.layers.mask,s.matrix=this.matrix.toArray(),s.up=this.up.toArray(),this.pivot!==null&&(s.pivot=this.pivot.toArray()),this.matrixAutoUpdate===!1&&(s.matrixAutoUpdate=!1),this.morphTargetDictionary!==void 0&&(s.morphTargetDictionary=Object.assign({},this.morphTargetDictionary)),this.morphTargetInfluences!==void 0&&(s.morphTargetInfluences=this.morphTargetInfluences.slice()),this.isInstancedMesh&&(s.type="InstancedMesh",s.count=this.count,s.instanceMatrix=this.instanceMatrix.toJSON(),this.instanceColor!==null&&(s.instanceColor=this.instanceColor.toJSON())),this.isBatchedMesh&&(s.type="BatchedMesh",s.perObjectFrustumCulled=this.perObjectFrustumCulled,s.sortObjects=this.sortObjects,s.drawRanges=this._drawRanges,s.reservedRanges=this._reservedRanges,s.geometryInfo=this._geometryInfo.map(o=>({...o,boundingBox:o.boundingBox?o.boundingBox.toJSON():void 0,boundingSphere:o.boundingSphere?o.boundingSphere.toJSON():void 0})),s.instanceInfo=this._instanceInfo.map(o=>({...o})),s.availableInstanceIds=this._availableInstanceIds.slice(),s.availableGeometryIds=this._availableGeometryIds.slice(),s.nextIndexStart=this._nextIndexStart,s.nextVertexStart=this._nextVertexStart,s.geometryCount=this._geometryCount,s.maxInstanceCount=this._maxInstanceCount,s.maxVertexCount=this._maxVertexCount,s.maxIndexCount=this._maxIndexCount,s.geometryInitialized=this._geometryInitialized,s.matricesTexture=this._matricesTexture.toJSON(e),s.indirectTexture=this._indirectTexture.toJSON(e),this._colorsTexture!==null&&(s.colorsTexture=this._colorsTexture.toJSON(e)),this.boundingSphere!==null&&(s.boundingSphere=this.boundingSphere.toJSON()),this.boundingBox!==null&&(s.boundingBox=this.boundingBox.toJSON()));function r(o,l){return o[l.uuid]===void 0&&(o[l.uuid]=l.toJSON(e)),l.uuid}if(this.isScene)this.background&&(this.background.isColor?s.background=this.background.toJSON():this.background.isTexture&&(s.background=this.background.toJSON(e).uuid)),this.environment&&this.environment.isTexture&&this.environment.isRenderTargetTexture!==!0&&(s.environment=this.environment.toJSON(e).uuid);else if(this.isMesh||this.isLine||this.isPoints){s.geometry=r(e.geometries,this.geometry);const o=this.geometry.parameters;if(o!==void 0&&o.shapes!==void 0){const l=o.shapes;if(Array.isArray(l))for(let c=0,d=l.length;c<d;c++){const f=l[c];r(e.shapes,f)}else r(e.shapes,l)}}if(this.isSkinnedMesh&&(s.bindMode=this.bindMode,s.bindMatrix=this.bindMatrix.toArray(),this.skeleton!==void 0&&(r(e.skeletons,this.skeleton),s.skeleton=this.skeleton.uuid)),this.material!==void 0)if(Array.isArray(this.material)){const o=[];for(let l=0,c=this.material.length;l<c;l++)o.push(r(e.materials,this.material[l]));s.material=o}else s.material=r(e.materials,this.material);if(this.children.length>0){s.children=[];for(let o=0;o<this.children.length;o++)s.children.push(this.children[o].toJSON(e).object)}if(this.animations.length>0){s.animations=[];for(let o=0;o<this.animations.length;o++){const l=this.animations[o];s.animations.push(r(e.animations,l))}}if(t){const o=a(e.geometries),l=a(e.materials),c=a(e.textures),d=a(e.images),f=a(e.shapes),u=a(e.skeletons),g=a(e.animations),p=a(e.nodes);o.length>0&&(i.geometries=o),l.length>0&&(i.materials=l),c.length>0&&(i.textures=c),d.length>0&&(i.images=d),f.length>0&&(i.shapes=f),u.length>0&&(i.skeletons=u),g.length>0&&(i.animations=g),p.length>0&&(i.nodes=p)}return i.object=s,i;function a(o){const l=[];for(const c in o){const d=o[c];delete d.metadata,l.push(d)}return l}}clone(e){return new this.constructor().copy(this,e)}copy(e,t=!0){if(this.name=e.name,this.up.copy(e.up),this.position.copy(e.position),this.rotation.order=e.rotation.order,this.quaternion.copy(e.quaternion),this.scale.copy(e.scale),this.pivot=e.pivot!==null?e.pivot.clone():null,this.matrix.copy(e.matrix),this.matrixWorld.copy(e.matrixWorld),this.matrixAutoUpdate=e.matrixAutoUpdate,this.matrixWorldAutoUpdate=e.matrixWorldAutoUpdate,this.matrixWorldNeedsUpdate=e.matrixWorldNeedsUpdate,this.layers.mask=e.layers.mask,this.visible=e.visible,this.castShadow=e.castShadow,this.receiveShadow=e.receiveShadow,this.frustumCulled=e.frustumCulled,this.renderOrder=e.renderOrder,this.static=e.static,this.animations=e.animations.slice(),this.userData=JSON.parse(JSON.stringify(e.userData)),t===!0)for(let i=0;i<e.children.length;i++){const s=e.children[i];this.add(s.clone())}return this}}kt.DEFAULT_UP=new U(0,1,0);kt.DEFAULT_MATRIX_AUTO_UPDATE=!0;kt.DEFAULT_MATRIX_WORLD_AUTO_UPDATE=!0;class Er extends kt{constructor(){super(),this.isGroup=!0,this.type="Group"}}const Yp={type:"move"};class po{constructor(){this._targetRay=null,this._grip=null,this._hand=null}getHandSpace(){return this._hand===null&&(this._hand=new Er,this._hand.matrixAutoUpdate=!1,this._hand.visible=!1,this._hand.joints={},this._hand.inputState={pinching:!1}),this._hand}getTargetRaySpace(){return this._targetRay===null&&(this._targetRay=new Er,this._targetRay.matrixAutoUpdate=!1,this._targetRay.visible=!1,this._targetRay.hasLinearVelocity=!1,this._targetRay.linearVelocity=new U,this._targetRay.hasAngularVelocity=!1,this._targetRay.angularVelocity=new U),this._targetRay}getGripSpace(){return this._grip===null&&(this._grip=new Er,this._grip.matrixAutoUpdate=!1,this._grip.visible=!1,this._grip.hasLinearVelocity=!1,this._grip.linearVelocity=new U,this._grip.hasAngularVelocity=!1,this._grip.angularVelocity=new U,this._grip.eventsEnabled=!1),this._grip}dispatchEvent(e){return this._targetRay!==null&&this._targetRay.dispatchEvent(e),this._grip!==null&&this._grip.dispatchEvent(e),this._hand!==null&&this._hand.dispatchEvent(e),this}connect(e){if(e&&e.hand){const t=this._hand;if(t)for(const i of e.hand.values())this._getHandJoint(t,i)}return this.dispatchEvent({type:"connected",data:e}),this}disconnect(e){return this.dispatchEvent({type:"disconnected",data:e}),this._targetRay!==null&&(this._targetRay.visible=!1),this._grip!==null&&(this._grip.visible=!1),this._hand!==null&&(this._hand.visible=!1),this}update(e,t,i){let s=null,r=null,a=null;const o=this._targetRay,l=this._grip,c=this._hand;if(e&&t.session.visibilityState!=="visible-blurred"){if(c&&e.hand){a=!0;for(const _ of e.hand.values()){const m=t.getJointPose(_,i),h=this._getHandJoint(c,_);m!==null&&(h.matrix.fromArray(m.transform.matrix),h.matrix.decompose(h.position,h.rotation,h.scale),h.matrixWorldNeedsUpdate=!0,h.jointRadius=m.radius),h.visible=m!==null}const d=c.joints["index-finger-tip"],f=c.joints["thumb-tip"],u=d.position.distanceTo(f.position),g=.02,p=.005;c.inputState.pinching&&u>g+p?(c.inputState.pinching=!1,this.dispatchEvent({type:"pinchend",handedness:e.handedness,target:this})):!c.inputState.pinching&&u<=g-p&&(c.inputState.pinching=!0,this.dispatchEvent({type:"pinchstart",handedness:e.handedness,target:this}))}else l!==null&&e.gripSpace&&(r=t.getPose(e.gripSpace,i),r!==null&&(l.matrix.fromArray(r.transform.matrix),l.matrix.decompose(l.position,l.rotation,l.scale),l.matrixWorldNeedsUpdate=!0,r.linearVelocity?(l.hasLinearVelocity=!0,l.linearVelocity.copy(r.linearVelocity)):l.hasLinearVelocity=!1,r.angularVelocity?(l.hasAngularVelocity=!0,l.angularVelocity.copy(r.angularVelocity)):l.hasAngularVelocity=!1,l.eventsEnabled&&l.dispatchEvent({type:"gripUpdated",data:e,target:this})));o!==null&&(s=t.getPose(e.targetRaySpace,i),s===null&&r!==null&&(s=r),s!==null&&(o.matrix.fromArray(s.transform.matrix),o.matrix.decompose(o.position,o.rotation,o.scale),o.matrixWorldNeedsUpdate=!0,s.linearVelocity?(o.hasLinearVelocity=!0,o.linearVelocity.copy(s.linearVelocity)):o.hasLinearVelocity=!1,s.angularVelocity?(o.hasAngularVelocity=!0,o.angularVelocity.copy(s.angularVelocity)):o.hasAngularVelocity=!1,this.dispatchEvent(Yp)))}return o!==null&&(o.visible=s!==null),l!==null&&(l.visible=r!==null),c!==null&&(c.visible=a!==null),this}_getHandJoint(e,t){if(e.joints[t.jointName]===void 0){const i=new Er;i.matrixAutoUpdate=!1,i.visible=!1,e.joints[t.jointName]=i,e.add(i)}return e.joints[t.jointName]}}const ih={aliceblue:15792383,antiquewhite:16444375,aqua:65535,aquamarine:8388564,azure:15794175,beige:16119260,bisque:16770244,black:0,blanchedalmond:16772045,blue:255,blueviolet:9055202,brown:10824234,burlywood:14596231,cadetblue:6266528,chartreuse:8388352,chocolate:13789470,coral:16744272,cornflowerblue:6591981,cornsilk:16775388,crimson:14423100,cyan:65535,darkblue:139,darkcyan:35723,darkgoldenrod:12092939,darkgray:11119017,darkgreen:25600,darkgrey:11119017,darkkhaki:12433259,darkmagenta:9109643,darkolivegreen:5597999,darkorange:16747520,darkorchid:10040012,darkred:9109504,darksalmon:15308410,darkseagreen:9419919,darkslateblue:4734347,darkslategray:3100495,darkslategrey:3100495,darkturquoise:52945,darkviolet:9699539,deeppink:16716947,deepskyblue:49151,dimgray:6908265,dimgrey:6908265,dodgerblue:2003199,firebrick:11674146,floralwhite:16775920,forestgreen:2263842,fuchsia:16711935,gainsboro:14474460,ghostwhite:16316671,gold:16766720,goldenrod:14329120,gray:8421504,green:32768,greenyellow:11403055,grey:8421504,honeydew:15794160,hotpink:16738740,indianred:13458524,indigo:4915330,ivory:16777200,khaki:15787660,lavender:15132410,lavenderblush:16773365,lawngreen:8190976,lemonchiffon:16775885,lightblue:11393254,lightcoral:15761536,lightcyan:14745599,lightgoldenrodyellow:16448210,lightgray:13882323,lightgreen:9498256,lightgrey:13882323,lightpink:16758465,lightsalmon:16752762,lightseagreen:2142890,lightskyblue:8900346,lightslategray:7833753,lightslategrey:7833753,lightsteelblue:11584734,lightyellow:16777184,lime:65280,limegreen:3329330,linen:16445670,magenta:16711935,maroon:8388608,mediumaquamarine:6737322,mediumblue:205,mediumorchid:12211667,mediumpurple:9662683,mediumseagreen:3978097,mediumslateblue:8087790,mediumspringgreen:64154,mediumturquoise:4772300,mediumvioletred:13047173,midnightblue:1644912,mintcream:16121850,mistyrose:16770273,moccasin:16770229,navajowhite:16768685,navy:128,oldlace:16643558,olive:8421376,olivedrab:7048739,orange:16753920,orangered:16729344,orchid:14315734,palegoldenrod:15657130,palegreen:10025880,paleturquoise:11529966,palevioletred:14381203,papayawhip:16773077,peachpuff:16767673,peru:13468991,pink:16761035,plum:14524637,powderblue:11591910,purple:8388736,rebeccapurple:6697881,red:16711680,rosybrown:12357519,royalblue:4286945,saddlebrown:9127187,salmon:16416882,sandybrown:16032864,seagreen:3050327,seashell:16774638,sienna:10506797,silver:12632256,skyblue:8900331,slateblue:6970061,slategray:7372944,slategrey:7372944,snow:16775930,springgreen:65407,steelblue:4620980,tan:13808780,teal:32896,thistle:14204888,tomato:16737095,turquoise:4251856,violet:15631086,wheat:16113331,white:16777215,whitesmoke:16119285,yellow:16776960,yellowgreen:10145074},hi={h:0,s:0,l:0},Tr={h:0,s:0,l:0};function mo(n,e,t){return t<0&&(t+=1),t>1&&(t-=1),t<1/6?n+(e-n)*6*t:t<1/2?e:t<2/3?n+(e-n)*6*(2/3-t):n}class it{constructor(e,t,i){return this.isColor=!0,this.r=1,this.g=1,this.b=1,this.set(e,t,i)}set(e,t,i){if(t===void 0&&i===void 0){const s=e;s&&s.isColor?this.copy(s):typeof s=="number"?this.setHex(s):typeof s=="string"&&this.setStyle(s)}else this.setRGB(e,t,i);return this}setScalar(e){return this.r=e,this.g=e,this.b=e,this}setHex(e,t=bn){return e=Math.floor(e),this.r=(e>>16&255)/255,this.g=(e>>8&255)/255,this.b=(e&255)/255,rt.colorSpaceToWorking(this,t),this}setRGB(e,t,i,s=rt.workingColorSpace){return this.r=e,this.g=t,this.b=i,rt.colorSpaceToWorking(this,s),this}setHSL(e,t,i,s=rt.workingColorSpace){if(e=fc(e,1),t=nt(t,0,1),i=nt(i,0,1),t===0)this.r=this.g=this.b=i;else{const r=i<=.5?i*(1+t):i+t-i*t,a=2*i-r;this.r=mo(a,r,e+1/3),this.g=mo(a,r,e),this.b=mo(a,r,e-1/3)}return rt.colorSpaceToWorking(this,s),this}setStyle(e,t=bn){function i(r){r!==void 0&&parseFloat(r)<1&&Ve("Color: Alpha component of "+e+" will be ignored.")}let s;if(s=/^(\w+)\(([^\)]*)\)/.exec(e)){let r;const a=s[1],o=s[2];switch(a){case"rgb":case"rgba":if(r=/^\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*(?:,\s*(\d*\.?\d+)\s*)?$/.exec(o))return i(r[4]),this.setRGB(Math.min(255,parseInt(r[1],10))/255,Math.min(255,parseInt(r[2],10))/255,Math.min(255,parseInt(r[3],10))/255,t);if(r=/^\s*(\d+)\%\s*,\s*(\d+)\%\s*,\s*(\d+)\%\s*(?:,\s*(\d*\.?\d+)\s*)?$/.exec(o))return i(r[4]),this.setRGB(Math.min(100,parseInt(r[1],10))/100,Math.min(100,parseInt(r[2],10))/100,Math.min(100,parseInt(r[3],10))/100,t);break;case"hsl":case"hsla":if(r=/^\s*(\d*\.?\d+)\s*,\s*(\d*\.?\d+)\%\s*,\s*(\d*\.?\d+)\%\s*(?:,\s*(\d*\.?\d+)\s*)?$/.exec(o))return i(r[4]),this.setHSL(parseFloat(r[1])/360,parseFloat(r[2])/100,parseFloat(r[3])/100,t);break;default:Ve("Color: Unknown color model "+e)}}else if(s=/^\#([A-Fa-f\d]+)$/.exec(e)){const r=s[1],a=r.length;if(a===3)return this.setRGB(parseInt(r.charAt(0),16)/15,parseInt(r.charAt(1),16)/15,parseInt(r.charAt(2),16)/15,t);if(a===6)return this.setHex(parseInt(r,16),t);Ve("Color: Invalid hex color "+e)}else if(e&&e.length>0)return this.setColorName(e,t);return this}setColorName(e,t=bn){const i=ih[e.toLowerCase()];return i!==void 0?this.setHex(i,t):Ve("Color: Unknown color "+e),this}clone(){return new this.constructor(this.r,this.g,this.b)}copy(e){return this.r=e.r,this.g=e.g,this.b=e.b,this}copySRGBToLinear(e){return this.r=ri(e.r),this.g=ri(e.g),this.b=ri(e.b),this}copyLinearToSRGB(e){return this.r=Ps(e.r),this.g=Ps(e.g),this.b=Ps(e.b),this}convertSRGBToLinear(){return this.copySRGBToLinear(this),this}convertLinearToSRGB(){return this.copyLinearToSRGB(this),this}getHex(e=bn){return rt.workingToColorSpace(Kt.copy(this),e),Math.round(nt(Kt.r*255,0,255))*65536+Math.round(nt(Kt.g*255,0,255))*256+Math.round(nt(Kt.b*255,0,255))}getHexString(e=bn){return("000000"+this.getHex(e).toString(16)).slice(-6)}getHSL(e,t=rt.workingColorSpace){rt.workingToColorSpace(Kt.copy(this),t);const i=Kt.r,s=Kt.g,r=Kt.b,a=Math.max(i,s,r),o=Math.min(i,s,r);let l,c;const d=(o+a)/2;if(o===a)l=0,c=0;else{const f=a-o;switch(c=d<=.5?f/(a+o):f/(2-a-o),a){case i:l=(s-r)/f+(s<r?6:0);break;case s:l=(r-i)/f+2;break;case r:l=(i-s)/f+4;break}l/=6}return e.h=l,e.s=c,e.l=d,e}getRGB(e,t=rt.workingColorSpace){return rt.workingToColorSpace(Kt.copy(this),t),e.r=Kt.r,e.g=Kt.g,e.b=Kt.b,e}getStyle(e=bn){rt.workingToColorSpace(Kt.copy(this),e);const t=Kt.r,i=Kt.g,s=Kt.b;return e!==bn?`color(${e} ${t.toFixed(3)} ${i.toFixed(3)} ${s.toFixed(3)})`:`rgb(${Math.round(t*255)},${Math.round(i*255)},${Math.round(s*255)})`}offsetHSL(e,t,i){return this.getHSL(hi),this.setHSL(hi.h+e,hi.s+t,hi.l+i)}add(e){return this.r+=e.r,this.g+=e.g,this.b+=e.b,this}addColors(e,t){return this.r=e.r+t.r,this.g=e.g+t.g,this.b=e.b+t.b,this}addScalar(e){return this.r+=e,this.g+=e,this.b+=e,this}sub(e){return this.r=Math.max(0,this.r-e.r),this.g=Math.max(0,this.g-e.g),this.b=Math.max(0,this.b-e.b),this}multiply(e){return this.r*=e.r,this.g*=e.g,this.b*=e.b,this}multiplyScalar(e){return this.r*=e,this.g*=e,this.b*=e,this}lerp(e,t){return this.r+=(e.r-this.r)*t,this.g+=(e.g-this.g)*t,this.b+=(e.b-this.b)*t,this}lerpColors(e,t,i){return this.r=e.r+(t.r-e.r)*i,this.g=e.g+(t.g-e.g)*i,this.b=e.b+(t.b-e.b)*i,this}lerpHSL(e,t){this.getHSL(hi),e.getHSL(Tr);const i=lr(hi.h,Tr.h,t),s=lr(hi.s,Tr.s,t),r=lr(hi.l,Tr.l,t);return this.setHSL(i,s,r),this}setFromVector3(e){return this.r=e.x,this.g=e.y,this.b=e.z,this}applyMatrix3(e){const t=this.r,i=this.g,s=this.b,r=e.elements;return this.r=r[0]*t+r[3]*i+r[6]*s,this.g=r[1]*t+r[4]*i+r[7]*s,this.b=r[2]*t+r[5]*i+r[8]*s,this}equals(e){return e.r===this.r&&e.g===this.g&&e.b===this.b}fromArray(e,t=0){return this.r=e[t],this.g=e[t+1],this.b=e[t+2],this}toArray(e=[],t=0){return e[t]=this.r,e[t+1]=this.g,e[t+2]=this.b,e}fromBufferAttribute(e,t){return this.r=e.getX(t),this.g=e.getY(t),this.b=e.getZ(t),this}toJSON(){return this.getHex()}*[Symbol.iterator](){yield this.r,yield this.g,yield this.b}}const Kt=new it;it.NAMES=ih;class Kp extends kt{constructor(){super(),this.isScene=!0,this.type="Scene",this.background=null,this.environment=null,this.fog=null,this.backgroundBlurriness=0,this.backgroundIntensity=1,this.backgroundRotation=new Ci,this.environmentIntensity=1,this.environmentRotation=new Ci,this.overrideMaterial=null,typeof __THREE_DEVTOOLS__<"u"&&__THREE_DEVTOOLS__.dispatchEvent(new CustomEvent("observe",{detail:this}))}copy(e,t){return super.copy(e,t),e.background!==null&&(this.background=e.background.clone()),e.environment!==null&&(this.environment=e.environment.clone()),e.fog!==null&&(this.fog=e.fog.clone()),this.backgroundBlurriness=e.backgroundBlurriness,this.backgroundIntensity=e.backgroundIntensity,this.backgroundRotation.copy(e.backgroundRotation),this.environmentIntensity=e.environmentIntensity,this.environmentRotation.copy(e.environmentRotation),e.overrideMaterial!==null&&(this.overrideMaterial=e.overrideMaterial.clone()),this.matrixAutoUpdate=e.matrixAutoUpdate,this}toJSON(e){const t=super.toJSON(e);return this.fog!==null&&(t.object.fog=this.fog.toJSON()),this.backgroundBlurriness>0&&(t.object.backgroundBlurriness=this.backgroundBlurriness),this.backgroundIntensity!==1&&(t.object.backgroundIntensity=this.backgroundIntensity),t.object.backgroundRotation=this.backgroundRotation.toArray(),this.environmentIntensity!==1&&(t.object.environmentIntensity=this.environmentIntensity),t.object.environmentRotation=this.environmentRotation.toArray(),t}}const Tn=new U,Kn=new U,go=new U,Zn=new U,as=new U,os=new U,cd=new U,_o=new U,vo=new U,xo=new U,bo=new Pt,yo=new Pt,Mo=new Pt;class pn{constructor(e=new U,t=new U,i=new U){this.a=e,this.b=t,this.c=i}static getNormal(e,t,i,s){s.subVectors(i,t),Tn.subVectors(e,t),s.cross(Tn);const r=s.lengthSq();return r>0?s.multiplyScalar(1/Math.sqrt(r)):s.set(0,0,0)}static getBarycoord(e,t,i,s,r){Tn.subVectors(s,t),Kn.subVectors(i,t),go.subVectors(e,t);const a=Tn.dot(Tn),o=Tn.dot(Kn),l=Tn.dot(go),c=Kn.dot(Kn),d=Kn.dot(go),f=a*c-o*o;if(f===0)return r.set(0,0,0),null;const u=1/f,g=(c*l-o*d)*u,p=(a*d-o*l)*u;return r.set(1-g-p,p,g)}static containsPoint(e,t,i,s){return this.getBarycoord(e,t,i,s,Zn)===null?!1:Zn.x>=0&&Zn.y>=0&&Zn.x+Zn.y<=1}static getInterpolation(e,t,i,s,r,a,o,l){return this.getBarycoord(e,t,i,s,Zn)===null?(l.x=0,l.y=0,"z"in l&&(l.z=0),"w"in l&&(l.w=0),null):(l.setScalar(0),l.addScaledVector(r,Zn.x),l.addScaledVector(a,Zn.y),l.addScaledVector(o,Zn.z),l)}static getInterpolatedAttribute(e,t,i,s,r,a){return bo.setScalar(0),yo.setScalar(0),Mo.setScalar(0),bo.fromBufferAttribute(e,t),yo.fromBufferAttribute(e,i),Mo.fromBufferAttribute(e,s),a.setScalar(0),a.addScaledVector(bo,r.x),a.addScaledVector(yo,r.y),a.addScaledVector(Mo,r.z),a}static isFrontFacing(e,t,i,s){return Tn.subVectors(i,t),Kn.subVectors(e,t),Tn.cross(Kn).dot(s)<0}set(e,t,i){return this.a.copy(e),this.b.copy(t),this.c.copy(i),this}setFromPointsAndIndices(e,t,i,s){return this.a.copy(e[t]),this.b.copy(e[i]),this.c.copy(e[s]),this}setFromAttributeAndIndices(e,t,i,s){return this.a.fromBufferAttribute(e,t),this.b.fromBufferAttribute(e,i),this.c.fromBufferAttribute(e,s),this}clone(){return new this.constructor().copy(this)}copy(e){return this.a.copy(e.a),this.b.copy(e.b),this.c.copy(e.c),this}getArea(){return Tn.subVectors(this.c,this.b),Kn.subVectors(this.a,this.b),Tn.cross(Kn).length()*.5}getMidpoint(e){return e.addVectors(this.a,this.b).add(this.c).multiplyScalar(1/3)}getNormal(e){return pn.getNormal(this.a,this.b,this.c,e)}getPlane(e){return e.setFromCoplanarPoints(this.a,this.b,this.c)}getBarycoord(e,t){return pn.getBarycoord(e,this.a,this.b,this.c,t)}getInterpolation(e,t,i,s,r){return pn.getInterpolation(e,this.a,this.b,this.c,t,i,s,r)}containsPoint(e){return pn.containsPoint(e,this.a,this.b,this.c)}isFrontFacing(e){return pn.isFrontFacing(this.a,this.b,this.c,e)}intersectsBox(e){return e.intersectsTriangle(this)}closestPointToPoint(e,t){const i=this.a,s=this.b,r=this.c;let a,o;as.subVectors(s,i),os.subVectors(r,i),_o.subVectors(e,i);const l=as.dot(_o),c=os.dot(_o);if(l<=0&&c<=0)return t.copy(i);vo.subVectors(e,s);const d=as.dot(vo),f=os.dot(vo);if(d>=0&&f<=d)return t.copy(s);const u=l*f-d*c;if(u<=0&&l>=0&&d<=0)return a=l/(l-d),t.copy(i).addScaledVector(as,a);xo.subVectors(e,r);const g=as.dot(xo),p=os.dot(xo);if(p>=0&&g<=p)return t.copy(r);const _=g*c-l*p;if(_<=0&&c>=0&&p<=0)return o=c/(c-p),t.copy(i).addScaledVector(os,o);const m=d*p-g*f;if(m<=0&&f-d>=0&&g-p>=0)return cd.subVectors(r,s),o=(f-d)/(f-d+(g-p)),t.copy(s).addScaledVector(cd,o);const h=1/(m+_+u);return a=_*h,o=u*h,t.copy(i).addScaledVector(as,a).addScaledVector(os,o)}equals(e){return e.a.equals(this.a)&&e.b.equals(this.b)&&e.c.equals(this.c)}}class Zi{constructor(e=new U(1/0,1/0,1/0),t=new U(-1/0,-1/0,-1/0)){this.isBox3=!0,this.min=e,this.max=t}set(e,t){return this.min.copy(e),this.max.copy(t),this}setFromArray(e){this.makeEmpty();for(let t=0,i=e.length;t<i;t+=3)this.expandByPoint(An.fromArray(e,t));return this}setFromBufferAttribute(e){this.makeEmpty();for(let t=0,i=e.count;t<i;t++)this.expandByPoint(An.fromBufferAttribute(e,t));return this}setFromPoints(e){this.makeEmpty();for(let t=0,i=e.length;t<i;t++)this.expandByPoint(e[t]);return this}setFromCenterAndSize(e,t){const i=An.copy(t).multiplyScalar(.5);return this.min.copy(e).sub(i),this.max.copy(e).add(i),this}setFromObject(e,t=!1){return this.makeEmpty(),this.expandByObject(e,t)}clone(){return new this.constructor().copy(this)}copy(e){return this.min.copy(e.min),this.max.copy(e.max),this}makeEmpty(){return this.min.x=this.min.y=this.min.z=1/0,this.max.x=this.max.y=this.max.z=-1/0,this}isEmpty(){return this.max.x<this.min.x||this.max.y<this.min.y||this.max.z<this.min.z}getCenter(e){return this.isEmpty()?e.set(0,0,0):e.addVectors(this.min,this.max).multiplyScalar(.5)}getSize(e){return this.isEmpty()?e.set(0,0,0):e.subVectors(this.max,this.min)}expandByPoint(e){return this.min.min(e),this.max.max(e),this}expandByVector(e){return this.min.sub(e),this.max.add(e),this}expandByScalar(e){return this.min.addScalar(-e),this.max.addScalar(e),this}expandByObject(e,t=!1){e.updateWorldMatrix(!1,!1);const i=e.geometry;if(i!==void 0){const r=i.getAttribute("position");if(t===!0&&r!==void 0&&e.isInstancedMesh!==!0)for(let a=0,o=r.count;a<o;a++)e.isMesh===!0?e.getVertexPosition(a,An):An.fromBufferAttribute(r,a),An.applyMatrix4(e.matrixWorld),this.expandByPoint(An);else e.boundingBox!==void 0?(e.boundingBox===null&&e.computeBoundingBox(),Ar.copy(e.boundingBox)):(i.boundingBox===null&&i.computeBoundingBox(),Ar.copy(i.boundingBox)),Ar.applyMatrix4(e.matrixWorld),this.union(Ar)}const s=e.children;for(let r=0,a=s.length;r<a;r++)this.expandByObject(s[r],t);return this}containsPoint(e){return e.x>=this.min.x&&e.x<=this.max.x&&e.y>=this.min.y&&e.y<=this.max.y&&e.z>=this.min.z&&e.z<=this.max.z}containsBox(e){return this.min.x<=e.min.x&&e.max.x<=this.max.x&&this.min.y<=e.min.y&&e.max.y<=this.max.y&&this.min.z<=e.min.z&&e.max.z<=this.max.z}getParameter(e,t){return t.set((e.x-this.min.x)/(this.max.x-this.min.x),(e.y-this.min.y)/(this.max.y-this.min.y),(e.z-this.min.z)/(this.max.z-this.min.z))}intersectsBox(e){return e.max.x>=this.min.x&&e.min.x<=this.max.x&&e.max.y>=this.min.y&&e.min.y<=this.max.y&&e.max.z>=this.min.z&&e.min.z<=this.max.z}intersectsSphere(e){return this.clampPoint(e.center,An),An.distanceToSquared(e.center)<=e.radius*e.radius}intersectsPlane(e){let t,i;return e.normal.x>0?(t=e.normal.x*this.min.x,i=e.normal.x*this.max.x):(t=e.normal.x*this.max.x,i=e.normal.x*this.min.x),e.normal.y>0?(t+=e.normal.y*this.min.y,i+=e.normal.y*this.max.y):(t+=e.normal.y*this.max.y,i+=e.normal.y*this.min.y),e.normal.z>0?(t+=e.normal.z*this.min.z,i+=e.normal.z*this.max.z):(t+=e.normal.z*this.max.z,i+=e.normal.z*this.min.z),t<=-e.constant&&i>=-e.constant}intersectsTriangle(e){if(this.isEmpty())return!1;this.getCenter(Ys),Cr.subVectors(this.max,Ys),ls.subVectors(e.a,Ys),cs.subVectors(e.b,Ys),ds.subVectors(e.c,Ys),fi.subVectors(cs,ls),pi.subVectors(ds,cs),Di.subVectors(ls,ds);let t=[0,-fi.z,fi.y,0,-pi.z,pi.y,0,-Di.z,Di.y,fi.z,0,-fi.x,pi.z,0,-pi.x,Di.z,0,-Di.x,-fi.y,fi.x,0,-pi.y,pi.x,0,-Di.y,Di.x,0];return!So(t,ls,cs,ds,Cr)||(t=[1,0,0,0,1,0,0,0,1],!So(t,ls,cs,ds,Cr))?!1:(Rr.crossVectors(fi,pi),t=[Rr.x,Rr.y,Rr.z],So(t,ls,cs,ds,Cr))}clampPoint(e,t){return t.copy(e).clamp(this.min,this.max)}distanceToPoint(e){return this.clampPoint(e,An).distanceTo(e)}getBoundingSphere(e){return this.isEmpty()?e.makeEmpty():(this.getCenter(e.center),e.radius=this.getSize(An).length()*.5),e}intersect(e){return this.min.max(e.min),this.max.min(e.max),this.isEmpty()&&this.makeEmpty(),this}union(e){return this.min.min(e.min),this.max.max(e.max),this}applyMatrix4(e){return this.isEmpty()?this:(Jn[0].set(this.min.x,this.min.y,this.min.z).applyMatrix4(e),Jn[1].set(this.min.x,this.min.y,this.max.z).applyMatrix4(e),Jn[2].set(this.min.x,this.max.y,this.min.z).applyMatrix4(e),Jn[3].set(this.min.x,this.max.y,this.max.z).applyMatrix4(e),Jn[4].set(this.max.x,this.min.y,this.min.z).applyMatrix4(e),Jn[5].set(this.max.x,this.min.y,this.max.z).applyMatrix4(e),Jn[6].set(this.max.x,this.max.y,this.min.z).applyMatrix4(e),Jn[7].set(this.max.x,this.max.y,this.max.z).applyMatrix4(e),this.setFromPoints(Jn),this)}translate(e){return this.min.add(e),this.max.add(e),this}equals(e){return e.min.equals(this.min)&&e.max.equals(this.max)}toJSON(){return{min:this.min.toArray(),max:this.max.toArray()}}fromJSON(e){return this.min.fromArray(e.min),this.max.fromArray(e.max),this}}const Jn=[new U,new U,new U,new U,new U,new U,new U,new U],An=new U,Ar=new Zi,ls=new U,cs=new U,ds=new U,fi=new U,pi=new U,Di=new U,Ys=new U,Cr=new U,Rr=new U,Ii=new U;function So(n,e,t,i,s){for(let r=0,a=n.length-3;r<=a;r+=3){Ii.fromArray(n,r);const o=s.x*Math.abs(Ii.x)+s.y*Math.abs(Ii.y)+s.z*Math.abs(Ii.z),l=e.dot(Ii),c=t.dot(Ii),d=i.dot(Ii);if(Math.max(-Math.max(l,c,d),Math.min(l,c,d))>o)return!1}return!0}const Ft=new U,Pr=new Ye;let Zp=0;class Sn extends Ri{constructor(e,t,i=!1){if(super(),Array.isArray(e))throw new TypeError("THREE.BufferAttribute: array should be a Typed Array.");this.isBufferAttribute=!0,Object.defineProperty(this,"id",{value:Zp++}),this.name="",this.array=e,this.itemSize=t,this.count=e!==void 0?e.length/t:0,this.normalized=i,this.usage=zl,this.updateRanges=[],this.gpuType=Ln,this.version=0}onUploadCallback(){}set needsUpdate(e){e===!0&&this.version++}setUsage(e){return this.usage=e,this}addUpdateRange(e,t){this.updateRanges.push({start:e,count:t})}clearUpdateRanges(){this.updateRanges.length=0}copy(e){return this.name=e.name,this.array=new e.array.constructor(e.array),this.itemSize=e.itemSize,this.count=e.count,this.normalized=e.normalized,this.usage=e.usage,this.gpuType=e.gpuType,this}copyAt(e,t,i){e*=this.itemSize,i*=t.itemSize;for(let s=0,r=this.itemSize;s<r;s++)this.array[e+s]=t.array[i+s];return this}copyArray(e){return this.array.set(e),this}applyMatrix3(e){if(this.itemSize===2)for(let t=0,i=this.count;t<i;t++)Pr.fromBufferAttribute(this,t),Pr.applyMatrix3(e),this.setXY(t,Pr.x,Pr.y);else if(this.itemSize===3)for(let t=0,i=this.count;t<i;t++)Ft.fromBufferAttribute(this,t),Ft.applyMatrix3(e),this.setXYZ(t,Ft.x,Ft.y,Ft.z);return this}applyMatrix4(e){for(let t=0,i=this.count;t<i;t++)Ft.fromBufferAttribute(this,t),Ft.applyMatrix4(e),this.setXYZ(t,Ft.x,Ft.y,Ft.z);return this}applyNormalMatrix(e){for(let t=0,i=this.count;t<i;t++)Ft.fromBufferAttribute(this,t),Ft.applyNormalMatrix(e),this.setXYZ(t,Ft.x,Ft.y,Ft.z);return this}transformDirection(e){for(let t=0,i=this.count;t<i;t++)Ft.fromBufferAttribute(this,t),Ft.transformDirection(e),this.setXYZ(t,Ft.x,Ft.y,Ft.z);return this}set(e,t=0){return this.array.set(e,t),this}getComponent(e,t){let i=this.array[e*this.itemSize+t];return this.normalized&&(i=Pn(i,this.array)),i}setComponent(e,t,i){return this.normalized&&(i=gt(i,this.array)),this.array[e*this.itemSize+t]=i,this}getX(e){let t=this.array[e*this.itemSize];return this.normalized&&(t=Pn(t,this.array)),t}setX(e,t){return this.normalized&&(t=gt(t,this.array)),this.array[e*this.itemSize]=t,this}getY(e){let t=this.array[e*this.itemSize+1];return this.normalized&&(t=Pn(t,this.array)),t}setY(e,t){return this.normalized&&(t=gt(t,this.array)),this.array[e*this.itemSize+1]=t,this}getZ(e){let t=this.array[e*this.itemSize+2];return this.normalized&&(t=Pn(t,this.array)),t}setZ(e,t){return this.normalized&&(t=gt(t,this.array)),this.array[e*this.itemSize+2]=t,this}getW(e){let t=this.array[e*this.itemSize+3];return this.normalized&&(t=Pn(t,this.array)),t}setW(e,t){return this.normalized&&(t=gt(t,this.array)),this.array[e*this.itemSize+3]=t,this}setXY(e,t,i){return e*=this.itemSize,this.normalized&&(t=gt(t,this.array),i=gt(i,this.array)),this.array[e+0]=t,this.array[e+1]=i,this}setXYZ(e,t,i,s){return e*=this.itemSize,this.normalized&&(t=gt(t,this.array),i=gt(i,this.array),s=gt(s,this.array)),this.array[e+0]=t,this.array[e+1]=i,this.array[e+2]=s,this}setXYZW(e,t,i,s,r){return e*=this.itemSize,this.normalized&&(t=gt(t,this.array),i=gt(i,this.array),s=gt(s,this.array),r=gt(r,this.array)),this.array[e+0]=t,this.array[e+1]=i,this.array[e+2]=s,this.array[e+3]=r,this}onUpload(e){return this.onUploadCallback=e,this}clone(){return new this.constructor(this.array,this.itemSize).copy(this)}toJSON(){const e={itemSize:this.itemSize,type:this.array.constructor.name,array:Array.from(this.array),normalized:this.normalized};return this.name!==""&&(e.name=this.name),this.usage!==zl&&(e.usage=this.usage),e}dispose(){this.dispatchEvent({type:"dispose"})}}class sh extends Sn{constructor(e,t,i){super(new Uint16Array(e),t,i)}}class rh extends Sn{constructor(e,t,i){super(new Uint32Array(e),t,i)}}class Ct extends Sn{constructor(e,t,i){super(new Float32Array(e),t,i)}}const Jp=new Zi,Ks=new U,wo=new U;class Ji{constructor(e=new U,t=-1){this.isSphere=!0,this.center=e,this.radius=t}set(e,t){return this.center.copy(e),this.radius=t,this}setFromPoints(e,t){const i=this.center;t!==void 0?i.copy(t):Jp.setFromPoints(e).getCenter(i);let s=0;for(let r=0,a=e.length;r<a;r++)s=Math.max(s,i.distanceToSquared(e[r]));return this.radius=Math.sqrt(s),this}copy(e){return this.center.copy(e.center),this.radius=e.radius,this}isEmpty(){return this.radius<0}makeEmpty(){return this.center.set(0,0,0),this.radius=-1,this}containsPoint(e){return e.distanceToSquared(this.center)<=this.radius*this.radius}distanceToPoint(e){return e.distanceTo(this.center)-this.radius}intersectsSphere(e){const t=this.radius+e.radius;return e.center.distanceToSquared(this.center)<=t*t}intersectsBox(e){return e.intersectsSphere(this)}intersectsPlane(e){return Math.abs(e.distanceToPoint(this.center))<=this.radius}clampPoint(e,t){const i=this.center.distanceToSquared(e);return t.copy(e),i>this.radius*this.radius&&(t.sub(this.center).normalize(),t.multiplyScalar(this.radius).add(this.center)),t}getBoundingBox(e){return this.isEmpty()?(e.makeEmpty(),e):(e.set(this.center,this.center),e.expandByScalar(this.radius),e)}applyMatrix4(e){return this.center.applyMatrix4(e),this.radius=this.radius*e.getMaxScaleOnAxis(),this}translate(e){return this.center.add(e),this}expandByPoint(e){if(this.isEmpty())return this.center.copy(e),this.radius=0,this;Ks.subVectors(e,this.center);const t=Ks.lengthSq();if(t>this.radius*this.radius){const i=Math.sqrt(t),s=(i-this.radius)*.5;this.center.addScaledVector(Ks,s/i),this.radius+=s}return this}union(e){return e.isEmpty()?this:this.isEmpty()?(this.copy(e),this):(this.center.equals(e.center)===!0?this.radius=Math.max(this.radius,e.radius):(wo.subVectors(e.center,this.center).setLength(e.radius),this.expandByPoint(Ks.copy(e.center).add(wo)),this.expandByPoint(Ks.copy(e.center).sub(wo))),this)}equals(e){return e.center.equals(this.center)&&e.radius===this.radius}clone(){return new this.constructor().copy(this)}toJSON(){return{radius:this.radius,center:this.center.toArray()}}fromJSON(e){return this.radius=e.radius,this.center.fromArray(e.center),this}}let Qp=0;const _n=new vt,Eo=new kt,us=new U,un=new Zi,Zs=new Zi,zt=new U;class Vt extends Ri{constructor(){super(),this.isBufferGeometry=!0,Object.defineProperty(this,"id",{value:Qp++}),this.uuid=si(),this.name="",this.type="BufferGeometry",this.index=null,this.indirect=null,this.indirectOffset=0,this.attributes={},this.morphAttributes={},this.morphTargetsRelative=!1,this.groups=[],this.boundingBox=null,this.boundingSphere=null,this.drawRange={start:0,count:1/0},this.userData={},this._transformed=!1}getIndex(){return this.index}setIndex(e){return Array.isArray(e)?this.index=new(gp(e)?rh:sh)(e,1):this.index=e,this}setIndirect(e,t=0){return this.indirect=e,this.indirectOffset=t,this}getIndirect(){return this.indirect}getAttribute(e){return this.attributes[e]}setAttribute(e,t){return this.attributes[e]=t,this}deleteAttribute(e){return delete this.attributes[e],this}hasAttribute(e){return this.attributes[e]!==void 0}addGroup(e,t,i=0){this.groups.push({start:e,count:t,materialIndex:i})}clearGroups(){this.groups=[]}setDrawRange(e,t){this.drawRange.start=e,this.drawRange.count=t}applyMatrix4(e){const t=this.attributes.position;t!==void 0&&(t.applyMatrix4(e),t.needsUpdate=!0);const i=this.attributes.normal;if(i!==void 0){const r=new Xe().getNormalMatrix(e);i.applyNormalMatrix(r),i.needsUpdate=!0}const s=this.attributes.tangent;return s!==void 0&&(s.transformDirection(e),s.needsUpdate=!0),this.boundingBox!==null&&this.computeBoundingBox(),this.boundingSphere!==null&&this.computeBoundingSphere(),this._transformed=!0,this}applyQuaternion(e){return _n.makeRotationFromQuaternion(e),this.applyMatrix4(_n),this}rotateX(e){return _n.makeRotationX(e),this.applyMatrix4(_n),this}rotateY(e){return _n.makeRotationY(e),this.applyMatrix4(_n),this}rotateZ(e){return _n.makeRotationZ(e),this.applyMatrix4(_n),this}translate(e,t,i){return _n.makeTranslation(e,t,i),this.applyMatrix4(_n),this}scale(e,t,i){return _n.makeScale(e,t,i),this.applyMatrix4(_n),this}lookAt(e){return Eo.lookAt(e),Eo.updateMatrix(),this.applyMatrix4(Eo.matrix),this}center(){return this.computeBoundingBox(),this.boundingBox.getCenter(us).negate(),this.translate(us.x,us.y,us.z),this}setFromPoints(e){const t=this.getAttribute("position");if(t===void 0){const i=[];for(let s=0,r=e.length;s<r;s++){const a=e[s];i.push(a.x,a.y,a.z||0)}this.setAttribute("position",new Ct(i,3))}else{const i=Math.min(e.length,t.count);for(let s=0;s<i;s++){const r=e[s];t.setXYZ(s,r.x,r.y,r.z||0)}e.length>t.count&&Ve("BufferGeometry: Buffer size too small for points data. Use .dispose() and create a new geometry."),t.needsUpdate=!0}return this}computeBoundingBox(){this.boundingBox===null&&(this.boundingBox=new Zi);const e=this.attributes.position,t=this.morphAttributes.position;if(e&&e.isGLBufferAttribute){st("BufferGeometry.computeBoundingBox(): GLBufferAttribute requires a manual bounding box.",this),this.boundingBox.set(new U(-1/0,-1/0,-1/0),new U(1/0,1/0,1/0));return}if(e!==void 0){if(this.boundingBox.setFromBufferAttribute(e),t)for(let i=0,s=t.length;i<s;i++){const r=t[i];un.setFromBufferAttribute(r),this.morphTargetsRelative?(zt.addVectors(this.boundingBox.min,un.min),this.boundingBox.expandByPoint(zt),zt.addVectors(this.boundingBox.max,un.max),this.boundingBox.expandByPoint(zt)):(this.boundingBox.expandByPoint(un.min),this.boundingBox.expandByPoint(un.max))}}else this.boundingBox.makeEmpty();(isNaN(this.boundingBox.min.x)||isNaN(this.boundingBox.min.y)||isNaN(this.boundingBox.min.z))&&st('BufferGeometry.computeBoundingBox(): Computed min/max have NaN values. The "position" attribute is likely to have NaN values.',this)}computeBoundingSphere(){this.boundingSphere===null&&(this.boundingSphere=new Ji);const e=this.attributes.position,t=this.morphAttributes.position;if(e&&e.isGLBufferAttribute){st("BufferGeometry.computeBoundingSphere(): GLBufferAttribute requires a manual bounding sphere.",this),this.boundingSphere.set(new U,1/0);return}if(e){const i=this.boundingSphere.center;if(un.setFromBufferAttribute(e),t)for(let r=0,a=t.length;r<a;r++){const o=t[r];Zs.setFromBufferAttribute(o),this.morphTargetsRelative?(zt.addVectors(un.min,Zs.min),un.expandByPoint(zt),zt.addVectors(un.max,Zs.max),un.expandByPoint(zt)):(un.expandByPoint(Zs.min),un.expandByPoint(Zs.max))}un.getCenter(i);let s=0;for(let r=0,a=e.count;r<a;r++)zt.fromBufferAttribute(e,r),s=Math.max(s,i.distanceToSquared(zt));if(t)for(let r=0,a=t.length;r<a;r++){const o=t[r],l=this.morphTargetsRelative;for(let c=0,d=o.count;c<d;c++)zt.fromBufferAttribute(o,c),l&&(us.fromBufferAttribute(e,c),zt.add(us)),s=Math.max(s,i.distanceToSquared(zt))}this.boundingSphere.radius=Math.sqrt(s),isNaN(this.boundingSphere.radius)&&st('BufferGeometry.computeBoundingSphere(): Computed radius is NaN. The "position" attribute is likely to have NaN values.',this)}}computeTangents(){const e=this.index,t=this.attributes;if(e===null||t.position===void 0||t.normal===void 0||t.uv===void 0){st("BufferGeometry: .computeTangents() failed. Missing required attributes (index, position, normal or uv)");return}const i=t.position,s=t.normal,r=t.uv;let a=this.getAttribute("tangent");(a===void 0||a.count!==i.count)&&(a=new Sn(new Float32Array(4*i.count),4),this.setAttribute("tangent",a));const o=[],l=[];for(let x=0;x<i.count;x++)o[x]=new U,l[x]=new U;const c=new U,d=new U,f=new U,u=new Ye,g=new Ye,p=new Ye,_=new U,m=new U;function h(x,T,R){c.fromBufferAttribute(i,x),d.fromBufferAttribute(i,T),f.fromBufferAttribute(i,R),u.fromBufferAttribute(r,x),g.fromBufferAttribute(r,T),p.fromBufferAttribute(r,R),d.sub(c),f.sub(c),g.sub(u),p.sub(u);const P=1/(g.x*p.y-p.x*g.y);isFinite(P)&&(_.copy(d).multiplyScalar(p.y).addScaledVector(f,-g.y).multiplyScalar(P),m.copy(f).multiplyScalar(g.x).addScaledVector(d,-p.x).multiplyScalar(P),o[x].add(_),o[T].add(_),o[R].add(_),l[x].add(m),l[T].add(m),l[R].add(m))}let S=this.groups;S.length===0&&(S=[{start:0,count:e.count}]);for(let x=0,T=S.length;x<T;++x){const R=S[x],P=R.start,L=R.count;for(let B=P,q=P+L;B<q;B+=3)h(e.getX(B+0),e.getX(B+1),e.getX(B+2))}const M=new U,b=new U,E=new U,y=new U;function C(x){E.fromBufferAttribute(s,x),y.copy(E);const T=o[x];M.copy(T),M.sub(E.multiplyScalar(E.dot(T))).normalize(),b.crossVectors(y,T);const P=b.dot(l[x])<0?-1:1;a.setXYZW(x,M.x,M.y,M.z,P)}for(let x=0,T=S.length;x<T;++x){const R=S[x],P=R.start,L=R.count;for(let B=P,q=P+L;B<q;B+=3)C(e.getX(B+0)),C(e.getX(B+1)),C(e.getX(B+2))}this._transformed=!0}computeVertexNormals(){const e=this.index,t=this.getAttribute("position");if(t!==void 0){let i=this.getAttribute("normal");if(i===void 0||i.count!==t.count)i=new Sn(new Float32Array(t.count*3),3),this.setAttribute("normal",i);else for(let u=0,g=i.count;u<g;u++)i.setXYZ(u,0,0,0);const s=new U,r=new U,a=new U,o=new U,l=new U,c=new U,d=new U,f=new U;if(e)for(let u=0,g=e.count;u<g;u+=3){const p=e.getX(u+0),_=e.getX(u+1),m=e.getX(u+2);s.fromBufferAttribute(t,p),r.fromBufferAttribute(t,_),a.fromBufferAttribute(t,m),d.subVectors(a,r),f.subVectors(s,r),d.cross(f),o.fromBufferAttribute(i,p),l.fromBufferAttribute(i,_),c.fromBufferAttribute(i,m),o.add(d),l.add(d),c.add(d),i.setXYZ(p,o.x,o.y,o.z),i.setXYZ(_,l.x,l.y,l.z),i.setXYZ(m,c.x,c.y,c.z)}else for(let u=0,g=t.count;u<g;u+=3)s.fromBufferAttribute(t,u+0),r.fromBufferAttribute(t,u+1),a.fromBufferAttribute(t,u+2),d.subVectors(a,r),f.subVectors(s,r),d.cross(f),i.setXYZ(u+0,d.x,d.y,d.z),i.setXYZ(u+1,d.x,d.y,d.z),i.setXYZ(u+2,d.x,d.y,d.z);this.normalizeNormals(),i.needsUpdate=!0}}normalizeNormals(){const e=this.attributes.normal;for(let t=0,i=e.count;t<i;t++)zt.fromBufferAttribute(e,t),zt.normalize(),e.setXYZ(t,zt.x,zt.y,zt.z)}toNonIndexed(){function e(o,l){const c=o.array,d=o.itemSize,f=o.normalized,u=new c.constructor(l.length*d);let g=0,p=0;for(let _=0,m=l.length;_<m;_++){o.isInterleavedBufferAttribute?g=l[_]*o.data.stride+o.offset:g=l[_]*d;for(let h=0;h<d;h++)u[p++]=c[g++]}return new Sn(u,d,f)}if(this.index===null)return Ve("BufferGeometry.toNonIndexed(): BufferGeometry is already non-indexed."),this;const t=new Vt,i=this.index.array,s=this.attributes;for(const o in s){const l=s[o],c=e(l,i);t.setAttribute(o,c)}const r=this.morphAttributes;for(const o in r){const l=[],c=r[o];for(let d=0,f=c.length;d<f;d++){const u=c[d],g=e(u,i);l.push(g)}t.morphAttributes[o]=l}t.morphTargetsRelative=this.morphTargetsRelative;const a=this.groups;for(let o=0,l=a.length;o<l;o++){const c=a[o];t.addGroup(c.start,c.count,c.materialIndex)}return t}toJSON(){const e={metadata:{version:4.7,type:"BufferGeometry",generator:"BufferGeometry.toJSON"}};if(e.uuid=this.uuid,e.type=this.parameters!==void 0&&this._transformed===!0?"BufferGeometry":this.type,this.name!==""&&(e.name=this.name),Object.keys(this.userData).length>0&&(e.userData=this.userData),this.parameters!==void 0&&this._transformed!==!0){const l=this.parameters;for(const c in l)l[c]!==void 0&&(e[c]=l[c]);return e}e.data={attributes:{}};const t=this.index;t!==null&&(e.data.index={type:t.array.constructor.name,array:Array.prototype.slice.call(t.array)});const i=this.attributes;for(const l in i){const c=i[l];e.data.attributes[l]=c.toJSON(e.data)}const s={};let r=!1;for(const l in this.morphAttributes){const c=this.morphAttributes[l],d=[];for(let f=0,u=c.length;f<u;f++){const g=c[f];d.push(g.toJSON(e.data))}d.length>0&&(s[l]=d,r=!0)}r&&(e.data.morphAttributes=s,e.data.morphTargetsRelative=this.morphTargetsRelative);const a=this.groups;a.length>0&&(e.data.groups=JSON.parse(JSON.stringify(a)));const o=this.boundingSphere;return o!==null&&(e.data.boundingSphere=o.toJSON()),e}clone(){return new this.constructor().copy(this)}copy(e){this.index=null,this.attributes={},this.morphAttributes={},this.groups=[],this.boundingBox=null,this.boundingSphere=null;const t={};this.name=e.name;const i=e.index;i!==null&&this.setIndex(i.clone());const s=e.attributes;for(const c in s){const d=s[c];this.setAttribute(c,d.clone(t))}const r=e.morphAttributes;for(const c in r){const d=[],f=r[c];for(let u=0,g=f.length;u<g;u++)d.push(f[u].clone(t));this.morphAttributes[c]=d}this.morphTargetsRelative=e.morphTargetsRelative;const a=e.groups;for(let c=0,d=a.length;c<d;c++){const f=a[c];this.addGroup(f.start,f.count,f.materialIndex)}const o=e.boundingBox;o!==null&&(this.boundingBox=o.clone());const l=e.boundingSphere;return l!==null&&(this.boundingSphere=l.clone()),this.drawRange.start=e.drawRange.start,this.drawRange.count=e.drawRange.count,this.userData=e.userData,this._transformed=e._transformed,this}dispose(){this.dispatchEvent({type:"dispose"})}}class jp{constructor(e,t){this.isInterleavedBuffer=!0,this.array=e,this.stride=t,this.count=e!==void 0?e.length/t:0,this.usage=zl,this.updateRanges=[],this.version=0,this.uuid=si()}onUploadCallback(){}set needsUpdate(e){e===!0&&this.version++}setUsage(e){return this.usage=e,this}addUpdateRange(e,t){this.updateRanges.push({start:e,count:t})}clearUpdateRanges(){this.updateRanges.length=0}copy(e){return this.array=new e.array.constructor(e.array),this.count=e.count,this.stride=e.stride,this.usage=e.usage,this}copyAt(e,t,i){e*=this.stride,i*=t.stride;for(let s=0,r=this.stride;s<r;s++)this.array[e+s]=t.array[i+s];return this}set(e,t=0){return this.array.set(e,t),this}clone(e){e.arrayBuffers===void 0&&(e.arrayBuffers={}),this.array.buffer._uuid===void 0&&(this.array.buffer._uuid=si()),e.arrayBuffers[this.array.buffer._uuid]===void 0&&(e.arrayBuffers[this.array.buffer._uuid]=this.array.slice(0).buffer);const t=new this.array.constructor(e.arrayBuffers[this.array.buffer._uuid]),i=new this.constructor(t,this.stride);return i.setUsage(this.usage),i}onUpload(e){return this.onUploadCallback=e,this}toJSON(e){return e.arrayBuffers===void 0&&(e.arrayBuffers={}),this.array.buffer._uuid===void 0&&(this.array.buffer._uuid=si()),e.arrayBuffers[this.array.buffer._uuid]===void 0&&(e.arrayBuffers[this.array.buffer._uuid]=Array.from(new Uint32Array(this.array.buffer))),{uuid:this.uuid,buffer:this.array.buffer._uuid,type:this.array.constructor.name,stride:this.stride}}}const jt=new U;class Na{constructor(e,t,i,s=!1){this.isInterleavedBufferAttribute=!0,this.name="",this.data=e,this.itemSize=t,this.offset=i,this.normalized=s}get count(){return this.data.count}get array(){return this.data.array}set needsUpdate(e){this.data.needsUpdate=e}applyMatrix4(e){for(let t=0,i=this.data.count;t<i;t++)jt.fromBufferAttribute(this,t),jt.applyMatrix4(e),this.setXYZ(t,jt.x,jt.y,jt.z);return this}applyNormalMatrix(e){for(let t=0,i=this.count;t<i;t++)jt.fromBufferAttribute(this,t),jt.applyNormalMatrix(e),this.setXYZ(t,jt.x,jt.y,jt.z);return this}transformDirection(e){for(let t=0,i=this.count;t<i;t++)jt.fromBufferAttribute(this,t),jt.transformDirection(e),this.setXYZ(t,jt.x,jt.y,jt.z);return this}getComponent(e,t){let i=this.array[e*this.data.stride+this.offset+t];return this.normalized&&(i=Pn(i,this.array)),i}setComponent(e,t,i){return this.normalized&&(i=gt(i,this.array)),this.data.array[e*this.data.stride+this.offset+t]=i,this}setX(e,t){return this.normalized&&(t=gt(t,this.array)),this.data.array[e*this.data.stride+this.offset]=t,this}setY(e,t){return this.normalized&&(t=gt(t,this.array)),this.data.array[e*this.data.stride+this.offset+1]=t,this}setZ(e,t){return this.normalized&&(t=gt(t,this.array)),this.data.array[e*this.data.stride+this.offset+2]=t,this}setW(e,t){return this.normalized&&(t=gt(t,this.array)),this.data.array[e*this.data.stride+this.offset+3]=t,this}getX(e){let t=this.data.array[e*this.data.stride+this.offset];return this.normalized&&(t=Pn(t,this.array)),t}getY(e){let t=this.data.array[e*this.data.stride+this.offset+1];return this.normalized&&(t=Pn(t,this.array)),t}getZ(e){let t=this.data.array[e*this.data.stride+this.offset+2];return this.normalized&&(t=Pn(t,this.array)),t}getW(e){let t=this.data.array[e*this.data.stride+this.offset+3];return this.normalized&&(t=Pn(t,this.array)),t}setXY(e,t,i){return e=e*this.data.stride+this.offset,this.normalized&&(t=gt(t,this.array),i=gt(i,this.array)),this.data.array[e+0]=t,this.data.array[e+1]=i,this}setXYZ(e,t,i,s){return e=e*this.data.stride+this.offset,this.normalized&&(t=gt(t,this.array),i=gt(i,this.array),s=gt(s,this.array)),this.data.array[e+0]=t,this.data.array[e+1]=i,this.data.array[e+2]=s,this}setXYZW(e,t,i,s,r){return e=e*this.data.stride+this.offset,this.normalized&&(t=gt(t,this.array),i=gt(i,this.array),s=gt(s,this.array),r=gt(r,this.array)),this.data.array[e+0]=t,this.data.array[e+1]=i,this.data.array[e+2]=s,this.data.array[e+3]=r,this}clone(e){if(e===void 0){Ia("InterleavedBufferAttribute.clone(): Cloning an interleaved buffer attribute will de-interleave buffer data.");const t=[];for(let i=0;i<this.count;i++){const s=i*this.data.stride+this.offset;for(let r=0;r<this.itemSize;r++)t.push(this.data.array[s+r])}return new Sn(new this.array.constructor(t),this.itemSize,this.normalized)}else return e.interleavedBuffers===void 0&&(e.interleavedBuffers={}),e.interleavedBuffers[this.data.uuid]===void 0&&(e.interleavedBuffers[this.data.uuid]=this.data.clone(e)),new Na(e.interleavedBuffers[this.data.uuid],this.itemSize,this.offset,this.normalized)}toJSON(e){if(e===void 0){Ia("InterleavedBufferAttribute.toJSON(): Serializing an interleaved buffer attribute will de-interleave buffer data.");const t=[];for(let i=0;i<this.count;i++){const s=i*this.data.stride+this.offset;for(let r=0;r<this.itemSize;r++)t.push(this.data.array[s+r])}return{itemSize:this.itemSize,type:this.array.constructor.name,array:t,normalized:this.normalized}}else return e.interleavedBuffers===void 0&&(e.interleavedBuffers={}),e.interleavedBuffers[this.data.uuid]===void 0&&(e.interleavedBuffers[this.data.uuid]=this.data.toJSON(e)),{isInterleavedBufferAttribute:!0,itemSize:this.itemSize,data:this.data.uuid,offset:this.offset,normalized:this.normalized}}}let em=0;class Pi extends Ri{constructor(){super(),this.isMaterial=!0,Object.defineProperty(this,"id",{value:em++}),this.uuid=si(),this.name="",this.type="Material",this.blending=As,this.side=Ai,this.vertexColors=!1,this.opacity=1,this.transparent=!1,this.alphaHash=!1,this.blendSrc=Qo,this.blendDst=jo,this.blendEquation=Bi,this.blendSrcAlpha=null,this.blendDstAlpha=null,this.blendEquationAlpha=null,this.blendColor=new it(0,0,0),this.blendAlpha=0,this.depthFunc=Os,this.depthTest=!0,this.depthWrite=!0,this.stencilWriteMask=255,this.stencilFunc=Kc,this.stencilRef=0,this.stencilFuncMask=255,this.stencilFail=ts,this.stencilZFail=ts,this.stencilZPass=ts,this.stencilWrite=!1,this.clippingPlanes=null,this.clipIntersection=!1,this.clipShadows=!1,this.shadowSide=null,this.colorWrite=!0,this.precision=null,this.polygonOffset=!1,this.polygonOffsetFactor=0,this.polygonOffsetUnits=0,this.dithering=!1,this.alphaToCoverage=!1,this.premultipliedAlpha=!1,this.forceSinglePass=!1,this.allowOverride=!0,this.visible=!0,this.toneMapped=!0,this.userData={},this.version=0,this._alphaTest=0}get alphaTest(){return this._alphaTest}set alphaTest(e){this._alphaTest>0!=e>0&&this.version++,this._alphaTest=e}onBeforeRender(){}onBeforeCompile(){}customProgramCacheKey(){return this.onBeforeCompile.toString()}setValues(e){if(e!==void 0)for(const t in e){const i=e[t];if(i===void 0){Ve(`Material: parameter '${t}' has value of undefined.`);continue}const s=this[t];if(s===void 0){Ve(`Material: '${t}' is not a property of THREE.${this.type}.`);continue}s&&s.isColor?s.set(i):s&&s.isVector2&&i&&i.isVector2||s&&s.isEuler&&i&&i.isEuler||s&&s.isVector3&&i&&i.isVector3?s.copy(i):this[t]=i}}toJSON(e){const t=e===void 0||typeof e=="string";t&&(e={textures:{},images:{}});const i={metadata:{version:4.7,type:"Material",generator:"Material.toJSON"}};i.uuid=this.uuid,i.type=this.type,this.name!==""&&(i.name=this.name),this.color&&this.color.isColor&&(i.color=this.color.getHex()),this.roughness!==void 0&&(i.roughness=this.roughness),this.metalness!==void 0&&(i.metalness=this.metalness),this.sheen!==void 0&&(i.sheen=this.sheen),this.sheenColor&&this.sheenColor.isColor&&(i.sheenColor=this.sheenColor.getHex()),this.sheenRoughness!==void 0&&(i.sheenRoughness=this.sheenRoughness),this.emissive&&this.emissive.isColor&&(i.emissive=this.emissive.getHex()),this.emissiveIntensity!==void 0&&this.emissiveIntensity!==1&&(i.emissiveIntensity=this.emissiveIntensity),this.specular&&this.specular.isColor&&(i.specular=this.specular.getHex()),this.specularIntensity!==void 0&&(i.specularIntensity=this.specularIntensity),this.specularColor&&this.specularColor.isColor&&(i.specularColor=this.specularColor.getHex()),this.shininess!==void 0&&(i.shininess=this.shininess),this.clearcoat!==void 0&&(i.clearcoat=this.clearcoat),this.clearcoatRoughness!==void 0&&(i.clearcoatRoughness=this.clearcoatRoughness),this.clearcoatMap&&this.clearcoatMap.isTexture&&(i.clearcoatMap=this.clearcoatMap.toJSON(e).uuid),this.clearcoatRoughnessMap&&this.clearcoatRoughnessMap.isTexture&&(i.clearcoatRoughnessMap=this.clearcoatRoughnessMap.toJSON(e).uuid),this.clearcoatNormalMap&&this.clearcoatNormalMap.isTexture&&(i.clearcoatNormalMap=this.clearcoatNormalMap.toJSON(e).uuid,i.clearcoatNormalScale=this.clearcoatNormalScale.toArray()),this.sheenColorMap&&this.sheenColorMap.isTexture&&(i.sheenColorMap=this.sheenColorMap.toJSON(e).uuid),this.sheenRoughnessMap&&this.sheenRoughnessMap.isTexture&&(i.sheenRoughnessMap=this.sheenRoughnessMap.toJSON(e).uuid),this.dispersion!==void 0&&(i.dispersion=this.dispersion),this.iridescence!==void 0&&(i.iridescence=this.iridescence),this.iridescenceIOR!==void 0&&(i.iridescenceIOR=this.iridescenceIOR),this.iridescenceThicknessRange!==void 0&&(i.iridescenceThicknessRange=this.iridescenceThicknessRange),this.iridescenceMap&&this.iridescenceMap.isTexture&&(i.iridescenceMap=this.iridescenceMap.toJSON(e).uuid),this.iridescenceThicknessMap&&this.iridescenceThicknessMap.isTexture&&(i.iridescenceThicknessMap=this.iridescenceThicknessMap.toJSON(e).uuid),this.anisotropy!==void 0&&(i.anisotropy=this.anisotropy),this.anisotropyRotation!==void 0&&(i.anisotropyRotation=this.anisotropyRotation),this.anisotropyMap&&this.anisotropyMap.isTexture&&(i.anisotropyMap=this.anisotropyMap.toJSON(e).uuid),this.map&&this.map.isTexture&&(i.map=this.map.toJSON(e).uuid),this.matcap&&this.matcap.isTexture&&(i.matcap=this.matcap.toJSON(e).uuid),this.alphaMap&&this.alphaMap.isTexture&&(i.alphaMap=this.alphaMap.toJSON(e).uuid),this.lightMap&&this.lightMap.isTexture&&(i.lightMap=this.lightMap.toJSON(e).uuid,i.lightMapIntensity=this.lightMapIntensity),this.aoMap&&this.aoMap.isTexture&&(i.aoMap=this.aoMap.toJSON(e).uuid,i.aoMapIntensity=this.aoMapIntensity),this.bumpMap&&this.bumpMap.isTexture&&(i.bumpMap=this.bumpMap.toJSON(e).uuid,i.bumpScale=this.bumpScale),this.normalMap&&this.normalMap.isTexture&&(i.normalMap=this.normalMap.toJSON(e).uuid,i.normalMapType=this.normalMapType,i.normalScale=this.normalScale.toArray()),this.displacementMap&&this.displacementMap.isTexture&&(i.displacementMap=this.displacementMap.toJSON(e).uuid,i.displacementScale=this.displacementScale,i.displacementBias=this.displacementBias),this.roughnessMap&&this.roughnessMap.isTexture&&(i.roughnessMap=this.roughnessMap.toJSON(e).uuid),this.metalnessMap&&this.metalnessMap.isTexture&&(i.metalnessMap=this.metalnessMap.toJSON(e).uuid),this.emissiveMap&&this.emissiveMap.isTexture&&(i.emissiveMap=this.emissiveMap.toJSON(e).uuid),this.specularMap&&this.specularMap.isTexture&&(i.specularMap=this.specularMap.toJSON(e).uuid),this.specularIntensityMap&&this.specularIntensityMap.isTexture&&(i.specularIntensityMap=this.specularIntensityMap.toJSON(e).uuid),this.specularColorMap&&this.specularColorMap.isTexture&&(i.specularColorMap=this.specularColorMap.toJSON(e).uuid),this.envMap&&this.envMap.isTexture&&(i.envMap=this.envMap.toJSON(e).uuid,this.combine!==void 0&&(i.combine=this.combine)),this.envMapRotation!==void 0&&(i.envMapRotation=this.envMapRotation.toArray()),this.envMapIntensity!==void 0&&(i.envMapIntensity=this.envMapIntensity),this.reflectivity!==void 0&&(i.reflectivity=this.reflectivity),this.refractionRatio!==void 0&&(i.refractionRatio=this.refractionRatio),this.gradientMap&&this.gradientMap.isTexture&&(i.gradientMap=this.gradientMap.toJSON(e).uuid),this.transmission!==void 0&&(i.transmission=this.transmission),this.transmissionMap&&this.transmissionMap.isTexture&&(i.transmissionMap=this.transmissionMap.toJSON(e).uuid),this.thickness!==void 0&&(i.thickness=this.thickness),this.thicknessMap&&this.thicknessMap.isTexture&&(i.thicknessMap=this.thicknessMap.toJSON(e).uuid),this.attenuationDistance!==void 0&&this.attenuationDistance!==1/0&&(i.attenuationDistance=this.attenuationDistance),this.attenuationColor!==void 0&&(i.attenuationColor=this.attenuationColor.getHex()),this.size!==void 0&&(i.size=this.size),this.shadowSide!==null&&(i.shadowSide=this.shadowSide),this.sizeAttenuation!==void 0&&(i.sizeAttenuation=this.sizeAttenuation),this.blending!==As&&(i.blending=this.blending),this.side!==Ai&&(i.side=this.side),this.vertexColors===!0&&(i.vertexColors=!0),this.opacity<1&&(i.opacity=this.opacity),this.transparent===!0&&(i.transparent=!0),this.blendSrc!==Qo&&(i.blendSrc=this.blendSrc),this.blendDst!==jo&&(i.blendDst=this.blendDst),this.blendEquation!==Bi&&(i.blendEquation=this.blendEquation),this.blendSrcAlpha!==null&&(i.blendSrcAlpha=this.blendSrcAlpha),this.blendDstAlpha!==null&&(i.blendDstAlpha=this.blendDstAlpha),this.blendEquationAlpha!==null&&(i.blendEquationAlpha=this.blendEquationAlpha),this.blendColor&&this.blendColor.isColor&&(i.blendColor=this.blendColor.getHex()),this.blendAlpha!==0&&(i.blendAlpha=this.blendAlpha),this.depthFunc!==Os&&(i.depthFunc=this.depthFunc),this.depthTest===!1&&(i.depthTest=this.depthTest),this.depthWrite===!1&&(i.depthWrite=this.depthWrite),this.colorWrite===!1&&(i.colorWrite=this.colorWrite),this.stencilWriteMask!==255&&(i.stencilWriteMask=this.stencilWriteMask),this.stencilFunc!==Kc&&(i.stencilFunc=this.stencilFunc),this.stencilRef!==0&&(i.stencilRef=this.stencilRef),this.stencilFuncMask!==255&&(i.stencilFuncMask=this.stencilFuncMask),this.stencilFail!==ts&&(i.stencilFail=this.stencilFail),this.stencilZFail!==ts&&(i.stencilZFail=this.stencilZFail),this.stencilZPass!==ts&&(i.stencilZPass=this.stencilZPass),this.stencilWrite===!0&&(i.stencilWrite=this.stencilWrite),this.rotation!==void 0&&this.rotation!==0&&(i.rotation=this.rotation),this.polygonOffset===!0&&(i.polygonOffset=!0),this.polygonOffsetFactor!==0&&(i.polygonOffsetFactor=this.polygonOffsetFactor),this.polygonOffsetUnits!==0&&(i.polygonOffsetUnits=this.polygonOffsetUnits),this.linewidth!==void 0&&this.linewidth!==1&&(i.linewidth=this.linewidth),this.dashSize!==void 0&&(i.dashSize=this.dashSize),this.gapSize!==void 0&&(i.gapSize=this.gapSize),this.scale!==void 0&&(i.scale=this.scale),this.dithering===!0&&(i.dithering=!0),this.alphaTest>0&&(i.alphaTest=this.alphaTest),this.alphaHash===!0&&(i.alphaHash=!0),this.alphaToCoverage===!0&&(i.alphaToCoverage=!0),this.premultipliedAlpha===!0&&(i.premultipliedAlpha=!0),this.forceSinglePass===!0&&(i.forceSinglePass=!0),this.allowOverride===!1&&(i.allowOverride=!1),this.wireframe===!0&&(i.wireframe=!0),this.wireframeLinewidth>1&&(i.wireframeLinewidth=this.wireframeLinewidth),this.wireframeLinecap!=="round"&&(i.wireframeLinecap=this.wireframeLinecap),this.wireframeLinejoin!=="round"&&(i.wireframeLinejoin=this.wireframeLinejoin),this.flatShading===!0&&(i.flatShading=!0),this.visible===!1&&(i.visible=!1),this.toneMapped===!1&&(i.toneMapped=!1),this.fog===!1&&(i.fog=!1),Object.keys(this.userData).length>0&&(i.userData=this.userData);function s(r){const a=[];for(const o in r){const l=r[o];delete l.metadata,a.push(l)}return a}if(t){const r=s(e.textures),a=s(e.images);r.length>0&&(i.textures=r),a.length>0&&(i.images=a)}return i}fromJSON(e,t){if(e.uuid!==void 0&&(this.uuid=e.uuid),e.name!==void 0&&(this.name=e.name),e.color!==void 0&&this.color!==void 0&&this.color.setHex(e.color),e.roughness!==void 0&&(this.roughness=e.roughness),e.metalness!==void 0&&(this.metalness=e.metalness),e.sheen!==void 0&&(this.sheen=e.sheen),e.sheenColor!==void 0&&(this.sheenColor=new it().setHex(e.sheenColor)),e.sheenRoughness!==void 0&&(this.sheenRoughness=e.sheenRoughness),e.emissive!==void 0&&this.emissive!==void 0&&this.emissive.setHex(e.emissive),e.specular!==void 0&&this.specular!==void 0&&this.specular.setHex(e.specular),e.specularIntensity!==void 0&&(this.specularIntensity=e.specularIntensity),e.specularColor!==void 0&&this.specularColor!==void 0&&this.specularColor.setHex(e.specularColor),e.shininess!==void 0&&(this.shininess=e.shininess),e.clearcoat!==void 0&&(this.clearcoat=e.clearcoat),e.clearcoatRoughness!==void 0&&(this.clearcoatRoughness=e.clearcoatRoughness),e.dispersion!==void 0&&(this.dispersion=e.dispersion),e.iridescence!==void 0&&(this.iridescence=e.iridescence),e.iridescenceIOR!==void 0&&(this.iridescenceIOR=e.iridescenceIOR),e.iridescenceThicknessRange!==void 0&&(this.iridescenceThicknessRange=e.iridescenceThicknessRange),e.transmission!==void 0&&(this.transmission=e.transmission),e.thickness!==void 0&&(this.thickness=e.thickness),e.attenuationDistance!==void 0&&(this.attenuationDistance=e.attenuationDistance),e.attenuationColor!==void 0&&this.attenuationColor!==void 0&&this.attenuationColor.setHex(e.attenuationColor),e.anisotropy!==void 0&&(this.anisotropy=e.anisotropy),e.anisotropyRotation!==void 0&&(this.anisotropyRotation=e.anisotropyRotation),e.fog!==void 0&&(this.fog=e.fog),e.flatShading!==void 0&&(this.flatShading=e.flatShading),e.blending!==void 0&&(this.blending=e.blending),e.combine!==void 0&&(this.combine=e.combine),e.side!==void 0&&(this.side=e.side),e.shadowSide!==void 0&&(this.shadowSide=e.shadowSide),e.opacity!==void 0&&(this.opacity=e.opacity),e.transparent!==void 0&&(this.transparent=e.transparent),e.alphaTest!==void 0&&(this.alphaTest=e.alphaTest),e.alphaHash!==void 0&&(this.alphaHash=e.alphaHash),e.depthFunc!==void 0&&(this.depthFunc=e.depthFunc),e.depthTest!==void 0&&(this.depthTest=e.depthTest),e.depthWrite!==void 0&&(this.depthWrite=e.depthWrite),e.colorWrite!==void 0&&(this.colorWrite=e.colorWrite),e.blendSrc!==void 0&&(this.blendSrc=e.blendSrc),e.blendDst!==void 0&&(this.blendDst=e.blendDst),e.blendEquation!==void 0&&(this.blendEquation=e.blendEquation),e.blendSrcAlpha!==void 0&&(this.blendSrcAlpha=e.blendSrcAlpha),e.blendDstAlpha!==void 0&&(this.blendDstAlpha=e.blendDstAlpha),e.blendEquationAlpha!==void 0&&(this.blendEquationAlpha=e.blendEquationAlpha),e.blendColor!==void 0&&this.blendColor!==void 0&&this.blendColor.setHex(e.blendColor),e.blendAlpha!==void 0&&(this.blendAlpha=e.blendAlpha),e.stencilWriteMask!==void 0&&(this.stencilWriteMask=e.stencilWriteMask),e.stencilFunc!==void 0&&(this.stencilFunc=e.stencilFunc),e.stencilRef!==void 0&&(this.stencilRef=e.stencilRef),e.stencilFuncMask!==void 0&&(this.stencilFuncMask=e.stencilFuncMask),e.stencilFail!==void 0&&(this.stencilFail=e.stencilFail),e.stencilZFail!==void 0&&(this.stencilZFail=e.stencilZFail),e.stencilZPass!==void 0&&(this.stencilZPass=e.stencilZPass),e.stencilWrite!==void 0&&(this.stencilWrite=e.stencilWrite),e.wireframe!==void 0&&(this.wireframe=e.wireframe),e.wireframeLinewidth!==void 0&&(this.wireframeLinewidth=e.wireframeLinewidth),e.wireframeLinecap!==void 0&&(this.wireframeLinecap=e.wireframeLinecap),e.wireframeLinejoin!==void 0&&(this.wireframeLinejoin=e.wireframeLinejoin),e.rotation!==void 0&&(this.rotation=e.rotation),e.linewidth!==void 0&&(this.linewidth=e.linewidth),e.dashSize!==void 0&&(this.dashSize=e.dashSize),e.gapSize!==void 0&&(this.gapSize=e.gapSize),e.scale!==void 0&&(this.scale=e.scale),e.polygonOffset!==void 0&&(this.polygonOffset=e.polygonOffset),e.polygonOffsetFactor!==void 0&&(this.polygonOffsetFactor=e.polygonOffsetFactor),e.polygonOffsetUnits!==void 0&&(this.polygonOffsetUnits=e.polygonOffsetUnits),e.dithering!==void 0&&(this.dithering=e.dithering),e.alphaToCoverage!==void 0&&(this.alphaToCoverage=e.alphaToCoverage),e.premultipliedAlpha!==void 0&&(this.premultipliedAlpha=e.premultipliedAlpha),e.forceSinglePass!==void 0&&(this.forceSinglePass=e.forceSinglePass),e.allowOverride!==void 0&&(this.allowOverride=e.allowOverride),e.visible!==void 0&&(this.visible=e.visible),e.toneMapped!==void 0&&(this.toneMapped=e.toneMapped),e.userData!==void 0&&(this.userData=e.userData),e.vertexColors!==void 0&&(typeof e.vertexColors=="number"?this.vertexColors=e.vertexColors>0:this.vertexColors=e.vertexColors),e.size!==void 0&&(this.size=e.size),e.sizeAttenuation!==void 0&&(this.sizeAttenuation=e.sizeAttenuation),e.map!==void 0&&(this.map=t[e.map]||null),e.matcap!==void 0&&(this.matcap=t[e.matcap]||null),e.alphaMap!==void 0&&(this.alphaMap=t[e.alphaMap]||null),e.bumpMap!==void 0&&(this.bumpMap=t[e.bumpMap]||null),e.bumpScale!==void 0&&(this.bumpScale=e.bumpScale),e.normalMap!==void 0&&(this.normalMap=t[e.normalMap]||null),e.normalMapType!==void 0&&(this.normalMapType=e.normalMapType),e.normalScale!==void 0){let i=e.normalScale;Array.isArray(i)===!1&&(i=[i,i]),this.normalScale=new Ye().fromArray(i)}return e.displacementMap!==void 0&&(this.displacementMap=t[e.displacementMap]||null),e.displacementScale!==void 0&&(this.displacementScale=e.displacementScale),e.displacementBias!==void 0&&(this.displacementBias=e.displacementBias),e.roughnessMap!==void 0&&(this.roughnessMap=t[e.roughnessMap]||null),e.metalnessMap!==void 0&&(this.metalnessMap=t[e.metalnessMap]||null),e.emissiveMap!==void 0&&(this.emissiveMap=t[e.emissiveMap]||null),e.emissiveIntensity!==void 0&&(this.emissiveIntensity=e.emissiveIntensity),e.specularMap!==void 0&&(this.specularMap=t[e.specularMap]||null),e.specularIntensityMap!==void 0&&(this.specularIntensityMap=t[e.specularIntensityMap]||null),e.specularColorMap!==void 0&&(this.specularColorMap=t[e.specularColorMap]||null),e.envMap!==void 0&&(this.envMap=t[e.envMap]||null),e.envMapRotation!==void 0&&this.envMapRotation.fromArray(e.envMapRotation),e.envMapIntensity!==void 0&&(this.envMapIntensity=e.envMapIntensity),e.reflectivity!==void 0&&(this.reflectivity=e.reflectivity),e.refractionRatio!==void 0&&(this.refractionRatio=e.refractionRatio),e.lightMap!==void 0&&(this.lightMap=t[e.lightMap]||null),e.lightMapIntensity!==void 0&&(this.lightMapIntensity=e.lightMapIntensity),e.aoMap!==void 0&&(this.aoMap=t[e.aoMap]||null),e.aoMapIntensity!==void 0&&(this.aoMapIntensity=e.aoMapIntensity),e.gradientMap!==void 0&&(this.gradientMap=t[e.gradientMap]||null),e.clearcoatMap!==void 0&&(this.clearcoatMap=t[e.clearcoatMap]||null),e.clearcoatRoughnessMap!==void 0&&(this.clearcoatRoughnessMap=t[e.clearcoatRoughnessMap]||null),e.clearcoatNormalMap!==void 0&&(this.clearcoatNormalMap=t[e.clearcoatNormalMap]||null),e.clearcoatNormalScale!==void 0&&(this.clearcoatNormalScale=new Ye().fromArray(e.clearcoatNormalScale)),e.iridescenceMap!==void 0&&(this.iridescenceMap=t[e.iridescenceMap]||null),e.iridescenceThicknessMap!==void 0&&(this.iridescenceThicknessMap=t[e.iridescenceThicknessMap]||null),e.transmissionMap!==void 0&&(this.transmissionMap=t[e.transmissionMap]||null),e.thicknessMap!==void 0&&(this.thicknessMap=t[e.thicknessMap]||null),e.anisotropyMap!==void 0&&(this.anisotropyMap=t[e.anisotropyMap]||null),e.sheenColorMap!==void 0&&(this.sheenColorMap=t[e.sheenColorMap]||null),e.sheenRoughnessMap!==void 0&&(this.sheenRoughnessMap=t[e.sheenRoughnessMap]||null),this}clone(){return new this.constructor().copy(this)}copy(e){this.name=e.name,this.blending=e.blending,this.side=e.side,this.vertexColors=e.vertexColors,this.opacity=e.opacity,this.transparent=e.transparent,this.blendSrc=e.blendSrc,this.blendDst=e.blendDst,this.blendEquation=e.blendEquation,this.blendSrcAlpha=e.blendSrcAlpha,this.blendDstAlpha=e.blendDstAlpha,this.blendEquationAlpha=e.blendEquationAlpha,this.blendColor.copy(e.blendColor),this.blendAlpha=e.blendAlpha,this.depthFunc=e.depthFunc,this.depthTest=e.depthTest,this.depthWrite=e.depthWrite,this.stencilWriteMask=e.stencilWriteMask,this.stencilFunc=e.stencilFunc,this.stencilRef=e.stencilRef,this.stencilFuncMask=e.stencilFuncMask,this.stencilFail=e.stencilFail,this.stencilZFail=e.stencilZFail,this.stencilZPass=e.stencilZPass,this.stencilWrite=e.stencilWrite;const t=e.clippingPlanes;let i=null;if(t!==null){const s=t.length;i=new Array(s);for(let r=0;r!==s;++r)i[r]=t[r].clone()}return this.clippingPlanes=i,this.clipIntersection=e.clipIntersection,this.clipShadows=e.clipShadows,this.shadowSide=e.shadowSide,this.colorWrite=e.colorWrite,this.precision=e.precision,this.polygonOffset=e.polygonOffset,this.polygonOffsetFactor=e.polygonOffsetFactor,this.polygonOffsetUnits=e.polygonOffsetUnits,this.dithering=e.dithering,this.alphaTest=e.alphaTest,this.alphaHash=e.alphaHash,this.alphaToCoverage=e.alphaToCoverage,this.premultipliedAlpha=e.premultipliedAlpha,this.forceSinglePass=e.forceSinglePass,this.allowOverride=e.allowOverride,this.visible=e.visible,this.toneMapped=e.toneMapped,this.userData=JSON.parse(JSON.stringify(e.userData)),this}dispose(){this.dispatchEvent({type:"dispose"})}set needsUpdate(e){e===!0&&this.version++}}class tm extends Pi{constructor(e){super(),this.isSpriteMaterial=!0,this.type="SpriteMaterial",this.color=new it(16777215),this.map=null,this.alphaMap=null,this.rotation=0,this.sizeAttenuation=!0,this.transparent=!0,this.fog=!0,this.setValues(e)}copy(e){return super.copy(e),this.color.copy(e.color),this.map=e.map,this.alphaMap=e.alphaMap,this.rotation=e.rotation,this.sizeAttenuation=e.sizeAttenuation,this.fog=e.fog,this}}let hs;const Js=new U,fs=new U,ps=new U,ms=new Ye,Qs=new Ye,ah=new vt,Lr=new U,js=new U,Dr=new U,dd=new Ye,To=new Ye,ud=new Ye;class Wy extends kt{constructor(e=new tm){if(super(),this.isSprite=!0,this.type="Sprite",hs===void 0){hs=new Vt;const t=new Float32Array([-.5,-.5,0,0,0,.5,-.5,0,1,0,.5,.5,0,1,1,-.5,.5,0,0,1]),i=new jp(t,5);hs.setIndex([0,1,2,0,2,3]),hs.setAttribute("position",new Na(i,3,0,!1)),hs.setAttribute("uv",new Na(i,2,3,!1))}this.geometry=hs,this.material=e,this.center=new Ye(.5,.5),this.count=1}raycast(e,t){e.camera===null&&st('Sprite: "Raycaster.camera" needs to be set in order to raycast against sprites.'),fs.setFromMatrixScale(this.matrixWorld),ah.copy(e.camera.matrixWorld),this.modelViewMatrix.multiplyMatrices(e.camera.matrixWorldInverse,this.matrixWorld),ps.setFromMatrixPosition(this.modelViewMatrix),e.camera.isPerspectiveCamera&&this.material.sizeAttenuation===!1&&fs.multiplyScalar(-ps.z);const i=this.material.rotation;let s,r;i!==0&&(r=Math.cos(i),s=Math.sin(i));const a=this.center;Ir(Lr.set(-.5,-.5,0),ps,a,fs,s,r),Ir(js.set(.5,-.5,0),ps,a,fs,s,r),Ir(Dr.set(.5,.5,0),ps,a,fs,s,r),dd.set(0,0),To.set(1,0),ud.set(1,1);let o=e.ray.intersectTriangle(Lr,js,Dr,!1,Js);if(o===null&&(Ir(js.set(-.5,.5,0),ps,a,fs,s,r),To.set(0,1),o=e.ray.intersectTriangle(Lr,Dr,js,!1,Js),o===null))return;const l=e.ray.origin.distanceTo(Js);l<e.near||l>e.far||t.push({distance:l,point:Js.clone(),uv:pn.getInterpolation(Js,Lr,js,Dr,dd,To,ud,new Ye),face:null,object:this})}copy(e,t){return super.copy(e,t),e.center!==void 0&&this.center.copy(e.center),this.material=e.material,this}}function Ir(n,e,t,i,s,r){ms.subVectors(n,t).addScalar(.5).multiply(i),s!==void 0?(Qs.x=r*ms.x-s*ms.y,Qs.y=s*ms.x+r*ms.y):Qs.copy(ms),n.copy(e),n.x+=Qs.x,n.y+=Qs.y,n.applyMatrix4(ah)}const Qn=new U,Ao=new U,Nr=new U,mi=new U,Co=new U,Ur=new U,Ro=new U;class Ka{constructor(e=new U,t=new U(0,0,-1)){this.origin=e,this.direction=t}set(e,t){return this.origin.copy(e),this.direction.copy(t),this}copy(e){return this.origin.copy(e.origin),this.direction.copy(e.direction),this}at(e,t){return t.copy(this.origin).addScaledVector(this.direction,e)}lookAt(e){return this.direction.copy(e).sub(this.origin).normalize(),this}recast(e){return this.origin.copy(this.at(e,Qn)),this}closestPointToPoint(e,t){t.subVectors(e,this.origin);const i=t.dot(this.direction);return i<0?t.copy(this.origin):t.copy(this.origin).addScaledVector(this.direction,i)}distanceToPoint(e){return Math.sqrt(this.distanceSqToPoint(e))}distanceSqToPoint(e){const t=Qn.subVectors(e,this.origin).dot(this.direction);return t<0?this.origin.distanceToSquared(e):(Qn.copy(this.origin).addScaledVector(this.direction,t),Qn.distanceToSquared(e))}distanceSqToSegment(e,t,i,s){Ao.copy(e).add(t).multiplyScalar(.5),Nr.copy(t).sub(e).normalize(),mi.copy(this.origin).sub(Ao);const r=e.distanceTo(t)*.5,a=-this.direction.dot(Nr),o=mi.dot(this.direction),l=-mi.dot(Nr),c=mi.lengthSq(),d=Math.abs(1-a*a);let f,u,g,p;if(d>0)if(f=a*l-o,u=a*o-l,p=r*d,f>=0)if(u>=-p)if(u<=p){const _=1/d;f*=_,u*=_,g=f*(f+a*u+2*o)+u*(a*f+u+2*l)+c}else u=r,f=Math.max(0,-(a*u+o)),g=-f*f+u*(u+2*l)+c;else u=-r,f=Math.max(0,-(a*u+o)),g=-f*f+u*(u+2*l)+c;else u<=-p?(f=Math.max(0,-(-a*r+o)),u=f>0?-r:Math.min(Math.max(-r,-l),r),g=-f*f+u*(u+2*l)+c):u<=p?(f=0,u=Math.min(Math.max(-r,-l),r),g=u*(u+2*l)+c):(f=Math.max(0,-(a*r+o)),u=f>0?r:Math.min(Math.max(-r,-l),r),g=-f*f+u*(u+2*l)+c);else u=a>0?-r:r,f=Math.max(0,-(a*u+o)),g=-f*f+u*(u+2*l)+c;return i&&i.copy(this.origin).addScaledVector(this.direction,f),s&&s.copy(Ao).addScaledVector(Nr,u),g}intersectSphere(e,t){Qn.subVectors(e.center,this.origin);const i=Qn.dot(this.direction),s=Qn.dot(Qn)-i*i,r=e.radius*e.radius;if(s>r)return null;const a=Math.sqrt(r-s),o=i-a,l=i+a;return l<0?null:o<0?this.at(l,t):this.at(o,t)}intersectsSphere(e){return e.radius<0?!1:this.distanceSqToPoint(e.center)<=e.radius*e.radius}distanceToPlane(e){const t=e.normal.dot(this.direction);if(t===0)return e.distanceToPoint(this.origin)===0?0:null;const i=-(this.origin.dot(e.normal)+e.constant)/t;return i>=0?i:null}intersectPlane(e,t){const i=this.distanceToPlane(e);return i===null?null:this.at(i,t)}intersectsPlane(e){const t=e.distanceToPoint(this.origin);return t===0||e.normal.dot(this.direction)*t<0}intersectBox(e,t){let i,s,r,a,o,l;const c=1/this.direction.x,d=1/this.direction.y,f=1/this.direction.z,u=this.origin;return c>=0?(i=(e.min.x-u.x)*c,s=(e.max.x-u.x)*c):(i=(e.max.x-u.x)*c,s=(e.min.x-u.x)*c),d>=0?(r=(e.min.y-u.y)*d,a=(e.max.y-u.y)*d):(r=(e.max.y-u.y)*d,a=(e.min.y-u.y)*d),i>a||r>s||((r>i||isNaN(i))&&(i=r),(a<s||isNaN(s))&&(s=a),f>=0?(o=(e.min.z-u.z)*f,l=(e.max.z-u.z)*f):(o=(e.max.z-u.z)*f,l=(e.min.z-u.z)*f),i>l||o>s)||((o>i||i!==i)&&(i=o),(l<s||s!==s)&&(s=l),s<0)?null:this.at(i>=0?i:s,t)}intersectsBox(e){return this.intersectBox(e,Qn)!==null}intersectTriangle(e,t,i,s,r){Co.subVectors(t,e),Ur.subVectors(i,e),Ro.crossVectors(Co,Ur);let a=this.direction.dot(Ro),o;if(a>0){if(s)return null;o=1}else if(a<0)o=-1,a=-a;else return null;mi.subVectors(this.origin,e);const l=o*this.direction.dot(Ur.crossVectors(mi,Ur));if(l<0)return null;const c=o*this.direction.dot(Co.cross(mi));if(c<0||l+c>a)return null;const d=-o*mi.dot(Ro);return d<0?null:this.at(d/a,r)}applyMatrix4(e){return this.origin.applyMatrix4(e),this.direction.transformDirection(e),this}equals(e){return e.origin.equals(this.origin)&&e.direction.equals(this.direction)}clone(){return new this.constructor().copy(this)}}class oh extends Pi{constructor(e){super(),this.isMeshBasicMaterial=!0,this.type="MeshBasicMaterial",this.color=new it(16777215),this.map=null,this.lightMap=null,this.lightMapIntensity=1,this.aoMap=null,this.aoMapIntensity=1,this.specularMap=null,this.alphaMap=null,this.envMap=null,this.envMapRotation=new Ci,this.combine=zu,this.reflectivity=1,this.refractionRatio=.98,this.wireframe=!1,this.wireframeLinewidth=1,this.wireframeLinecap="round",this.wireframeLinejoin="round",this.fog=!0,this.setValues(e)}copy(e){return super.copy(e),this.color.copy(e.color),this.map=e.map,this.lightMap=e.lightMap,this.lightMapIntensity=e.lightMapIntensity,this.aoMap=e.aoMap,this.aoMapIntensity=e.aoMapIntensity,this.specularMap=e.specularMap,this.alphaMap=e.alphaMap,this.envMap=e.envMap,this.envMapRotation.copy(e.envMapRotation),this.combine=e.combine,this.reflectivity=e.reflectivity,this.refractionRatio=e.refractionRatio,this.wireframe=e.wireframe,this.wireframeLinewidth=e.wireframeLinewidth,this.wireframeLinecap=e.wireframeLinecap,this.wireframeLinejoin=e.wireframeLinejoin,this.fog=e.fog,this}}const hd=new vt,Ni=new Ka,Fr=new Ji,fd=new U,kr=new U,Or=new U,Br=new U,Po=new U,zr=new U,pd=new U,Gr=new U;class In extends kt{constructor(e=new Vt,t=new oh){super(),this.isMesh=!0,this.type="Mesh",this.geometry=e,this.material=t,this.morphTargetDictionary=void 0,this.morphTargetInfluences=void 0,this.count=1,this.updateMorphTargets()}copy(e,t){return super.copy(e,t),e.morphTargetInfluences!==void 0&&(this.morphTargetInfluences=e.morphTargetInfluences.slice()),e.morphTargetDictionary!==void 0&&(this.morphTargetDictionary=Object.assign({},e.morphTargetDictionary)),this.material=Array.isArray(e.material)?e.material.slice():e.material,this.geometry=e.geometry,this}updateMorphTargets(){const t=this.geometry.morphAttributes,i=Object.keys(t);if(i.length>0){const s=t[i[0]];if(s!==void 0){this.morphTargetInfluences=[],this.morphTargetDictionary={};for(let r=0,a=s.length;r<a;r++){const o=s[r].name||String(r);this.morphTargetInfluences.push(0),this.morphTargetDictionary[o]=r}}}}getVertexPosition(e,t){const i=this.geometry,s=i.attributes.position,r=i.morphAttributes.position,a=i.morphTargetsRelative;t.fromBufferAttribute(s,e);const o=this.morphTargetInfluences;if(r&&o){zr.set(0,0,0);for(let l=0,c=r.length;l<c;l++){const d=o[l],f=r[l];d!==0&&(Po.fromBufferAttribute(f,e),a?zr.addScaledVector(Po,d):zr.addScaledVector(Po.sub(t),d))}t.add(zr)}return t}raycast(e,t){const i=this.geometry,s=this.material,r=this.matrixWorld;s!==void 0&&(i.boundingSphere===null&&i.computeBoundingSphere(),Fr.copy(i.boundingSphere),Fr.applyMatrix4(r),Ni.copy(e.ray).recast(e.near),!(Fr.containsPoint(Ni.origin)===!1&&(Ni.intersectSphere(Fr,fd)===null||Ni.origin.distanceToSquared(fd)>(e.far-e.near)**2))&&(hd.copy(r).invert(),Ni.copy(e.ray).applyMatrix4(hd),!(i.boundingBox!==null&&Ni.intersectsBox(i.boundingBox)===!1)&&this._computeIntersections(e,t,Ni)))}_computeIntersections(e,t,i){let s;const r=this.geometry,a=this.material,o=r.index,l=r.attributes.position,c=r.attributes.uv,d=r.attributes.uv1,f=r.attributes.normal,u=r.groups,g=r.drawRange;if(o!==null)if(Array.isArray(a))for(let p=0,_=u.length;p<_;p++){const m=u[p],h=a[m.materialIndex],S=Math.max(m.start,g.start),M=Math.min(o.count,Math.min(m.start+m.count,g.start+g.count));for(let b=S,E=M;b<E;b+=3){const y=o.getX(b),C=o.getX(b+1),x=o.getX(b+2);s=$r(this,h,e,i,c,d,f,y,C,x),s&&(s.faceIndex=Math.floor(b/3),s.face.materialIndex=m.materialIndex,t.push(s))}}else{const p=Math.max(0,g.start),_=Math.min(o.count,g.start+g.count);for(let m=p,h=_;m<h;m+=3){const S=o.getX(m),M=o.getX(m+1),b=o.getX(m+2);s=$r(this,a,e,i,c,d,f,S,M,b),s&&(s.faceIndex=Math.floor(m/3),t.push(s))}}else if(l!==void 0)if(Array.isArray(a))for(let p=0,_=u.length;p<_;p++){const m=u[p],h=a[m.materialIndex],S=Math.max(m.start,g.start),M=Math.min(l.count,Math.min(m.start+m.count,g.start+g.count));for(let b=S,E=M;b<E;b+=3){const y=b,C=b+1,x=b+2;s=$r(this,h,e,i,c,d,f,y,C,x),s&&(s.faceIndex=Math.floor(b/3),s.face.materialIndex=m.materialIndex,t.push(s))}}else{const p=Math.max(0,g.start),_=Math.min(l.count,g.start+g.count);for(let m=p,h=_;m<h;m+=3){const S=m,M=m+1,b=m+2;s=$r(this,a,e,i,c,d,f,S,M,b),s&&(s.faceIndex=Math.floor(m/3),t.push(s))}}}}function nm(n,e,t,i,s,r,a,o){let l;if(e.side===ln?l=i.intersectTriangle(a,r,s,!0,o):l=i.intersectTriangle(s,r,a,e.side===Ai,o),l===null)return null;Gr.copy(o),Gr.applyMatrix4(n.matrixWorld);const c=t.ray.origin.distanceTo(Gr);return c<t.near||c>t.far?null:{distance:c,point:Gr.clone(),object:n}}function $r(n,e,t,i,s,r,a,o,l,c){n.getVertexPosition(o,kr),n.getVertexPosition(l,Or),n.getVertexPosition(c,Br);const d=nm(n,e,t,i,kr,Or,Br,pd);if(d){const f=new U;pn.getBarycoord(pd,kr,Or,Br,f),s&&(d.uv=pn.getInterpolatedAttribute(s,o,l,c,f,new Ye)),r&&(d.uv1=pn.getInterpolatedAttribute(r,o,l,c,f,new Ye)),a&&(d.normal=pn.getInterpolatedAttribute(a,o,l,c,f,new U),d.normal.dot(i.direction)>0&&d.normal.multiplyScalar(-1));const u={a:o,b:l,c,normal:new U,materialIndex:0};pn.getNormal(kr,Or,Br,u.normal),d.face=u,d.barycoord=f}return d}class lh extends Jt{constructor(e=null,t=1,i=1,s,r,a,o,l,c=Wt,d=Wt,f,u){super(null,a,o,l,c,d,s,r,f,u),this.isDataTexture=!0,this.image={data:e,width:t,height:i},this.generateMipmaps=!1,this.flipY=!1,this.unpackAlignment=1}}class md extends Sn{constructor(e,t,i,s=1){super(e,t,i),this.isInstancedBufferAttribute=!0,this.meshPerAttribute=s}copy(e){return super.copy(e),this.meshPerAttribute=e.meshPerAttribute,this}toJSON(){const e=super.toJSON();return e.meshPerAttribute=this.meshPerAttribute,e.isInstancedBufferAttribute=!0,e}}const gs=new vt,gd=new vt,Vr=[],_d=new Zi,im=new vt,er=new In,tr=new Ji;class Xy extends In{constructor(e,t,i){super(e,t),this.isInstancedMesh=!0,this.instanceMatrix=new md(new Float32Array(i*16),16),this.instanceColor=null,this.morphTexture=null,this.count=i,this.boundingBox=null,this.boundingSphere=null;for(let s=0;s<i;s++)this.setMatrixAt(s,im)}computeBoundingBox(){const e=this.geometry,t=this.count;this.boundingBox===null&&(this.boundingBox=new Zi),e.boundingBox===null&&e.computeBoundingBox(),this.boundingBox.makeEmpty();for(let i=0;i<t;i++)this.getMatrixAt(i,gs),_d.copy(e.boundingBox).applyMatrix4(gs),this.boundingBox.union(_d)}computeBoundingSphere(){const e=this.geometry,t=this.count;this.boundingSphere===null&&(this.boundingSphere=new Ji),e.boundingSphere===null&&e.computeBoundingSphere(),this.boundingSphere.makeEmpty();for(let i=0;i<t;i++)this.getMatrixAt(i,gs),tr.copy(e.boundingSphere).applyMatrix4(gs),this.boundingSphere.union(tr)}copy(e,t){return super.copy(e,t),this.instanceMatrix.copy(e.instanceMatrix),e.morphTexture!==null&&(this.morphTexture=e.morphTexture.clone()),e.instanceColor!==null&&(this.instanceColor=e.instanceColor.clone()),this.count=e.count,e.boundingBox!==null&&(this.boundingBox=e.boundingBox.clone()),e.boundingSphere!==null&&(this.boundingSphere=e.boundingSphere.clone()),this}getColorAt(e,t){return this.instanceColor===null?t.setRGB(1,1,1):t.fromArray(this.instanceColor.array,e*3)}getMatrixAt(e,t){return t.fromArray(this.instanceMatrix.array,e*16)}getMorphAt(e,t){const i=t.morphTargetInfluences,s=this.morphTexture.source.data.data,r=i.length+1,a=e*r+1;for(let o=0;o<i.length;o++)i[o]=s[a+o]}raycast(e,t){const i=this.matrixWorld,s=this.count;if(er.geometry=this.geometry,er.material=this.material,er.material!==void 0&&(this.boundingSphere===null&&this.computeBoundingSphere(),tr.copy(this.boundingSphere),tr.applyMatrix4(i),e.ray.intersectsSphere(tr)!==!1))for(let r=0;r<s;r++){this.getMatrixAt(r,gs),gd.multiplyMatrices(i,gs),er.matrixWorld=gd,er.raycast(e,Vr);for(let a=0,o=Vr.length;a<o;a++){const l=Vr[a];l.instanceId=r,l.object=this,t.push(l)}Vr.length=0}}setColorAt(e,t){return this.instanceColor===null&&(this.instanceColor=new md(new Float32Array(this.instanceMatrix.count*3).fill(1),3)),t.toArray(this.instanceColor.array,e*3),this}setMatrixAt(e,t){return t.toArray(this.instanceMatrix.array,e*16),this}setMorphAt(e,t){const i=t.morphTargetInfluences,s=i.length+1;this.morphTexture===null&&(this.morphTexture=new lh(new Float32Array(s*this.count),s,this.count,oc,Ln));const r=this.morphTexture.source.data.data;let a=0;for(let c=0;c<i.length;c++)a+=i[c];const o=this.geometry.morphTargetsRelative?1:1-a,l=s*e;return r[l]=o,r.set(i,l+1),this}updateMorphTargets(){}dispose(){this.dispatchEvent({type:"dispose"}),this.morphTexture!==null&&(this.morphTexture.dispose(),this.morphTexture=null)}}const Lo=new U,sm=new U,rm=new Xe;class Oi{constructor(e=new U(1,0,0),t=0){this.isPlane=!0,this.normal=e,this.constant=t}set(e,t){return this.normal.copy(e),this.constant=t,this}setComponents(e,t,i,s){return this.normal.set(e,t,i),this.constant=s,this}setFromNormalAndCoplanarPoint(e,t){return this.normal.copy(e),this.constant=-t.dot(this.normal),this}setFromCoplanarPoints(e,t,i){const s=Lo.subVectors(i,t).cross(sm.subVectors(e,t)).normalize();return this.setFromNormalAndCoplanarPoint(s,e),this}copy(e){return this.normal.copy(e.normal),this.constant=e.constant,this}normalize(){const e=1/this.normal.length();return this.normal.multiplyScalar(e),this.constant*=e,this}negate(){return this.constant*=-1,this.normal.negate(),this}distanceToPoint(e){return this.normal.dot(e)+this.constant}distanceToSphere(e){return this.distanceToPoint(e.center)-e.radius}projectPoint(e,t){return t.copy(e).addScaledVector(this.normal,-this.distanceToPoint(e))}intersectLine(e,t,i=!0){const s=e.delta(Lo),r=this.normal.dot(s);if(r===0)return this.distanceToPoint(e.start)===0?t.copy(e.start):null;const a=-(e.start.dot(this.normal)+this.constant)/r;return i===!0&&(a<0||a>1)?null:t.copy(e.start).addScaledVector(s,a)}intersectsLine(e){const t=this.distanceToPoint(e.start),i=this.distanceToPoint(e.end);return t<0&&i>0||i<0&&t>0}intersectsBox(e){return e.intersectsPlane(this)}intersectsSphere(e){return e.intersectsPlane(this)}coplanarPoint(e){return e.copy(this.normal).multiplyScalar(-this.constant)}applyMatrix4(e,t){const i=t||rm.getNormalMatrix(e),s=this.coplanarPoint(Lo).applyMatrix4(e),r=this.normal.applyMatrix3(i).normalize();return this.constant=-s.dot(r),this}translate(e){return this.constant-=e.dot(this.normal),this}equals(e){return e.normal.equals(this.normal)&&e.constant===this.constant}clone(){return new this.constructor().copy(this)}}const Ui=new Ji,am=new Ye(.5,.5),Hr=new U;class gc{constructor(e=new Oi,t=new Oi,i=new Oi,s=new Oi,r=new Oi,a=new Oi){this.planes=[e,t,i,s,r,a]}set(e,t,i,s,r,a){const o=this.planes;return o[0].copy(e),o[1].copy(t),o[2].copy(i),o[3].copy(s),o[4].copy(r),o[5].copy(a),this}copy(e){const t=this.planes;for(let i=0;i<6;i++)t[i].copy(e.planes[i]);return this}setFromProjectionMatrix(e,t=Vn,i=!1){const s=this.planes,r=e.elements,a=r[0],o=r[1],l=r[2],c=r[3],d=r[4],f=r[5],u=r[6],g=r[7],p=r[8],_=r[9],m=r[10],h=r[11],S=r[12],M=r[13],b=r[14],E=r[15];if(s[0].setComponents(c-a,g-d,h-p,E-S).normalize(),s[1].setComponents(c+a,g+d,h+p,E+S).normalize(),s[2].setComponents(c+o,g+f,h+_,E+M).normalize(),s[3].setComponents(c-o,g-f,h-_,E-M).normalize(),i)s[4].setComponents(l,u,m,b).normalize(),s[5].setComponents(c-l,g-u,h-m,E-b).normalize();else if(s[4].setComponents(c-l,g-u,h-m,E-b).normalize(),t===Vn)s[5].setComponents(c+l,g+u,h+m,E+b).normalize();else if(t===hr)s[5].setComponents(l,u,m,b).normalize();else throw new Error("THREE.Frustum.setFromProjectionMatrix(): Invalid coordinate system: "+t);return this}intersectsObject(e){if(e.boundingSphere!==void 0)e.boundingSphere===null&&e.computeBoundingSphere(),Ui.copy(e.boundingSphere).applyMatrix4(e.matrixWorld);else{const t=e.geometry;t.boundingSphere===null&&t.computeBoundingSphere(),Ui.copy(t.boundingSphere).applyMatrix4(e.matrixWorld)}return this.intersectsSphere(Ui)}intersectsSprite(e){Ui.center.set(0,0,0);const t=am.distanceTo(e.center);return Ui.radius=.7071067811865476+t,Ui.applyMatrix4(e.matrixWorld),this.intersectsSphere(Ui)}intersectsSphere(e){const t=this.planes,i=e.center,s=-e.radius;for(let r=0;r<6;r++)if(t[r].distanceToPoint(i)<s)return!1;return!0}intersectsBox(e){const t=this.planes;for(let i=0;i<6;i++){const s=t[i];if(Hr.x=s.normal.x>0?e.max.x:e.min.x,Hr.y=s.normal.y>0?e.max.y:e.min.y,Hr.z=s.normal.z>0?e.max.z:e.min.z,s.distanceToPoint(Hr)<0)return!1}return!0}containsPoint(e){const t=this.planes;for(let i=0;i<6;i++)if(t[i].distanceToPoint(e)<0)return!1;return!0}clone(){return new this.constructor().copy(this)}}class ch extends Pi{constructor(e){super(),this.isLineBasicMaterial=!0,this.type="LineBasicMaterial",this.color=new it(16777215),this.map=null,this.linewidth=1,this.linecap="round",this.linejoin="round",this.fog=!0,this.setValues(e)}copy(e){return super.copy(e),this.color.copy(e.color),this.map=e.map,this.linewidth=e.linewidth,this.linecap=e.linecap,this.linejoin=e.linejoin,this.fog=e.fog,this}}const Ua=new U,Fa=new U,vd=new vt,nr=new Ka,Wr=new Ji,Do=new U,xd=new U;class om extends kt{constructor(e=new Vt,t=new ch){super(),this.isLine=!0,this.type="Line",this.geometry=e,this.material=t,this.morphTargetDictionary=void 0,this.morphTargetInfluences=void 0,this.updateMorphTargets()}copy(e,t){return super.copy(e,t),this.material=Array.isArray(e.material)?e.material.slice():e.material,this.geometry=e.geometry,this}computeLineDistances(){const e=this.geometry;if(e.index===null){const t=e.attributes.position,i=[0];for(let s=1,r=t.count;s<r;s++)Ua.fromBufferAttribute(t,s-1),Fa.fromBufferAttribute(t,s),i[s]=i[s-1],i[s]+=Ua.distanceTo(Fa);e.setAttribute("lineDistance",new Ct(i,1))}else Ve("Line.computeLineDistances(): Computation only possible with non-indexed BufferGeometry.");return this}raycast(e,t){const i=this.geometry,s=this.matrixWorld,r=e.params.Line.threshold,a=i.drawRange;if(i.boundingSphere===null&&i.computeBoundingSphere(),Wr.copy(i.boundingSphere),Wr.applyMatrix4(s),Wr.radius+=r,e.ray.intersectsSphere(Wr)===!1)return;vd.copy(s).invert(),nr.copy(e.ray).applyMatrix4(vd);const o=r/((this.scale.x+this.scale.y+this.scale.z)/3),l=o*o,c=this.isLineSegments?2:1,d=i.index,u=i.attributes.position;if(d!==null){const g=Math.max(0,a.start),p=Math.min(d.count,a.start+a.count);for(let _=g,m=p-1;_<m;_+=c){const h=d.getX(_),S=d.getX(_+1),M=Xr(this,e,nr,l,h,S,_);M&&t.push(M)}if(this.isLineLoop){const _=d.getX(p-1),m=d.getX(g),h=Xr(this,e,nr,l,_,m,p-1);h&&t.push(h)}}else{const g=Math.max(0,a.start),p=Math.min(u.count,a.start+a.count);for(let _=g,m=p-1;_<m;_+=c){const h=Xr(this,e,nr,l,_,_+1,_);h&&t.push(h)}if(this.isLineLoop){const _=Xr(this,e,nr,l,p-1,g,p-1);_&&t.push(_)}}}updateMorphTargets(){const t=this.geometry.morphAttributes,i=Object.keys(t);if(i.length>0){const s=t[i[0]];if(s!==void 0){this.morphTargetInfluences=[],this.morphTargetDictionary={};for(let r=0,a=s.length;r<a;r++){const o=s[r].name||String(r);this.morphTargetInfluences.push(0),this.morphTargetDictionary[o]=r}}}}}function Xr(n,e,t,i,s,r,a){const o=n.geometry.attributes.position;if(Ua.fromBufferAttribute(o,s),Fa.fromBufferAttribute(o,r),t.distanceSqToSegment(Ua,Fa,Do,xd)>i)return;Do.applyMatrix4(n.matrixWorld);const c=e.ray.origin.distanceTo(Do);if(!(c<e.near||c>e.far))return{distance:c,point:xd.clone().applyMatrix4(n.matrixWorld),index:a,face:null,faceIndex:null,barycoord:null,object:n}}const bd=new U,yd=new U;class lm extends om{constructor(e,t){super(e,t),this.isLineSegments=!0,this.type="LineSegments"}computeLineDistances(){const e=this.geometry;if(e.index===null){const t=e.attributes.position,i=[];for(let s=0,r=t.count;s<r;s+=2)bd.fromBufferAttribute(t,s),yd.fromBufferAttribute(t,s+1),i[s]=s===0?0:i[s-1],i[s+1]=i[s]+bd.distanceTo(yd);e.setAttribute("lineDistance",new Ct(i,1))}else Ve("LineSegments.computeLineDistances(): Computation only possible with non-indexed BufferGeometry.");return this}}class cm extends Pi{constructor(e){super(),this.isPointsMaterial=!0,this.type="PointsMaterial",this.color=new it(16777215),this.map=null,this.alphaMap=null,this.size=1,this.sizeAttenuation=!0,this.fog=!0,this.setValues(e)}copy(e){return super.copy(e),this.color.copy(e.color),this.map=e.map,this.alphaMap=e.alphaMap,this.size=e.size,this.sizeAttenuation=e.sizeAttenuation,this.fog=e.fog,this}}const Md=new vt,Gl=new Ka,qr=new Ji,Yr=new U;class qy extends kt{constructor(e=new Vt,t=new cm){super(),this.isPoints=!0,this.type="Points",this.geometry=e,this.material=t,this.morphTargetDictionary=void 0,this.morphTargetInfluences=void 0,this.updateMorphTargets()}copy(e,t){return super.copy(e,t),this.material=Array.isArray(e.material)?e.material.slice():e.material,this.geometry=e.geometry,this}raycast(e,t){const i=this.geometry,s=this.matrixWorld,r=e.params.Points.threshold,a=i.drawRange;if(i.boundingSphere===null&&i.computeBoundingSphere(),qr.copy(i.boundingSphere),qr.applyMatrix4(s),qr.radius+=r,e.ray.intersectsSphere(qr)===!1)return;Md.copy(s).invert(),Gl.copy(e.ray).applyMatrix4(Md);const o=r/((this.scale.x+this.scale.y+this.scale.z)/3),l=o*o,c=i.index,f=i.attributes.position;if(c!==null){const u=Math.max(0,a.start),g=Math.min(c.count,a.start+a.count);for(let p=u,_=g;p<_;p++){const m=c.getX(p);Yr.fromBufferAttribute(f,m),Sd(Yr,m,l,s,e,t,this)}}else{const u=Math.max(0,a.start),g=Math.min(f.count,a.start+a.count);for(let p=u,_=g;p<_;p++)Yr.fromBufferAttribute(f,p),Sd(Yr,p,l,s,e,t,this)}}updateMorphTargets(){const t=this.geometry.morphAttributes,i=Object.keys(t);if(i.length>0){const s=t[i[0]];if(s!==void 0){this.morphTargetInfluences=[],this.morphTargetDictionary={};for(let r=0,a=s.length;r<a;r++){const o=s[r].name||String(r);this.morphTargetInfluences.push(0),this.morphTargetDictionary[o]=r}}}}}function Sd(n,e,t,i,s,r,a){const o=Gl.distanceSqToPoint(n);if(o<t){const l=new U;Gl.closestPointToPoint(n,l),l.applyMatrix4(i);const c=s.ray.origin.distanceTo(l);if(c<s.near||c>s.far)return;r.push({distance:c,distanceToRay:Math.sqrt(o),point:l,index:e,face:null,faceIndex:null,barycoord:null,object:a})}}class dh extends Jt{constructor(e=[],t=qi,i,s,r,a,o,l,c,d){super(e,t,i,s,r,a,o,l,c,d),this.isCubeTexture=!0,this.flipY=!1}get images(){return this.image}set images(e){this.image=e}}class Yy extends Jt{constructor(e,t,i,s,r,a,o,l,c){super(e,t,i,s,r,a,o,l,c),this.isCanvasTexture=!0,this.needsUpdate=!0}}class zs extends Jt{constructor(e,t,i=Xn,s,r,a,o=Wt,l=Wt,c,d=oi,f=1){if(d!==oi&&d!==Wi)throw new Error("THREE.DepthTexture: format must be either THREE.DepthFormat or THREE.DepthStencilFormat");const u={width:e,height:t,depth:f};super(u,s,r,a,o,l,d,i,c),this.isDepthTexture=!0,this.flipY=!1,this.generateMipmaps=!1,this.compareFunction=null}copy(e){return super.copy(e),this.source=new pc(Object.assign({},e.image)),this.compareFunction=e.compareFunction,this}toJSON(e){const t=super.toJSON(e);return this.compareFunction!==null&&(t.compareFunction=this.compareFunction),t}}class dm extends zs{constructor(e,t=Xn,i=qi,s,r,a=Wt,o=Wt,l,c=oi){const d={width:e,height:e,depth:1},f=[d,d,d,d,d,d];super(e,e,t,i,s,r,a,o,l,c),this.image=f,this.isCubeDepthTexture=!0,this.isCubeTexture=!0}get images(){return this.image}set images(e){this.image=e}}class uh extends Jt{constructor(e=null){super(),this.sourceTexture=e,this.isExternalTexture=!0}copy(e){return super.copy(e),this.sourceTexture=e.sourceTexture,this}}class _r extends Vt{constructor(e=1,t=1,i=1,s=1,r=1,a=1){super(),this.type="BoxGeometry",this.parameters={width:e,height:t,depth:i,widthSegments:s,heightSegments:r,depthSegments:a};const o=this;s=Math.floor(s),r=Math.floor(r),a=Math.floor(a);const l=[],c=[],d=[],f=[];let u=0,g=0;p("z","y","x",-1,-1,i,t,e,a,r,0),p("z","y","x",1,-1,i,t,-e,a,r,1),p("x","z","y",1,1,e,i,t,s,a,2),p("x","z","y",1,-1,e,i,-t,s,a,3),p("x","y","z",1,-1,e,t,i,s,r,4),p("x","y","z",-1,-1,e,t,-i,s,r,5),this.setIndex(l),this.setAttribute("position",new Ct(c,3)),this.setAttribute("normal",new Ct(d,3)),this.setAttribute("uv",new Ct(f,2));function p(_,m,h,S,M,b,E,y,C,x,T){const R=b/C,P=E/x,L=b/2,B=E/2,q=y/2,O=C+1,Y=x+1;let K=0,ne=0;const re=new U;for(let xe=0;xe<Y;xe++){const Se=xe*P-B;for(let Ce=0;Ce<O;Ce++){const H=Ce*R-L;re[_]=H*S,re[m]=Se*M,re[h]=q,c.push(re.x,re.y,re.z),re[_]=0,re[m]=0,re[h]=y>0?1:-1,d.push(re.x,re.y,re.z),f.push(Ce/C),f.push(1-xe/x),K+=1}}for(let xe=0;xe<x;xe++)for(let Se=0;Se<C;Se++){const Ce=u+Se+O*xe,H=u+Se+O*(xe+1),ie=u+(Se+1)+O*(xe+1),te=u+(Se+1)+O*xe;l.push(Ce,H,te),l.push(H,ie,te),ne+=6}o.addGroup(g,ne,T),g+=ne,u+=K}}copy(e){return super.copy(e),this.parameters=Object.assign({},e.parameters),this}static fromJSON(e){return new _r(e.width,e.height,e.depth,e.widthSegments,e.heightSegments,e.depthSegments)}}class hh extends Vt{constructor(e=1,t=1,i=1,s=32,r=1,a=!1,o=0,l=Math.PI*2){super(),this.type="CylinderGeometry",this.parameters={radiusTop:e,radiusBottom:t,height:i,radialSegments:s,heightSegments:r,openEnded:a,thetaStart:o,thetaLength:l};const c=this;s=Math.floor(s),r=Math.floor(r);const d=[],f=[],u=[],g=[];let p=0;const _=[],m=i/2;let h=0;S(),a===!1&&(e>0&&M(!0),t>0&&M(!1)),this.setIndex(d),this.setAttribute("position",new Ct(f,3)),this.setAttribute("normal",new Ct(u,3)),this.setAttribute("uv",new Ct(g,2));function S(){const b=new U,E=new U;let y=0;const C=(t-e)/i;for(let x=0;x<=r;x++){const T=[],R=x/r,P=R*(t-e)+e;for(let L=0;L<=s;L++){const B=L/s,q=B*l+o,O=Math.sin(q),Y=Math.cos(q);E.x=P*O,E.y=-R*i+m,E.z=P*Y,f.push(E.x,E.y,E.z),b.set(O,C,Y).normalize(),u.push(b.x,b.y,b.z),g.push(B,1-R),T.push(p++)}_.push(T)}for(let x=0;x<s;x++)for(let T=0;T<r;T++){const R=_[T][x],P=_[T+1][x],L=_[T+1][x+1],B=_[T][x+1];(e>0||T!==0)&&(d.push(R,P,B),y+=3),(t>0||T!==r-1)&&(d.push(P,L,B),y+=3)}c.addGroup(h,y,0),h+=y}function M(b){const E=p,y=new Ye,C=new U;let x=0;const T=b===!0?e:t,R=b===!0?1:-1;for(let L=1;L<=s;L++)f.push(0,m*R,0),u.push(0,R,0),g.push(.5,.5),p++;const P=p;for(let L=0;L<=s;L++){const q=L/s*l+o,O=Math.cos(q),Y=Math.sin(q);C.x=T*Y,C.y=m*R,C.z=T*O,f.push(C.x,C.y,C.z),u.push(0,R,0),y.x=O*.5+.5,y.y=Y*.5*R+.5,g.push(y.x,y.y),p++}for(let L=0;L<s;L++){const B=E+L,q=P+L;b===!0?d.push(q,q+1,B):d.push(q+1,q,B),x+=3}c.addGroup(h,x,b===!0?1:2),h+=x}}copy(e){return super.copy(e),this.parameters=Object.assign({},e.parameters),this}static fromJSON(e){return new hh(e.radiusTop,e.radiusBottom,e.height,e.radialSegments,e.heightSegments,e.openEnded,e.thetaStart,e.thetaLength)}}const Kr=new U,Zr=new U,Io=new U,Jr=new pn;class Ky extends Vt{constructor(e=null,t=1){if(super(),this.type="EdgesGeometry",this.parameters={geometry:e,thresholdAngle:t},e!==null){const s=Math.pow(10,4),r=Math.cos(Rs*t),a=e.getIndex(),o=e.getAttribute("position"),l=a?a.count:o.count,c=[0,0,0],d=["a","b","c"],f=new Array(3),u={},g=[];for(let p=0;p<l;p+=3){a?(c[0]=a.getX(p),c[1]=a.getX(p+1),c[2]=a.getX(p+2)):(c[0]=p,c[1]=p+1,c[2]=p+2);const{a:_,b:m,c:h}=Jr;if(_.fromBufferAttribute(o,c[0]),m.fromBufferAttribute(o,c[1]),h.fromBufferAttribute(o,c[2]),Jr.getNormal(Io),f[0]=`${Math.round(_.x*s)},${Math.round(_.y*s)},${Math.round(_.z*s)}`,f[1]=`${Math.round(m.x*s)},${Math.round(m.y*s)},${Math.round(m.z*s)}`,f[2]=`${Math.round(h.x*s)},${Math.round(h.y*s)},${Math.round(h.z*s)}`,!(f[0]===f[1]||f[1]===f[2]||f[2]===f[0]))for(let S=0;S<3;S++){const M=(S+1)%3,b=f[S],E=f[M],y=Jr[d[S]],C=Jr[d[M]],x=`${b}_${E}`,T=`${E}_${b}`;T in u&&u[T]?(Io.dot(u[T].normal)<=r&&(g.push(y.x,y.y,y.z),g.push(C.x,C.y,C.z)),u[T]=null):x in u||(u[x]={index0:c[S],index1:c[M],normal:Io.clone()})}}for(const p in u)if(u[p]){const{index0:_,index1:m}=u[p];Kr.fromBufferAttribute(o,_),Zr.fromBufferAttribute(o,m),g.push(Kr.x,Kr.y,Kr.z),g.push(Zr.x,Zr.y,Zr.z)}this.setAttribute("position",new Ct(g,3))}}copy(e){return super.copy(e),this.parameters=Object.assign({},e.parameters),this}}class Za extends Vt{constructor(e=1,t=1,i=1,s=1){super(),this.type="PlaneGeometry",this.parameters={width:e,height:t,widthSegments:i,heightSegments:s};const r=e/2,a=t/2,o=Math.floor(i),l=Math.floor(s),c=o+1,d=l+1,f=e/o,u=t/l,g=[],p=[],_=[],m=[];for(let h=0;h<d;h++){const S=h*u-a;for(let M=0;M<c;M++){const b=M*f-r;p.push(b,-S,0),_.push(0,0,1),m.push(M/o),m.push(1-h/l)}}for(let h=0;h<l;h++)for(let S=0;S<o;S++){const M=S+c*h,b=S+c*(h+1),E=S+1+c*(h+1),y=S+1+c*h;g.push(M,b,y),g.push(b,E,y)}this.setIndex(g),this.setAttribute("position",new Ct(p,3)),this.setAttribute("normal",new Ct(_,3)),this.setAttribute("uv",new Ct(m,2))}copy(e){return super.copy(e),this.parameters=Object.assign({},e.parameters),this}static fromJSON(e){return new Za(e.width,e.height,e.widthSegments,e.heightSegments)}}class fh extends Vt{constructor(e=.5,t=1,i=32,s=1,r=0,a=Math.PI*2){super(),this.type="RingGeometry",this.parameters={innerRadius:e,outerRadius:t,thetaSegments:i,phiSegments:s,thetaStart:r,thetaLength:a},i=Math.max(3,i),s=Math.max(1,s);const o=[],l=[],c=[],d=[];let f=e;const u=(t-e)/s,g=new U,p=new Ye;for(let _=0;_<=s;_++){for(let m=0;m<=i;m++){const h=r+m/i*a;g.x=f*Math.cos(h),g.y=f*Math.sin(h),l.push(g.x,g.y,g.z),c.push(0,0,1),p.x=(g.x/t+1)/2,p.y=(g.y/t+1)/2,d.push(p.x,p.y)}f+=u}for(let _=0;_<s;_++){const m=_*(i+1);for(let h=0;h<i;h++){const S=h+m,M=S,b=S+i+1,E=S+i+2,y=S+1;o.push(M,b,y),o.push(b,E,y)}}this.setIndex(o),this.setAttribute("position",new Ct(l,3)),this.setAttribute("normal",new Ct(c,3)),this.setAttribute("uv",new Ct(d,2))}copy(e){return super.copy(e),this.parameters=Object.assign({},e.parameters),this}static fromJSON(e){return new fh(e.innerRadius,e.outerRadius,e.thetaSegments,e.phiSegments,e.thetaStart,e.thetaLength)}}class ph extends Vt{constructor(e=1,t=32,i=16,s=0,r=Math.PI*2,a=0,o=Math.PI){super(),this.type="SphereGeometry",this.parameters={radius:e,widthSegments:t,heightSegments:i,phiStart:s,phiLength:r,thetaStart:a,thetaLength:o},t=Math.max(3,Math.floor(t)),i=Math.max(2,Math.floor(i));const l=Math.min(a+o,Math.PI);let c=0;const d=[],f=new U,u=new U,g=[],p=[],_=[],m=[];for(let h=0;h<=i;h++){const S=[],M=h/i,b=a+M*o,E=e*Math.cos(b),y=Math.sqrt(e*e-E*E);let C=0;h===0&&a===0?C=.5/t:h===i&&l===Math.PI&&(C=-.5/t);for(let x=0;x<=t;x++){const T=x/t,R=s+T*r;f.x=-y*Math.cos(R),f.y=E,f.z=y*Math.sin(R),p.push(f.x,f.y,f.z),u.copy(f).normalize(),_.push(u.x,u.y,u.z),m.push(T+C,1-M),S.push(c++)}d.push(S)}for(let h=0;h<i;h++)for(let S=0;S<t;S++){const M=d[h][S+1],b=d[h][S],E=d[h+1][S],y=d[h+1][S+1];(h!==0||a>0)&&g.push(M,b,y),(h!==i-1||l<Math.PI)&&g.push(b,E,y)}this.setIndex(g),this.setAttribute("position",new Ct(p,3)),this.setAttribute("normal",new Ct(_,3)),this.setAttribute("uv",new Ct(m,2))}copy(e){return super.copy(e),this.parameters=Object.assign({},e.parameters),this}static fromJSON(e){return new ph(e.radius,e.widthSegments,e.heightSegments,e.phiStart,e.phiLength,e.thetaStart,e.thetaLength)}}class mh extends Vt{constructor(e=1,t=.4,i=12,s=48,r=Math.PI*2,a=0,o=Math.PI*2){super(),this.type="TorusGeometry",this.parameters={radius:e,tube:t,radialSegments:i,tubularSegments:s,arc:r,thetaStart:a,thetaLength:o},i=Math.floor(i),s=Math.floor(s);const l=[],c=[],d=[],f=[],u=new U,g=new U,p=new U;for(let _=0;_<=i;_++){const m=a+_/i*o;for(let h=0;h<=s;h++){const S=h/s*r;g.x=(e+t*Math.cos(m))*Math.cos(S),g.y=(e+t*Math.cos(m))*Math.sin(S),g.z=t*Math.sin(m),c.push(g.x,g.y,g.z),u.x=e*Math.cos(S),u.y=e*Math.sin(S),p.subVectors(g,u).normalize(),d.push(p.x,p.y,p.z),f.push(h/s),f.push(_/i)}}for(let _=1;_<=i;_++)for(let m=1;m<=s;m++){const h=(s+1)*_+m-1,S=(s+1)*(_-1)+m-1,M=(s+1)*(_-1)+m,b=(s+1)*_+m;l.push(h,S,b),l.push(S,M,b)}this.setIndex(l),this.setAttribute("position",new Ct(c,3)),this.setAttribute("normal",new Ct(d,3)),this.setAttribute("uv",new Ct(f,2))}copy(e){return super.copy(e),this.parameters=Object.assign({},e.parameters),this}static fromJSON(e){return new mh(e.radius,e.tube,e.radialSegments,e.tubularSegments,e.arc)}}function Gs(n){const e={};for(const t in n){e[t]={};for(const i in n[t]){const s=n[t][i];if(wd(s))s.isRenderTargetTexture?(Ve("UniformsUtils: Textures of render targets cannot be cloned via cloneUniforms() or mergeUniforms()."),e[t][i]=null):e[t][i]=s.clone();else if(Array.isArray(s))if(wd(s[0])){const r=[];for(let a=0,o=s.length;a<o;a++)r[a]=s[a].clone();e[t][i]=r}else e[t][i]=s.slice();else e[t][i]=s}}return e}function nn(n){const e={};for(let t=0;t<n.length;t++){const i=Gs(n[t]);for(const s in i)e[s]=i[s]}return e}function wd(n){return n&&(n.isColor||n.isMatrix3||n.isMatrix4||n.isVector2||n.isVector3||n.isVector4||n.isTexture||n.isQuaternion)}function um(n){const e=[];for(let t=0;t<n.length;t++)e.push(n[t].clone());return e}function gh(n){const e=n.getRenderTarget();return e===null?n.outputColorSpace:e.isXRRenderTarget===!0?e.texture.colorSpace:rt.workingColorSpace}const hm={clone:Gs,merge:nn};var fm=`void main() {
	gl_Position = projectionMatrix * modelViewMatrix * vec4( position, 1.0 );
}`,pm=`void main() {
	gl_FragColor = vec4( 1.0, 0.0, 0.0, 1.0 );
}`;class qn extends Pi{constructor(e){super(),this.isShaderMaterial=!0,this.type="ShaderMaterial",this.defines={},this.uniforms={},this.uniformsGroups=[],this.vertexShader=fm,this.fragmentShader=pm,this.linewidth=1,this.wireframe=!1,this.wireframeLinewidth=1,this.fog=!1,this.lights=!1,this.clipping=!1,this.forceSinglePass=!0,this.extensions={clipCullDistance:!1,multiDraw:!1},this.defaultAttributeValues={color:[1,1,1],uv:[0,0],uv1:[0,0]},this.index0AttributeName=void 0,this.uniformsNeedUpdate=!1,this.glslVersion=null,e!==void 0&&this.setValues(e)}copy(e){return super.copy(e),this.fragmentShader=e.fragmentShader,this.vertexShader=e.vertexShader,this.uniforms=Gs(e.uniforms),this.uniformsGroups=um(e.uniformsGroups),this.defines=Object.assign({},e.defines),this.wireframe=e.wireframe,this.wireframeLinewidth=e.wireframeLinewidth,this.fog=e.fog,this.lights=e.lights,this.clipping=e.clipping,this.extensions=Object.assign({},e.extensions),this.glslVersion=e.glslVersion,this.defaultAttributeValues=Object.assign({},e.defaultAttributeValues),this.index0AttributeName=e.index0AttributeName,this.uniformsNeedUpdate=e.uniformsNeedUpdate,this}toJSON(e){const t=super.toJSON(e);t.glslVersion=this.glslVersion,t.uniforms={};for(const s in this.uniforms){const a=this.uniforms[s].value;a&&a.isTexture?t.uniforms[s]={type:"t",value:a.toJSON(e).uuid}:a&&a.isColor?t.uniforms[s]={type:"c",value:a.getHex()}:a&&a.isVector2?t.uniforms[s]={type:"v2",value:a.toArray()}:a&&a.isVector3?t.uniforms[s]={type:"v3",value:a.toArray()}:a&&a.isVector4?t.uniforms[s]={type:"v4",value:a.toArray()}:a&&a.isMatrix3?t.uniforms[s]={type:"m3",value:a.toArray()}:a&&a.isMatrix4?t.uniforms[s]={type:"m4",value:a.toArray()}:t.uniforms[s]={value:a}}Object.keys(this.defines).length>0&&(t.defines=this.defines),t.vertexShader=this.vertexShader,t.fragmentShader=this.fragmentShader,t.lights=this.lights,t.clipping=this.clipping;const i={};for(const s in this.extensions)this.extensions[s]===!0&&(i[s]=!0);return Object.keys(i).length>0&&(t.extensions=i),t}fromJSON(e,t){if(super.fromJSON(e,t),e.uniforms!==void 0)for(const i in e.uniforms){const s=e.uniforms[i];switch(this.uniforms[i]={},s.type){case"t":this.uniforms[i].value=t[s.value]||null;break;case"c":this.uniforms[i].value=new it().setHex(s.value);break;case"v2":this.uniforms[i].value=new Ye().fromArray(s.value);break;case"v3":this.uniforms[i].value=new U().fromArray(s.value);break;case"v4":this.uniforms[i].value=new Pt().fromArray(s.value);break;case"m3":this.uniforms[i].value=new Xe().fromArray(s.value);break;case"m4":this.uniforms[i].value=new vt().fromArray(s.value);break;default:this.uniforms[i].value=s.value}}if(e.defines!==void 0&&(this.defines=e.defines),e.vertexShader!==void 0&&(this.vertexShader=e.vertexShader),e.fragmentShader!==void 0&&(this.fragmentShader=e.fragmentShader),e.glslVersion!==void 0&&(this.glslVersion=e.glslVersion),e.extensions!==void 0)for(const i in e.extensions)this.extensions[i]=e.extensions[i];return e.lights!==void 0&&(this.lights=e.lights),e.clipping!==void 0&&(this.clipping=e.clipping),this}}class mm extends qn{constructor(e){super(e),this.isRawShaderMaterial=!0,this.type="RawShaderMaterial"}}class Zy extends Pi{constructor(e){super(),this.isMeshStandardMaterial=!0,this.type="MeshStandardMaterial",this.defines={STANDARD:""},this.color=new it(16777215),this.roughness=1,this.metalness=0,this.map=null,this.lightMap=null,this.lightMapIntensity=1,this.aoMap=null,this.aoMapIntensity=1,this.emissive=new it(0),this.emissiveIntensity=1,this.emissiveMap=null,this.bumpMap=null,this.bumpScale=1,this.normalMap=null,this.normalMapType=Bl,this.normalScale=new Ye(1,1),this.displacementMap=null,this.displacementScale=1,this.displacementBias=0,this.roughnessMap=null,this.metalnessMap=null,this.alphaMap=null,this.envMap=null,this.envMapRotation=new Ci,this.envMapIntensity=1,this.wireframe=!1,this.wireframeLinewidth=1,this.wireframeLinecap="round",this.wireframeLinejoin="round",this.flatShading=!1,this.fog=!0,this.setValues(e)}copy(e){return super.copy(e),this.defines={STANDARD:""},this.color.copy(e.color),this.roughness=e.roughness,this.metalness=e.metalness,this.map=e.map,this.lightMap=e.lightMap,this.lightMapIntensity=e.lightMapIntensity,this.aoMap=e.aoMap,this.aoMapIntensity=e.aoMapIntensity,this.emissive.copy(e.emissive),this.emissiveMap=e.emissiveMap,this.emissiveIntensity=e.emissiveIntensity,this.bumpMap=e.bumpMap,this.bumpScale=e.bumpScale,this.normalMap=e.normalMap,this.normalMapType=e.normalMapType,this.normalScale.copy(e.normalScale),this.displacementMap=e.displacementMap,this.displacementScale=e.displacementScale,this.displacementBias=e.displacementBias,this.roughnessMap=e.roughnessMap,this.metalnessMap=e.metalnessMap,this.alphaMap=e.alphaMap,this.envMap=e.envMap,this.envMapRotation.copy(e.envMapRotation),this.envMapIntensity=e.envMapIntensity,this.wireframe=e.wireframe,this.wireframeLinewidth=e.wireframeLinewidth,this.wireframeLinecap=e.wireframeLinecap,this.wireframeLinejoin=e.wireframeLinejoin,this.flatShading=e.flatShading,this.fog=e.fog,this}}class gm extends Pi{constructor(e){super(),this.isMeshDepthMaterial=!0,this.type="MeshDepthMaterial",this.depthPacking=lp,this.map=null,this.alphaMap=null,this.displacementMap=null,this.displacementScale=1,this.displacementBias=0,this.wireframe=!1,this.wireframeLinewidth=1,this.setValues(e)}copy(e){return super.copy(e),this.depthPacking=e.depthPacking,this.map=e.map,this.alphaMap=e.alphaMap,this.displacementMap=e.displacementMap,this.displacementScale=e.displacementScale,this.displacementBias=e.displacementBias,this.wireframe=e.wireframe,this.wireframeLinewidth=e.wireframeLinewidth,this}}class _m extends Pi{constructor(e){super(),this.isMeshDistanceMaterial=!0,this.type="MeshDistanceMaterial",this.map=null,this.alphaMap=null,this.displacementMap=null,this.displacementScale=1,this.displacementBias=0,this.setValues(e)}copy(e){return super.copy(e),this.map=e.map,this.alphaMap=e.alphaMap,this.displacementMap=e.displacementMap,this.displacementScale=e.displacementScale,this.displacementBias=e.displacementBias,this}}class _h extends kt{constructor(e,t=1){super(),this.isLight=!0,this.type="Light",this.color=new it(e),this.intensity=t}dispose(){this.dispatchEvent({type:"dispose"})}copy(e,t){return super.copy(e,t),this.color.copy(e.color),this.intensity=e.intensity,this}toJSON(e){const t=super.toJSON(e);return t.object.color=this.color.getHex(),t.object.intensity=this.intensity,t}}const No=new vt,Ed=new U,Td=new U;class vm{constructor(e){this.camera=e,this.intensity=1,this.bias=0,this.biasNode=null,this.normalBias=0,this.radius=1,this.blurSamples=8,this.mapSize=new Ye(512,512),this.mapType=fn,this.map=null,this.mapPass=null,this.matrix=new vt,this.autoUpdate=!0,this.needsUpdate=!1,this._frustum=new gc,this._frameExtents=new Ye(1,1),this._viewportCount=1,this._viewports=[new Pt(0,0,1,1)]}getViewportCount(){return this._viewportCount}getFrustum(){return this._frustum}updateMatrices(e){const t=this.camera,i=this.matrix;Ed.setFromMatrixPosition(e.matrixWorld),t.position.copy(Ed),Td.setFromMatrixPosition(e.target.matrixWorld),t.lookAt(Td),t.updateMatrixWorld(),No.multiplyMatrices(t.projectionMatrix,t.matrixWorldInverse),this._frustum.setFromProjectionMatrix(No,t.coordinateSystem,t.reversedDepth),t.coordinateSystem===hr||t.reversedDepth?i.set(.5,0,0,.5,0,.5,0,.5,0,0,1,0,0,0,0,1):i.set(.5,0,0,.5,0,.5,0,.5,0,0,.5,.5,0,0,0,1),i.multiply(No)}getViewport(e){return this._viewports[e]}getFrameExtents(){return this._frameExtents}dispose(){this.map&&this.map.dispose(),this.mapPass&&this.mapPass.dispose()}copy(e){return this.camera=e.camera.clone(),this.intensity=e.intensity,this.bias=e.bias,this.radius=e.radius,this.autoUpdate=e.autoUpdate,this.needsUpdate=e.needsUpdate,this.normalBias=e.normalBias,this.blurSamples=e.blurSamples,this.mapSize.copy(e.mapSize),this.biasNode=e.biasNode,this}clone(){return new this.constructor().copy(this)}toJSON(){const e={};return this.intensity!==1&&(e.intensity=this.intensity),this.bias!==0&&(e.bias=this.bias),this.normalBias!==0&&(e.normalBias=this.normalBias),this.radius!==1&&(e.radius=this.radius),(this.mapSize.x!==512||this.mapSize.y!==512)&&(e.mapSize=this.mapSize.toArray()),e.camera=this.camera.toJSON(!1).object,delete e.camera.matrix,e}}const Qr=new U,jr=new Ws,On=new U;class vh extends kt{constructor(){super(),this.isCamera=!0,this.type="Camera",this.matrixWorldInverse=new vt,this.projectionMatrix=new vt,this.projectionMatrixInverse=new vt,this.coordinateSystem=Vn,this._reversedDepth=!1}get reversedDepth(){return this._reversedDepth}copy(e,t){return super.copy(e,t),this.matrixWorldInverse.copy(e.matrixWorldInverse),this.projectionMatrix.copy(e.projectionMatrix),this.projectionMatrixInverse.copy(e.projectionMatrixInverse),this.coordinateSystem=e.coordinateSystem,this}getWorldDirection(e){return super.getWorldDirection(e).negate()}updateMatrixWorld(e){super.updateMatrixWorld(e),this.matrixWorld.decompose(Qr,jr,On),On.x===1&&On.y===1&&On.z===1?this.matrixWorldInverse.copy(this.matrixWorld).invert():this.matrixWorldInverse.compose(Qr,jr,On.set(1,1,1)).invert()}updateWorldMatrix(e,t,i=!1){super.updateWorldMatrix(e,t,i),this.matrixWorld.decompose(Qr,jr,On),On.x===1&&On.y===1&&On.z===1?this.matrixWorldInverse.copy(this.matrixWorld).invert():this.matrixWorldInverse.compose(Qr,jr,On.set(1,1,1)).invert()}clone(){return new this.constructor().copy(this)}}const gi=new U,Ad=new Ye,Cd=new Ye;class yn extends vh{constructor(e=50,t=1,i=.1,s=2e3){super(),this.isPerspectiveCamera=!0,this.type="PerspectiveCamera",this.fov=e,this.zoom=1,this.near=i,this.far=s,this.focus=10,this.aspect=t,this.view=null,this.filmGauge=35,this.filmOffset=0,this.updateProjectionMatrix()}copy(e,t){return super.copy(e,t),this.fov=e.fov,this.zoom=e.zoom,this.near=e.near,this.far=e.far,this.focus=e.focus,this.aspect=e.aspect,this.view=e.view===null?null:Object.assign({},e.view),this.filmGauge=e.filmGauge,this.filmOffset=e.filmOffset,this}setFocalLength(e){const t=.5*this.getFilmHeight()/e;this.fov=fr*2*Math.atan(t),this.updateProjectionMatrix()}getFocalLength(){const e=Math.tan(Rs*.5*this.fov);return .5*this.getFilmHeight()/e}getEffectiveFOV(){return fr*2*Math.atan(Math.tan(Rs*.5*this.fov)/this.zoom)}getFilmWidth(){return this.filmGauge*Math.min(this.aspect,1)}getFilmHeight(){return this.filmGauge/Math.max(this.aspect,1)}getViewBounds(e,t,i){gi.set(-1,-1,.5).applyMatrix4(this.projectionMatrixInverse),t.set(gi.x,gi.y).multiplyScalar(-e/gi.z),gi.set(1,1,.5).applyMatrix4(this.projectionMatrixInverse),i.set(gi.x,gi.y).multiplyScalar(-e/gi.z)}getViewSize(e,t){return this.getViewBounds(e,Ad,Cd),t.subVectors(Cd,Ad)}setViewOffset(e,t,i,s,r,a){this.aspect=e/t,this.view===null&&(this.view={enabled:!0,fullWidth:1,fullHeight:1,offsetX:0,offsetY:0,width:1,height:1}),this.view.enabled=!0,this.view.fullWidth=e,this.view.fullHeight=t,this.view.offsetX=i,this.view.offsetY=s,this.view.width=r,this.view.height=a,this.updateProjectionMatrix()}clearViewOffset(){this.view!==null&&(this.view.enabled=!1),this.updateProjectionMatrix()}updateProjectionMatrix(){const e=this.near;let t=e*Math.tan(Rs*.5*this.fov)/this.zoom,i=2*t,s=this.aspect*i,r=-.5*s;const a=this.view;if(this.view!==null&&this.view.enabled){const l=a.fullWidth,c=a.fullHeight;r+=a.offsetX*s/l,t-=a.offsetY*i/c,s*=a.width/l,i*=a.height/c}const o=this.filmOffset;o!==0&&(r+=e*o/this.getFilmWidth()),this.projectionMatrix.makePerspective(r,r+s,t,t-i,e,this.far,this.coordinateSystem,this.reversedDepth),this.projectionMatrixInverse.copy(this.projectionMatrix).invert()}toJSON(e){const t=super.toJSON(e);return t.object.fov=this.fov,t.object.zoom=this.zoom,t.object.near=this.near,t.object.far=this.far,t.object.focus=this.focus,t.object.aspect=this.aspect,this.view!==null&&(t.object.view=Object.assign({},this.view)),t.object.filmGauge=this.filmGauge,t.object.filmOffset=this.filmOffset,t}}class Ja extends vh{constructor(e=-1,t=1,i=1,s=-1,r=.1,a=2e3){super(),this.isOrthographicCamera=!0,this.type="OrthographicCamera",this.zoom=1,this.view=null,this.left=e,this.right=t,this.top=i,this.bottom=s,this.near=r,this.far=a,this.updateProjectionMatrix()}copy(e,t){return super.copy(e,t),this.left=e.left,this.right=e.right,this.top=e.top,this.bottom=e.bottom,this.near=e.near,this.far=e.far,this.zoom=e.zoom,this.view=e.view===null?null:Object.assign({},e.view),this}setViewOffset(e,t,i,s,r,a){this.view===null&&(this.view={enabled:!0,fullWidth:1,fullHeight:1,offsetX:0,offsetY:0,width:1,height:1}),this.view.enabled=!0,this.view.fullWidth=e,this.view.fullHeight=t,this.view.offsetX=i,this.view.offsetY=s,this.view.width=r,this.view.height=a,this.updateProjectionMatrix()}clearViewOffset(){this.view!==null&&(this.view.enabled=!1),this.updateProjectionMatrix()}updateProjectionMatrix(){const e=(this.right-this.left)/(2*this.zoom),t=(this.top-this.bottom)/(2*this.zoom),i=(this.right+this.left)/2,s=(this.top+this.bottom)/2;let r=i-e,a=i+e,o=s+t,l=s-t;if(this.view!==null&&this.view.enabled){const c=(this.right-this.left)/this.view.fullWidth/this.zoom,d=(this.top-this.bottom)/this.view.fullHeight/this.zoom;r+=c*this.view.offsetX,a=r+c*this.view.width,o-=d*this.view.offsetY,l=o-d*this.view.height}this.projectionMatrix.makeOrthographic(r,a,o,l,this.near,this.far,this.coordinateSystem,this.reversedDepth),this.projectionMatrixInverse.copy(this.projectionMatrix).invert()}toJSON(e){const t=super.toJSON(e);return t.object.zoom=this.zoom,t.object.left=this.left,t.object.right=this.right,t.object.top=this.top,t.object.bottom=this.bottom,t.object.near=this.near,t.object.far=this.far,this.view!==null&&(t.object.view=Object.assign({},this.view)),t}}class xm extends vm{constructor(){super(new Ja(-5,5,5,-5,.5,500)),this.isDirectionalLightShadow=!0}}class Jy extends _h{constructor(e,t){super(e,t),this.isDirectionalLight=!0,this.type="DirectionalLight",this.position.copy(kt.DEFAULT_UP),this.updateMatrix(),this.target=new kt,this.shadow=new xm}dispose(){super.dispose(),this.shadow.dispose()}copy(e){return super.copy(e),this.target=e.target.clone(),this.shadow=e.shadow.clone(),this}toJSON(e){const t=super.toJSON(e);return t.object.shadow=this.shadow.toJSON(),t.object.target=this.target.uuid,t}}class Qy extends _h{constructor(e,t){super(e,t),this.isAmbientLight=!0,this.type="AmbientLight"}}const _s=-90,vs=1;class bm extends kt{constructor(e,t,i){super(),this.type="CubeCamera",this.renderTarget=i,this.coordinateSystem=null,this.activeMipmapLevel=0;const s=new yn(_s,vs,e,t);s.layers=this.layers,this.add(s);const r=new yn(_s,vs,e,t);r.layers=this.layers,this.add(r);const a=new yn(_s,vs,e,t);a.layers=this.layers,this.add(a);const o=new yn(_s,vs,e,t);o.layers=this.layers,this.add(o);const l=new yn(_s,vs,e,t);l.layers=this.layers,this.add(l);const c=new yn(_s,vs,e,t);c.layers=this.layers,this.add(c)}updateCoordinateSystem(){const e=this.coordinateSystem,t=this.children.concat(),[i,s,r,a,o,l]=t;for(const c of t)this.remove(c);if(e===Vn)i.up.set(0,1,0),i.lookAt(1,0,0),s.up.set(0,1,0),s.lookAt(-1,0,0),r.up.set(0,0,-1),r.lookAt(0,1,0),a.up.set(0,0,1),a.lookAt(0,-1,0),o.up.set(0,1,0),o.lookAt(0,0,1),l.up.set(0,1,0),l.lookAt(0,0,-1);else if(e===hr)i.up.set(0,-1,0),i.lookAt(-1,0,0),s.up.set(0,-1,0),s.lookAt(1,0,0),r.up.set(0,0,1),r.lookAt(0,1,0),a.up.set(0,0,-1),a.lookAt(0,-1,0),o.up.set(0,-1,0),o.lookAt(0,0,1),l.up.set(0,-1,0),l.lookAt(0,0,-1);else throw new Error("THREE.CubeCamera.updateCoordinateSystem(): Invalid coordinate system: "+e);for(const c of t)this.add(c),c.updateMatrixWorld()}update(e,t){this.parent===null&&this.updateMatrixWorld();const{renderTarget:i,activeMipmapLevel:s}=this;this.coordinateSystem!==e.coordinateSystem&&(this.coordinateSystem=e.coordinateSystem,this.updateCoordinateSystem());const[r,a,o,l,c,d]=this.children,f=e.getRenderTarget(),u=e.getActiveCubeFace(),g=e.getActiveMipmapLevel(),p=e.xr.enabled;e.xr.enabled=!1;const _=i.texture.generateMipmaps;i.texture.generateMipmaps=!1;let m=!1;e.isWebGLRenderer===!0?m=e.state.buffers.depth.getReversed():m=e.reversedDepthBuffer,e.setRenderTarget(i,0,s),m&&e.autoClear===!1&&e.clearDepth(),e.render(t,r),e.setRenderTarget(i,1,s),m&&e.autoClear===!1&&e.clearDepth(),e.render(t,a),e.setRenderTarget(i,2,s),m&&e.autoClear===!1&&e.clearDepth(),e.render(t,o),e.setRenderTarget(i,3,s),m&&e.autoClear===!1&&e.clearDepth(),e.render(t,l),e.setRenderTarget(i,4,s),m&&e.autoClear===!1&&e.clearDepth(),e.render(t,c),i.texture.generateMipmaps=_,e.setRenderTarget(i,5,s),m&&e.autoClear===!1&&e.clearDepth(),e.render(t,d),e.setRenderTarget(f,u,g),e.xr.enabled=p,i.texture.needsPMREMUpdate=!0}}class ym extends yn{constructor(e=[]){super(),this.isArrayCamera=!0,this.isMultiViewCamera=!1,this.cameras=e}}const Rd=new vt;class jy{constructor(e,t,i=0,s=1/0){this.ray=new Ka(e,t),this.near=i,this.far=s,this.camera=null,this.layers=new mc,this.params={Mesh:{},Line:{threshold:1},LOD:{},Points:{threshold:1},Sprite:{}}}set(e,t){this.ray.set(e,t)}setFromCamera(e,t){t.isPerspectiveCamera?(this.ray.origin.setFromMatrixPosition(t.matrixWorld),this.ray.direction.set(e.x,e.y,.5).unproject(t).sub(this.ray.origin).normalize(),this.camera=t):t.isOrthographicCamera?(this.ray.origin.set(e.x,e.y,t.projectionMatrix.elements[14]).unproject(t),this.ray.direction.set(0,0,-1).transformDirection(t.matrixWorld),this.camera=t):st("Raycaster: Unsupported camera type: "+t.type)}setFromXRController(e){return Rd.identity().extractRotation(e.matrixWorld),this.ray.origin.setFromMatrixPosition(e.matrixWorld),this.ray.direction.set(0,0,-1).applyMatrix4(Rd),this}intersectObject(e,t=!0,i=[]){return $l(e,this,i,t),i.sort(Pd),i}intersectObjects(e,t=!0,i=[]){for(let s=0,r=e.length;s<r;s++)$l(e[s],this,i,t);return i.sort(Pd),i}}function Pd(n,e){return n.distance-e.distance}function $l(n,e,t,i){let s=!0;if(n.layers.test(e.layers)&&n.raycast(e,t)===!1&&(s=!1),s===!0&&i===!0){const r=n.children;for(let a=0,o=r.length;a<o;a++)$l(r[a],e,t,!0)}}class eM{constructor(e=1,t=0,i=0){this.radius=e,this.phi=t,this.theta=i}set(e,t,i){return this.radius=e,this.phi=t,this.theta=i,this}copy(e){return this.radius=e.radius,this.phi=e.phi,this.theta=e.theta,this}makeSafe(){return this.phi=nt(this.phi,1e-6,Math.PI-1e-6),this}setFromVector3(e){return this.setFromCartesianCoords(e.x,e.y,e.z)}setFromCartesianCoords(e,t,i){return this.radius=Math.sqrt(e*e+t*t+i*i),this.radius===0?(this.theta=0,this.phi=0):(this.theta=Math.atan2(e,i),this.phi=Math.acos(nt(t/this.radius,-1,1))),this}clone(){return new this.constructor().copy(this)}}const Rc=class Rc{constructor(e,t,i,s){this.elements=[1,0,0,1],e!==void 0&&this.set(e,t,i,s)}identity(){return this.set(1,0,0,1),this}fromArray(e,t=0){for(let i=0;i<4;i++)this.elements[i]=e[i+t];return this}set(e,t,i,s){const r=this.elements;return r[0]=e,r[2]=t,r[1]=i,r[3]=s,this}};Rc.prototype.isMatrix2=!0;let Ld=Rc;class tM extends lm{constructor(e=10,t=10,i=4473924,s=8947848){i=new it(i),s=new it(s);const r=t/2,a=e/t,o=e/2,l=[],c=[];for(let u=0,g=0,p=-o;u<=t;u++,p+=a){l.push(-o,0,p,o,0,p),l.push(p,0,-o,p,0,o);const _=u===r?i:s;_.toArray(c,g),g+=3,_.toArray(c,g),g+=3,_.toArray(c,g),g+=3,_.toArray(c,g),g+=3}const d=new Vt;d.setAttribute("position",new Ct(l,3)),d.setAttribute("color",new Ct(c,3));const f=new ch({vertexColors:!0,toneMapped:!1});super(d,f),this.type="GridHelper"}dispose(){this.geometry.dispose(),this.material.dispose()}}class nM extends Ri{constructor(e,t=null){super(),this.object=e,this.domElement=t,this.enabled=!0,this.state=-1,this.keys={},this.mouseButtons={LEFT:null,MIDDLE:null,RIGHT:null},this.touches={ONE:null,TWO:null}}connect(e){if(e===void 0){Ve("Controls: connect() now requires an element.");return}this.domElement!==null&&this.disconnect(),this.domElement=e}disconnect(){}dispose(){}update(){}}function Dd(n,e,t,i){const s=Mm(i);switch(t){case ju:return n*e;case oc:return n*e/s.components*s.byteLength;case lc:return n*e/s.components*s.byteLength;case Yi:return n*e*2/s.components*s.byteLength;case cc:return n*e*2/s.components*s.byteLength;case eh:return n*e*3/s.components*s.byteLength;case Dn:return n*e*4/s.components*s.byteLength;case dc:return n*e*4/s.components*s.byteLength;case ga:case _a:return Math.floor((n+3)/4)*Math.floor((e+3)/4)*8;case va:case xa:return Math.floor((n+3)/4)*Math.floor((e+3)/4)*16;case dl:case hl:return Math.max(n,16)*Math.max(e,8)/4;case cl:case ul:return Math.max(n,8)*Math.max(e,8)/2;case fl:case pl:case gl:case _l:return Math.floor((n+3)/4)*Math.floor((e+3)/4)*8;case ml:case Ca:case vl:return Math.floor((n+3)/4)*Math.floor((e+3)/4)*16;case xl:return Math.floor((n+3)/4)*Math.floor((e+3)/4)*16;case bl:return Math.floor((n+4)/5)*Math.floor((e+3)/4)*16;case yl:return Math.floor((n+4)/5)*Math.floor((e+4)/5)*16;case Ml:return Math.floor((n+5)/6)*Math.floor((e+4)/5)*16;case Sl:return Math.floor((n+5)/6)*Math.floor((e+5)/6)*16;case wl:return Math.floor((n+7)/8)*Math.floor((e+4)/5)*16;case El:return Math.floor((n+7)/8)*Math.floor((e+5)/6)*16;case Tl:return Math.floor((n+7)/8)*Math.floor((e+7)/8)*16;case Al:return Math.floor((n+9)/10)*Math.floor((e+4)/5)*16;case Cl:return Math.floor((n+9)/10)*Math.floor((e+5)/6)*16;case Rl:return Math.floor((n+9)/10)*Math.floor((e+7)/8)*16;case Pl:return Math.floor((n+9)/10)*Math.floor((e+9)/10)*16;case Ll:return Math.floor((n+11)/12)*Math.floor((e+9)/10)*16;case Dl:return Math.floor((n+11)/12)*Math.floor((e+11)/12)*16;case Il:case Nl:case Ul:return Math.ceil(n/4)*Math.ceil(e/4)*16;case Fl:case kl:return Math.ceil(n/4)*Math.ceil(e/4)*8;case Ra:case Ol:return Math.ceil(n/4)*Math.ceil(e/4)*16}throw new Error(`Unable to determine texture byte length for ${t} format.`)}function Mm(n){switch(n){case fn:case Ku:return{byteLength:1,components:1};case dr:case Zu:case ai:return{byteLength:2,components:1};case rc:case ac:return{byteLength:2,components:4};case Xn:case sc:case Ln:return{byteLength:4,components:1};case Ju:case Qu:return{byteLength:4,components:3}}throw new Error(`THREE.TextureUtils: Unknown texture type ${n}.`)}typeof __THREE_DEVTOOLS__<"u"&&__THREE_DEVTOOLS__.dispatchEvent(new CustomEvent("register",{detail:{revision:ic}}));typeof window<"u"&&(window.__THREE__?Ve("WARNING: Multiple instances of Three.js being imported."):window.__THREE__=ic);/**
 * @license
 * Copyright 2010-2026 Three.js Authors
 * SPDX-License-Identifier: MIT
 */function xh(){let n=null,e=!1,t=null,i=null;function s(r,a){t(r,a),i=n.requestAnimationFrame(s)}return{start:function(){e!==!0&&t!==null&&n!==null&&(i=n.requestAnimationFrame(s),e=!0)},stop:function(){n!==null&&n.cancelAnimationFrame(i),e=!1},setAnimationLoop:function(r){t=r},setContext:function(r){n=r}}}function Sm(n){const e=new WeakMap;function t(o,l){const c=o.array,d=o.usage,f=c.byteLength,u=n.createBuffer();n.bindBuffer(l,u),n.bufferData(l,c,d),o.onUploadCallback();let g;if(c instanceof Float32Array)g=n.FLOAT;else if(typeof Float16Array<"u"&&c instanceof Float16Array)g=n.HALF_FLOAT;else if(c instanceof Uint16Array)o.isFloat16BufferAttribute?g=n.HALF_FLOAT:g=n.UNSIGNED_SHORT;else if(c instanceof Int16Array)g=n.SHORT;else if(c instanceof Uint32Array)g=n.UNSIGNED_INT;else if(c instanceof Int32Array)g=n.INT;else if(c instanceof Int8Array)g=n.BYTE;else if(c instanceof Uint8Array)g=n.UNSIGNED_BYTE;else if(c instanceof Uint8ClampedArray)g=n.UNSIGNED_BYTE;else throw new Error("THREE.WebGLAttributes: Unsupported buffer data format: "+c);return{buffer:u,type:g,bytesPerElement:c.BYTES_PER_ELEMENT,version:o.version,size:f}}function i(o,l,c){const d=l.array,f=l.updateRanges;if(n.bindBuffer(c,o),f.length===0)n.bufferSubData(c,0,d);else{f.sort((g,p)=>g.start-p.start);let u=0;for(let g=1;g<f.length;g++){const p=f[u],_=f[g];_.start<=p.start+p.count+1?p.count=Math.max(p.count,_.start+_.count-p.start):(++u,f[u]=_)}f.length=u+1;for(let g=0,p=f.length;g<p;g++){const _=f[g];n.bufferSubData(c,_.start*d.BYTES_PER_ELEMENT,d,_.start,_.count)}l.clearUpdateRanges()}l.onUploadCallback()}function s(o){return o.isInterleavedBufferAttribute&&(o=o.data),e.get(o)}function r(o){o.isInterleavedBufferAttribute&&(o=o.data);const l=e.get(o);l&&(n.deleteBuffer(l.buffer),e.delete(o))}function a(o,l){if(o.isInterleavedBufferAttribute&&(o=o.data),o.isGLBufferAttribute){const d=e.get(o);(!d||d.version<o.version)&&e.set(o,{buffer:o.buffer,type:o.type,bytesPerElement:o.elementSize,version:o.version});return}const c=e.get(o);if(c===void 0)e.set(o,t(o,l));else if(c.version<o.version){if(c.size!==o.array.byteLength)throw new Error("THREE.WebGLAttributes: The size of the buffer attribute's array buffer does not match the original size. Resizing buffer attributes is not supported.");i(c.buffer,o,l),c.version=o.version}}return{get:s,remove:r,update:a}}var wm=`#ifdef USE_ALPHAHASH
	if ( diffuseColor.a < getAlphaHashThreshold( vPosition ) ) discard;
#endif`,Em=`#ifdef USE_ALPHAHASH
	const float ALPHA_HASH_SCALE = 0.05;
	float hash2D( vec2 value ) {
		return fract( 1.0e4 * sin( 17.0 * value.x + 0.1 * value.y ) * ( 0.1 + abs( sin( 13.0 * value.y + value.x ) ) ) );
	}
	float hash3D( vec3 value ) {
		return hash2D( vec2( hash2D( value.xy ), value.z ) );
	}
	float getAlphaHashThreshold( vec3 position ) {
		float maxDeriv = max(
			length( dFdx( position.xyz ) ),
			length( dFdy( position.xyz ) )
		);
		float pixScale = 1.0 / ( ALPHA_HASH_SCALE * maxDeriv );
		vec2 pixScales = vec2(
			exp2( floor( log2( pixScale ) ) ),
			exp2( ceil( log2( pixScale ) ) )
		);
		vec2 alpha = vec2(
			hash3D( floor( pixScales.x * position.xyz ) ),
			hash3D( floor( pixScales.y * position.xyz ) )
		);
		float lerpFactor = fract( log2( pixScale ) );
		float x = ( 1.0 - lerpFactor ) * alpha.x + lerpFactor * alpha.y;
		float a = min( lerpFactor, 1.0 - lerpFactor );
		vec3 cases = vec3(
			x * x / ( 2.0 * a * ( 1.0 - a ) ),
			( x - 0.5 * a ) / ( 1.0 - a ),
			1.0 - ( ( 1.0 - x ) * ( 1.0 - x ) / ( 2.0 * a * ( 1.0 - a ) ) )
		);
		float threshold = ( x < ( 1.0 - a ) )
			? ( ( x < a ) ? cases.x : cases.y )
			: cases.z;
		return clamp( threshold , 1.0e-6, 1.0 );
	}
#endif`,Tm=`#ifdef USE_ALPHAMAP
	diffuseColor.a *= texture2D( alphaMap, vAlphaMapUv ).g;
#endif`,Am=`#ifdef USE_ALPHAMAP
	uniform sampler2D alphaMap;
#endif`,Cm=`#ifdef USE_ALPHATEST
	#ifdef ALPHA_TO_COVERAGE
	diffuseColor.a = smoothstep( alphaTest, alphaTest + fwidth( diffuseColor.a ), diffuseColor.a );
	if ( diffuseColor.a == 0.0 ) discard;
	#else
	if ( diffuseColor.a < alphaTest ) discard;
	#endif
#endif`,Rm=`#ifdef USE_ALPHATEST
	uniform float alphaTest;
#endif`,Pm=`#ifdef USE_AOMAP
	float ambientOcclusion = ( texture2D( aoMap, vAoMapUv ).r - 1.0 ) * aoMapIntensity + 1.0;
	reflectedLight.indirectDiffuse *= ambientOcclusion;
	#if defined( USE_CLEARCOAT ) 
		clearcoatSpecularIndirect *= ambientOcclusion;
	#endif
	#if defined( USE_SHEEN ) 
		sheenSpecularIndirect *= ambientOcclusion;
	#endif
	#if defined( USE_ENVMAP ) && defined( STANDARD )
		float dotNV = saturate( dot( geometryNormal, geometryViewDir ) );
		reflectedLight.indirectSpecular *= computeSpecularOcclusion( dotNV, ambientOcclusion, material.roughness );
	#endif
#endif`,Lm=`#ifdef USE_AOMAP
	uniform sampler2D aoMap;
	uniform float aoMapIntensity;
#endif`,Dm=`#ifdef USE_BATCHING
	#if ! defined( GL_ANGLE_multi_draw )
	#define gl_DrawID _gl_DrawID
	uniform int _gl_DrawID;
	#endif
	uniform highp sampler2D batchingTexture;
	uniform highp usampler2D batchingIdTexture;
	mat4 getBatchingMatrix( const in float i ) {
		int size = textureSize( batchingTexture, 0 ).x;
		int j = int( i ) * 4;
		int x = j % size;
		int y = j / size;
		vec4 v1 = texelFetch( batchingTexture, ivec2( x, y ), 0 );
		vec4 v2 = texelFetch( batchingTexture, ivec2( x + 1, y ), 0 );
		vec4 v3 = texelFetch( batchingTexture, ivec2( x + 2, y ), 0 );
		vec4 v4 = texelFetch( batchingTexture, ivec2( x + 3, y ), 0 );
		return mat4( v1, v2, v3, v4 );
	}
	float getIndirectIndex( const in int i ) {
		int size = textureSize( batchingIdTexture, 0 ).x;
		int x = i % size;
		int y = i / size;
		return float( texelFetch( batchingIdTexture, ivec2( x, y ), 0 ).r );
	}
#endif
#ifdef USE_BATCHING_COLOR
	uniform sampler2D batchingColorTexture;
	vec4 getBatchingColor( const in float i ) {
		int size = textureSize( batchingColorTexture, 0 ).x;
		int j = int( i );
		int x = j % size;
		int y = j / size;
		return texelFetch( batchingColorTexture, ivec2( x, y ), 0 );
	}
#endif`,Im=`#ifdef USE_BATCHING
	mat4 batchingMatrix = getBatchingMatrix( getIndirectIndex( gl_DrawID ) );
#endif`,Nm=`vec3 transformed = vec3( position );
#ifdef USE_ALPHAHASH
	vPosition = vec3( position );
#endif`,Um=`vec3 objectNormal = vec3( normal );
#ifdef USE_TANGENT
	vec3 objectTangent = vec3( tangent.xyz );
#endif`,Fm=`float G_BlinnPhong_Implicit( ) {
	return 0.25;
}
float D_BlinnPhong( const in float shininess, const in float dotNH ) {
	return RECIPROCAL_PI * ( shininess * 0.5 + 1.0 ) * pow( dotNH, shininess );
}
vec3 BRDF_BlinnPhong( const in vec3 lightDir, const in vec3 viewDir, const in vec3 normal, const in vec3 specularColor, const in float shininess ) {
	vec3 halfDir = normalize( lightDir + viewDir );
	float dotNH = saturate( dot( normal, halfDir ) );
	float dotVH = saturate( dot( viewDir, halfDir ) );
	vec3 F = F_Schlick( specularColor, 1.0, dotVH );
	float G = G_BlinnPhong_Implicit( );
	float D = D_BlinnPhong( shininess, dotNH );
	return F * ( G * D );
} // validated`,km=`#ifdef USE_IRIDESCENCE
	const mat3 XYZ_TO_REC709 = mat3(
		 3.2404542, -0.9692660,  0.0556434,
		-1.5371385,  1.8760108, -0.2040259,
		-0.4985314,  0.0415560,  1.0572252
	);
	vec3 Fresnel0ToIor( vec3 fresnel0 ) {
		vec3 sqrtF0 = sqrt( fresnel0 );
		return ( vec3( 1.0 ) + sqrtF0 ) / ( vec3( 1.0 ) - sqrtF0 );
	}
	vec3 IorToFresnel0( vec3 transmittedIor, float incidentIor ) {
		return pow2( ( transmittedIor - vec3( incidentIor ) ) / ( transmittedIor + vec3( incidentIor ) ) );
	}
	float IorToFresnel0( float transmittedIor, float incidentIor ) {
		return pow2( ( transmittedIor - incidentIor ) / ( transmittedIor + incidentIor ));
	}
	vec3 evalSensitivity( float OPD, vec3 shift ) {
		float phase = 2.0 * PI * OPD * 1.0e-9;
		vec3 val = vec3( 5.4856e-13, 4.4201e-13, 5.2481e-13 );
		vec3 pos = vec3( 1.6810e+06, 1.7953e+06, 2.2084e+06 );
		vec3 var = vec3( 4.3278e+09, 9.3046e+09, 6.6121e+09 );
		vec3 xyz = val * sqrt( 2.0 * PI * var ) * cos( pos * phase + shift ) * exp( - pow2( phase ) * var );
		xyz.x += 9.7470e-14 * sqrt( 2.0 * PI * 4.5282e+09 ) * cos( 2.2399e+06 * phase + shift[ 0 ] ) * exp( - 4.5282e+09 * pow2( phase ) );
		xyz /= 1.0685e-7;
		vec3 rgb = XYZ_TO_REC709 * xyz;
		return rgb;
	}
	vec3 evalIridescence( float outsideIOR, float eta2, float cosTheta1, float thinFilmThickness, vec3 baseF0 ) {
		vec3 I;
		float iridescenceIOR = mix( outsideIOR, eta2, smoothstep( 0.0, 0.03, thinFilmThickness ) );
		float sinTheta2Sq = pow2( outsideIOR / iridescenceIOR ) * ( 1.0 - pow2( cosTheta1 ) );
		float cosTheta2Sq = 1.0 - sinTheta2Sq;
		if ( cosTheta2Sq < 0.0 ) {
			return vec3( 1.0 );
		}
		float cosTheta2 = sqrt( cosTheta2Sq );
		float R0 = IorToFresnel0( iridescenceIOR, outsideIOR );
		float R12 = F_Schlick( R0, 1.0, cosTheta1 );
		float T121 = 1.0 - R12;
		float phi12 = 0.0;
		if ( iridescenceIOR < outsideIOR ) phi12 = PI;
		float phi21 = PI - phi12;
		vec3 baseIOR = Fresnel0ToIor( clamp( baseF0, 0.0, 0.9999 ) );		vec3 R1 = IorToFresnel0( baseIOR, iridescenceIOR );
		vec3 R23 = F_Schlick( R1, 1.0, cosTheta2 );
		vec3 phi23 = vec3( 0.0 );
		if ( baseIOR[ 0 ] < iridescenceIOR ) phi23[ 0 ] = PI;
		if ( baseIOR[ 1 ] < iridescenceIOR ) phi23[ 1 ] = PI;
		if ( baseIOR[ 2 ] < iridescenceIOR ) phi23[ 2 ] = PI;
		float OPD = 2.0 * iridescenceIOR * thinFilmThickness * cosTheta2;
		vec3 phi = vec3( phi21 ) + phi23;
		vec3 R123 = clamp( R12 * R23, 1e-5, 0.9999 );
		vec3 r123 = sqrt( R123 );
		vec3 Rs = pow2( T121 ) * R23 / ( vec3( 1.0 ) - R123 );
		vec3 C0 = R12 + Rs;
		I = C0;
		vec3 Cm = Rs - T121;
		for ( int m = 1; m <= 2; ++ m ) {
			Cm *= r123;
			vec3 Sm = 2.0 * evalSensitivity( float( m ) * OPD, float( m ) * phi );
			I += Cm * Sm;
		}
		return max( I, vec3( 0.0 ) );
	}
#endif`,Om=`#ifdef USE_BUMPMAP
	uniform sampler2D bumpMap;
	uniform float bumpScale;
	vec2 dHdxy_fwd() {
		vec2 dSTdx = dFdx( vBumpMapUv );
		vec2 dSTdy = dFdy( vBumpMapUv );
		float Hll = bumpScale * texture2D( bumpMap, vBumpMapUv ).x;
		float dBx = bumpScale * texture2D( bumpMap, vBumpMapUv + dSTdx ).x - Hll;
		float dBy = bumpScale * texture2D( bumpMap, vBumpMapUv + dSTdy ).x - Hll;
		return vec2( dBx, dBy );
	}
	vec3 perturbNormalArb( vec3 surf_pos, vec3 surf_norm, vec2 dHdxy, float faceDirection ) {
		vec3 vSigmaX = normalize( dFdx( surf_pos.xyz ) );
		vec3 vSigmaY = normalize( dFdy( surf_pos.xyz ) );
		vec3 vN = surf_norm;
		vec3 R1 = cross( vSigmaY, vN );
		vec3 R2 = cross( vN, vSigmaX );
		float fDet = dot( vSigmaX, R1 ) * faceDirection;
		vec3 vGrad = sign( fDet ) * ( dHdxy.x * R1 + dHdxy.y * R2 );
		return normalize( abs( fDet ) * surf_norm - vGrad );
	}
#endif`,Bm=`#if NUM_CLIPPING_PLANES > 0
	vec4 plane;
	#ifdef ALPHA_TO_COVERAGE
		float distanceToPlane, distanceGradient;
		float clipOpacity = 1.0;
		#pragma unroll_loop_start
		for ( int i = 0; i < UNION_CLIPPING_PLANES; i ++ ) {
			plane = clippingPlanes[ i ];
			distanceToPlane = - dot( vClipPosition, plane.xyz ) + plane.w;
			distanceGradient = fwidth( distanceToPlane ) / 2.0;
			clipOpacity *= smoothstep( - distanceGradient, distanceGradient, distanceToPlane );
			if ( clipOpacity == 0.0 ) discard;
		}
		#pragma unroll_loop_end
		#if UNION_CLIPPING_PLANES < NUM_CLIPPING_PLANES
			float unionClipOpacity = 1.0;
			#pragma unroll_loop_start
			for ( int i = UNION_CLIPPING_PLANES; i < NUM_CLIPPING_PLANES; i ++ ) {
				plane = clippingPlanes[ i ];
				distanceToPlane = - dot( vClipPosition, plane.xyz ) + plane.w;
				distanceGradient = fwidth( distanceToPlane ) / 2.0;
				unionClipOpacity *= 1.0 - smoothstep( - distanceGradient, distanceGradient, distanceToPlane );
			}
			#pragma unroll_loop_end
			clipOpacity *= 1.0 - unionClipOpacity;
		#endif
		diffuseColor.a *= clipOpacity;
		if ( diffuseColor.a == 0.0 ) discard;
	#else
		#pragma unroll_loop_start
		for ( int i = 0; i < UNION_CLIPPING_PLANES; i ++ ) {
			plane = clippingPlanes[ i ];
			if ( dot( vClipPosition, plane.xyz ) > plane.w ) discard;
		}
		#pragma unroll_loop_end
		#if UNION_CLIPPING_PLANES < NUM_CLIPPING_PLANES
			bool clipped = true;
			#pragma unroll_loop_start
			for ( int i = UNION_CLIPPING_PLANES; i < NUM_CLIPPING_PLANES; i ++ ) {
				plane = clippingPlanes[ i ];
				clipped = ( dot( vClipPosition, plane.xyz ) > plane.w ) && clipped;
			}
			#pragma unroll_loop_end
			if ( clipped ) discard;
		#endif
	#endif
#endif`,zm=`#if NUM_CLIPPING_PLANES > 0
	varying vec3 vClipPosition;
	uniform vec4 clippingPlanes[ NUM_CLIPPING_PLANES ];
#endif`,Gm=`#if NUM_CLIPPING_PLANES > 0
	varying vec3 vClipPosition;
#endif`,$m=`#if NUM_CLIPPING_PLANES > 0
	vClipPosition = - mvPosition.xyz;
#endif`,Vm=`#if defined( USE_COLOR ) || defined( USE_COLOR_ALPHA )
	diffuseColor *= vColor;
#endif`,Hm=`#if defined( USE_COLOR ) || defined( USE_COLOR_ALPHA )
	varying vec4 vColor;
#endif`,Wm=`#if defined( USE_COLOR ) || defined( USE_COLOR_ALPHA ) || defined( USE_INSTANCING_COLOR ) || defined( USE_BATCHING_COLOR )
	varying vec4 vColor;
#endif`,Xm=`#if defined( USE_COLOR ) || defined( USE_COLOR_ALPHA ) || defined( USE_INSTANCING_COLOR ) || defined( USE_BATCHING_COLOR )
	vColor = vec4( 1.0 );
#endif
#ifdef USE_COLOR_ALPHA
	vColor *= color;
#elif defined( USE_COLOR )
	vColor.rgb *= color;
#endif
#ifdef USE_INSTANCING_COLOR
	vColor.rgb *= instanceColor.rgb;
#endif
#ifdef USE_BATCHING_COLOR
	vColor *= getBatchingColor( getIndirectIndex( gl_DrawID ) );
#endif`,qm=`#define PI 3.141592653589793
#define PI2 6.283185307179586
#define PI_HALF 1.5707963267948966
#define RECIPROCAL_PI 0.3183098861837907
#define RECIPROCAL_PI2 0.15915494309189535
#define EPSILON 1e-6
#ifndef saturate
#define saturate( a ) clamp( a, 0.0, 1.0 )
#endif
#define whiteComplement( a ) ( 1.0 - saturate( a ) )
float pow2( const in float x ) { return x*x; }
vec3 pow2( const in vec3 x ) { return x*x; }
float pow3( const in float x ) { return x*x*x; }
float pow4( const in float x ) { float x2 = x*x; return x2*x2; }
float max3( const in vec3 v ) { return max( max( v.x, v.y ), v.z ); }
float average( const in vec3 v ) { return dot( v, vec3( 0.3333333 ) ); }
highp float rand( const in vec2 uv ) {
	const highp float a = 12.9898, b = 78.233, c = 43758.5453;
	highp float dt = dot( uv.xy, vec2( a,b ) ), sn = mod( dt, PI );
	return fract( sin( sn ) * c );
}
#ifdef HIGH_PRECISION
	float precisionSafeLength( vec3 v ) { return length( v ); }
#else
	float precisionSafeLength( vec3 v ) {
		float maxComponent = max3( abs( v ) );
		return length( v / maxComponent ) * maxComponent;
	}
#endif
struct IncidentLight {
	vec3 color;
	vec3 direction;
	bool visible;
};
struct ReflectedLight {
	vec3 directDiffuse;
	vec3 directSpecular;
	vec3 indirectDiffuse;
	vec3 indirectSpecular;
};
#ifdef USE_ALPHAHASH
	varying vec3 vPosition;
#endif
vec3 transformDirection( in vec3 dir, in mat4 matrix ) {
	return normalize( ( matrix * vec4( dir, 0.0 ) ).xyz );
}
#define inverseTransformDirection transformDirectionByInverseViewMatrix
vec3 transformNormalByInverseViewMatrix( in vec3 normal, in mat4 viewMatrix ) {
	return normalize( ( vec4( normal, 0.0 ) * viewMatrix ).xyz );
}
vec3 transformDirectionByInverseViewMatrix( in vec3 dir, in mat4 viewMatrix ) {
	return normalize( ( vec4( dir, 0.0 ) * viewMatrix ).xyz );
}
bool isPerspectiveMatrix( mat4 m ) {
	return m[ 2 ][ 3 ] == - 1.0;
}
vec2 equirectUv( in vec3 dir ) {
	float u = atan( dir.z, dir.x ) * RECIPROCAL_PI2 + 0.5;
	float v = asin( clamp( dir.y, - 1.0, 1.0 ) ) * RECIPROCAL_PI + 0.5;
	return vec2( u, v );
}
vec3 BRDF_Lambert( const in vec3 diffuseColor ) {
	return RECIPROCAL_PI * diffuseColor;
}
vec3 F_Schlick( const in vec3 f0, const in float f90, const in float dotVH ) {
	float fresnel = exp2( ( - 5.55473 * dotVH - 6.98316 ) * dotVH );
	return f0 * ( 1.0 - fresnel ) + ( f90 * fresnel );
}
float F_Schlick( const in float f0, const in float f90, const in float dotVH ) {
	float fresnel = exp2( ( - 5.55473 * dotVH - 6.98316 ) * dotVH );
	return f0 * ( 1.0 - fresnel ) + ( f90 * fresnel );
} // validated`,Ym=`#ifdef ENVMAP_TYPE_CUBE_UV
	#define cubeUV_minMipLevel 4.0
	#define cubeUV_minTileSize 16.0
	float getFace( vec3 direction ) {
		vec3 absDirection = abs( direction );
		float face = - 1.0;
		if ( absDirection.x > absDirection.z ) {
			if ( absDirection.x > absDirection.y )
				face = direction.x > 0.0 ? 0.0 : 3.0;
			else
				face = direction.y > 0.0 ? 1.0 : 4.0;
		} else {
			if ( absDirection.z > absDirection.y )
				face = direction.z > 0.0 ? 2.0 : 5.0;
			else
				face = direction.y > 0.0 ? 1.0 : 4.0;
		}
		return face;
	}
	vec2 getUV( vec3 direction, float face ) {
		vec2 uv;
		if ( face == 0.0 ) {
			uv = vec2( direction.z, direction.y ) / abs( direction.x );
		} else if ( face == 1.0 ) {
			uv = vec2( - direction.x, - direction.z ) / abs( direction.y );
		} else if ( face == 2.0 ) {
			uv = vec2( - direction.x, direction.y ) / abs( direction.z );
		} else if ( face == 3.0 ) {
			uv = vec2( - direction.z, direction.y ) / abs( direction.x );
		} else if ( face == 4.0 ) {
			uv = vec2( - direction.x, direction.z ) / abs( direction.y );
		} else {
			uv = vec2( direction.x, direction.y ) / abs( direction.z );
		}
		return 0.5 * ( uv + 1.0 );
	}
	vec3 bilinearCubeUV( sampler2D envMap, vec3 direction, float mipInt ) {
		float face = getFace( direction );
		float filterInt = max( cubeUV_minMipLevel - mipInt, 0.0 );
		mipInt = max( mipInt, cubeUV_minMipLevel );
		float faceSize = exp2( mipInt );
		highp vec2 uv = getUV( direction, face ) * ( faceSize - 2.0 ) + 1.0;
		if ( face > 2.0 ) {
			uv.y += faceSize;
			face -= 3.0;
		}
		uv.x += face * faceSize;
		uv.x += filterInt * 3.0 * cubeUV_minTileSize;
		uv.y += 4.0 * ( exp2( CUBEUV_MAX_MIP ) - faceSize );
		uv.x *= CUBEUV_TEXEL_WIDTH;
		uv.y *= CUBEUV_TEXEL_HEIGHT;
		#ifdef texture2DGradEXT
			return texture2DGradEXT( envMap, uv, vec2( 0.0 ), vec2( 0.0 ) ).rgb;
		#else
			return texture2D( envMap, uv ).rgb;
		#endif
	}
	#define cubeUV_r0 1.0
	#define cubeUV_m0 - 2.0
	#define cubeUV_r1 0.8
	#define cubeUV_m1 - 1.0
	#define cubeUV_r4 0.4
	#define cubeUV_m4 2.0
	#define cubeUV_r5 0.305
	#define cubeUV_m5 3.0
	#define cubeUV_r6 0.21
	#define cubeUV_m6 4.0
	float roughnessToMip( float roughness ) {
		float mip = 0.0;
		if ( roughness >= cubeUV_r1 ) {
			mip = ( cubeUV_r0 - roughness ) * ( cubeUV_m1 - cubeUV_m0 ) / ( cubeUV_r0 - cubeUV_r1 ) + cubeUV_m0;
		} else if ( roughness >= cubeUV_r4 ) {
			mip = ( cubeUV_r1 - roughness ) * ( cubeUV_m4 - cubeUV_m1 ) / ( cubeUV_r1 - cubeUV_r4 ) + cubeUV_m1;
		} else if ( roughness >= cubeUV_r5 ) {
			mip = ( cubeUV_r4 - roughness ) * ( cubeUV_m5 - cubeUV_m4 ) / ( cubeUV_r4 - cubeUV_r5 ) + cubeUV_m4;
		} else if ( roughness >= cubeUV_r6 ) {
			mip = ( cubeUV_r5 - roughness ) * ( cubeUV_m6 - cubeUV_m5 ) / ( cubeUV_r5 - cubeUV_r6 ) + cubeUV_m5;
		} else {
			mip = - 2.0 * log2( 1.16 * roughness );		}
		return mip;
	}
	vec4 textureCubeUV( sampler2D envMap, vec3 sampleDir, float roughness ) {
		float mip = clamp( roughnessToMip( roughness ), cubeUV_m0, CUBEUV_MAX_MIP );
		float mipF = fract( mip );
		float mipInt = floor( mip );
		vec3 color0 = bilinearCubeUV( envMap, sampleDir, mipInt );
		if ( mipF == 0.0 ) {
			return vec4( color0, 1.0 );
		} else {
			vec3 color1 = bilinearCubeUV( envMap, sampleDir, mipInt + 1.0 );
			return vec4( mix( color0, color1, mipF ), 1.0 );
		}
	}
#endif`,Km=`vec3 transformedNormal = objectNormal;
#ifdef USE_TANGENT
	vec3 transformedTangent = objectTangent;
#endif
#ifdef USE_BATCHING
	mat3 bm = mat3( batchingMatrix );
	transformedNormal /= vec3( dot( bm[ 0 ], bm[ 0 ] ), dot( bm[ 1 ], bm[ 1 ] ), dot( bm[ 2 ], bm[ 2 ] ) );
	transformedNormal = bm * transformedNormal;
	#ifdef USE_TANGENT
		transformedTangent = bm * transformedTangent;
	#endif
#endif
#ifdef USE_INSTANCING
	mat3 im = mat3( instanceMatrix );
	transformedNormal /= vec3( dot( im[ 0 ], im[ 0 ] ), dot( im[ 1 ], im[ 1 ] ), dot( im[ 2 ], im[ 2 ] ) );
	transformedNormal = im * transformedNormal;
	#ifdef USE_TANGENT
		transformedTangent = im * transformedTangent;
	#endif
#endif
transformedNormal = normalMatrix * transformedNormal;
#ifdef FLIP_SIDED
	transformedNormal = - transformedNormal;
#endif
#ifdef USE_TANGENT
	transformedTangent = ( modelViewMatrix * vec4( transformedTangent, 0.0 ) ).xyz;
#endif`,Zm=`#ifdef USE_DISPLACEMENTMAP
	uniform sampler2D displacementMap;
	uniform float displacementScale;
	uniform float displacementBias;
#endif`,Jm=`#ifdef USE_DISPLACEMENTMAP
	transformed += normalize( objectNormal ) * ( texture2D( displacementMap, vDisplacementMapUv ).x * displacementScale + displacementBias );
#endif`,Qm=`#ifdef USE_EMISSIVEMAP
	vec4 emissiveColor = texture2D( emissiveMap, vEmissiveMapUv );
	#ifdef DECODE_VIDEO_TEXTURE_EMISSIVE
		emissiveColor = sRGBTransferEOTF( emissiveColor );
	#endif
	totalEmissiveRadiance *= emissiveColor.rgb;
#endif`,jm=`#ifdef USE_EMISSIVEMAP
	uniform sampler2D emissiveMap;
#endif`,eg="gl_FragColor = linearToOutputTexel( gl_FragColor );",tg=`vec4 LinearTransferOETF( in vec4 value ) {
	return value;
}
vec4 sRGBTransferEOTF( in vec4 value ) {
	return vec4( mix( pow( value.rgb * 0.9478672986 + vec3( 0.0521327014 ), vec3( 2.4 ) ), value.rgb * 0.0773993808, vec3( lessThanEqual( value.rgb, vec3( 0.04045 ) ) ) ), value.a );
}
vec4 sRGBTransferOETF( in vec4 value ) {
	return vec4( mix( pow( value.rgb, vec3( 0.41666 ) ) * 1.055 - vec3( 0.055 ), value.rgb * 12.92, vec3( lessThanEqual( value.rgb, vec3( 0.0031308 ) ) ) ), value.a );
}`,ng=`#ifdef USE_ENVMAP
	#ifdef ENV_WORLDPOS
		vec3 cameraToFrag;
		if ( isOrthographic ) {
			cameraToFrag = normalize( vec3( - viewMatrix[ 0 ][ 2 ], - viewMatrix[ 1 ][ 2 ], - viewMatrix[ 2 ][ 2 ] ) );
		} else {
			cameraToFrag = normalize( vWorldPosition - cameraPosition );
		}
		vec3 worldNormal = transformNormalByInverseViewMatrix( normal, viewMatrix );
		#ifdef ENVMAP_MODE_REFLECTION
			vec3 reflectVec = reflect( cameraToFrag, worldNormal );
		#else
			vec3 reflectVec = refract( cameraToFrag, worldNormal, refractionRatio );
		#endif
	#else
		vec3 reflectVec = vReflect;
	#endif
	#ifdef ENVMAP_TYPE_CUBE
		vec4 envColor = textureCube( envMap, envMapRotation * reflectVec );
		#ifdef ENVMAP_BLENDING_MULTIPLY
			outgoingLight = mix( outgoingLight, outgoingLight * envColor.xyz, specularStrength * reflectivity );
		#elif defined( ENVMAP_BLENDING_MIX )
			outgoingLight = mix( outgoingLight, envColor.xyz, specularStrength * reflectivity );
		#elif defined( ENVMAP_BLENDING_ADD )
			outgoingLight += envColor.xyz * specularStrength * reflectivity;
		#endif
	#endif
#endif`,ig=`#ifdef USE_ENVMAP
	uniform float envMapIntensity;
	uniform mat3 envMapRotation;
	#ifdef ENVMAP_TYPE_CUBE
		uniform samplerCube envMap;
	#else
		uniform sampler2D envMap;
	#endif
#endif`,sg=`#ifdef USE_ENVMAP
	uniform float reflectivity;
	#if defined( USE_BUMPMAP ) || defined( USE_NORMALMAP ) || defined( PHONG ) || defined( LAMBERT )
		#define ENV_WORLDPOS
	#endif
	#ifdef ENV_WORLDPOS
		varying vec3 vWorldPosition;
		uniform float refractionRatio;
	#else
		varying vec3 vReflect;
	#endif
#endif`,rg=`#ifdef USE_ENVMAP
	#if defined( USE_BUMPMAP ) || defined( USE_NORMALMAP ) || defined( PHONG ) || defined( LAMBERT )
		#define ENV_WORLDPOS
	#endif
	#ifdef ENV_WORLDPOS
		
		varying vec3 vWorldPosition;
	#else
		varying vec3 vReflect;
		uniform float refractionRatio;
	#endif
#endif`,ag=`#ifdef USE_ENVMAP
	#ifdef ENV_WORLDPOS
		vWorldPosition = worldPosition.xyz;
	#else
		vec3 cameraToVertex;
		if ( isOrthographic ) {
			cameraToVertex = normalize( vec3( - viewMatrix[ 0 ][ 2 ], - viewMatrix[ 1 ][ 2 ], - viewMatrix[ 2 ][ 2 ] ) );
		} else {
			cameraToVertex = normalize( worldPosition.xyz - cameraPosition );
		}
		vec3 worldNormal = transformNormalByInverseViewMatrix( transformedNormal, viewMatrix );
		#ifdef ENVMAP_MODE_REFLECTION
			vReflect = reflect( cameraToVertex, worldNormal );
		#else
			vReflect = refract( cameraToVertex, worldNormal, refractionRatio );
		#endif
	#endif
#endif`,og=`#ifdef USE_FOG
	vFogDepth = - mvPosition.z;
#endif`,lg=`#ifdef USE_FOG
	varying float vFogDepth;
#endif`,cg=`#ifdef USE_FOG
	#ifdef FOG_EXP2
		float fogFactor = 1.0 - exp( - fogDensity * fogDensity * vFogDepth * vFogDepth );
	#else
		float fogFactor = smoothstep( fogNear, fogFar, vFogDepth );
	#endif
	gl_FragColor.rgb = mix( gl_FragColor.rgb, fogColor, fogFactor );
#endif`,dg=`#ifdef USE_FOG
	uniform vec3 fogColor;
	varying float vFogDepth;
	#ifdef FOG_EXP2
		uniform float fogDensity;
	#else
		uniform float fogNear;
		uniform float fogFar;
	#endif
#endif`,ug=`#ifdef USE_GRADIENTMAP
	uniform sampler2D gradientMap;
#endif
vec3 getGradientIrradiance( vec3 normal, vec3 lightDirection ) {
	float dotNL = dot( normal, lightDirection );
	vec2 coord = vec2( dotNL * 0.5 + 0.5, 0.0 );
	#ifdef USE_GRADIENTMAP
		return vec3( texture2D( gradientMap, coord ).r );
	#else
		vec2 fw = fwidth( coord ) * 0.5;
		return mix( vec3( 0.7 ), vec3( 1.0 ), smoothstep( 0.7 - fw.x, 0.7 + fw.x, coord.x ) );
	#endif
}`,hg=`#ifdef USE_LIGHTMAP
	uniform sampler2D lightMap;
	uniform float lightMapIntensity;
#endif`,fg=`LambertMaterial material;
material.diffuseColor = diffuseColor.rgb;
material.specularStrength = specularStrength;`,pg=`varying vec3 vViewPosition;
struct LambertMaterial {
	vec3 diffuseColor;
	float specularStrength;
};
void RE_Direct_Lambert( const in IncidentLight directLight, const in vec3 geometryPosition, const in vec3 geometryNormal, const in vec3 geometryViewDir, const in vec3 geometryClearcoatNormal, const in LambertMaterial material, inout ReflectedLight reflectedLight ) {
	float dotNL = saturate( dot( geometryNormal, directLight.direction ) );
	vec3 irradiance = dotNL * directLight.color;
	reflectedLight.directDiffuse += irradiance * BRDF_Lambert( material.diffuseColor );
}
void RE_IndirectDiffuse_Lambert( const in vec3 irradiance, const in vec3 geometryPosition, const in vec3 geometryNormal, const in vec3 geometryViewDir, const in vec3 geometryClearcoatNormal, const in LambertMaterial material, inout ReflectedLight reflectedLight ) {
	reflectedLight.indirectDiffuse += irradiance * BRDF_Lambert( material.diffuseColor );
}
#define RE_Direct				RE_Direct_Lambert
#define RE_IndirectDiffuse		RE_IndirectDiffuse_Lambert`,mg=`uniform bool receiveShadow;
uniform vec3 ambientLightColor;
#if defined( USE_LIGHT_PROBES )
	uniform vec3 lightProbe[ 9 ];
#endif
vec3 shGetIrradianceAt( in vec3 normal, in vec3 shCoefficients[ 9 ] ) {
	float x = normal.x, y = normal.y, z = normal.z;
	vec3 result = shCoefficients[ 0 ] * 0.886227;
	result += shCoefficients[ 1 ] * 2.0 * 0.511664 * y;
	result += shCoefficients[ 2 ] * 2.0 * 0.511664 * z;
	result += shCoefficients[ 3 ] * 2.0 * 0.511664 * x;
	result += shCoefficients[ 4 ] * 2.0 * 0.429043 * x * y;
	result += shCoefficients[ 5 ] * 2.0 * 0.429043 * y * z;
	result += shCoefficients[ 6 ] * ( 0.743125 * z * z - 0.247708 );
	result += shCoefficients[ 7 ] * 2.0 * 0.429043 * x * z;
	result += shCoefficients[ 8 ] * 0.429043 * ( x * x - y * y );
	return result;
}
vec3 getLightProbeIrradiance( const in vec3 lightProbe[ 9 ], const in vec3 normal ) {
	vec3 worldNormal = transformNormalByInverseViewMatrix( normal, viewMatrix );
	vec3 irradiance = shGetIrradianceAt( worldNormal, lightProbe );
	return irradiance;
}
vec3 getAmbientLightIrradiance( const in vec3 ambientLightColor ) {
	vec3 irradiance = ambientLightColor;
	return irradiance;
}
float getDistanceAttenuation( const in float lightDistance, const in float cutoffDistance, const in float decayExponent ) {
	float distanceFalloff = 1.0 / max( pow( lightDistance, decayExponent ), 0.01 );
	if ( cutoffDistance > 0.0 ) {
		distanceFalloff *= pow2( saturate( 1.0 - pow4( lightDistance / cutoffDistance ) ) );
	}
	return distanceFalloff;
}
float getSpotAttenuation( const in float coneCosine, const in float penumbraCosine, const in float angleCosine ) {
	return smoothstep( coneCosine, penumbraCosine, angleCosine );
}
#if NUM_DIR_LIGHTS > 0
	struct DirectionalLight {
		vec3 direction;
		vec3 color;
	};
	uniform DirectionalLight directionalLights[ NUM_DIR_LIGHTS ];
	void getDirectionalLightInfo( const in DirectionalLight directionalLight, out IncidentLight light ) {
		light.color = directionalLight.color;
		light.direction = directionalLight.direction;
		light.visible = true;
	}
#endif
#if NUM_POINT_LIGHTS > 0
	struct PointLight {
		vec3 position;
		vec3 color;
		float distance;
		float decay;
	};
	uniform PointLight pointLights[ NUM_POINT_LIGHTS ];
	void getPointLightInfo( const in PointLight pointLight, const in vec3 geometryPosition, out IncidentLight light ) {
		vec3 lVector = pointLight.position - geometryPosition;
		light.direction = normalize( lVector );
		float lightDistance = length( lVector );
		light.color = pointLight.color;
		light.color *= getDistanceAttenuation( lightDistance, pointLight.distance, pointLight.decay );
		light.visible = ( light.color != vec3( 0.0 ) );
	}
#endif
#if NUM_SPOT_LIGHTS > 0
	struct SpotLight {
		vec3 position;
		vec3 direction;
		vec3 color;
		float distance;
		float decay;
		float coneCos;
		float penumbraCos;
	};
	uniform SpotLight spotLights[ NUM_SPOT_LIGHTS ];
	void getSpotLightInfo( const in SpotLight spotLight, const in vec3 geometryPosition, out IncidentLight light ) {
		vec3 lVector = spotLight.position - geometryPosition;
		light.direction = normalize( lVector );
		float angleCos = dot( light.direction, spotLight.direction );
		float spotAttenuation = getSpotAttenuation( spotLight.coneCos, spotLight.penumbraCos, angleCos );
		if ( spotAttenuation > 0.0 ) {
			float lightDistance = length( lVector );
			light.color = spotLight.color * spotAttenuation;
			light.color *= getDistanceAttenuation( lightDistance, spotLight.distance, spotLight.decay );
			light.visible = ( light.color != vec3( 0.0 ) );
		} else {
			light.color = vec3( 0.0 );
			light.visible = false;
		}
	}
#endif
#if NUM_RECT_AREA_LIGHTS > 0
	struct RectAreaLight {
		vec3 color;
		vec3 position;
		vec3 halfWidth;
		vec3 halfHeight;
	};
	uniform sampler2D ltc_1;	uniform sampler2D ltc_2;
	uniform RectAreaLight rectAreaLights[ NUM_RECT_AREA_LIGHTS ];
#endif
#if NUM_HEMI_LIGHTS > 0
	struct HemisphereLight {
		vec3 direction;
		vec3 skyColor;
		vec3 groundColor;
	};
	uniform HemisphereLight hemisphereLights[ NUM_HEMI_LIGHTS ];
	vec3 getHemisphereLightIrradiance( const in HemisphereLight hemiLight, const in vec3 normal ) {
		float dotNL = dot( normal, hemiLight.direction );
		float hemiDiffuseWeight = 0.5 * dotNL + 0.5;
		vec3 irradiance = mix( hemiLight.groundColor, hemiLight.skyColor, hemiDiffuseWeight );
		return irradiance;
	}
#endif
#include <lightprobes_pars_fragment>`,gg=`#ifdef USE_ENVMAP
	vec3 getIBLIrradiance( const in vec3 normal ) {
		#ifdef ENVMAP_TYPE_CUBE_UV
			vec3 worldNormal = transformNormalByInverseViewMatrix( normal, viewMatrix );
			vec4 envMapColor = textureCubeUV( envMap, envMapRotation * worldNormal, 1.0 );
			return PI * envMapColor.rgb * envMapIntensity;
		#else
			return vec3( 0.0 );
		#endif
	}
	vec3 getIBLRadiance( const in vec3 viewDir, const in vec3 normal, const in float roughness ) {
		#ifdef ENVMAP_TYPE_CUBE_UV
			vec3 reflectVec = reflect( - viewDir, normal );
			reflectVec = normalize( mix( reflectVec, normal, pow4( roughness ) ) );
			reflectVec = transformDirectionByInverseViewMatrix( reflectVec, viewMatrix );
			vec4 envMapColor = textureCubeUV( envMap, envMapRotation * reflectVec, roughness );
			return envMapColor.rgb * envMapIntensity;
		#else
			return vec3( 0.0 );
		#endif
	}
	#ifdef USE_ANISOTROPY
		vec3 getIBLAnisotropyRadiance( const in vec3 viewDir, const in vec3 normal, const in float roughness, const in vec3 bitangent, const in float anisotropy ) {
			#ifdef ENVMAP_TYPE_CUBE_UV
				vec3 bentNormal = cross( bitangent, viewDir );
				bentNormal = normalize( cross( bentNormal, bitangent ) );
				bentNormal = normalize( mix( bentNormal, normal, pow2( pow2( 1.0 - anisotropy * ( 1.0 - roughness ) ) ) ) );
				return getIBLRadiance( viewDir, bentNormal, roughness );
			#else
				return vec3( 0.0 );
			#endif
		}
	#endif
#endif`,_g=`ToonMaterial material;
material.diffuseColor = diffuseColor.rgb;`,vg=`varying vec3 vViewPosition;
struct ToonMaterial {
	vec3 diffuseColor;
};
void RE_Direct_Toon( const in IncidentLight directLight, const in vec3 geometryPosition, const in vec3 geometryNormal, const in vec3 geometryViewDir, const in vec3 geometryClearcoatNormal, const in ToonMaterial material, inout ReflectedLight reflectedLight ) {
	vec3 irradiance = getGradientIrradiance( geometryNormal, directLight.direction ) * directLight.color;
	reflectedLight.directDiffuse += irradiance * BRDF_Lambert( material.diffuseColor );
}
void RE_IndirectDiffuse_Toon( const in vec3 irradiance, const in vec3 geometryPosition, const in vec3 geometryNormal, const in vec3 geometryViewDir, const in vec3 geometryClearcoatNormal, const in ToonMaterial material, inout ReflectedLight reflectedLight ) {
	reflectedLight.indirectDiffuse += irradiance * BRDF_Lambert( material.diffuseColor );
}
#define RE_Direct				RE_Direct_Toon
#define RE_IndirectDiffuse		RE_IndirectDiffuse_Toon`,xg=`BlinnPhongMaterial material;
material.diffuseColor = diffuseColor.rgb;
material.specularColor = specular;
material.specularShininess = shininess;
material.specularStrength = specularStrength;`,bg=`varying vec3 vViewPosition;
struct BlinnPhongMaterial {
	vec3 diffuseColor;
	vec3 specularColor;
	float specularShininess;
	float specularStrength;
};
void RE_Direct_BlinnPhong( const in IncidentLight directLight, const in vec3 geometryPosition, const in vec3 geometryNormal, const in vec3 geometryViewDir, const in vec3 geometryClearcoatNormal, const in BlinnPhongMaterial material, inout ReflectedLight reflectedLight ) {
	float dotNL = saturate( dot( geometryNormal, directLight.direction ) );
	vec3 irradiance = dotNL * directLight.color;
	reflectedLight.directDiffuse += irradiance * BRDF_Lambert( material.diffuseColor );
	reflectedLight.directSpecular += irradiance * BRDF_BlinnPhong( directLight.direction, geometryViewDir, geometryNormal, material.specularColor, material.specularShininess ) * material.specularStrength;
}
void RE_IndirectDiffuse_BlinnPhong( const in vec3 irradiance, const in vec3 geometryPosition, const in vec3 geometryNormal, const in vec3 geometryViewDir, const in vec3 geometryClearcoatNormal, const in BlinnPhongMaterial material, inout ReflectedLight reflectedLight ) {
	reflectedLight.indirectDiffuse += irradiance * BRDF_Lambert( material.diffuseColor );
}
#define RE_Direct				RE_Direct_BlinnPhong
#define RE_IndirectDiffuse		RE_IndirectDiffuse_BlinnPhong`,yg=`PhysicalMaterial material;
material.diffuseColor = diffuseColor.rgb;
material.diffuseContribution = diffuseColor.rgb * ( 1.0 - metalnessFactor );
material.metalness = metalnessFactor;
vec3 dxy = max( abs( dFdx( nonPerturbedNormal ) ), abs( dFdy( nonPerturbedNormal ) ) );
float geometryRoughness = max( max( dxy.x, dxy.y ), dxy.z );
material.roughness = max( roughnessFactor, 0.0525 );material.roughness += geometryRoughness;
material.roughness = min( material.roughness, 1.0 );
#ifdef IOR
	material.ior = ior;
	#ifdef USE_SPECULAR
		float specularIntensityFactor = specularIntensity;
		vec3 specularColorFactor = specularColor;
		#ifdef USE_SPECULAR_COLORMAP
			specularColorFactor *= texture2D( specularColorMap, vSpecularColorMapUv ).rgb;
		#endif
		#ifdef USE_SPECULAR_INTENSITYMAP
			specularIntensityFactor *= texture2D( specularIntensityMap, vSpecularIntensityMapUv ).a;
		#endif
		material.specularF90 = mix( specularIntensityFactor, 1.0, metalnessFactor );
	#else
		float specularIntensityFactor = 1.0;
		vec3 specularColorFactor = vec3( 1.0 );
		material.specularF90 = 1.0;
	#endif
	material.specularColor = min( pow2( ( material.ior - 1.0 ) / ( material.ior + 1.0 ) ) * specularColorFactor, vec3( 1.0 ) ) * specularIntensityFactor;
	material.specularColorBlended = mix( material.specularColor, diffuseColor.rgb, metalnessFactor );
#else
	material.specularColor = vec3( 0.04 );
	material.specularColorBlended = mix( material.specularColor, diffuseColor.rgb, metalnessFactor );
	material.specularF90 = 1.0;
#endif
#ifdef USE_CLEARCOAT
	material.clearcoat = clearcoat;
	material.clearcoatRoughness = clearcoatRoughness;
	material.clearcoatF0 = vec3( 0.04 );
	material.clearcoatF90 = 1.0;
	#ifdef USE_CLEARCOATMAP
		material.clearcoat *= texture2D( clearcoatMap, vClearcoatMapUv ).x;
	#endif
	#ifdef USE_CLEARCOAT_ROUGHNESSMAP
		material.clearcoatRoughness *= texture2D( clearcoatRoughnessMap, vClearcoatRoughnessMapUv ).y;
	#endif
	material.clearcoat = saturate( material.clearcoat );	material.clearcoatRoughness = max( material.clearcoatRoughness, 0.0525 );
	material.clearcoatRoughness += geometryRoughness;
	material.clearcoatRoughness = min( material.clearcoatRoughness, 1.0 );
#endif
#ifdef USE_DISPERSION
	material.dispersion = dispersion;
#endif
#ifdef USE_IRIDESCENCE
	material.iridescence = iridescence;
	material.iridescenceIOR = iridescenceIOR;
	#ifdef USE_IRIDESCENCEMAP
		material.iridescence *= texture2D( iridescenceMap, vIridescenceMapUv ).r;
	#endif
	#ifdef USE_IRIDESCENCE_THICKNESSMAP
		material.iridescenceThickness = (iridescenceThicknessMaximum - iridescenceThicknessMinimum) * texture2D( iridescenceThicknessMap, vIridescenceThicknessMapUv ).g + iridescenceThicknessMinimum;
	#else
		material.iridescenceThickness = iridescenceThicknessMaximum;
	#endif
#endif
#ifdef USE_SHEEN
	material.sheenColor = sheenColor;
	#ifdef USE_SHEEN_COLORMAP
		material.sheenColor *= texture2D( sheenColorMap, vSheenColorMapUv ).rgb;
	#endif
	material.sheenRoughness = clamp( sheenRoughness, 0.0001, 1.0 );
	#ifdef USE_SHEEN_ROUGHNESSMAP
		material.sheenRoughness *= texture2D( sheenRoughnessMap, vSheenRoughnessMapUv ).a;
	#endif
#endif
#ifdef USE_ANISOTROPY
	#ifdef USE_ANISOTROPYMAP
		mat2 anisotropyMat = mat2( anisotropyVector.x, anisotropyVector.y, - anisotropyVector.y, anisotropyVector.x );
		vec3 anisotropyPolar = texture2D( anisotropyMap, vAnisotropyMapUv ).rgb;
		vec2 anisotropyV = anisotropyMat * normalize( 2.0 * anisotropyPolar.rg - vec2( 1.0 ) ) * anisotropyPolar.b;
	#else
		vec2 anisotropyV = anisotropyVector;
	#endif
	material.anisotropy = length( anisotropyV );
	if( material.anisotropy == 0.0 ) {
		anisotropyV = vec2( 1.0, 0.0 );
	} else {
		anisotropyV /= material.anisotropy;
		material.anisotropy = saturate( material.anisotropy );
	}
	material.alphaT = mix( pow2( material.roughness ), 1.0, pow2( material.anisotropy ) );
	material.anisotropyT = tbn[ 0 ] * anisotropyV.x + tbn[ 1 ] * anisotropyV.y;
	material.anisotropyB = tbn[ 1 ] * anisotropyV.x - tbn[ 0 ] * anisotropyV.y;
#endif`,Mg=`uniform sampler2D dfgLUT;
struct PhysicalMaterial {
	vec3 diffuseColor;
	vec3 diffuseContribution;
	vec3 specularColor;
	vec3 specularColorBlended;
	float roughness;
	float metalness;
	float specularF90;
	float dispersion;
	#ifdef USE_CLEARCOAT
		float clearcoat;
		float clearcoatRoughness;
		vec3 clearcoatF0;
		float clearcoatF90;
	#endif
	#ifdef USE_IRIDESCENCE
		float iridescence;
		float iridescenceIOR;
		float iridescenceThickness;
		vec3 iridescenceFresnel;
		vec3 iridescenceF0;
		vec3 iridescenceFresnelDielectric;
		vec3 iridescenceFresnelMetallic;
	#endif
	#ifdef USE_SHEEN
		vec3 sheenColor;
		float sheenRoughness;
	#endif
	#ifdef IOR
		float ior;
	#endif
	#ifdef USE_TRANSMISSION
		float transmission;
		float transmissionAlpha;
		float thickness;
		float attenuationDistance;
		vec3 attenuationColor;
	#endif
	#ifdef USE_ANISOTROPY
		float anisotropy;
		float alphaT;
		vec3 anisotropyT;
		vec3 anisotropyB;
	#endif
};
vec3 clearcoatSpecularDirect = vec3( 0.0 );
vec3 clearcoatSpecularIndirect = vec3( 0.0 );
vec3 sheenSpecularDirect = vec3( 0.0 );
vec3 sheenSpecularIndirect = vec3(0.0 );
vec3 Schlick_to_F0( const in vec3 f, const in float f90, const in float dotVH ) {
    float x = clamp( 1.0 - dotVH, 0.0, 1.0 );
    float x2 = x * x;
    float x5 = clamp( x * x2 * x2, 0.0, 0.9999 );
    return ( f - vec3( f90 ) * x5 ) / ( 1.0 - x5 );
}
float V_GGX_SmithCorrelated( const in float alpha, const in float dotNL, const in float dotNV ) {
	float a2 = pow2( alpha );
	float gv = dotNL * sqrt( a2 + ( 1.0 - a2 ) * pow2( dotNV ) );
	float gl = dotNV * sqrt( a2 + ( 1.0 - a2 ) * pow2( dotNL ) );
	return 0.5 / max( gv + gl, EPSILON );
}
float D_GGX( const in float alpha, const in float dotNH ) {
	float a2 = pow2( alpha );
	float denom = pow2( dotNH ) * ( a2 - 1.0 ) + 1.0;
	return RECIPROCAL_PI * a2 / pow2( denom );
}
#ifdef USE_ANISOTROPY
	float V_GGX_SmithCorrelated_Anisotropic( const in float alphaT, const in float alphaB, const in float dotTV, const in float dotBV, const in float dotTL, const in float dotBL, const in float dotNV, const in float dotNL ) {
		float gv = dotNL * length( vec3( alphaT * dotTV, alphaB * dotBV, dotNV ) );
		float gl = dotNV * length( vec3( alphaT * dotTL, alphaB * dotBL, dotNL ) );
		return 0.5 / max( gv + gl, EPSILON );
	}
	float D_GGX_Anisotropic( const in float alphaT, const in float alphaB, const in float dotNH, const in float dotTH, const in float dotBH ) {
		float a2 = alphaT * alphaB;
		highp vec3 v = vec3( alphaB * dotTH, alphaT * dotBH, a2 * dotNH );
		highp float v2 = dot( v, v );
		float w2 = a2 / v2;
		return RECIPROCAL_PI * a2 * pow2 ( w2 );
	}
#endif
#ifdef USE_CLEARCOAT
	vec3 BRDF_GGX_Clearcoat( const in vec3 lightDir, const in vec3 viewDir, const in vec3 normal, const in PhysicalMaterial material) {
		vec3 f0 = material.clearcoatF0;
		float f90 = material.clearcoatF90;
		float roughness = material.clearcoatRoughness;
		float alpha = pow2( roughness );
		vec3 halfDir = normalize( lightDir + viewDir );
		float dotNL = saturate( dot( normal, lightDir ) );
		float dotNV = saturate( dot( normal, viewDir ) );
		float dotNH = saturate( dot( normal, halfDir ) );
		float dotVH = saturate( dot( viewDir, halfDir ) );
		vec3 F = F_Schlick( f0, f90, dotVH );
		float V = V_GGX_SmithCorrelated( alpha, dotNL, dotNV );
		float D = D_GGX( alpha, dotNH );
		return F * ( V * D );
	}
#endif
vec3 BRDF_GGX( const in vec3 lightDir, const in vec3 viewDir, const in vec3 normal, const in PhysicalMaterial material ) {
	vec3 f0 = material.specularColorBlended;
	float f90 = material.specularF90;
	float roughness = material.roughness;
	float alpha = pow2( roughness );
	vec3 halfDir = normalize( lightDir + viewDir );
	float dotNL = saturate( dot( normal, lightDir ) );
	float dotNV = saturate( dot( normal, viewDir ) );
	float dotNH = saturate( dot( normal, halfDir ) );
	float dotVH = saturate( dot( viewDir, halfDir ) );
	vec3 F = F_Schlick( f0, f90, dotVH );
	#ifdef USE_IRIDESCENCE
		F = mix( F, material.iridescenceFresnel, material.iridescence );
	#endif
	#ifdef USE_ANISOTROPY
		float dotTL = dot( material.anisotropyT, lightDir );
		float dotTV = dot( material.anisotropyT, viewDir );
		float dotTH = dot( material.anisotropyT, halfDir );
		float dotBL = dot( material.anisotropyB, lightDir );
		float dotBV = dot( material.anisotropyB, viewDir );
		float dotBH = dot( material.anisotropyB, halfDir );
		float V = V_GGX_SmithCorrelated_Anisotropic( material.alphaT, alpha, dotTV, dotBV, dotTL, dotBL, dotNV, dotNL );
		float D = D_GGX_Anisotropic( material.alphaT, alpha, dotNH, dotTH, dotBH );
	#else
		float V = V_GGX_SmithCorrelated( alpha, dotNL, dotNV );
		float D = D_GGX( alpha, dotNH );
	#endif
	return F * ( V * D );
}
vec2 LTC_Uv( const in vec3 N, const in vec3 V, const in float roughness ) {
	const float LUT_SIZE = 64.0;
	const float LUT_SCALE = ( LUT_SIZE - 1.0 ) / LUT_SIZE;
	const float LUT_BIAS = 0.5 / LUT_SIZE;
	float dotNV = saturate( dot( N, V ) );
	vec2 uv = vec2( roughness, sqrt( 1.0 - dotNV ) );
	uv = uv * LUT_SCALE + LUT_BIAS;
	return uv;
}
float LTC_ClippedSphereFormFactor( const in vec3 f ) {
	float l = length( f );
	return max( ( l * l + f.z ) / ( l + 1.0 ), 0.0 );
}
vec3 LTC_EdgeVectorFormFactor( const in vec3 v1, const in vec3 v2 ) {
	float x = dot( v1, v2 );
	float y = abs( x );
	float a = 0.8543985 + ( 0.4965155 + 0.0145206 * y ) * y;
	float b = 3.4175940 + ( 4.1616724 + y ) * y;
	float v = a / b;
	float theta_sintheta = ( x > 0.0 ) ? v : 0.5 * inversesqrt( max( 1.0 - x * x, 1e-7 ) ) - v;
	return cross( v1, v2 ) * theta_sintheta;
}
vec3 LTC_Evaluate( const in vec3 N, const in vec3 V, const in vec3 P, const in mat3 mInv, const in vec3 rectCoords[ 4 ] ) {
	vec3 v1 = rectCoords[ 1 ] - rectCoords[ 0 ];
	vec3 v2 = rectCoords[ 3 ] - rectCoords[ 0 ];
	vec3 lightNormal = cross( v1, v2 );
	if( dot( lightNormal, P - rectCoords[ 0 ] ) < 0.0 ) return vec3( 0.0 );
	vec3 T1, T2;
	T1 = normalize( V - N * dot( V, N ) );
	T2 = - cross( N, T1 );
	mat3 mat = mInv * transpose( mat3( T1, T2, N ) );
	vec3 coords[ 4 ];
	coords[ 0 ] = mat * ( rectCoords[ 0 ] - P );
	coords[ 1 ] = mat * ( rectCoords[ 1 ] - P );
	coords[ 2 ] = mat * ( rectCoords[ 2 ] - P );
	coords[ 3 ] = mat * ( rectCoords[ 3 ] - P );
	coords[ 0 ] = normalize( coords[ 0 ] );
	coords[ 1 ] = normalize( coords[ 1 ] );
	coords[ 2 ] = normalize( coords[ 2 ] );
	coords[ 3 ] = normalize( coords[ 3 ] );
	vec3 vectorFormFactor = vec3( 0.0 );
	vectorFormFactor += LTC_EdgeVectorFormFactor( coords[ 0 ], coords[ 1 ] );
	vectorFormFactor += LTC_EdgeVectorFormFactor( coords[ 1 ], coords[ 2 ] );
	vectorFormFactor += LTC_EdgeVectorFormFactor( coords[ 2 ], coords[ 3 ] );
	vectorFormFactor += LTC_EdgeVectorFormFactor( coords[ 3 ], coords[ 0 ] );
	float result = LTC_ClippedSphereFormFactor( vectorFormFactor );
	return vec3( result );
}
#if defined( USE_SHEEN )
float D_Charlie( float roughness, float dotNH ) {
	float alpha = pow2( roughness );
	float invAlpha = 1.0 / alpha;
	float cos2h = dotNH * dotNH;
	float sin2h = max( 1.0 - cos2h, 0.0078125 );
	return ( 2.0 + invAlpha ) * pow( sin2h, invAlpha * 0.5 ) / ( 2.0 * PI );
}
float V_Neubelt( float dotNV, float dotNL ) {
	return saturate( 1.0 / ( 4.0 * ( dotNL + dotNV - dotNL * dotNV ) ) );
}
vec3 BRDF_Sheen( const in vec3 lightDir, const in vec3 viewDir, const in vec3 normal, vec3 sheenColor, const in float sheenRoughness ) {
	vec3 halfDir = normalize( lightDir + viewDir );
	float dotNL = saturate( dot( normal, lightDir ) );
	float dotNV = saturate( dot( normal, viewDir ) );
	float dotNH = saturate( dot( normal, halfDir ) );
	float D = D_Charlie( sheenRoughness, dotNH );
	float V = V_Neubelt( dotNV, dotNL );
	return sheenColor * ( D * V );
}
#endif
float IBLSheenBRDF( const in vec3 normal, const in vec3 viewDir, const in float roughness ) {
	float dotNV = saturate( dot( normal, viewDir ) );
	float r2 = roughness * roughness;
	float rInv = 1.0 / ( roughness + 0.1 );
	float a = -1.9362 + 1.0678 * roughness + 0.4573 * r2 - 0.8469 * rInv;
	float b = -0.6014 + 0.5538 * roughness - 0.4670 * r2 - 0.1255 * rInv;
	float DG = exp( a * dotNV + b );
	return saturate( DG );
}
vec3 EnvironmentBRDF( const in vec3 normal, const in vec3 viewDir, const in vec3 specularColor, const in float specularF90, const in float roughness ) {
	float dotNV = saturate( dot( normal, viewDir ) );
	vec2 fab = texture2D( dfgLUT, vec2( roughness, dotNV ) ).rg;
	return specularColor * fab.x + specularF90 * fab.y;
}
#ifdef USE_IRIDESCENCE
void computeMultiscatteringIridescence( const in vec3 normal, const in vec3 viewDir, const in vec3 specularColor, const in float specularF90, const in float iridescence, const in vec3 iridescenceF0, const in float roughness, inout vec3 singleScatter, inout vec3 multiScatter ) {
#else
void computeMultiscattering( const in vec3 normal, const in vec3 viewDir, const in vec3 specularColor, const in float specularF90, const in float roughness, inout vec3 singleScatter, inout vec3 multiScatter ) {
#endif
	float dotNV = saturate( dot( normal, viewDir ) );
	vec2 fab = texture2D( dfgLUT, vec2( roughness, dotNV ) ).rg;
	#ifdef USE_IRIDESCENCE
		vec3 Fr = mix( specularColor, iridescenceF0, iridescence );
	#else
		vec3 Fr = specularColor;
	#endif
	vec3 FssEss = Fr * fab.x + specularF90 * fab.y;
	float Ess = fab.x + fab.y;
	float Ems = 1.0 - Ess;
	vec3 Favg = Fr + ( 1.0 - Fr ) * 0.047619;	vec3 Fms = FssEss * Favg / ( 1.0 - Ems * Favg );
	singleScatter += FssEss;
	multiScatter += Fms * Ems;
}
vec3 BRDF_GGX_Multiscatter( const in vec3 lightDir, const in vec3 viewDir, const in vec3 normal, const in PhysicalMaterial material ) {
	vec3 singleScatter = BRDF_GGX( lightDir, viewDir, normal, material );
	float dotNL = saturate( dot( normal, lightDir ) );
	float dotNV = saturate( dot( normal, viewDir ) );
	vec2 dfgV = texture2D( dfgLUT, vec2( material.roughness, dotNV ) ).rg;
	vec2 dfgL = texture2D( dfgLUT, vec2( material.roughness, dotNL ) ).rg;
	vec3 FssEss_V = material.specularColorBlended * dfgV.x + material.specularF90 * dfgV.y;
	vec3 FssEss_L = material.specularColorBlended * dfgL.x + material.specularF90 * dfgL.y;
	float Ess_V = dfgV.x + dfgV.y;
	float Ess_L = dfgL.x + dfgL.y;
	float Ems_V = 1.0 - Ess_V;
	float Ems_L = 1.0 - Ess_L;
	vec3 Favg = material.specularColorBlended + ( 1.0 - material.specularColorBlended ) * 0.047619;
	vec3 Fms = FssEss_V * FssEss_L * Favg / ( 1.0 - Ems_V * Ems_L * Favg + EPSILON );
	float compensationFactor = Ems_V * Ems_L;
	vec3 multiScatter = Fms * compensationFactor;
	return singleScatter + multiScatter;
}
#if NUM_RECT_AREA_LIGHTS > 0
	void RE_Direct_RectArea_Physical( const in RectAreaLight rectAreaLight, const in vec3 geometryPosition, const in vec3 geometryNormal, const in vec3 geometryViewDir, const in vec3 geometryClearcoatNormal, const in PhysicalMaterial material, inout ReflectedLight reflectedLight ) {
		vec3 normal = geometryNormal;
		vec3 viewDir = geometryViewDir;
		vec3 position = geometryPosition;
		vec3 lightPos = rectAreaLight.position;
		vec3 halfWidth = rectAreaLight.halfWidth;
		vec3 halfHeight = rectAreaLight.halfHeight;
		vec3 lightColor = rectAreaLight.color;
		float roughness = material.roughness;
		vec3 rectCoords[ 4 ];
		rectCoords[ 0 ] = lightPos + halfWidth - halfHeight;		rectCoords[ 1 ] = lightPos - halfWidth - halfHeight;
		rectCoords[ 2 ] = lightPos - halfWidth + halfHeight;
		rectCoords[ 3 ] = lightPos + halfWidth + halfHeight;
		vec2 uv = LTC_Uv( normal, viewDir, roughness );
		vec4 t1 = texture2D( ltc_1, uv );
		vec4 t2 = texture2D( ltc_2, uv );
		mat3 mInv = mat3(
			vec3( t1.x, 0, t1.y ),
			vec3(    0, 1,    0 ),
			vec3( t1.z, 0, t1.w )
		);
		vec3 fresnel = ( material.specularColorBlended * t2.x + ( material.specularF90 - material.specularColorBlended ) * t2.y );
		reflectedLight.directSpecular += lightColor * fresnel * LTC_Evaluate( normal, viewDir, position, mInv, rectCoords );
		reflectedLight.directDiffuse += lightColor * material.diffuseContribution * LTC_Evaluate( normal, viewDir, position, mat3( 1.0 ), rectCoords );
		#ifdef USE_CLEARCOAT
			vec3 Ncc = geometryClearcoatNormal;
			vec2 uvClearcoat = LTC_Uv( Ncc, viewDir, material.clearcoatRoughness );
			vec4 t1Clearcoat = texture2D( ltc_1, uvClearcoat );
			vec4 t2Clearcoat = texture2D( ltc_2, uvClearcoat );
			mat3 mInvClearcoat = mat3(
				vec3( t1Clearcoat.x, 0, t1Clearcoat.y ),
				vec3(             0, 1,             0 ),
				vec3( t1Clearcoat.z, 0, t1Clearcoat.w )
			);
			vec3 fresnelClearcoat = material.clearcoatF0 * t2Clearcoat.x + ( material.clearcoatF90 - material.clearcoatF0 ) * t2Clearcoat.y;
			clearcoatSpecularDirect += lightColor * fresnelClearcoat * LTC_Evaluate( Ncc, viewDir, position, mInvClearcoat, rectCoords );
		#endif
	}
#endif
void RE_Direct_Physical( const in IncidentLight directLight, const in vec3 geometryPosition, const in vec3 geometryNormal, const in vec3 geometryViewDir, const in vec3 geometryClearcoatNormal, const in PhysicalMaterial material, inout ReflectedLight reflectedLight ) {
	float dotNL = saturate( dot( geometryNormal, directLight.direction ) );
	vec3 irradiance = dotNL * directLight.color;
	#ifdef USE_CLEARCOAT
		float dotNLcc = saturate( dot( geometryClearcoatNormal, directLight.direction ) );
		vec3 ccIrradiance = dotNLcc * directLight.color;
		clearcoatSpecularDirect += ccIrradiance * BRDF_GGX_Clearcoat( directLight.direction, geometryViewDir, geometryClearcoatNormal, material );
	#endif
	#ifdef USE_SHEEN
 
 		sheenSpecularDirect += irradiance * BRDF_Sheen( directLight.direction, geometryViewDir, geometryNormal, material.sheenColor, material.sheenRoughness );
 
 		float sheenAlbedoV = IBLSheenBRDF( geometryNormal, geometryViewDir, material.sheenRoughness );
 		float sheenAlbedoL = IBLSheenBRDF( geometryNormal, directLight.direction, material.sheenRoughness );
 
 		float sheenEnergyComp = 1.0 - max3( material.sheenColor ) * max( sheenAlbedoV, sheenAlbedoL );
 
 		irradiance *= sheenEnergyComp;
 
 	#endif
	reflectedLight.directSpecular += irradiance * BRDF_GGX_Multiscatter( directLight.direction, geometryViewDir, geometryNormal, material );
	reflectedLight.directDiffuse += irradiance * BRDF_Lambert( material.diffuseContribution );
}
void RE_IndirectDiffuse_Physical( const in vec3 irradiance, const in vec3 geometryPosition, const in vec3 geometryNormal, const in vec3 geometryViewDir, const in vec3 geometryClearcoatNormal, const in PhysicalMaterial material, inout ReflectedLight reflectedLight ) {
	vec3 diffuse = irradiance * BRDF_Lambert( material.diffuseContribution );
	#ifdef USE_SHEEN
		float sheenAlbedo = IBLSheenBRDF( geometryNormal, geometryViewDir, material.sheenRoughness );
		float sheenEnergyComp = 1.0 - max3( material.sheenColor ) * sheenAlbedo;
		diffuse *= sheenEnergyComp;
	#endif
	reflectedLight.indirectDiffuse += diffuse;
}
void RE_IndirectSpecular_Physical( const in vec3 radiance, const in vec3 irradiance, const in vec3 clearcoatRadiance, const in vec3 geometryPosition, const in vec3 geometryNormal, const in vec3 geometryViewDir, const in vec3 geometryClearcoatNormal, const in PhysicalMaterial material, inout ReflectedLight reflectedLight) {
	#ifdef USE_CLEARCOAT
		clearcoatSpecularIndirect += clearcoatRadiance * EnvironmentBRDF( geometryClearcoatNormal, geometryViewDir, material.clearcoatF0, material.clearcoatF90, material.clearcoatRoughness );
	#endif
	#ifdef USE_SHEEN
		sheenSpecularIndirect += irradiance * material.sheenColor * IBLSheenBRDF( geometryNormal, geometryViewDir, material.sheenRoughness ) * RECIPROCAL_PI;
 	#endif
	vec3 singleScatteringDielectric = vec3( 0.0 );
	vec3 multiScatteringDielectric = vec3( 0.0 );
	vec3 singleScatteringMetallic = vec3( 0.0 );
	vec3 multiScatteringMetallic = vec3( 0.0 );
	#ifdef USE_IRIDESCENCE
		computeMultiscatteringIridescence( geometryNormal, geometryViewDir, material.specularColor, material.specularF90, material.iridescence, material.iridescenceFresnelDielectric, material.roughness, singleScatteringDielectric, multiScatteringDielectric );
		computeMultiscatteringIridescence( geometryNormal, geometryViewDir, material.diffuseColor, material.specularF90, material.iridescence, material.iridescenceFresnelMetallic, material.roughness, singleScatteringMetallic, multiScatteringMetallic );
	#else
		computeMultiscattering( geometryNormal, geometryViewDir, material.specularColor, material.specularF90, material.roughness, singleScatteringDielectric, multiScatteringDielectric );
		computeMultiscattering( geometryNormal, geometryViewDir, material.diffuseColor, material.specularF90, material.roughness, singleScatteringMetallic, multiScatteringMetallic );
	#endif
	vec3 singleScattering = mix( singleScatteringDielectric, singleScatteringMetallic, material.metalness );
	vec3 multiScattering = mix( multiScatteringDielectric, multiScatteringMetallic, material.metalness );
	vec3 totalScatteringDielectric = singleScatteringDielectric + multiScatteringDielectric;
	vec3 diffuse = material.diffuseContribution * ( 1.0 - totalScatteringDielectric );
	vec3 cosineWeightedIrradiance = irradiance * RECIPROCAL_PI;
	vec3 indirectSpecular = radiance * singleScattering;
	indirectSpecular += multiScattering * cosineWeightedIrradiance;
	vec3 indirectDiffuse = diffuse * cosineWeightedIrradiance;
	#ifdef USE_SHEEN
		float sheenAlbedo = IBLSheenBRDF( geometryNormal, geometryViewDir, material.sheenRoughness );
		float sheenEnergyComp = 1.0 - max3( material.sheenColor ) * sheenAlbedo;
		indirectSpecular *= sheenEnergyComp;
		indirectDiffuse *= sheenEnergyComp;
	#endif
	reflectedLight.indirectSpecular += indirectSpecular;
	reflectedLight.indirectDiffuse += indirectDiffuse;
}
#define RE_Direct				RE_Direct_Physical
#define RE_Direct_RectArea		RE_Direct_RectArea_Physical
#define RE_IndirectDiffuse		RE_IndirectDiffuse_Physical
#define RE_IndirectSpecular		RE_IndirectSpecular_Physical
float computeSpecularOcclusion( const in float dotNV, const in float ambientOcclusion, const in float roughness ) {
	return saturate( pow( dotNV + ambientOcclusion, exp2( - 16.0 * roughness - 1.0 ) ) - 1.0 + ambientOcclusion );
}`,Sg=`
vec3 geometryPosition = - vViewPosition;
vec3 geometryNormal = normal;
vec3 geometryViewDir = ( isOrthographic ) ? vec3( 0, 0, 1 ) : normalize( vViewPosition );
vec3 geometryClearcoatNormal = vec3( 0.0 );
#ifdef USE_CLEARCOAT
	geometryClearcoatNormal = clearcoatNormal;
#endif
#ifdef USE_IRIDESCENCE
	float dotNVi = saturate( dot( normal, geometryViewDir ) );
	if ( material.iridescenceThickness == 0.0 ) {
		material.iridescence = 0.0;
	} else {
		material.iridescence = saturate( material.iridescence );
	}
	if ( material.iridescence > 0.0 ) {
		material.iridescenceFresnelDielectric = evalIridescence( 1.0, material.iridescenceIOR, dotNVi, material.iridescenceThickness, material.specularColor );
		material.iridescenceFresnelMetallic = evalIridescence( 1.0, material.iridescenceIOR, dotNVi, material.iridescenceThickness, material.diffuseColor );
		material.iridescenceFresnel = mix( material.iridescenceFresnelDielectric, material.iridescenceFresnelMetallic, material.metalness );
		material.iridescenceF0 = Schlick_to_F0( material.iridescenceFresnel, 1.0, dotNVi );
	}
#endif
IncidentLight directLight;
#if ( NUM_POINT_LIGHTS > 0 ) && defined( RE_Direct )
	PointLight pointLight;
	#if defined( USE_SHADOWMAP ) && NUM_POINT_LIGHT_SHADOWS > 0
	PointLightShadow pointLightShadow;
	#endif
	#pragma unroll_loop_start
	for ( int i = 0; i < NUM_POINT_LIGHTS; i ++ ) {
		pointLight = pointLights[ i ];
		getPointLightInfo( pointLight, geometryPosition, directLight );
		#if defined( USE_SHADOWMAP ) && ( UNROLLED_LOOP_INDEX < NUM_POINT_LIGHT_SHADOWS ) && ( defined( SHADOWMAP_TYPE_PCF ) || defined( SHADOWMAP_TYPE_BASIC ) )
		pointLightShadow = pointLightShadows[ i ];
		directLight.color *= ( directLight.visible && receiveShadow ) ? getPointShadow( pointShadowMap[ i ], pointLightShadow.shadowMapSize, pointLightShadow.shadowIntensity, pointLightShadow.shadowBias, pointLightShadow.shadowRadius, vPointShadowCoord[ i ], pointLightShadow.shadowCameraNear, pointLightShadow.shadowCameraFar ) : 1.0;
		#endif
		RE_Direct( directLight, geometryPosition, geometryNormal, geometryViewDir, geometryClearcoatNormal, material, reflectedLight );
	}
	#pragma unroll_loop_end
#endif
#if ( NUM_SPOT_LIGHTS > 0 ) && defined( RE_Direct )
	SpotLight spotLight;
	vec4 spotColor;
	vec3 spotLightCoord;
	bool inSpotLightMap;
	#if defined( USE_SHADOWMAP ) && NUM_SPOT_LIGHT_SHADOWS > 0
	SpotLightShadow spotLightShadow;
	#endif
	#pragma unroll_loop_start
	for ( int i = 0; i < NUM_SPOT_LIGHTS; i ++ ) {
		spotLight = spotLights[ i ];
		getSpotLightInfo( spotLight, geometryPosition, directLight );
		#if ( UNROLLED_LOOP_INDEX < NUM_SPOT_LIGHT_SHADOWS_WITH_MAPS )
		#define SPOT_LIGHT_MAP_INDEX UNROLLED_LOOP_INDEX
		#elif ( UNROLLED_LOOP_INDEX < NUM_SPOT_LIGHT_SHADOWS )
		#define SPOT_LIGHT_MAP_INDEX NUM_SPOT_LIGHT_MAPS
		#else
		#define SPOT_LIGHT_MAP_INDEX ( UNROLLED_LOOP_INDEX - NUM_SPOT_LIGHT_SHADOWS + NUM_SPOT_LIGHT_SHADOWS_WITH_MAPS )
		#endif
		#if ( SPOT_LIGHT_MAP_INDEX < NUM_SPOT_LIGHT_MAPS )
			spotLightCoord = vSpotLightCoord[ i ].xyz / vSpotLightCoord[ i ].w;
			inSpotLightMap = all( lessThan( abs( spotLightCoord * 2. - 1. ), vec3( 1.0 ) ) );
			spotColor = texture2D( spotLightMap[ SPOT_LIGHT_MAP_INDEX ], spotLightCoord.xy );
			directLight.color = inSpotLightMap ? directLight.color * spotColor.rgb : directLight.color;
		#endif
		#undef SPOT_LIGHT_MAP_INDEX
		#if defined( USE_SHADOWMAP ) && ( UNROLLED_LOOP_INDEX < NUM_SPOT_LIGHT_SHADOWS )
		spotLightShadow = spotLightShadows[ i ];
		directLight.color *= ( directLight.visible && receiveShadow ) ? getShadow( spotShadowMap[ i ], spotLightShadow.shadowMapSize, spotLightShadow.shadowIntensity, spotLightShadow.shadowBias, spotLightShadow.shadowRadius, vSpotLightCoord[ i ] ) : 1.0;
		#endif
		RE_Direct( directLight, geometryPosition, geometryNormal, geometryViewDir, geometryClearcoatNormal, material, reflectedLight );
	}
	#pragma unroll_loop_end
#endif
#if ( NUM_DIR_LIGHTS > 0 ) && defined( RE_Direct )
	DirectionalLight directionalLight;
	#if defined( USE_SHADOWMAP ) && NUM_DIR_LIGHT_SHADOWS > 0
	DirectionalLightShadow directionalLightShadow;
	#endif
	#pragma unroll_loop_start
	for ( int i = 0; i < NUM_DIR_LIGHTS; i ++ ) {
		directionalLight = directionalLights[ i ];
		getDirectionalLightInfo( directionalLight, directLight );
		#if defined( USE_SHADOWMAP ) && ( UNROLLED_LOOP_INDEX < NUM_DIR_LIGHT_SHADOWS )
		directionalLightShadow = directionalLightShadows[ i ];
		directLight.color *= ( directLight.visible && receiveShadow ) ? getShadow( directionalShadowMap[ i ], directionalLightShadow.shadowMapSize, directionalLightShadow.shadowIntensity, directionalLightShadow.shadowBias, directionalLightShadow.shadowRadius, vDirectionalShadowCoord[ i ] ) : 1.0;
		#endif
		RE_Direct( directLight, geometryPosition, geometryNormal, geometryViewDir, geometryClearcoatNormal, material, reflectedLight );
	}
	#pragma unroll_loop_end
#endif
#if ( NUM_RECT_AREA_LIGHTS > 0 ) && defined( RE_Direct_RectArea )
	RectAreaLight rectAreaLight;
	#pragma unroll_loop_start
	for ( int i = 0; i < NUM_RECT_AREA_LIGHTS; i ++ ) {
		rectAreaLight = rectAreaLights[ i ];
		RE_Direct_RectArea( rectAreaLight, geometryPosition, geometryNormal, geometryViewDir, geometryClearcoatNormal, material, reflectedLight );
	}
	#pragma unroll_loop_end
#endif
#if defined( RE_IndirectDiffuse )
	vec3 iblIrradiance = vec3( 0.0 );
	vec3 irradiance = getAmbientLightIrradiance( ambientLightColor );
	#if defined( USE_LIGHT_PROBES )
		irradiance += getLightProbeIrradiance( lightProbe, geometryNormal );
	#endif
	#if ( NUM_HEMI_LIGHTS > 0 )
		#pragma unroll_loop_start
		for ( int i = 0; i < NUM_HEMI_LIGHTS; i ++ ) {
			irradiance += getHemisphereLightIrradiance( hemisphereLights[ i ], geometryNormal );
		}
		#pragma unroll_loop_end
	#endif
	#ifdef USE_LIGHT_PROBES_GRID
		vec3 probeWorldPos = ( ( vec4( geometryPosition, 1.0 ) - viewMatrix[ 3 ] ) * viewMatrix ).xyz;
		vec3 probeWorldNormal = transformNormalByInverseViewMatrix( geometryNormal, viewMatrix );
		irradiance += getLightProbeGridIrradiance( probeWorldPos, probeWorldNormal );
	#endif
#endif
#if defined( RE_IndirectSpecular )
	vec3 radiance = vec3( 0.0 );
	vec3 clearcoatRadiance = vec3( 0.0 );
#endif`,wg=`#if defined( RE_IndirectDiffuse )
	#ifdef USE_LIGHTMAP
		vec4 lightMapTexel = texture2D( lightMap, vLightMapUv );
		vec3 lightMapIrradiance = lightMapTexel.rgb * lightMapIntensity;
		irradiance += lightMapIrradiance;
	#endif
	#if defined( USE_ENVMAP ) && defined( ENVMAP_TYPE_CUBE_UV )
		#if defined( STANDARD ) || defined( LAMBERT ) || defined( PHONG )
			iblIrradiance += getIBLIrradiance( geometryNormal );
		#endif
	#endif
#endif
#if defined( USE_ENVMAP ) && defined( RE_IndirectSpecular )
	#ifdef USE_ANISOTROPY
		radiance += getIBLAnisotropyRadiance( geometryViewDir, geometryNormal, material.roughness, material.anisotropyB, material.anisotropy );
	#else
		radiance += getIBLRadiance( geometryViewDir, geometryNormal, material.roughness );
	#endif
	#ifdef USE_CLEARCOAT
		clearcoatRadiance += getIBLRadiance( geometryViewDir, geometryClearcoatNormal, material.clearcoatRoughness );
	#endif
#endif`,Eg=`#if defined( RE_IndirectDiffuse )
	#if defined( LAMBERT ) || defined( PHONG )
		irradiance += iblIrradiance;
	#endif
	RE_IndirectDiffuse( irradiance, geometryPosition, geometryNormal, geometryViewDir, geometryClearcoatNormal, material, reflectedLight );
#endif
#if defined( RE_IndirectSpecular )
	RE_IndirectSpecular( radiance, iblIrradiance, clearcoatRadiance, geometryPosition, geometryNormal, geometryViewDir, geometryClearcoatNormal, material, reflectedLight );
#endif`,Tg=`#ifdef USE_LIGHT_PROBES_GRID
uniform highp sampler3D probesSH;
uniform vec3 probesMin;
uniform vec3 probesMax;
uniform vec3 probesResolution;
vec3 getLightProbeGridIrradiance( vec3 worldPos, vec3 worldNormal ) {
	vec3 res = probesResolution;
	vec3 gridRange = probesMax - probesMin;
	vec3 resMinusOne = res - 1.0;
	vec3 probeSpacing = gridRange / resMinusOne;
	vec3 samplePos = worldPos + worldNormal * probeSpacing * 0.5;
	vec3 uvw = clamp( ( samplePos - probesMin ) / gridRange, 0.0, 1.0 );
	uvw = uvw * resMinusOne / res + 0.5 / res;
	float nz          = res.z;
	float paddedSlices = nz + 2.0;
	float atlasDepth  = 7.0 * paddedSlices;
	float uvZBase     = uvw.z * nz + 1.0;
	vec4 s0 = texture( probesSH, vec3( uvw.xy, ( uvZBase                       ) / atlasDepth ) );
	vec4 s1 = texture( probesSH, vec3( uvw.xy, ( uvZBase +       paddedSlices   ) / atlasDepth ) );
	vec4 s2 = texture( probesSH, vec3( uvw.xy, ( uvZBase + 2.0 * paddedSlices   ) / atlasDepth ) );
	vec4 s3 = texture( probesSH, vec3( uvw.xy, ( uvZBase + 3.0 * paddedSlices   ) / atlasDepth ) );
	vec4 s4 = texture( probesSH, vec3( uvw.xy, ( uvZBase + 4.0 * paddedSlices   ) / atlasDepth ) );
	vec4 s5 = texture( probesSH, vec3( uvw.xy, ( uvZBase + 5.0 * paddedSlices   ) / atlasDepth ) );
	vec4 s6 = texture( probesSH, vec3( uvw.xy, ( uvZBase + 6.0 * paddedSlices   ) / atlasDepth ) );
	vec3 c0 = s0.xyz;
	vec3 c1 = vec3( s0.w, s1.xy );
	vec3 c2 = vec3( s1.zw, s2.x );
	vec3 c3 = s2.yzw;
	vec3 c4 = s3.xyz;
	vec3 c5 = vec3( s3.w, s4.xy );
	vec3 c6 = vec3( s4.zw, s5.x );
	vec3 c7 = s5.yzw;
	vec3 c8 = s6.xyz;
	float x = worldNormal.x, y = worldNormal.y, z = worldNormal.z;
	vec3 result = c0 * 0.886227;
	result += c1 * 2.0 * 0.511664 * y;
	result += c2 * 2.0 * 0.511664 * z;
	result += c3 * 2.0 * 0.511664 * x;
	result += c4 * 2.0 * 0.429043 * x * y;
	result += c5 * 2.0 * 0.429043 * y * z;
	result += c6 * ( 0.743125 * z * z - 0.247708 );
	result += c7 * 2.0 * 0.429043 * x * z;
	result += c8 * 0.429043 * ( x * x - y * y );
	return max( result, vec3( 0.0 ) );
}
#endif`,Ag=`#if defined( USE_LOGARITHMIC_DEPTH_BUFFER )
	gl_FragDepth = vIsPerspective == 0.0 ? gl_FragCoord.z : log2( vFragDepth ) * logDepthBufFC * 0.5;
#endif`,Cg=`#if defined( USE_LOGARITHMIC_DEPTH_BUFFER )
	uniform float logDepthBufFC;
	varying float vFragDepth;
	varying float vIsPerspective;
#endif`,Rg=`#ifdef USE_LOGARITHMIC_DEPTH_BUFFER
	varying float vFragDepth;
	varying float vIsPerspective;
#endif`,Pg=`#ifdef USE_LOGARITHMIC_DEPTH_BUFFER
	vFragDepth = 1.0 + gl_Position.w;
	vIsPerspective = float( isPerspectiveMatrix( projectionMatrix ) );
#endif`,Lg=`#ifdef USE_MAP
	vec4 sampledDiffuseColor = texture2D( map, vMapUv );
	#ifdef DECODE_VIDEO_TEXTURE
		sampledDiffuseColor = sRGBTransferEOTF( sampledDiffuseColor );
	#endif
	diffuseColor *= sampledDiffuseColor;
#endif`,Dg=`#ifdef USE_MAP
	uniform sampler2D map;
#endif`,Ig=`#if defined( USE_MAP ) || defined( USE_ALPHAMAP )
	#if defined( USE_POINTS_UV )
		vec2 uv = vUv;
	#else
		vec2 uv = ( uvTransform * vec3( gl_PointCoord.x, 1.0 - gl_PointCoord.y, 1 ) ).xy;
	#endif
#endif
#ifdef USE_MAP
	diffuseColor *= texture2D( map, uv );
#endif
#ifdef USE_ALPHAMAP
	diffuseColor.a *= texture2D( alphaMap, uv ).g;
#endif`,Ng=`#if defined( USE_POINTS_UV )
	varying vec2 vUv;
#else
	#if defined( USE_MAP ) || defined( USE_ALPHAMAP )
		uniform mat3 uvTransform;
	#endif
#endif
#ifdef USE_MAP
	uniform sampler2D map;
#endif
#ifdef USE_ALPHAMAP
	uniform sampler2D alphaMap;
#endif`,Ug=`float metalnessFactor = metalness;
#ifdef USE_METALNESSMAP
	vec4 texelMetalness = texture2D( metalnessMap, vMetalnessMapUv );
	metalnessFactor *= texelMetalness.b;
#endif`,Fg=`#ifdef USE_METALNESSMAP
	uniform sampler2D metalnessMap;
#endif`,kg=`#ifdef USE_INSTANCING_MORPH
	float morphTargetInfluences[ MORPHTARGETS_COUNT ];
	float morphTargetBaseInfluence = texelFetch( morphTexture, ivec2( 0, gl_InstanceID ), 0 ).r;
	for ( int i = 0; i < MORPHTARGETS_COUNT; i ++ ) {
		morphTargetInfluences[i] =  texelFetch( morphTexture, ivec2( i + 1, gl_InstanceID ), 0 ).r;
	}
#endif`,Og=`#if defined( USE_MORPHCOLORS )
	vColor *= morphTargetBaseInfluence;
	for ( int i = 0; i < MORPHTARGETS_COUNT; i ++ ) {
		#if defined( USE_COLOR_ALPHA )
			if ( morphTargetInfluences[ i ] != 0.0 ) vColor += getMorph( gl_VertexID, i, 2 ) * morphTargetInfluences[ i ];
		#elif defined( USE_COLOR )
			if ( morphTargetInfluences[ i ] != 0.0 ) vColor += getMorph( gl_VertexID, i, 2 ).rgb * morphTargetInfluences[ i ];
		#endif
	}
#endif`,Bg=`#ifdef USE_MORPHNORMALS
	objectNormal *= morphTargetBaseInfluence;
	for ( int i = 0; i < MORPHTARGETS_COUNT; i ++ ) {
		if ( morphTargetInfluences[ i ] != 0.0 ) objectNormal += getMorph( gl_VertexID, i, 1 ).xyz * morphTargetInfluences[ i ];
	}
#endif`,zg=`#ifdef USE_MORPHTARGETS
	#ifndef USE_INSTANCING_MORPH
		uniform float morphTargetBaseInfluence;
		uniform float morphTargetInfluences[ MORPHTARGETS_COUNT ];
	#endif
	uniform sampler2DArray morphTargetsTexture;
	uniform ivec2 morphTargetsTextureSize;
	vec4 getMorph( const in int vertexIndex, const in int morphTargetIndex, const in int offset ) {
		int texelIndex = vertexIndex * MORPHTARGETS_TEXTURE_STRIDE + offset;
		int y = texelIndex / morphTargetsTextureSize.x;
		int x = texelIndex - y * morphTargetsTextureSize.x;
		ivec3 morphUV = ivec3( x, y, morphTargetIndex );
		return texelFetch( morphTargetsTexture, morphUV, 0 );
	}
#endif`,Gg=`#ifdef USE_MORPHTARGETS
	transformed *= morphTargetBaseInfluence;
	for ( int i = 0; i < MORPHTARGETS_COUNT; i ++ ) {
		if ( morphTargetInfluences[ i ] != 0.0 ) transformed += getMorph( gl_VertexID, i, 0 ).xyz * morphTargetInfluences[ i ];
	}
#endif`,$g=`float faceDirection = gl_FrontFacing ? 1.0 : - 1.0;
#ifdef FLAT_SHADED
	vec3 fdx = dFdx( vViewPosition );
	vec3 fdy = dFdy( vViewPosition );
	vec3 normal = normalize( cross( fdx, fdy ) );
#else
	vec3 normal = normalize( vNormal );
	#ifdef DOUBLE_SIDED
		normal *= faceDirection;
	#endif
#endif
#if defined( USE_NORMALMAP_TANGENTSPACE ) || defined( USE_CLEARCOAT_NORMALMAP ) || defined( USE_ANISOTROPY )
	#ifdef USE_TANGENT
		mat3 tbn = mat3( normalize( vTangent ), normalize( vBitangent ), normal );
	#else
		mat3 tbn = getTangentFrame( - vViewPosition, normal,
		#if defined( USE_NORMALMAP )
			vNormalMapUv
		#elif defined( USE_CLEARCOAT_NORMALMAP )
			vClearcoatNormalMapUv
		#else
			vUv
		#endif
		);
	#endif
	#ifdef DOUBLE_SIDED
		tbn[0] *= faceDirection;
		tbn[1] *= faceDirection;
	#endif
#endif
#ifdef USE_CLEARCOAT_NORMALMAP
	#ifdef USE_TANGENT
		mat3 tbn2 = mat3( normalize( vTangent ), normalize( vBitangent ), normal );
	#else
		mat3 tbn2 = getTangentFrame( - vViewPosition, normal, vClearcoatNormalMapUv );
	#endif
	#ifdef DOUBLE_SIDED
		tbn2[0] *= faceDirection;
		tbn2[1] *= faceDirection;
	#endif
#endif
vec3 nonPerturbedNormal = normal;`,Vg=`#ifdef USE_NORMALMAP_OBJECTSPACE
	normal = texture2D( normalMap, vNormalMapUv ).xyz * 2.0 - 1.0;
	#ifdef FLIP_SIDED
		normal = - normal;
	#endif
	#ifdef DOUBLE_SIDED
		normal = normal * faceDirection;
	#endif
	normal = normalize( normalMatrix * normal );
#elif defined( USE_NORMALMAP_TANGENTSPACE )
	vec3 mapN = texture2D( normalMap, vNormalMapUv ).xyz * 2.0 - 1.0;
	#if defined( USE_PACKED_NORMALMAP )
		mapN = vec3( mapN.xy, sqrt( saturate( 1.0 - dot( mapN.xy, mapN.xy ) ) ) );
	#endif
	mapN.xy *= normalScale;
	normal = normalize( tbn * mapN );
#elif defined( USE_BUMPMAP )
	normal = perturbNormalArb( - vViewPosition, normal, dHdxy_fwd(), faceDirection );
#endif`,Hg=`#ifndef FLAT_SHADED
	varying vec3 vNormal;
	#ifdef USE_TANGENT
		varying vec3 vTangent;
		varying vec3 vBitangent;
	#endif
#endif`,Wg=`#ifndef FLAT_SHADED
	varying vec3 vNormal;
	#ifdef USE_TANGENT
		varying vec3 vTangent;
		varying vec3 vBitangent;
	#endif
#endif`,Xg=`#ifndef FLAT_SHADED
	vNormal = normalize( transformedNormal );
	#ifdef USE_TANGENT
		vTangent = normalize( transformedTangent );
		vBitangent = normalize( cross( vNormal, vTangent ) * tangent.w );
		#ifdef FLIP_SIDED
			vBitangent = - vBitangent;
		#endif
	#endif
#endif`,qg=`#ifdef USE_NORMALMAP
	uniform sampler2D normalMap;
	uniform vec2 normalScale;
#endif
#ifdef USE_NORMALMAP_OBJECTSPACE
	uniform mat3 normalMatrix;
#endif
#if ! defined ( USE_TANGENT ) && ( defined ( USE_NORMALMAP_TANGENTSPACE ) || defined ( USE_CLEARCOAT_NORMALMAP ) || defined( USE_ANISOTROPY ) )
	mat3 getTangentFrame( vec3 eye_pos, vec3 surf_norm, vec2 uv ) {
		vec3 q0 = dFdx( eye_pos.xyz );
		vec3 q1 = dFdy( eye_pos.xyz );
		vec2 st0 = dFdx( uv.st );
		vec2 st1 = dFdy( uv.st );
		vec3 N = surf_norm;
		vec3 q1perp = cross( q1, N );
		vec3 q0perp = cross( N, q0 );
		vec3 T = q1perp * st0.x + q0perp * st1.x;
		vec3 B = q1perp * st0.y + q0perp * st1.y;
		float det = max( dot( T, T ), dot( B, B ) );
		float scale = ( det == 0.0 ) ? 0.0 : inversesqrt( det );
		return mat3( T * scale, B * scale, N );
	}
#endif`,Yg=`#ifdef USE_CLEARCOAT
	vec3 clearcoatNormal = nonPerturbedNormal;
#endif`,Kg=`#ifdef USE_CLEARCOAT_NORMALMAP
	vec3 clearcoatMapN = texture2D( clearcoatNormalMap, vClearcoatNormalMapUv ).xyz * 2.0 - 1.0;
	clearcoatMapN.xy *= clearcoatNormalScale;
	clearcoatNormal = normalize( tbn2 * clearcoatMapN );
#endif`,Zg=`#ifdef USE_CLEARCOATMAP
	uniform sampler2D clearcoatMap;
#endif
#ifdef USE_CLEARCOAT_NORMALMAP
	uniform sampler2D clearcoatNormalMap;
	uniform vec2 clearcoatNormalScale;
#endif
#ifdef USE_CLEARCOAT_ROUGHNESSMAP
	uniform sampler2D clearcoatRoughnessMap;
#endif`,Jg=`#ifdef USE_IRIDESCENCEMAP
	uniform sampler2D iridescenceMap;
#endif
#ifdef USE_IRIDESCENCE_THICKNESSMAP
	uniform sampler2D iridescenceThicknessMap;
#endif`,Qg=`#ifdef OPAQUE
diffuseColor.a = 1.0;
#endif
#ifdef USE_TRANSMISSION
diffuseColor.a *= material.transmissionAlpha;
#endif
gl_FragColor = vec4( outgoingLight, diffuseColor.a );`,jg=`vec3 packNormalToRGB( const in vec3 normal ) {
	return normalize( normal ) * 0.5 + 0.5;
}
vec3 unpackRGBToNormal( const in vec3 rgb ) {
	return 2.0 * rgb.xyz - 1.0;
}
const float PackUpscale = 256. / 255.;const float UnpackDownscale = 255. / 256.;const float ShiftRight8 = 1. / 256.;
const float Inv255 = 1. / 255.;
const vec4 PackFactors = vec4( 1.0, 256.0, 256.0 * 256.0, 256.0 * 256.0 * 256.0 );
const vec2 UnpackFactors2 = vec2( UnpackDownscale, 1.0 / PackFactors.g );
const vec3 UnpackFactors3 = vec3( UnpackDownscale / PackFactors.rg, 1.0 / PackFactors.b );
const vec4 UnpackFactors4 = vec4( UnpackDownscale / PackFactors.rgb, 1.0 / PackFactors.a );
vec4 packDepthToRGBA( const in float v ) {
	if( v <= 0.0 )
		return vec4( 0., 0., 0., 0. );
	if( v >= 1.0 )
		return vec4( 1., 1., 1., 1. );
	float vuf;
	float af = modf( v * PackFactors.a, vuf );
	float bf = modf( vuf * ShiftRight8, vuf );
	float gf = modf( vuf * ShiftRight8, vuf );
	return vec4( vuf * Inv255, gf * PackUpscale, bf * PackUpscale, af );
}
vec3 packDepthToRGB( const in float v ) {
	if( v <= 0.0 )
		return vec3( 0., 0., 0. );
	if( v >= 1.0 )
		return vec3( 1., 1., 1. );
	float vuf;
	float bf = modf( v * PackFactors.b, vuf );
	float gf = modf( vuf * ShiftRight8, vuf );
	return vec3( vuf * Inv255, gf * PackUpscale, bf );
}
vec2 packDepthToRG( const in float v ) {
	if( v <= 0.0 )
		return vec2( 0., 0. );
	if( v >= 1.0 )
		return vec2( 1., 1. );
	float vuf;
	float gf = modf( v * 256., vuf );
	return vec2( vuf * Inv255, gf );
}
float unpackRGBAToDepth( const in vec4 v ) {
	return dot( v, UnpackFactors4 );
}
float unpackRGBToDepth( const in vec3 v ) {
	return dot( v, UnpackFactors3 );
}
float unpackRGToDepth( const in vec2 v ) {
	return v.r * UnpackFactors2.r + v.g * UnpackFactors2.g;
}
vec4 pack2HalfToRGBA( const in vec2 v ) {
	vec4 r = vec4( v.x, fract( v.x * 255.0 ), v.y, fract( v.y * 255.0 ) );
	return vec4( r.x - r.y / 255.0, r.y, r.z - r.w / 255.0, r.w );
}
vec2 unpackRGBATo2Half( const in vec4 v ) {
	return vec2( v.x + ( v.y / 255.0 ), v.z + ( v.w / 255.0 ) );
}
float viewZToOrthographicDepth( const in float viewZ, const in float near, const in float far ) {
	return ( viewZ + near ) / ( near - far );
}
float orthographicDepthToViewZ( const in float depth, const in float near, const in float far ) {
	#ifdef USE_REVERSED_DEPTH_BUFFER
	
		return depth * ( far - near ) - far;
	#else
		return depth * ( near - far ) - near;
	#endif
}
float viewZToPerspectiveDepth( const in float viewZ, const in float near, const in float far ) {
	return ( ( near + viewZ ) * far ) / ( ( far - near ) * viewZ );
}
float perspectiveDepthToViewZ( const in float depth, const in float near, const in float far ) {
	
	#ifdef USE_REVERSED_DEPTH_BUFFER
		return ( near * far ) / ( ( near - far ) * depth - near );
	#else
		return ( near * far ) / ( ( far - near ) * depth - far );
	#endif
}`,e0=`#ifdef PREMULTIPLIED_ALPHA
	gl_FragColor.rgb *= gl_FragColor.a;
#endif`,t0=`vec4 mvPosition = vec4( transformed, 1.0 );
#ifdef USE_BATCHING
	mvPosition = batchingMatrix * mvPosition;
#endif
#ifdef USE_INSTANCING
	mvPosition = instanceMatrix * mvPosition;
#endif
mvPosition = modelViewMatrix * mvPosition;
gl_Position = projectionMatrix * mvPosition;`,n0=`#ifdef DITHERING
	gl_FragColor.rgb = dithering( gl_FragColor.rgb );
#endif`,i0=`#ifdef DITHERING
	vec3 dithering( vec3 color ) {
		float grid_position = rand( gl_FragCoord.xy );
		vec3 dither_shift_RGB = vec3( 0.25 / 255.0, -0.25 / 255.0, 0.25 / 255.0 );
		dither_shift_RGB = mix( 2.0 * dither_shift_RGB, -2.0 * dither_shift_RGB, grid_position );
		return color + dither_shift_RGB;
	}
#endif`,s0=`float roughnessFactor = roughness;
#ifdef USE_ROUGHNESSMAP
	vec4 texelRoughness = texture2D( roughnessMap, vRoughnessMapUv );
	roughnessFactor *= texelRoughness.g;
#endif`,r0=`#ifdef USE_ROUGHNESSMAP
	uniform sampler2D roughnessMap;
#endif`,a0=`#if NUM_SPOT_LIGHT_COORDS > 0
	varying vec4 vSpotLightCoord[ NUM_SPOT_LIGHT_COORDS ];
#endif
#if NUM_SPOT_LIGHT_MAPS > 0
	uniform sampler2D spotLightMap[ NUM_SPOT_LIGHT_MAPS ];
#endif
#ifdef USE_SHADOWMAP
	#if NUM_DIR_LIGHT_SHADOWS > 0
		#if defined( SHADOWMAP_TYPE_PCF )
			uniform sampler2DShadow directionalShadowMap[ NUM_DIR_LIGHT_SHADOWS ];
		#else
			uniform sampler2D directionalShadowMap[ NUM_DIR_LIGHT_SHADOWS ];
		#endif
		varying vec4 vDirectionalShadowCoord[ NUM_DIR_LIGHT_SHADOWS ];
		struct DirectionalLightShadow {
			float shadowIntensity;
			float shadowBias;
			float shadowNormalBias;
			float shadowRadius;
			vec2 shadowMapSize;
		};
		uniform DirectionalLightShadow directionalLightShadows[ NUM_DIR_LIGHT_SHADOWS ];
	#endif
	#if NUM_SPOT_LIGHT_SHADOWS > 0
		#if defined( SHADOWMAP_TYPE_PCF )
			uniform sampler2DShadow spotShadowMap[ NUM_SPOT_LIGHT_SHADOWS ];
		#else
			uniform sampler2D spotShadowMap[ NUM_SPOT_LIGHT_SHADOWS ];
		#endif
		struct SpotLightShadow {
			float shadowIntensity;
			float shadowBias;
			float shadowNormalBias;
			float shadowRadius;
			vec2 shadowMapSize;
		};
		uniform SpotLightShadow spotLightShadows[ NUM_SPOT_LIGHT_SHADOWS ];
	#endif
	#if NUM_POINT_LIGHT_SHADOWS > 0
		#if defined( SHADOWMAP_TYPE_PCF )
			uniform samplerCubeShadow pointShadowMap[ NUM_POINT_LIGHT_SHADOWS ];
		#elif defined( SHADOWMAP_TYPE_BASIC )
			uniform samplerCube pointShadowMap[ NUM_POINT_LIGHT_SHADOWS ];
		#endif
		varying vec4 vPointShadowCoord[ NUM_POINT_LIGHT_SHADOWS ];
		struct PointLightShadow {
			float shadowIntensity;
			float shadowBias;
			float shadowNormalBias;
			float shadowRadius;
			vec2 shadowMapSize;
			float shadowCameraNear;
			float shadowCameraFar;
		};
		uniform PointLightShadow pointLightShadows[ NUM_POINT_LIGHT_SHADOWS ];
	#endif
	#if defined( SHADOWMAP_TYPE_PCF )
		float interleavedGradientNoise( vec2 position ) {
			return fract( 52.9829189 * fract( dot( position, vec2( 0.06711056, 0.00583715 ) ) ) );
		}
		vec2 vogelDiskSample( int sampleIndex, int samplesCount, float phi ) {
			const float goldenAngle = 2.399963229728653;
			float r = sqrt( ( float( sampleIndex ) + 0.5 ) / float( samplesCount ) );
			float theta = float( sampleIndex ) * goldenAngle + phi;
			return vec2( cos( theta ), sin( theta ) ) * r;
		}
	#endif
	#if defined( SHADOWMAP_TYPE_PCF )
		float getShadow( sampler2DShadow shadowMap, vec2 shadowMapSize, float shadowIntensity, float shadowBias, float shadowRadius, vec4 shadowCoord ) {
			float shadow = 1.0;
			shadowCoord.xyz /= shadowCoord.w;
			shadowCoord.z += shadowBias;
			bool inFrustum = shadowCoord.x >= 0.0 && shadowCoord.x <= 1.0 && shadowCoord.y >= 0.0 && shadowCoord.y <= 1.0;
			bool frustumTest = inFrustum && shadowCoord.z <= 1.0;
			if ( frustumTest ) {
				vec2 texelSize = vec2( 1.0 ) / shadowMapSize;
				float radius = shadowRadius * texelSize.x;
				float phi = interleavedGradientNoise( gl_FragCoord.xy ) * PI2;
				shadow = (
					texture( shadowMap, vec3( shadowCoord.xy + vogelDiskSample( 0, 5, phi ) * radius, shadowCoord.z ) ) +
					texture( shadowMap, vec3( shadowCoord.xy + vogelDiskSample( 1, 5, phi ) * radius, shadowCoord.z ) ) +
					texture( shadowMap, vec3( shadowCoord.xy + vogelDiskSample( 2, 5, phi ) * radius, shadowCoord.z ) ) +
					texture( shadowMap, vec3( shadowCoord.xy + vogelDiskSample( 3, 5, phi ) * radius, shadowCoord.z ) ) +
					texture( shadowMap, vec3( shadowCoord.xy + vogelDiskSample( 4, 5, phi ) * radius, shadowCoord.z ) )
				) * 0.2;
			}
			return mix( 1.0, shadow, shadowIntensity );
		}
	#elif defined( SHADOWMAP_TYPE_VSM )
		float getShadow( sampler2D shadowMap, vec2 shadowMapSize, float shadowIntensity, float shadowBias, float shadowRadius, vec4 shadowCoord ) {
			float shadow = 1.0;
			shadowCoord.xyz /= shadowCoord.w;
			#ifdef USE_REVERSED_DEPTH_BUFFER
				shadowCoord.z -= shadowBias;
			#else
				shadowCoord.z += shadowBias;
			#endif
			bool inFrustum = shadowCoord.x >= 0.0 && shadowCoord.x <= 1.0 && shadowCoord.y >= 0.0 && shadowCoord.y <= 1.0;
			bool frustumTest = inFrustum && shadowCoord.z <= 1.0;
			if ( frustumTest ) {
				vec2 distribution = texture2D( shadowMap, shadowCoord.xy ).rg;
				float mean = distribution.x;
				float variance = distribution.y * distribution.y;
				#ifdef USE_REVERSED_DEPTH_BUFFER
					float hard_shadow = step( mean, shadowCoord.z );
				#else
					float hard_shadow = step( shadowCoord.z, mean );
				#endif
				
				if ( hard_shadow == 1.0 ) {
					shadow = 1.0;
				} else {
					variance = max( variance, 0.0000001 );
					float d = shadowCoord.z - mean;
					float p_max = variance / ( variance + d * d );
					p_max = clamp( ( p_max - 0.3 ) / 0.65, 0.0, 1.0 );
					shadow = max( hard_shadow, p_max );
				}
			}
			return mix( 1.0, shadow, shadowIntensity );
		}
	#else
		float getShadow( sampler2D shadowMap, vec2 shadowMapSize, float shadowIntensity, float shadowBias, float shadowRadius, vec4 shadowCoord ) {
			float shadow = 1.0;
			shadowCoord.xyz /= shadowCoord.w;
			#ifdef USE_REVERSED_DEPTH_BUFFER
				shadowCoord.z -= shadowBias;
			#else
				shadowCoord.z += shadowBias;
			#endif
			bool inFrustum = shadowCoord.x >= 0.0 && shadowCoord.x <= 1.0 && shadowCoord.y >= 0.0 && shadowCoord.y <= 1.0;
			bool frustumTest = inFrustum && shadowCoord.z <= 1.0;
			if ( frustumTest ) {
				float depth = texture2D( shadowMap, shadowCoord.xy ).r;
				#ifdef USE_REVERSED_DEPTH_BUFFER
					shadow = step( depth, shadowCoord.z );
				#else
					shadow = step( shadowCoord.z, depth );
				#endif
			}
			return mix( 1.0, shadow, shadowIntensity );
		}
	#endif
	#if NUM_POINT_LIGHT_SHADOWS > 0
	#if defined( SHADOWMAP_TYPE_PCF )
	float getPointShadow( samplerCubeShadow shadowMap, vec2 shadowMapSize, float shadowIntensity, float shadowBias, float shadowRadius, vec4 shadowCoord, float shadowCameraNear, float shadowCameraFar ) {
		float shadow = 1.0;
		vec3 lightToPosition = shadowCoord.xyz;
		vec3 bd3D = normalize( lightToPosition );
		vec3 absVec = abs( lightToPosition );
		float viewSpaceZ = max( max( absVec.x, absVec.y ), absVec.z );
		if ( viewSpaceZ - shadowCameraFar <= 0.0 && viewSpaceZ - shadowCameraNear >= 0.0 ) {
			#ifdef USE_REVERSED_DEPTH_BUFFER
				float dp = ( shadowCameraNear * ( shadowCameraFar - viewSpaceZ ) ) / ( viewSpaceZ * ( shadowCameraFar - shadowCameraNear ) );
				dp -= shadowBias;
			#else
				float dp = ( shadowCameraFar * ( viewSpaceZ - shadowCameraNear ) ) / ( viewSpaceZ * ( shadowCameraFar - shadowCameraNear ) );
				dp += shadowBias;
			#endif
			float texelSize = shadowRadius / shadowMapSize.x;
			vec3 absDir = abs( bd3D );
			vec3 tangent = absDir.x > absDir.z ? vec3( 0.0, 1.0, 0.0 ) : vec3( 1.0, 0.0, 0.0 );
			tangent = normalize( cross( bd3D, tangent ) );
			vec3 bitangent = cross( bd3D, tangent );
			float phi = interleavedGradientNoise( gl_FragCoord.xy ) * PI2;
			vec2 sample0 = vogelDiskSample( 0, 5, phi );
			vec2 sample1 = vogelDiskSample( 1, 5, phi );
			vec2 sample2 = vogelDiskSample( 2, 5, phi );
			vec2 sample3 = vogelDiskSample( 3, 5, phi );
			vec2 sample4 = vogelDiskSample( 4, 5, phi );
			shadow = (
				texture( shadowMap, vec4( bd3D + ( tangent * sample0.x + bitangent * sample0.y ) * texelSize, dp ) ) +
				texture( shadowMap, vec4( bd3D + ( tangent * sample1.x + bitangent * sample1.y ) * texelSize, dp ) ) +
				texture( shadowMap, vec4( bd3D + ( tangent * sample2.x + bitangent * sample2.y ) * texelSize, dp ) ) +
				texture( shadowMap, vec4( bd3D + ( tangent * sample3.x + bitangent * sample3.y ) * texelSize, dp ) ) +
				texture( shadowMap, vec4( bd3D + ( tangent * sample4.x + bitangent * sample4.y ) * texelSize, dp ) )
			) * 0.2;
		}
		return mix( 1.0, shadow, shadowIntensity );
	}
	#elif defined( SHADOWMAP_TYPE_BASIC )
	float getPointShadow( samplerCube shadowMap, vec2 shadowMapSize, float shadowIntensity, float shadowBias, float shadowRadius, vec4 shadowCoord, float shadowCameraNear, float shadowCameraFar ) {
		float shadow = 1.0;
		vec3 lightToPosition = shadowCoord.xyz;
		vec3 absVec = abs( lightToPosition );
		float viewSpaceZ = max( max( absVec.x, absVec.y ), absVec.z );
		if ( viewSpaceZ - shadowCameraFar <= 0.0 && viewSpaceZ - shadowCameraNear >= 0.0 ) {
			float dp = ( shadowCameraFar * ( viewSpaceZ - shadowCameraNear ) ) / ( viewSpaceZ * ( shadowCameraFar - shadowCameraNear ) );
			dp += shadowBias;
			vec3 bd3D = normalize( lightToPosition );
			float depth = textureCube( shadowMap, bd3D ).r;
			#ifdef USE_REVERSED_DEPTH_BUFFER
				depth = 1.0 - depth;
			#endif
			shadow = step( dp, depth );
		}
		return mix( 1.0, shadow, shadowIntensity );
	}
	#endif
	#endif
#endif`,o0=`#if NUM_SPOT_LIGHT_COORDS > 0
	uniform mat4 spotLightMatrix[ NUM_SPOT_LIGHT_COORDS ];
	varying vec4 vSpotLightCoord[ NUM_SPOT_LIGHT_COORDS ];
#endif
#ifdef USE_SHADOWMAP
	#if NUM_DIR_LIGHT_SHADOWS > 0
		uniform mat4 directionalShadowMatrix[ NUM_DIR_LIGHT_SHADOWS ];
		varying vec4 vDirectionalShadowCoord[ NUM_DIR_LIGHT_SHADOWS ];
		struct DirectionalLightShadow {
			float shadowIntensity;
			float shadowBias;
			float shadowNormalBias;
			float shadowRadius;
			vec2 shadowMapSize;
		};
		uniform DirectionalLightShadow directionalLightShadows[ NUM_DIR_LIGHT_SHADOWS ];
	#endif
	#if NUM_SPOT_LIGHT_SHADOWS > 0
		struct SpotLightShadow {
			float shadowIntensity;
			float shadowBias;
			float shadowNormalBias;
			float shadowRadius;
			vec2 shadowMapSize;
		};
		uniform SpotLightShadow spotLightShadows[ NUM_SPOT_LIGHT_SHADOWS ];
	#endif
	#if NUM_POINT_LIGHT_SHADOWS > 0
		uniform mat4 pointShadowMatrix[ NUM_POINT_LIGHT_SHADOWS ];
		varying vec4 vPointShadowCoord[ NUM_POINT_LIGHT_SHADOWS ];
		struct PointLightShadow {
			float shadowIntensity;
			float shadowBias;
			float shadowNormalBias;
			float shadowRadius;
			vec2 shadowMapSize;
			float shadowCameraNear;
			float shadowCameraFar;
		};
		uniform PointLightShadow pointLightShadows[ NUM_POINT_LIGHT_SHADOWS ];
	#endif
#endif`,l0=`#if ( defined( USE_SHADOWMAP ) && ( NUM_DIR_LIGHT_SHADOWS > 0 || NUM_POINT_LIGHT_SHADOWS > 0 ) ) || ( NUM_SPOT_LIGHT_COORDS > 0 )
	#ifdef HAS_NORMAL
		vec3 shadowWorldNormal = transformNormalByInverseViewMatrix( transformedNormal, viewMatrix );
	#else
		vec3 shadowWorldNormal = vec3( 0.0 );
	#endif
	vec4 shadowWorldPosition;
#endif
#if defined( USE_SHADOWMAP )
	#if NUM_DIR_LIGHT_SHADOWS > 0
		#pragma unroll_loop_start
		for ( int i = 0; i < NUM_DIR_LIGHT_SHADOWS; i ++ ) {
			shadowWorldPosition = worldPosition + vec4( shadowWorldNormal * directionalLightShadows[ i ].shadowNormalBias, 0 );
			vDirectionalShadowCoord[ i ] = directionalShadowMatrix[ i ] * shadowWorldPosition;
		}
		#pragma unroll_loop_end
	#endif
	#if NUM_POINT_LIGHT_SHADOWS > 0
		#pragma unroll_loop_start
		for ( int i = 0; i < NUM_POINT_LIGHT_SHADOWS; i ++ ) {
			shadowWorldPosition = worldPosition + vec4( shadowWorldNormal * pointLightShadows[ i ].shadowNormalBias, 0 );
			vPointShadowCoord[ i ] = pointShadowMatrix[ i ] * shadowWorldPosition;
		}
		#pragma unroll_loop_end
	#endif
#endif
#if NUM_SPOT_LIGHT_COORDS > 0
	#pragma unroll_loop_start
	for ( int i = 0; i < NUM_SPOT_LIGHT_COORDS; i ++ ) {
		shadowWorldPosition = worldPosition;
		#if ( defined( USE_SHADOWMAP ) && UNROLLED_LOOP_INDEX < NUM_SPOT_LIGHT_SHADOWS )
			shadowWorldPosition.xyz += shadowWorldNormal * spotLightShadows[ i ].shadowNormalBias;
		#endif
		vSpotLightCoord[ i ] = spotLightMatrix[ i ] * shadowWorldPosition;
	}
	#pragma unroll_loop_end
#endif`,c0=`float getShadowMask() {
	float shadow = 1.0;
	#ifdef USE_SHADOWMAP
	#if NUM_DIR_LIGHT_SHADOWS > 0
	DirectionalLightShadow directionalLight;
	#pragma unroll_loop_start
	for ( int i = 0; i < NUM_DIR_LIGHT_SHADOWS; i ++ ) {
		directionalLight = directionalLightShadows[ i ];
		shadow *= receiveShadow ? getShadow( directionalShadowMap[ i ], directionalLight.shadowMapSize, directionalLight.shadowIntensity, directionalLight.shadowBias, directionalLight.shadowRadius, vDirectionalShadowCoord[ i ] ) : 1.0;
	}
	#pragma unroll_loop_end
	#endif
	#if NUM_SPOT_LIGHT_SHADOWS > 0
	SpotLightShadow spotLight;
	#pragma unroll_loop_start
	for ( int i = 0; i < NUM_SPOT_LIGHT_SHADOWS; i ++ ) {
		spotLight = spotLightShadows[ i ];
		shadow *= receiveShadow ? getShadow( spotShadowMap[ i ], spotLight.shadowMapSize, spotLight.shadowIntensity, spotLight.shadowBias, spotLight.shadowRadius, vSpotLightCoord[ i ] ) : 1.0;
	}
	#pragma unroll_loop_end
	#endif
	#if NUM_POINT_LIGHT_SHADOWS > 0 && ( defined( SHADOWMAP_TYPE_PCF ) || defined( SHADOWMAP_TYPE_BASIC ) )
	PointLightShadow pointLight;
	#pragma unroll_loop_start
	for ( int i = 0; i < NUM_POINT_LIGHT_SHADOWS; i ++ ) {
		pointLight = pointLightShadows[ i ];
		shadow *= receiveShadow ? getPointShadow( pointShadowMap[ i ], pointLight.shadowMapSize, pointLight.shadowIntensity, pointLight.shadowBias, pointLight.shadowRadius, vPointShadowCoord[ i ], pointLight.shadowCameraNear, pointLight.shadowCameraFar ) : 1.0;
	}
	#pragma unroll_loop_end
	#endif
	#endif
	return shadow;
}`,d0=`#ifdef USE_SKINNING
	mat4 boneMatX = getBoneMatrix( skinIndex.x );
	mat4 boneMatY = getBoneMatrix( skinIndex.y );
	mat4 boneMatZ = getBoneMatrix( skinIndex.z );
	mat4 boneMatW = getBoneMatrix( skinIndex.w );
#endif`,u0=`#ifdef USE_SKINNING
	uniform mat4 bindMatrix;
	uniform mat4 bindMatrixInverse;
	uniform highp sampler2D boneTexture;
	mat4 getBoneMatrix( const in float i ) {
		int size = textureSize( boneTexture, 0 ).x;
		int j = int( i ) * 4;
		int x = j % size;
		int y = j / size;
		vec4 v1 = texelFetch( boneTexture, ivec2( x, y ), 0 );
		vec4 v2 = texelFetch( boneTexture, ivec2( x + 1, y ), 0 );
		vec4 v3 = texelFetch( boneTexture, ivec2( x + 2, y ), 0 );
		vec4 v4 = texelFetch( boneTexture, ivec2( x + 3, y ), 0 );
		return mat4( v1, v2, v3, v4 );
	}
#endif`,h0=`#ifdef USE_SKINNING
	vec4 skinVertex = bindMatrix * vec4( transformed, 1.0 );
	vec4 skinned = vec4( 0.0 );
	skinned += boneMatX * skinVertex * skinWeight.x;
	skinned += boneMatY * skinVertex * skinWeight.y;
	skinned += boneMatZ * skinVertex * skinWeight.z;
	skinned += boneMatW * skinVertex * skinWeight.w;
	transformed = ( bindMatrixInverse * skinned ).xyz;
#endif`,f0=`#ifdef USE_SKINNING
	mat4 skinMatrix = mat4( 0.0 );
	skinMatrix += skinWeight.x * boneMatX;
	skinMatrix += skinWeight.y * boneMatY;
	skinMatrix += skinWeight.z * boneMatZ;
	skinMatrix += skinWeight.w * boneMatW;
	skinMatrix = bindMatrixInverse * skinMatrix * bindMatrix;
	objectNormal = vec4( skinMatrix * vec4( objectNormal, 0.0 ) ).xyz;
	#ifdef USE_TANGENT
		objectTangent = vec4( skinMatrix * vec4( objectTangent, 0.0 ) ).xyz;
	#endif
#endif`,p0=`float specularStrength;
#ifdef USE_SPECULARMAP
	vec4 texelSpecular = texture2D( specularMap, vSpecularMapUv );
	specularStrength = texelSpecular.r;
#else
	specularStrength = 1.0;
#endif`,m0=`#ifdef USE_SPECULARMAP
	uniform sampler2D specularMap;
#endif`,g0=`#if defined( TONE_MAPPING )
	gl_FragColor.rgb = toneMapping( gl_FragColor.rgb );
#endif`,_0=`#ifndef saturate
#define saturate( a ) clamp( a, 0.0, 1.0 )
#endif
uniform float toneMappingExposure;
vec3 LinearToneMapping( vec3 color ) {
	return saturate( toneMappingExposure * color );
}
vec3 ReinhardToneMapping( vec3 color ) {
	color *= toneMappingExposure;
	return saturate( color / ( vec3( 1.0 ) + color ) );
}
vec3 CineonToneMapping( vec3 color ) {
	color *= toneMappingExposure;
	color = max( vec3( 0.0 ), color - 0.004 );
	return pow( ( color * ( 6.2 * color + 0.5 ) ) / ( color * ( 6.2 * color + 1.7 ) + 0.06 ), vec3( 2.2 ) );
}
vec3 RRTAndODTFit( vec3 v ) {
	vec3 a = v * ( v + 0.0245786 ) - 0.000090537;
	vec3 b = v * ( 0.983729 * v + 0.4329510 ) + 0.238081;
	return a / b;
}
vec3 ACESFilmicToneMapping( vec3 color ) {
	const mat3 ACESInputMat = mat3(
		vec3( 0.59719, 0.07600, 0.02840 ),		vec3( 0.35458, 0.90834, 0.13383 ),
		vec3( 0.04823, 0.01566, 0.83777 )
	);
	const mat3 ACESOutputMat = mat3(
		vec3(  1.60475, -0.10208, -0.00327 ),		vec3( -0.53108,  1.10813, -0.07276 ),
		vec3( -0.07367, -0.00605,  1.07602 )
	);
	color *= toneMappingExposure / 0.6;
	color = ACESInputMat * color;
	color = RRTAndODTFit( color );
	color = ACESOutputMat * color;
	return saturate( color );
}
const mat3 LINEAR_REC2020_TO_LINEAR_SRGB = mat3(
	vec3( 1.6605, - 0.1246, - 0.0182 ),
	vec3( - 0.5876, 1.1329, - 0.1006 ),
	vec3( - 0.0728, - 0.0083, 1.1187 )
);
const mat3 LINEAR_SRGB_TO_LINEAR_REC2020 = mat3(
	vec3( 0.6274, 0.0691, 0.0164 ),
	vec3( 0.3293, 0.9195, 0.0880 ),
	vec3( 0.0433, 0.0113, 0.8956 )
);
vec3 agxDefaultContrastApprox( vec3 x ) {
	vec3 x2 = x * x;
	vec3 x4 = x2 * x2;
	return + 15.5 * x4 * x2
		- 40.14 * x4 * x
		+ 31.96 * x4
		- 6.868 * x2 * x
		+ 0.4298 * x2
		+ 0.1191 * x
		- 0.00232;
}
vec3 AgXToneMapping( vec3 color ) {
	const mat3 AgXInsetMatrix = mat3(
		vec3( 0.856627153315983, 0.137318972929847, 0.11189821299995 ),
		vec3( 0.0951212405381588, 0.761241990602591, 0.0767994186031903 ),
		vec3( 0.0482516061458583, 0.101439036467562, 0.811302368396859 )
	);
	const mat3 AgXOutsetMatrix = mat3(
		vec3( 1.1271005818144368, - 0.1413297634984383, - 0.14132976349843826 ),
		vec3( - 0.11060664309660323, 1.157823702216272, - 0.11060664309660294 ),
		vec3( - 0.016493938717834573, - 0.016493938717834257, 1.2519364065950405 )
	);
	const float AgxMinEv = - 12.47393;	const float AgxMaxEv = 4.026069;
	color *= toneMappingExposure;
	color = LINEAR_SRGB_TO_LINEAR_REC2020 * color;
	color = AgXInsetMatrix * color;
	color = max( color, 1e-10 );	color = log2( color );
	color = ( color - AgxMinEv ) / ( AgxMaxEv - AgxMinEv );
	color = clamp( color, 0.0, 1.0 );
	color = agxDefaultContrastApprox( color );
	color = AgXOutsetMatrix * color;
	color = pow( max( vec3( 0.0 ), color ), vec3( 2.2 ) );
	color = LINEAR_REC2020_TO_LINEAR_SRGB * color;
	color = clamp( color, 0.0, 1.0 );
	return color;
}
vec3 NeutralToneMapping( vec3 color ) {
	const float StartCompression = 0.8 - 0.04;
	const float Desaturation = 0.15;
	color *= toneMappingExposure;
	float x = min( color.r, min( color.g, color.b ) );
	float offset = x < 0.08 ? x - 6.25 * x * x : 0.04;
	color -= offset;
	float peak = max( color.r, max( color.g, color.b ) );
	if ( peak < StartCompression ) return color;
	float d = 1. - StartCompression;
	float newPeak = 1. - d * d / ( peak + d - StartCompression );
	color *= newPeak / peak;
	float g = 1. - 1. / ( Desaturation * ( peak - newPeak ) + 1. );
	return mix( color, vec3( newPeak ), g );
}
vec3 CustomToneMapping( vec3 color ) { return color; }`,v0=`#ifdef USE_TRANSMISSION
	material.transmission = transmission;
	material.transmissionAlpha = 1.0;
	material.thickness = thickness;
	material.attenuationDistance = attenuationDistance;
	material.attenuationColor = attenuationColor;
	#ifdef USE_TRANSMISSIONMAP
		material.transmission *= texture2D( transmissionMap, vTransmissionMapUv ).r;
	#endif
	#ifdef USE_THICKNESSMAP
		material.thickness *= texture2D( thicknessMap, vThicknessMapUv ).g;
	#endif
	vec3 pos = vWorldPosition;
	vec3 v = normalize( cameraPosition - pos );
	vec3 n = transformNormalByInverseViewMatrix( normal, viewMatrix );
	vec4 transmitted = getIBLVolumeRefraction(
		n, v, material.roughness, material.diffuseContribution, material.specularColorBlended, material.specularF90,
		pos, modelMatrix, viewMatrix, projectionMatrix, material.dispersion, material.ior, material.thickness,
		material.attenuationColor, material.attenuationDistance );
	material.transmissionAlpha = mix( material.transmissionAlpha, transmitted.a, material.transmission );
	totalDiffuse = mix( totalDiffuse, transmitted.rgb, material.transmission );
#endif`,x0=`#ifdef USE_TRANSMISSION
	uniform float transmission;
	uniform float thickness;
	uniform float attenuationDistance;
	uniform vec3 attenuationColor;
	#ifdef USE_TRANSMISSIONMAP
		uniform sampler2D transmissionMap;
	#endif
	#ifdef USE_THICKNESSMAP
		uniform sampler2D thicknessMap;
	#endif
	uniform vec2 transmissionSamplerSize;
	uniform sampler2D transmissionSamplerMap;
	uniform mat4 modelMatrix;
	uniform mat4 projectionMatrix;
	varying vec3 vWorldPosition;
	float w0( float a ) {
		return ( 1.0 / 6.0 ) * ( a * ( a * ( - a + 3.0 ) - 3.0 ) + 1.0 );
	}
	float w1( float a ) {
		return ( 1.0 / 6.0 ) * ( a *  a * ( 3.0 * a - 6.0 ) + 4.0 );
	}
	float w2( float a ){
		return ( 1.0 / 6.0 ) * ( a * ( a * ( - 3.0 * a + 3.0 ) + 3.0 ) + 1.0 );
	}
	float w3( float a ) {
		return ( 1.0 / 6.0 ) * ( a * a * a );
	}
	float g0( float a ) {
		return w0( a ) + w1( a );
	}
	float g1( float a ) {
		return w2( a ) + w3( a );
	}
	float h0( float a ) {
		return - 1.0 + w1( a ) / ( w0( a ) + w1( a ) );
	}
	float h1( float a ) {
		return 1.0 + w3( a ) / ( w2( a ) + w3( a ) );
	}
	vec4 bicubic( sampler2D tex, vec2 uv, vec4 texelSize, float lod ) {
		uv = uv * texelSize.zw + 0.5;
		vec2 iuv = floor( uv );
		vec2 fuv = fract( uv );
		float g0x = g0( fuv.x );
		float g1x = g1( fuv.x );
		float h0x = h0( fuv.x );
		float h1x = h1( fuv.x );
		float h0y = h0( fuv.y );
		float h1y = h1( fuv.y );
		vec2 p0 = ( vec2( iuv.x + h0x, iuv.y + h0y ) - 0.5 ) * texelSize.xy;
		vec2 p1 = ( vec2( iuv.x + h1x, iuv.y + h0y ) - 0.5 ) * texelSize.xy;
		vec2 p2 = ( vec2( iuv.x + h0x, iuv.y + h1y ) - 0.5 ) * texelSize.xy;
		vec2 p3 = ( vec2( iuv.x + h1x, iuv.y + h1y ) - 0.5 ) * texelSize.xy;
		return g0( fuv.y ) * ( g0x * textureLod( tex, p0, lod ) + g1x * textureLod( tex, p1, lod ) ) +
			g1( fuv.y ) * ( g0x * textureLod( tex, p2, lod ) + g1x * textureLod( tex, p3, lod ) );
	}
	vec4 textureBicubic( sampler2D sampler, vec2 uv, float lod ) {
		vec2 fLodSize = vec2( textureSize( sampler, int( lod ) ) );
		vec2 cLodSize = vec2( textureSize( sampler, int( lod + 1.0 ) ) );
		vec2 fLodSizeInv = 1.0 / fLodSize;
		vec2 cLodSizeInv = 1.0 / cLodSize;
		vec4 fSample = bicubic( sampler, uv, vec4( fLodSizeInv, fLodSize ), floor( lod ) );
		vec4 cSample = bicubic( sampler, uv, vec4( cLodSizeInv, cLodSize ), ceil( lod ) );
		return mix( fSample, cSample, fract( lod ) );
	}
	vec3 getVolumeTransmissionRay( const in vec3 n, const in vec3 v, const in float thickness, const in float ior, const in mat4 modelMatrix ) {
		vec3 refractionVector = refract( - v, normalize( n ), 1.0 / ior );
		vec3 modelScale;
		modelScale.x = length( vec3( modelMatrix[ 0 ].xyz ) );
		modelScale.y = length( vec3( modelMatrix[ 1 ].xyz ) );
		modelScale.z = length( vec3( modelMatrix[ 2 ].xyz ) );
		return normalize( refractionVector ) * thickness * modelScale;
	}
	float applyIorToRoughness( const in float roughness, const in float ior ) {
		return roughness * clamp( ior * 2.0 - 2.0, 0.0, 1.0 );
	}
	vec4 getTransmissionSample( const in vec2 fragCoord, const in float roughness, const in float ior ) {
		float lod = log2( transmissionSamplerSize.x ) * applyIorToRoughness( roughness, ior );
		return textureBicubic( transmissionSamplerMap, fragCoord.xy, lod );
	}
	vec3 volumeAttenuation( const in float transmissionDistance, const in vec3 attenuationColor, const in float attenuationDistance ) {
		if ( isinf( attenuationDistance ) ) {
			return vec3( 1.0 );
		} else {
			vec3 attenuationCoefficient = -log( attenuationColor ) / attenuationDistance;
			vec3 transmittance = exp( - attenuationCoefficient * transmissionDistance );			return transmittance;
		}
	}
	vec4 getIBLVolumeRefraction( const in vec3 n, const in vec3 v, const in float roughness, const in vec3 diffuseColor,
		const in vec3 specularColor, const in float specularF90, const in vec3 position, const in mat4 modelMatrix,
		const in mat4 viewMatrix, const in mat4 projMatrix, const in float dispersion, const in float ior, const in float thickness,
		const in vec3 attenuationColor, const in float attenuationDistance ) {
		vec4 transmittedLight;
		vec3 transmittance;
		#ifdef USE_DISPERSION
			float halfSpread = ( ior - 1.0 ) * 0.025 * dispersion;
			vec3 iors = vec3( ior - halfSpread, ior, ior + halfSpread );
			for ( int i = 0; i < 3; i ++ ) {
				vec3 transmissionRay = getVolumeTransmissionRay( n, v, thickness, iors[ i ], modelMatrix );
				vec3 refractedRayExit = position + transmissionRay;
				vec4 ndcPos = projMatrix * viewMatrix * vec4( refractedRayExit, 1.0 );
				vec2 refractionCoords = ndcPos.xy / ndcPos.w;
				refractionCoords += 1.0;
				refractionCoords /= 2.0;
				vec4 transmissionSample = getTransmissionSample( refractionCoords, roughness, iors[ i ] );
				transmittedLight[ i ] = transmissionSample[ i ];
				transmittedLight.a += transmissionSample.a;
				transmittance[ i ] = diffuseColor[ i ] * volumeAttenuation( length( transmissionRay ), attenuationColor, attenuationDistance )[ i ];
			}
			transmittedLight.a /= 3.0;
		#else
			vec3 transmissionRay = getVolumeTransmissionRay( n, v, thickness, ior, modelMatrix );
			vec3 refractedRayExit = position + transmissionRay;
			vec4 ndcPos = projMatrix * viewMatrix * vec4( refractedRayExit, 1.0 );
			vec2 refractionCoords = ndcPos.xy / ndcPos.w;
			refractionCoords += 1.0;
			refractionCoords /= 2.0;
			transmittedLight = getTransmissionSample( refractionCoords, roughness, ior );
			transmittance = diffuseColor * volumeAttenuation( length( transmissionRay ), attenuationColor, attenuationDistance );
		#endif
		vec3 attenuatedColor = transmittance * transmittedLight.rgb;
		vec3 F = EnvironmentBRDF( n, v, specularColor, specularF90, roughness );
		float transmittanceFactor = ( transmittance.r + transmittance.g + transmittance.b ) / 3.0;
		return vec4( ( 1.0 - F ) * attenuatedColor, 1.0 - ( 1.0 - transmittedLight.a ) * transmittanceFactor );
	}
#endif`,b0=`#if defined( USE_UV ) || defined( USE_ANISOTROPY )
	varying vec2 vUv;
#endif
#ifdef USE_MAP
	varying vec2 vMapUv;
#endif
#ifdef USE_ALPHAMAP
	varying vec2 vAlphaMapUv;
#endif
#ifdef USE_LIGHTMAP
	varying vec2 vLightMapUv;
#endif
#ifdef USE_AOMAP
	varying vec2 vAoMapUv;
#endif
#ifdef USE_BUMPMAP
	varying vec2 vBumpMapUv;
#endif
#ifdef USE_NORMALMAP
	varying vec2 vNormalMapUv;
#endif
#ifdef USE_EMISSIVEMAP
	varying vec2 vEmissiveMapUv;
#endif
#ifdef USE_METALNESSMAP
	varying vec2 vMetalnessMapUv;
#endif
#ifdef USE_ROUGHNESSMAP
	varying vec2 vRoughnessMapUv;
#endif
#ifdef USE_ANISOTROPYMAP
	varying vec2 vAnisotropyMapUv;
#endif
#ifdef USE_CLEARCOATMAP
	varying vec2 vClearcoatMapUv;
#endif
#ifdef USE_CLEARCOAT_NORMALMAP
	varying vec2 vClearcoatNormalMapUv;
#endif
#ifdef USE_CLEARCOAT_ROUGHNESSMAP
	varying vec2 vClearcoatRoughnessMapUv;
#endif
#ifdef USE_IRIDESCENCEMAP
	varying vec2 vIridescenceMapUv;
#endif
#ifdef USE_IRIDESCENCE_THICKNESSMAP
	varying vec2 vIridescenceThicknessMapUv;
#endif
#ifdef USE_SHEEN_COLORMAP
	varying vec2 vSheenColorMapUv;
#endif
#ifdef USE_SHEEN_ROUGHNESSMAP
	varying vec2 vSheenRoughnessMapUv;
#endif
#ifdef USE_SPECULARMAP
	varying vec2 vSpecularMapUv;
#endif
#ifdef USE_SPECULAR_COLORMAP
	varying vec2 vSpecularColorMapUv;
#endif
#ifdef USE_SPECULAR_INTENSITYMAP
	varying vec2 vSpecularIntensityMapUv;
#endif
#ifdef USE_TRANSMISSIONMAP
	uniform mat3 transmissionMapTransform;
	varying vec2 vTransmissionMapUv;
#endif
#ifdef USE_THICKNESSMAP
	uniform mat3 thicknessMapTransform;
	varying vec2 vThicknessMapUv;
#endif`,y0=`#if defined( USE_UV ) || defined( USE_ANISOTROPY )
	varying vec2 vUv;
#endif
#ifdef USE_MAP
	uniform mat3 mapTransform;
	varying vec2 vMapUv;
#endif
#ifdef USE_ALPHAMAP
	uniform mat3 alphaMapTransform;
	varying vec2 vAlphaMapUv;
#endif
#ifdef USE_LIGHTMAP
	uniform mat3 lightMapTransform;
	varying vec2 vLightMapUv;
#endif
#ifdef USE_AOMAP
	uniform mat3 aoMapTransform;
	varying vec2 vAoMapUv;
#endif
#ifdef USE_BUMPMAP
	uniform mat3 bumpMapTransform;
	varying vec2 vBumpMapUv;
#endif
#ifdef USE_NORMALMAP
	uniform mat3 normalMapTransform;
	varying vec2 vNormalMapUv;
#endif
#ifdef USE_DISPLACEMENTMAP
	uniform mat3 displacementMapTransform;
	varying vec2 vDisplacementMapUv;
#endif
#ifdef USE_EMISSIVEMAP
	uniform mat3 emissiveMapTransform;
	varying vec2 vEmissiveMapUv;
#endif
#ifdef USE_METALNESSMAP
	uniform mat3 metalnessMapTransform;
	varying vec2 vMetalnessMapUv;
#endif
#ifdef USE_ROUGHNESSMAP
	uniform mat3 roughnessMapTransform;
	varying vec2 vRoughnessMapUv;
#endif
#ifdef USE_ANISOTROPYMAP
	uniform mat3 anisotropyMapTransform;
	varying vec2 vAnisotropyMapUv;
#endif
#ifdef USE_CLEARCOATMAP
	uniform mat3 clearcoatMapTransform;
	varying vec2 vClearcoatMapUv;
#endif
#ifdef USE_CLEARCOAT_NORMALMAP
	uniform mat3 clearcoatNormalMapTransform;
	varying vec2 vClearcoatNormalMapUv;
#endif
#ifdef USE_CLEARCOAT_ROUGHNESSMAP
	uniform mat3 clearcoatRoughnessMapTransform;
	varying vec2 vClearcoatRoughnessMapUv;
#endif
#ifdef USE_SHEEN_COLORMAP
	uniform mat3 sheenColorMapTransform;
	varying vec2 vSheenColorMapUv;
#endif
#ifdef USE_SHEEN_ROUGHNESSMAP
	uniform mat3 sheenRoughnessMapTransform;
	varying vec2 vSheenRoughnessMapUv;
#endif
#ifdef USE_IRIDESCENCEMAP
	uniform mat3 iridescenceMapTransform;
	varying vec2 vIridescenceMapUv;
#endif
#ifdef USE_IRIDESCENCE_THICKNESSMAP
	uniform mat3 iridescenceThicknessMapTransform;
	varying vec2 vIridescenceThicknessMapUv;
#endif
#ifdef USE_SPECULARMAP
	uniform mat3 specularMapTransform;
	varying vec2 vSpecularMapUv;
#endif
#ifdef USE_SPECULAR_COLORMAP
	uniform mat3 specularColorMapTransform;
	varying vec2 vSpecularColorMapUv;
#endif
#ifdef USE_SPECULAR_INTENSITYMAP
	uniform mat3 specularIntensityMapTransform;
	varying vec2 vSpecularIntensityMapUv;
#endif
#ifdef USE_TRANSMISSIONMAP
	uniform mat3 transmissionMapTransform;
	varying vec2 vTransmissionMapUv;
#endif
#ifdef USE_THICKNESSMAP
	uniform mat3 thicknessMapTransform;
	varying vec2 vThicknessMapUv;
#endif`,M0=`#if defined( USE_UV ) || defined( USE_ANISOTROPY )
	vUv = vec3( uv, 1 ).xy;
#endif
#ifdef USE_MAP
	vMapUv = ( mapTransform * vec3( MAP_UV, 1 ) ).xy;
#endif
#ifdef USE_ALPHAMAP
	vAlphaMapUv = ( alphaMapTransform * vec3( ALPHAMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_LIGHTMAP
	vLightMapUv = ( lightMapTransform * vec3( LIGHTMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_AOMAP
	vAoMapUv = ( aoMapTransform * vec3( AOMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_BUMPMAP
	vBumpMapUv = ( bumpMapTransform * vec3( BUMPMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_NORMALMAP
	vNormalMapUv = ( normalMapTransform * vec3( NORMALMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_DISPLACEMENTMAP
	vDisplacementMapUv = ( displacementMapTransform * vec3( DISPLACEMENTMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_EMISSIVEMAP
	vEmissiveMapUv = ( emissiveMapTransform * vec3( EMISSIVEMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_METALNESSMAP
	vMetalnessMapUv = ( metalnessMapTransform * vec3( METALNESSMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_ROUGHNESSMAP
	vRoughnessMapUv = ( roughnessMapTransform * vec3( ROUGHNESSMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_ANISOTROPYMAP
	vAnisotropyMapUv = ( anisotropyMapTransform * vec3( ANISOTROPYMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_CLEARCOATMAP
	vClearcoatMapUv = ( clearcoatMapTransform * vec3( CLEARCOATMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_CLEARCOAT_NORMALMAP
	vClearcoatNormalMapUv = ( clearcoatNormalMapTransform * vec3( CLEARCOAT_NORMALMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_CLEARCOAT_ROUGHNESSMAP
	vClearcoatRoughnessMapUv = ( clearcoatRoughnessMapTransform * vec3( CLEARCOAT_ROUGHNESSMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_IRIDESCENCEMAP
	vIridescenceMapUv = ( iridescenceMapTransform * vec3( IRIDESCENCEMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_IRIDESCENCE_THICKNESSMAP
	vIridescenceThicknessMapUv = ( iridescenceThicknessMapTransform * vec3( IRIDESCENCE_THICKNESSMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_SHEEN_COLORMAP
	vSheenColorMapUv = ( sheenColorMapTransform * vec3( SHEEN_COLORMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_SHEEN_ROUGHNESSMAP
	vSheenRoughnessMapUv = ( sheenRoughnessMapTransform * vec3( SHEEN_ROUGHNESSMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_SPECULARMAP
	vSpecularMapUv = ( specularMapTransform * vec3( SPECULARMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_SPECULAR_COLORMAP
	vSpecularColorMapUv = ( specularColorMapTransform * vec3( SPECULAR_COLORMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_SPECULAR_INTENSITYMAP
	vSpecularIntensityMapUv = ( specularIntensityMapTransform * vec3( SPECULAR_INTENSITYMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_TRANSMISSIONMAP
	vTransmissionMapUv = ( transmissionMapTransform * vec3( TRANSMISSIONMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_THICKNESSMAP
	vThicknessMapUv = ( thicknessMapTransform * vec3( THICKNESSMAP_UV, 1 ) ).xy;
#endif`,S0=`#if defined( USE_ENVMAP ) || defined( DISTANCE ) || defined ( USE_SHADOWMAP ) || defined ( USE_TRANSMISSION ) || NUM_SPOT_LIGHT_COORDS > 0
	vec4 worldPosition = vec4( transformed, 1.0 );
	#ifdef USE_BATCHING
		worldPosition = batchingMatrix * worldPosition;
	#endif
	#ifdef USE_INSTANCING
		worldPosition = instanceMatrix * worldPosition;
	#endif
	worldPosition = modelMatrix * worldPosition;
#endif`;const w0=`varying vec2 vUv;
uniform mat3 uvTransform;
void main() {
	vUv = ( uvTransform * vec3( uv, 1 ) ).xy;
	gl_Position = vec4( position.xy, 1.0, 1.0 );
}`,E0=`uniform sampler2D t2D;
uniform float backgroundIntensity;
varying vec2 vUv;
void main() {
	vec4 texColor = texture2D( t2D, vUv );
	#ifdef DECODE_VIDEO_TEXTURE
		texColor = vec4( mix( pow( texColor.rgb * 0.9478672986 + vec3( 0.0521327014 ), vec3( 2.4 ) ), texColor.rgb * 0.0773993808, vec3( lessThanEqual( texColor.rgb, vec3( 0.04045 ) ) ) ), texColor.w );
	#endif
	texColor.rgb *= backgroundIntensity;
	gl_FragColor = texColor;
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
}`,T0=`varying vec3 vWorldDirection;
#include <common>
void main() {
	vWorldDirection = transformDirection( position, modelMatrix );
	#include <begin_vertex>
	#include <project_vertex>
	gl_Position.z = gl_Position.w;
}`,A0=`#ifdef ENVMAP_TYPE_CUBE
	uniform samplerCube envMap;
#elif defined( ENVMAP_TYPE_CUBE_UV )
	uniform sampler2D envMap;
#endif
uniform float backgroundBlurriness;
uniform float backgroundIntensity;
uniform mat3 backgroundRotation;
varying vec3 vWorldDirection;
#include <cube_uv_reflection_fragment>
void main() {
	#ifdef ENVMAP_TYPE_CUBE
		vec4 texColor = textureCube( envMap, backgroundRotation * vWorldDirection );
	#elif defined( ENVMAP_TYPE_CUBE_UV )
		vec4 texColor = textureCubeUV( envMap, backgroundRotation * vWorldDirection, backgroundBlurriness );
	#else
		vec4 texColor = vec4( 0.0, 0.0, 0.0, 1.0 );
	#endif
	texColor.rgb *= backgroundIntensity;
	gl_FragColor = texColor;
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
}`,C0=`varying vec3 vWorldDirection;
#include <common>
void main() {
	vWorldDirection = transformDirection( position, modelMatrix );
	#include <begin_vertex>
	#include <project_vertex>
	gl_Position.z = gl_Position.w;
}`,R0=`uniform samplerCube tCube;
uniform float tFlip;
uniform float opacity;
varying vec3 vWorldDirection;
void main() {
	vec4 texColor = textureCube( tCube, vec3( tFlip * vWorldDirection.x, vWorldDirection.yz ) );
	gl_FragColor = texColor;
	gl_FragColor.a *= opacity;
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
}`,P0=`#include <common>
#include <batching_pars_vertex>
#include <uv_pars_vertex>
#include <displacementmap_pars_vertex>
#include <morphtarget_pars_vertex>
#include <skinning_pars_vertex>
#include <logdepthbuf_pars_vertex>
#include <clipping_planes_pars_vertex>
varying vec2 vHighPrecisionZW;
void main() {
	#include <uv_vertex>
	#include <batching_vertex>
	#include <skinbase_vertex>
	#include <morphinstance_vertex>
	#ifdef USE_DISPLACEMENTMAP
		#include <beginnormal_vertex>
		#include <morphnormal_vertex>
		#include <skinnormal_vertex>
	#endif
	#include <begin_vertex>
	#include <morphtarget_vertex>
	#include <skinning_vertex>
	#include <displacementmap_vertex>
	#include <project_vertex>
	#include <logdepthbuf_vertex>
	#include <clipping_planes_vertex>
	vHighPrecisionZW = gl_Position.zw;
}`,L0=`#if DEPTH_PACKING == 3200
	uniform float opacity;
#endif
#include <common>
#include <packing>
#include <uv_pars_fragment>
#include <map_pars_fragment>
#include <alphamap_pars_fragment>
#include <alphatest_pars_fragment>
#include <alphahash_pars_fragment>
#include <logdepthbuf_pars_fragment>
#include <clipping_planes_pars_fragment>
varying vec2 vHighPrecisionZW;
void main() {
	vec4 diffuseColor = vec4( 1.0 );
	#include <clipping_planes_fragment>
	#if DEPTH_PACKING == 3200
		diffuseColor.a = opacity;
	#endif
	#include <map_fragment>
	#include <alphamap_fragment>
	#include <alphatest_fragment>
	#include <alphahash_fragment>
	#include <logdepthbuf_fragment>
	#ifdef USE_REVERSED_DEPTH_BUFFER
		float fragCoordZ = vHighPrecisionZW[ 0 ] / vHighPrecisionZW[ 1 ];
	#else
		float fragCoordZ = 0.5 * vHighPrecisionZW[ 0 ] / vHighPrecisionZW[ 1 ] + 0.5;
	#endif
	#if DEPTH_PACKING == 3200
		gl_FragColor = vec4( vec3( 1.0 - fragCoordZ ), opacity );
	#elif DEPTH_PACKING == 3201
		gl_FragColor = packDepthToRGBA( fragCoordZ );
	#elif DEPTH_PACKING == 3202
		gl_FragColor = vec4( packDepthToRGB( fragCoordZ ), 1.0 );
	#elif DEPTH_PACKING == 3203
		gl_FragColor = vec4( packDepthToRG( fragCoordZ ), 0.0, 1.0 );
	#endif
}`,D0=`#define DISTANCE
varying vec3 vWorldPosition;
#include <common>
#include <batching_pars_vertex>
#include <uv_pars_vertex>
#include <displacementmap_pars_vertex>
#include <morphtarget_pars_vertex>
#include <skinning_pars_vertex>
#include <clipping_planes_pars_vertex>
void main() {
	#include <uv_vertex>
	#include <batching_vertex>
	#include <skinbase_vertex>
	#include <morphinstance_vertex>
	#ifdef USE_DISPLACEMENTMAP
		#include <beginnormal_vertex>
		#include <morphnormal_vertex>
		#include <skinnormal_vertex>
	#endif
	#include <begin_vertex>
	#include <morphtarget_vertex>
	#include <skinning_vertex>
	#include <displacementmap_vertex>
	#include <project_vertex>
	#include <worldpos_vertex>
	#include <clipping_planes_vertex>
	vWorldPosition = worldPosition.xyz;
}`,I0=`#define DISTANCE
uniform vec3 referencePosition;
uniform float nearDistance;
uniform float farDistance;
varying vec3 vWorldPosition;
#include <common>
#include <uv_pars_fragment>
#include <map_pars_fragment>
#include <alphamap_pars_fragment>
#include <alphatest_pars_fragment>
#include <alphahash_pars_fragment>
#include <clipping_planes_pars_fragment>
void main() {
	vec4 diffuseColor = vec4( 1.0 );
	#include <clipping_planes_fragment>
	#include <map_fragment>
	#include <alphamap_fragment>
	#include <alphatest_fragment>
	#include <alphahash_fragment>
	float dist = length( vWorldPosition - referencePosition );
	dist = ( dist - nearDistance ) / ( farDistance - nearDistance );
	dist = saturate( dist );
	gl_FragColor = vec4( dist, 0.0, 0.0, 1.0 );
}`,N0=`varying vec3 vWorldDirection;
#include <common>
void main() {
	vWorldDirection = transformDirection( position, modelMatrix );
	#include <begin_vertex>
	#include <project_vertex>
}`,U0=`uniform sampler2D tEquirect;
varying vec3 vWorldDirection;
#include <common>
void main() {
	vec3 direction = normalize( vWorldDirection );
	vec2 sampleUV = equirectUv( direction );
	gl_FragColor = texture2D( tEquirect, sampleUV );
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
}`,F0=`uniform float scale;
attribute float lineDistance;
varying float vLineDistance;
#include <common>
#include <uv_pars_vertex>
#include <color_pars_vertex>
#include <fog_pars_vertex>
#include <morphtarget_pars_vertex>
#include <logdepthbuf_pars_vertex>
#include <clipping_planes_pars_vertex>
void main() {
	vLineDistance = scale * lineDistance;
	#include <uv_vertex>
	#include <color_vertex>
	#include <morphinstance_vertex>
	#include <morphcolor_vertex>
	#include <begin_vertex>
	#include <morphtarget_vertex>
	#include <project_vertex>
	#include <logdepthbuf_vertex>
	#include <clipping_planes_vertex>
	#include <fog_vertex>
}`,k0=`uniform vec3 diffuse;
uniform float opacity;
uniform float dashSize;
uniform float totalSize;
varying float vLineDistance;
#include <common>
#include <color_pars_fragment>
#include <uv_pars_fragment>
#include <map_pars_fragment>
#include <fog_pars_fragment>
#include <logdepthbuf_pars_fragment>
#include <clipping_planes_pars_fragment>
void main() {
	vec4 diffuseColor = vec4( diffuse, opacity );
	#include <clipping_planes_fragment>
	if ( mod( vLineDistance, totalSize ) > dashSize ) {
		discard;
	}
	vec3 outgoingLight = vec3( 0.0 );
	#include <logdepthbuf_fragment>
	#include <map_fragment>
	#include <color_fragment>
	outgoingLight = diffuseColor.rgb;
	#include <opaque_fragment>
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
	#include <fog_fragment>
	#include <premultiplied_alpha_fragment>
}`,O0=`#include <common>
#include <batching_pars_vertex>
#include <uv_pars_vertex>
#include <envmap_pars_vertex>
#include <color_pars_vertex>
#include <fog_pars_vertex>
#include <morphtarget_pars_vertex>
#include <skinning_pars_vertex>
#include <logdepthbuf_pars_vertex>
#include <clipping_planes_pars_vertex>
void main() {
	#include <uv_vertex>
	#include <color_vertex>
	#include <morphinstance_vertex>
	#include <morphcolor_vertex>
	#include <batching_vertex>
	#if defined ( USE_ENVMAP ) || defined ( USE_SKINNING )
		#include <beginnormal_vertex>
		#include <morphnormal_vertex>
		#include <skinbase_vertex>
		#include <skinnormal_vertex>
		#include <defaultnormal_vertex>
	#endif
	#include <begin_vertex>
	#include <morphtarget_vertex>
	#include <skinning_vertex>
	#include <project_vertex>
	#include <logdepthbuf_vertex>
	#include <clipping_planes_vertex>
	#include <worldpos_vertex>
	#include <envmap_vertex>
	#include <fog_vertex>
}`,B0=`uniform vec3 diffuse;
uniform float opacity;
#ifndef FLAT_SHADED
	varying vec3 vNormal;
#endif
#include <common>
#include <dithering_pars_fragment>
#include <color_pars_fragment>
#include <uv_pars_fragment>
#include <map_pars_fragment>
#include <alphamap_pars_fragment>
#include <alphatest_pars_fragment>
#include <alphahash_pars_fragment>
#include <aomap_pars_fragment>
#include <lightmap_pars_fragment>
#include <envmap_common_pars_fragment>
#include <envmap_pars_fragment>
#include <fog_pars_fragment>
#include <specularmap_pars_fragment>
#include <logdepthbuf_pars_fragment>
#include <clipping_planes_pars_fragment>
void main() {
	vec4 diffuseColor = vec4( diffuse, opacity );
	#include <clipping_planes_fragment>
	#include <logdepthbuf_fragment>
	#include <map_fragment>
	#include <color_fragment>
	#include <alphamap_fragment>
	#include <alphatest_fragment>
	#include <alphahash_fragment>
	#include <specularmap_fragment>
	ReflectedLight reflectedLight = ReflectedLight( vec3( 0.0 ), vec3( 0.0 ), vec3( 0.0 ), vec3( 0.0 ) );
	#ifdef USE_LIGHTMAP
		vec4 lightMapTexel = texture2D( lightMap, vLightMapUv );
		reflectedLight.indirectDiffuse += lightMapTexel.rgb * lightMapIntensity * RECIPROCAL_PI;
	#else
		reflectedLight.indirectDiffuse += vec3( 1.0 );
	#endif
	#include <aomap_fragment>
	reflectedLight.indirectDiffuse *= diffuseColor.rgb;
	vec3 outgoingLight = reflectedLight.indirectDiffuse;
	#include <envmap_fragment>
	#include <opaque_fragment>
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
	#include <fog_fragment>
	#include <premultiplied_alpha_fragment>
	#include <dithering_fragment>
}`,z0=`#define LAMBERT
varying vec3 vViewPosition;
#include <common>
#include <batching_pars_vertex>
#include <uv_pars_vertex>
#include <displacementmap_pars_vertex>
#include <envmap_pars_vertex>
#include <color_pars_vertex>
#include <fog_pars_vertex>
#include <normal_pars_vertex>
#include <morphtarget_pars_vertex>
#include <skinning_pars_vertex>
#include <shadowmap_pars_vertex>
#include <logdepthbuf_pars_vertex>
#include <clipping_planes_pars_vertex>
void main() {
	#include <uv_vertex>
	#include <color_vertex>
	#include <morphinstance_vertex>
	#include <morphcolor_vertex>
	#include <batching_vertex>
	#include <beginnormal_vertex>
	#include <morphnormal_vertex>
	#include <skinbase_vertex>
	#include <skinnormal_vertex>
	#include <defaultnormal_vertex>
	#include <normal_vertex>
	#include <begin_vertex>
	#include <morphtarget_vertex>
	#include <skinning_vertex>
	#include <displacementmap_vertex>
	#include <project_vertex>
	#include <logdepthbuf_vertex>
	#include <clipping_planes_vertex>
	vViewPosition = - mvPosition.xyz;
	#include <worldpos_vertex>
	#include <envmap_vertex>
	#include <shadowmap_vertex>
	#include <fog_vertex>
}`,G0=`#define LAMBERT
uniform vec3 diffuse;
uniform vec3 emissive;
uniform float opacity;
#include <common>
#include <dithering_pars_fragment>
#include <color_pars_fragment>
#include <uv_pars_fragment>
#include <map_pars_fragment>
#include <alphamap_pars_fragment>
#include <alphatest_pars_fragment>
#include <alphahash_pars_fragment>
#include <aomap_pars_fragment>
#include <lightmap_pars_fragment>
#include <emissivemap_pars_fragment>
#include <cube_uv_reflection_fragment>
#include <envmap_common_pars_fragment>
#include <envmap_pars_fragment>
#include <envmap_physical_pars_fragment>
#include <fog_pars_fragment>
#include <bsdfs>
#include <lights_pars_begin>
#include <normal_pars_fragment>
#include <lights_lambert_pars_fragment>
#include <shadowmap_pars_fragment>
#include <bumpmap_pars_fragment>
#include <normalmap_pars_fragment>
#include <specularmap_pars_fragment>
#include <logdepthbuf_pars_fragment>
#include <clipping_planes_pars_fragment>
void main() {
	vec4 diffuseColor = vec4( diffuse, opacity );
	#include <clipping_planes_fragment>
	ReflectedLight reflectedLight = ReflectedLight( vec3( 0.0 ), vec3( 0.0 ), vec3( 0.0 ), vec3( 0.0 ) );
	vec3 totalEmissiveRadiance = emissive;
	#include <logdepthbuf_fragment>
	#include <map_fragment>
	#include <color_fragment>
	#include <alphamap_fragment>
	#include <alphatest_fragment>
	#include <alphahash_fragment>
	#include <specularmap_fragment>
	#include <normal_fragment_begin>
	#include <normal_fragment_maps>
	#include <emissivemap_fragment>
	#include <lights_lambert_fragment>
	#include <lights_fragment_begin>
	#include <lights_fragment_maps>
	#include <lights_fragment_end>
	#include <aomap_fragment>
	vec3 outgoingLight = reflectedLight.directDiffuse + reflectedLight.indirectDiffuse + totalEmissiveRadiance;
	#include <envmap_fragment>
	#include <opaque_fragment>
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
	#include <fog_fragment>
	#include <premultiplied_alpha_fragment>
	#include <dithering_fragment>
}`,$0=`#define MATCAP
varying vec3 vViewPosition;
#include <common>
#include <batching_pars_vertex>
#include <uv_pars_vertex>
#include <color_pars_vertex>
#include <displacementmap_pars_vertex>
#include <fog_pars_vertex>
#include <normal_pars_vertex>
#include <morphtarget_pars_vertex>
#include <skinning_pars_vertex>
#include <logdepthbuf_pars_vertex>
#include <clipping_planes_pars_vertex>
void main() {
	#include <uv_vertex>
	#include <color_vertex>
	#include <morphinstance_vertex>
	#include <morphcolor_vertex>
	#include <batching_vertex>
	#include <beginnormal_vertex>
	#include <morphnormal_vertex>
	#include <skinbase_vertex>
	#include <skinnormal_vertex>
	#include <defaultnormal_vertex>
	#include <normal_vertex>
	#include <begin_vertex>
	#include <morphtarget_vertex>
	#include <skinning_vertex>
	#include <displacementmap_vertex>
	#include <project_vertex>
	#include <logdepthbuf_vertex>
	#include <clipping_planes_vertex>
	#include <fog_vertex>
	vViewPosition = - mvPosition.xyz;
}`,V0=`#define MATCAP
uniform vec3 diffuse;
uniform float opacity;
uniform sampler2D matcap;
varying vec3 vViewPosition;
#include <common>
#include <dithering_pars_fragment>
#include <color_pars_fragment>
#include <uv_pars_fragment>
#include <map_pars_fragment>
#include <alphamap_pars_fragment>
#include <alphatest_pars_fragment>
#include <alphahash_pars_fragment>
#include <fog_pars_fragment>
#include <normal_pars_fragment>
#include <bumpmap_pars_fragment>
#include <normalmap_pars_fragment>
#include <logdepthbuf_pars_fragment>
#include <clipping_planes_pars_fragment>
void main() {
	vec4 diffuseColor = vec4( diffuse, opacity );
	#include <clipping_planes_fragment>
	#include <logdepthbuf_fragment>
	#include <map_fragment>
	#include <color_fragment>
	#include <alphamap_fragment>
	#include <alphatest_fragment>
	#include <alphahash_fragment>
	#include <normal_fragment_begin>
	#include <normal_fragment_maps>
	vec3 viewDir = normalize( vViewPosition );
	vec3 x = normalize( vec3( viewDir.z, 0.0, - viewDir.x ) );
	vec3 y = cross( viewDir, x );
	vec2 uv = vec2( dot( x, normal ), dot( y, normal ) ) * 0.495 + 0.5;
	#ifdef USE_MATCAP
		vec4 matcapColor = texture2D( matcap, uv );
	#else
		vec4 matcapColor = vec4( vec3( mix( 0.2, 0.8, uv.y ) ), 1.0 );
	#endif
	vec3 outgoingLight = diffuseColor.rgb * matcapColor.rgb;
	#include <opaque_fragment>
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
	#include <fog_fragment>
	#include <premultiplied_alpha_fragment>
	#include <dithering_fragment>
}`,H0=`#define NORMAL
#if defined( FLAT_SHADED ) || defined( USE_BUMPMAP ) || defined( USE_NORMALMAP_TANGENTSPACE )
	varying vec3 vViewPosition;
#endif
#include <common>
#include <batching_pars_vertex>
#include <uv_pars_vertex>
#include <displacementmap_pars_vertex>
#include <normal_pars_vertex>
#include <morphtarget_pars_vertex>
#include <skinning_pars_vertex>
#include <logdepthbuf_pars_vertex>
#include <clipping_planes_pars_vertex>
void main() {
	#include <uv_vertex>
	#include <batching_vertex>
	#include <beginnormal_vertex>
	#include <morphinstance_vertex>
	#include <morphnormal_vertex>
	#include <skinbase_vertex>
	#include <skinnormal_vertex>
	#include <defaultnormal_vertex>
	#include <normal_vertex>
	#include <begin_vertex>
	#include <morphtarget_vertex>
	#include <skinning_vertex>
	#include <displacementmap_vertex>
	#include <project_vertex>
	#include <logdepthbuf_vertex>
	#include <clipping_planes_vertex>
#if defined( FLAT_SHADED ) || defined( USE_BUMPMAP ) || defined( USE_NORMALMAP_TANGENTSPACE )
	vViewPosition = - mvPosition.xyz;
#endif
}`,W0=`#define NORMAL
uniform float opacity;
#if defined( FLAT_SHADED ) || defined( USE_BUMPMAP ) || defined( USE_NORMALMAP_TANGENTSPACE )
	varying vec3 vViewPosition;
#endif
#include <uv_pars_fragment>
#include <normal_pars_fragment>
#include <bumpmap_pars_fragment>
#include <normalmap_pars_fragment>
#include <logdepthbuf_pars_fragment>
#include <clipping_planes_pars_fragment>
void main() {
	vec4 diffuseColor = vec4( 0.0, 0.0, 0.0, opacity );
	#include <clipping_planes_fragment>
	#include <logdepthbuf_fragment>
	#include <normal_fragment_begin>
	#include <normal_fragment_maps>
	gl_FragColor = vec4( normalize( normal ) * 0.5 + 0.5, diffuseColor.a );
	#ifdef OPAQUE
		gl_FragColor.a = 1.0;
	#endif
}`,X0=`#define PHONG
varying vec3 vViewPosition;
#include <common>
#include <batching_pars_vertex>
#include <uv_pars_vertex>
#include <displacementmap_pars_vertex>
#include <envmap_pars_vertex>
#include <color_pars_vertex>
#include <fog_pars_vertex>
#include <normal_pars_vertex>
#include <morphtarget_pars_vertex>
#include <skinning_pars_vertex>
#include <shadowmap_pars_vertex>
#include <logdepthbuf_pars_vertex>
#include <clipping_planes_pars_vertex>
void main() {
	#include <uv_vertex>
	#include <color_vertex>
	#include <morphcolor_vertex>
	#include <batching_vertex>
	#include <beginnormal_vertex>
	#include <morphinstance_vertex>
	#include <morphnormal_vertex>
	#include <skinbase_vertex>
	#include <skinnormal_vertex>
	#include <defaultnormal_vertex>
	#include <normal_vertex>
	#include <begin_vertex>
	#include <morphtarget_vertex>
	#include <skinning_vertex>
	#include <displacementmap_vertex>
	#include <project_vertex>
	#include <logdepthbuf_vertex>
	#include <clipping_planes_vertex>
	vViewPosition = - mvPosition.xyz;
	#include <worldpos_vertex>
	#include <envmap_vertex>
	#include <shadowmap_vertex>
	#include <fog_vertex>
}`,q0=`#define PHONG
uniform vec3 diffuse;
uniform vec3 emissive;
uniform vec3 specular;
uniform float shininess;
uniform float opacity;
#include <common>
#include <dithering_pars_fragment>
#include <color_pars_fragment>
#include <uv_pars_fragment>
#include <map_pars_fragment>
#include <alphamap_pars_fragment>
#include <alphatest_pars_fragment>
#include <alphahash_pars_fragment>
#include <aomap_pars_fragment>
#include <lightmap_pars_fragment>
#include <emissivemap_pars_fragment>
#include <cube_uv_reflection_fragment>
#include <envmap_common_pars_fragment>
#include <envmap_pars_fragment>
#include <envmap_physical_pars_fragment>
#include <fog_pars_fragment>
#include <bsdfs>
#include <lights_pars_begin>
#include <normal_pars_fragment>
#include <lights_phong_pars_fragment>
#include <shadowmap_pars_fragment>
#include <bumpmap_pars_fragment>
#include <normalmap_pars_fragment>
#include <specularmap_pars_fragment>
#include <logdepthbuf_pars_fragment>
#include <clipping_planes_pars_fragment>
void main() {
	vec4 diffuseColor = vec4( diffuse, opacity );
	#include <clipping_planes_fragment>
	ReflectedLight reflectedLight = ReflectedLight( vec3( 0.0 ), vec3( 0.0 ), vec3( 0.0 ), vec3( 0.0 ) );
	vec3 totalEmissiveRadiance = emissive;
	#include <logdepthbuf_fragment>
	#include <map_fragment>
	#include <color_fragment>
	#include <alphamap_fragment>
	#include <alphatest_fragment>
	#include <alphahash_fragment>
	#include <specularmap_fragment>
	#include <normal_fragment_begin>
	#include <normal_fragment_maps>
	#include <emissivemap_fragment>
	#include <lights_phong_fragment>
	#include <lights_fragment_begin>
	#include <lights_fragment_maps>
	#include <lights_fragment_end>
	#include <aomap_fragment>
	vec3 outgoingLight = reflectedLight.directDiffuse + reflectedLight.indirectDiffuse + reflectedLight.directSpecular + reflectedLight.indirectSpecular + totalEmissiveRadiance;
	#include <envmap_fragment>
	#include <opaque_fragment>
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
	#include <fog_fragment>
	#include <premultiplied_alpha_fragment>
	#include <dithering_fragment>
}`,Y0=`#define STANDARD
varying vec3 vViewPosition;
#ifdef USE_TRANSMISSION
	varying vec3 vWorldPosition;
#endif
#include <common>
#include <batching_pars_vertex>
#include <uv_pars_vertex>
#include <displacementmap_pars_vertex>
#include <color_pars_vertex>
#include <fog_pars_vertex>
#include <normal_pars_vertex>
#include <morphtarget_pars_vertex>
#include <skinning_pars_vertex>
#include <shadowmap_pars_vertex>
#include <logdepthbuf_pars_vertex>
#include <clipping_planes_pars_vertex>
void main() {
	#include <uv_vertex>
	#include <color_vertex>
	#include <morphinstance_vertex>
	#include <morphcolor_vertex>
	#include <batching_vertex>
	#include <beginnormal_vertex>
	#include <morphnormal_vertex>
	#include <skinbase_vertex>
	#include <skinnormal_vertex>
	#include <defaultnormal_vertex>
	#include <normal_vertex>
	#include <begin_vertex>
	#include <morphtarget_vertex>
	#include <skinning_vertex>
	#include <displacementmap_vertex>
	#include <project_vertex>
	#include <logdepthbuf_vertex>
	#include <clipping_planes_vertex>
	vViewPosition = - mvPosition.xyz;
	#include <worldpos_vertex>
	#include <shadowmap_vertex>
	#include <fog_vertex>
#ifdef USE_TRANSMISSION
	vWorldPosition = worldPosition.xyz;
#endif
}`,K0=`#define STANDARD
#ifdef PHYSICAL
	#define IOR
	#define USE_SPECULAR
#endif
uniform vec3 diffuse;
uniform vec3 emissive;
uniform float roughness;
uniform float metalness;
uniform float opacity;
#ifdef IOR
	uniform float ior;
#endif
#ifdef USE_SPECULAR
	uniform float specularIntensity;
	uniform vec3 specularColor;
	#ifdef USE_SPECULAR_COLORMAP
		uniform sampler2D specularColorMap;
	#endif
	#ifdef USE_SPECULAR_INTENSITYMAP
		uniform sampler2D specularIntensityMap;
	#endif
#endif
#ifdef USE_CLEARCOAT
	uniform float clearcoat;
	uniform float clearcoatRoughness;
#endif
#ifdef USE_DISPERSION
	uniform float dispersion;
#endif
#ifdef USE_IRIDESCENCE
	uniform float iridescence;
	uniform float iridescenceIOR;
	uniform float iridescenceThicknessMinimum;
	uniform float iridescenceThicknessMaximum;
#endif
#ifdef USE_SHEEN
	uniform vec3 sheenColor;
	uniform float sheenRoughness;
	#ifdef USE_SHEEN_COLORMAP
		uniform sampler2D sheenColorMap;
	#endif
	#ifdef USE_SHEEN_ROUGHNESSMAP
		uniform sampler2D sheenRoughnessMap;
	#endif
#endif
#ifdef USE_ANISOTROPY
	uniform vec2 anisotropyVector;
	#ifdef USE_ANISOTROPYMAP
		uniform sampler2D anisotropyMap;
	#endif
#endif
varying vec3 vViewPosition;
#include <common>
#include <dithering_pars_fragment>
#include <color_pars_fragment>
#include <uv_pars_fragment>
#include <map_pars_fragment>
#include <alphamap_pars_fragment>
#include <alphatest_pars_fragment>
#include <alphahash_pars_fragment>
#include <aomap_pars_fragment>
#include <lightmap_pars_fragment>
#include <emissivemap_pars_fragment>
#include <iridescence_fragment>
#include <cube_uv_reflection_fragment>
#include <envmap_common_pars_fragment>
#include <envmap_physical_pars_fragment>
#include <fog_pars_fragment>
#include <lights_pars_begin>
#include <normal_pars_fragment>
#include <lights_physical_pars_fragment>
#include <transmission_pars_fragment>
#include <shadowmap_pars_fragment>
#include <bumpmap_pars_fragment>
#include <normalmap_pars_fragment>
#include <clearcoat_pars_fragment>
#include <iridescence_pars_fragment>
#include <roughnessmap_pars_fragment>
#include <metalnessmap_pars_fragment>
#include <logdepthbuf_pars_fragment>
#include <clipping_planes_pars_fragment>
void main() {
	vec4 diffuseColor = vec4( diffuse, opacity );
	#include <clipping_planes_fragment>
	ReflectedLight reflectedLight = ReflectedLight( vec3( 0.0 ), vec3( 0.0 ), vec3( 0.0 ), vec3( 0.0 ) );
	vec3 totalEmissiveRadiance = emissive;
	#include <logdepthbuf_fragment>
	#include <map_fragment>
	#include <color_fragment>
	#include <alphamap_fragment>
	#include <alphatest_fragment>
	#include <alphahash_fragment>
	#include <roughnessmap_fragment>
	#include <metalnessmap_fragment>
	#include <normal_fragment_begin>
	#include <normal_fragment_maps>
	#include <clearcoat_normal_fragment_begin>
	#include <clearcoat_normal_fragment_maps>
	#include <emissivemap_fragment>
	#include <lights_physical_fragment>
	#include <lights_fragment_begin>
	#include <lights_fragment_maps>
	#include <lights_fragment_end>
	#include <aomap_fragment>
	vec3 totalDiffuse = reflectedLight.directDiffuse + reflectedLight.indirectDiffuse;
	vec3 totalSpecular = reflectedLight.directSpecular + reflectedLight.indirectSpecular;
	#include <transmission_fragment>
	vec3 outgoingLight = totalDiffuse + totalSpecular + totalEmissiveRadiance;
	#ifdef USE_SHEEN
 
		outgoingLight = outgoingLight + sheenSpecularDirect + sheenSpecularIndirect;
 
 	#endif
	#ifdef USE_CLEARCOAT
		float dotNVcc = saturate( dot( geometryClearcoatNormal, geometryViewDir ) );
		vec3 Fcc = F_Schlick( material.clearcoatF0, material.clearcoatF90, dotNVcc );
		outgoingLight = outgoingLight * ( 1.0 - material.clearcoat * Fcc ) + ( clearcoatSpecularDirect + clearcoatSpecularIndirect ) * material.clearcoat;
	#endif
	#include <opaque_fragment>
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
	#include <fog_fragment>
	#include <premultiplied_alpha_fragment>
	#include <dithering_fragment>
}`,Z0=`#define TOON
varying vec3 vViewPosition;
#include <common>
#include <batching_pars_vertex>
#include <uv_pars_vertex>
#include <displacementmap_pars_vertex>
#include <color_pars_vertex>
#include <fog_pars_vertex>
#include <normal_pars_vertex>
#include <morphtarget_pars_vertex>
#include <skinning_pars_vertex>
#include <shadowmap_pars_vertex>
#include <logdepthbuf_pars_vertex>
#include <clipping_planes_pars_vertex>
void main() {
	#include <uv_vertex>
	#include <color_vertex>
	#include <morphinstance_vertex>
	#include <morphcolor_vertex>
	#include <batching_vertex>
	#include <beginnormal_vertex>
	#include <morphnormal_vertex>
	#include <skinbase_vertex>
	#include <skinnormal_vertex>
	#include <defaultnormal_vertex>
	#include <normal_vertex>
	#include <begin_vertex>
	#include <morphtarget_vertex>
	#include <skinning_vertex>
	#include <displacementmap_vertex>
	#include <project_vertex>
	#include <logdepthbuf_vertex>
	#include <clipping_planes_vertex>
	vViewPosition = - mvPosition.xyz;
	#include <worldpos_vertex>
	#include <shadowmap_vertex>
	#include <fog_vertex>
}`,J0=`#define TOON
uniform vec3 diffuse;
uniform vec3 emissive;
uniform float opacity;
#include <common>
#include <dithering_pars_fragment>
#include <color_pars_fragment>
#include <uv_pars_fragment>
#include <map_pars_fragment>
#include <alphamap_pars_fragment>
#include <alphatest_pars_fragment>
#include <alphahash_pars_fragment>
#include <aomap_pars_fragment>
#include <lightmap_pars_fragment>
#include <emissivemap_pars_fragment>
#include <gradientmap_pars_fragment>
#include <fog_pars_fragment>
#include <bsdfs>
#include <lights_pars_begin>
#include <normal_pars_fragment>
#include <lights_toon_pars_fragment>
#include <shadowmap_pars_fragment>
#include <bumpmap_pars_fragment>
#include <normalmap_pars_fragment>
#include <logdepthbuf_pars_fragment>
#include <clipping_planes_pars_fragment>
void main() {
	vec4 diffuseColor = vec4( diffuse, opacity );
	#include <clipping_planes_fragment>
	ReflectedLight reflectedLight = ReflectedLight( vec3( 0.0 ), vec3( 0.0 ), vec3( 0.0 ), vec3( 0.0 ) );
	vec3 totalEmissiveRadiance = emissive;
	#include <logdepthbuf_fragment>
	#include <map_fragment>
	#include <color_fragment>
	#include <alphamap_fragment>
	#include <alphatest_fragment>
	#include <alphahash_fragment>
	#include <normal_fragment_begin>
	#include <normal_fragment_maps>
	#include <emissivemap_fragment>
	#include <lights_toon_fragment>
	#include <lights_fragment_begin>
	#include <lights_fragment_maps>
	#include <lights_fragment_end>
	#include <aomap_fragment>
	vec3 outgoingLight = reflectedLight.directDiffuse + reflectedLight.indirectDiffuse + totalEmissiveRadiance;
	#include <opaque_fragment>
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
	#include <fog_fragment>
	#include <premultiplied_alpha_fragment>
	#include <dithering_fragment>
}`,Q0=`uniform float size;
uniform float scale;
#include <common>
#include <color_pars_vertex>
#include <fog_pars_vertex>
#include <morphtarget_pars_vertex>
#include <logdepthbuf_pars_vertex>
#include <clipping_planes_pars_vertex>
#ifdef USE_POINTS_UV
	varying vec2 vUv;
	uniform mat3 uvTransform;
#endif
void main() {
	#ifdef USE_POINTS_UV
		vUv = ( uvTransform * vec3( uv, 1 ) ).xy;
	#endif
	#include <color_vertex>
	#include <morphinstance_vertex>
	#include <morphcolor_vertex>
	#include <begin_vertex>
	#include <morphtarget_vertex>
	#include <project_vertex>
	gl_PointSize = size;
	#ifdef USE_SIZEATTENUATION
		bool isPerspective = isPerspectiveMatrix( projectionMatrix );
		if ( isPerspective ) gl_PointSize *= ( scale / - mvPosition.z );
	#endif
	#include <logdepthbuf_vertex>
	#include <clipping_planes_vertex>
	#include <worldpos_vertex>
	#include <fog_vertex>
}`,j0=`uniform vec3 diffuse;
uniform float opacity;
#include <common>
#include <color_pars_fragment>
#include <map_particle_pars_fragment>
#include <alphatest_pars_fragment>
#include <alphahash_pars_fragment>
#include <fog_pars_fragment>
#include <logdepthbuf_pars_fragment>
#include <clipping_planes_pars_fragment>
void main() {
	vec4 diffuseColor = vec4( diffuse, opacity );
	#include <clipping_planes_fragment>
	vec3 outgoingLight = vec3( 0.0 );
	#include <logdepthbuf_fragment>
	#include <map_particle_fragment>
	#include <color_fragment>
	#include <alphatest_fragment>
	#include <alphahash_fragment>
	outgoingLight = diffuseColor.rgb;
	#include <opaque_fragment>
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
	#include <fog_fragment>
	#include <premultiplied_alpha_fragment>
}`,e_=`#include <common>
#include <batching_pars_vertex>
#include <fog_pars_vertex>
#include <morphtarget_pars_vertex>
#include <skinning_pars_vertex>
#include <logdepthbuf_pars_vertex>
#include <shadowmap_pars_vertex>
void main() {
	#include <batching_vertex>
	#include <beginnormal_vertex>
	#include <morphinstance_vertex>
	#include <morphnormal_vertex>
	#include <skinbase_vertex>
	#include <skinnormal_vertex>
	#include <defaultnormal_vertex>
	#include <begin_vertex>
	#include <morphtarget_vertex>
	#include <skinning_vertex>
	#include <project_vertex>
	#include <logdepthbuf_vertex>
	#include <worldpos_vertex>
	#include <shadowmap_vertex>
	#include <fog_vertex>
}`,t_=`uniform vec3 color;
uniform float opacity;
#include <common>
#include <fog_pars_fragment>
#include <bsdfs>
#include <lights_pars_begin>
#include <logdepthbuf_pars_fragment>
#include <shadowmap_pars_fragment>
#include <shadowmask_pars_fragment>
void main() {
	#include <logdepthbuf_fragment>
	gl_FragColor = vec4( color, opacity * ( 1.0 - getShadowMask() ) );
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
	#include <fog_fragment>
	#include <premultiplied_alpha_fragment>
}`,n_=`uniform float rotation;
uniform vec2 center;
#include <common>
#include <uv_pars_vertex>
#include <fog_pars_vertex>
#include <logdepthbuf_pars_vertex>
#include <clipping_planes_pars_vertex>
void main() {
	#include <uv_vertex>
	vec4 mvPosition = modelViewMatrix[ 3 ];
	vec2 scale = vec2( length( modelMatrix[ 0 ].xyz ), length( modelMatrix[ 1 ].xyz ) );
	#ifndef USE_SIZEATTENUATION
		bool isPerspective = isPerspectiveMatrix( projectionMatrix );
		if ( isPerspective ) scale *= - mvPosition.z;
	#endif
	vec2 alignedPosition = ( position.xy - ( center - vec2( 0.5 ) ) ) * scale;
	vec2 rotatedPosition;
	rotatedPosition.x = cos( rotation ) * alignedPosition.x - sin( rotation ) * alignedPosition.y;
	rotatedPosition.y = sin( rotation ) * alignedPosition.x + cos( rotation ) * alignedPosition.y;
	mvPosition.xy += rotatedPosition;
	gl_Position = projectionMatrix * mvPosition;
	#include <logdepthbuf_vertex>
	#include <clipping_planes_vertex>
	#include <fog_vertex>
}`,i_=`uniform vec3 diffuse;
uniform float opacity;
#include <common>
#include <uv_pars_fragment>
#include <map_pars_fragment>
#include <alphamap_pars_fragment>
#include <alphatest_pars_fragment>
#include <alphahash_pars_fragment>
#include <fog_pars_fragment>
#include <logdepthbuf_pars_fragment>
#include <clipping_planes_pars_fragment>
void main() {
	vec4 diffuseColor = vec4( diffuse, opacity );
	#include <clipping_planes_fragment>
	vec3 outgoingLight = vec3( 0.0 );
	#include <logdepthbuf_fragment>
	#include <map_fragment>
	#include <alphamap_fragment>
	#include <alphatest_fragment>
	#include <alphahash_fragment>
	outgoingLight = diffuseColor.rgb;
	#include <opaque_fragment>
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
	#include <fog_fragment>
}`,je={alphahash_fragment:wm,alphahash_pars_fragment:Em,alphamap_fragment:Tm,alphamap_pars_fragment:Am,alphatest_fragment:Cm,alphatest_pars_fragment:Rm,aomap_fragment:Pm,aomap_pars_fragment:Lm,batching_pars_vertex:Dm,batching_vertex:Im,begin_vertex:Nm,beginnormal_vertex:Um,bsdfs:Fm,iridescence_fragment:km,bumpmap_pars_fragment:Om,clipping_planes_fragment:Bm,clipping_planes_pars_fragment:zm,clipping_planes_pars_vertex:Gm,clipping_planes_vertex:$m,color_fragment:Vm,color_pars_fragment:Hm,color_pars_vertex:Wm,color_vertex:Xm,common:qm,cube_uv_reflection_fragment:Ym,defaultnormal_vertex:Km,displacementmap_pars_vertex:Zm,displacementmap_vertex:Jm,emissivemap_fragment:Qm,emissivemap_pars_fragment:jm,colorspace_fragment:eg,colorspace_pars_fragment:tg,envmap_fragment:ng,envmap_common_pars_fragment:ig,envmap_pars_fragment:sg,envmap_pars_vertex:rg,envmap_physical_pars_fragment:gg,envmap_vertex:ag,fog_vertex:og,fog_pars_vertex:lg,fog_fragment:cg,fog_pars_fragment:dg,gradientmap_pars_fragment:ug,lightmap_pars_fragment:hg,lights_lambert_fragment:fg,lights_lambert_pars_fragment:pg,lights_pars_begin:mg,lights_toon_fragment:_g,lights_toon_pars_fragment:vg,lights_phong_fragment:xg,lights_phong_pars_fragment:bg,lights_physical_fragment:yg,lights_physical_pars_fragment:Mg,lights_fragment_begin:Sg,lights_fragment_maps:wg,lights_fragment_end:Eg,lightprobes_pars_fragment:Tg,logdepthbuf_fragment:Ag,logdepthbuf_pars_fragment:Cg,logdepthbuf_pars_vertex:Rg,logdepthbuf_vertex:Pg,map_fragment:Lg,map_pars_fragment:Dg,map_particle_fragment:Ig,map_particle_pars_fragment:Ng,metalnessmap_fragment:Ug,metalnessmap_pars_fragment:Fg,morphinstance_vertex:kg,morphcolor_vertex:Og,morphnormal_vertex:Bg,morphtarget_pars_vertex:zg,morphtarget_vertex:Gg,normal_fragment_begin:$g,normal_fragment_maps:Vg,normal_pars_fragment:Hg,normal_pars_vertex:Wg,normal_vertex:Xg,normalmap_pars_fragment:qg,clearcoat_normal_fragment_begin:Yg,clearcoat_normal_fragment_maps:Kg,clearcoat_pars_fragment:Zg,iridescence_pars_fragment:Jg,opaque_fragment:Qg,packing:jg,premultiplied_alpha_fragment:e0,project_vertex:t0,dithering_fragment:n0,dithering_pars_fragment:i0,roughnessmap_fragment:s0,roughnessmap_pars_fragment:r0,shadowmap_pars_fragment:a0,shadowmap_pars_vertex:o0,shadowmap_vertex:l0,shadowmask_pars_fragment:c0,skinbase_vertex:d0,skinning_pars_vertex:u0,skinning_vertex:h0,skinnormal_vertex:f0,specularmap_fragment:p0,specularmap_pars_fragment:m0,tonemapping_fragment:g0,tonemapping_pars_fragment:_0,transmission_fragment:v0,transmission_pars_fragment:x0,uv_pars_fragment:b0,uv_pars_vertex:y0,uv_vertex:M0,worldpos_vertex:S0,background_vert:w0,background_frag:E0,backgroundCube_vert:T0,backgroundCube_frag:A0,cube_vert:C0,cube_frag:R0,depth_vert:P0,depth_frag:L0,distance_vert:D0,distance_frag:I0,equirect_vert:N0,equirect_frag:U0,linedashed_vert:F0,linedashed_frag:k0,meshbasic_vert:O0,meshbasic_frag:B0,meshlambert_vert:z0,meshlambert_frag:G0,meshmatcap_vert:$0,meshmatcap_frag:V0,meshnormal_vert:H0,meshnormal_frag:W0,meshphong_vert:X0,meshphong_frag:q0,meshphysical_vert:Y0,meshphysical_frag:K0,meshtoon_vert:Z0,meshtoon_frag:J0,points_vert:Q0,points_frag:j0,shadow_vert:e_,shadow_frag:t_,sprite_vert:n_,sprite_frag:i_},ye={common:{diffuse:{value:new it(16777215)},opacity:{value:1},map:{value:null},mapTransform:{value:new Xe},alphaMap:{value:null},alphaMapTransform:{value:new Xe},alphaTest:{value:0}},specularmap:{specularMap:{value:null},specularMapTransform:{value:new Xe}},envmap:{envMap:{value:null},envMapRotation:{value:new Xe},reflectivity:{value:1},ior:{value:1.5},refractionRatio:{value:.98},dfgLUT:{value:null}},aomap:{aoMap:{value:null},aoMapIntensity:{value:1},aoMapTransform:{value:new Xe}},lightmap:{lightMap:{value:null},lightMapIntensity:{value:1},lightMapTransform:{value:new Xe}},bumpmap:{bumpMap:{value:null},bumpMapTransform:{value:new Xe},bumpScale:{value:1}},normalmap:{normalMap:{value:null},normalMapTransform:{value:new Xe},normalScale:{value:new Ye(1,1)}},displacementmap:{displacementMap:{value:null},displacementMapTransform:{value:new Xe},displacementScale:{value:1},displacementBias:{value:0}},emissivemap:{emissiveMap:{value:null},emissiveMapTransform:{value:new Xe}},metalnessmap:{metalnessMap:{value:null},metalnessMapTransform:{value:new Xe}},roughnessmap:{roughnessMap:{value:null},roughnessMapTransform:{value:new Xe}},gradientmap:{gradientMap:{value:null}},fog:{fogDensity:{value:25e-5},fogNear:{value:1},fogFar:{value:2e3},fogColor:{value:new it(16777215)}},lights:{ambientLightColor:{value:[]},lightProbe:{value:[]},directionalLights:{value:[],properties:{direction:{},color:{}}},directionalLightShadows:{value:[],properties:{shadowIntensity:1,shadowBias:{},shadowNormalBias:{},shadowRadius:{},shadowMapSize:{}}},directionalShadowMatrix:{value:[]},spotLights:{value:[],properties:{color:{},position:{},direction:{},distance:{},coneCos:{},penumbraCos:{},decay:{}}},spotLightShadows:{value:[],properties:{shadowIntensity:1,shadowBias:{},shadowNormalBias:{},shadowRadius:{},shadowMapSize:{}}},spotLightMap:{value:[]},spotLightMatrix:{value:[]},pointLights:{value:[],properties:{color:{},position:{},decay:{},distance:{}}},pointLightShadows:{value:[],properties:{shadowIntensity:1,shadowBias:{},shadowNormalBias:{},shadowRadius:{},shadowMapSize:{},shadowCameraNear:{},shadowCameraFar:{}}},pointShadowMatrix:{value:[]},hemisphereLights:{value:[],properties:{direction:{},skyColor:{},groundColor:{}}},rectAreaLights:{value:[],properties:{color:{},position:{},width:{},height:{}}},ltc_1:{value:null},ltc_2:{value:null},probesSH:{value:null},probesMin:{value:new U},probesMax:{value:new U},probesResolution:{value:new U}},points:{diffuse:{value:new it(16777215)},opacity:{value:1},size:{value:1},scale:{value:1},map:{value:null},alphaMap:{value:null},alphaMapTransform:{value:new Xe},alphaTest:{value:0},uvTransform:{value:new Xe}},sprite:{diffuse:{value:new it(16777215)},opacity:{value:1},center:{value:new Ye(.5,.5)},rotation:{value:0},map:{value:null},mapTransform:{value:new Xe},alphaMap:{value:null},alphaMapTransform:{value:new Xe},alphaTest:{value:0}}},Gn={basic:{uniforms:nn([ye.common,ye.specularmap,ye.envmap,ye.aomap,ye.lightmap,ye.fog]),vertexShader:je.meshbasic_vert,fragmentShader:je.meshbasic_frag},lambert:{uniforms:nn([ye.common,ye.specularmap,ye.envmap,ye.aomap,ye.lightmap,ye.emissivemap,ye.bumpmap,ye.normalmap,ye.displacementmap,ye.fog,ye.lights,{emissive:{value:new it(0)},envMapIntensity:{value:1}}]),vertexShader:je.meshlambert_vert,fragmentShader:je.meshlambert_frag},phong:{uniforms:nn([ye.common,ye.specularmap,ye.envmap,ye.aomap,ye.lightmap,ye.emissivemap,ye.bumpmap,ye.normalmap,ye.displacementmap,ye.fog,ye.lights,{emissive:{value:new it(0)},specular:{value:new it(1118481)},shininess:{value:30},envMapIntensity:{value:1}}]),vertexShader:je.meshphong_vert,fragmentShader:je.meshphong_frag},standard:{uniforms:nn([ye.common,ye.envmap,ye.aomap,ye.lightmap,ye.emissivemap,ye.bumpmap,ye.normalmap,ye.displacementmap,ye.roughnessmap,ye.metalnessmap,ye.fog,ye.lights,{emissive:{value:new it(0)},roughness:{value:1},metalness:{value:0},envMapIntensity:{value:1}}]),vertexShader:je.meshphysical_vert,fragmentShader:je.meshphysical_frag},toon:{uniforms:nn([ye.common,ye.aomap,ye.lightmap,ye.emissivemap,ye.bumpmap,ye.normalmap,ye.displacementmap,ye.gradientmap,ye.fog,ye.lights,{emissive:{value:new it(0)}}]),vertexShader:je.meshtoon_vert,fragmentShader:je.meshtoon_frag},matcap:{uniforms:nn([ye.common,ye.bumpmap,ye.normalmap,ye.displacementmap,ye.fog,{matcap:{value:null}}]),vertexShader:je.meshmatcap_vert,fragmentShader:je.meshmatcap_frag},points:{uniforms:nn([ye.points,ye.fog]),vertexShader:je.points_vert,fragmentShader:je.points_frag},dashed:{uniforms:nn([ye.common,ye.fog,{scale:{value:1},dashSize:{value:1},totalSize:{value:2}}]),vertexShader:je.linedashed_vert,fragmentShader:je.linedashed_frag},depth:{uniforms:nn([ye.common,ye.displacementmap]),vertexShader:je.depth_vert,fragmentShader:je.depth_frag},normal:{uniforms:nn([ye.common,ye.bumpmap,ye.normalmap,ye.displacementmap,{opacity:{value:1}}]),vertexShader:je.meshnormal_vert,fragmentShader:je.meshnormal_frag},sprite:{uniforms:nn([ye.sprite,ye.fog]),vertexShader:je.sprite_vert,fragmentShader:je.sprite_frag},background:{uniforms:{uvTransform:{value:new Xe},t2D:{value:null},backgroundIntensity:{value:1}},vertexShader:je.background_vert,fragmentShader:je.background_frag},backgroundCube:{uniforms:{envMap:{value:null},backgroundBlurriness:{value:0},backgroundIntensity:{value:1},backgroundRotation:{value:new Xe}},vertexShader:je.backgroundCube_vert,fragmentShader:je.backgroundCube_frag},cube:{uniforms:{tCube:{value:null},tFlip:{value:-1},opacity:{value:1}},vertexShader:je.cube_vert,fragmentShader:je.cube_frag},equirect:{uniforms:{tEquirect:{value:null}},vertexShader:je.equirect_vert,fragmentShader:je.equirect_frag},distance:{uniforms:nn([ye.common,ye.displacementmap,{referencePosition:{value:new U},nearDistance:{value:1},farDistance:{value:1e3}}]),vertexShader:je.distance_vert,fragmentShader:je.distance_frag},shadow:{uniforms:nn([ye.lights,ye.fog,{color:{value:new it(0)},opacity:{value:1}}]),vertexShader:je.shadow_vert,fragmentShader:je.shadow_frag}};Gn.physical={uniforms:nn([Gn.standard.uniforms,{clearcoat:{value:0},clearcoatMap:{value:null},clearcoatMapTransform:{value:new Xe},clearcoatNormalMap:{value:null},clearcoatNormalMapTransform:{value:new Xe},clearcoatNormalScale:{value:new Ye(1,1)},clearcoatRoughness:{value:0},clearcoatRoughnessMap:{value:null},clearcoatRoughnessMapTransform:{value:new Xe},dispersion:{value:0},iridescence:{value:0},iridescenceMap:{value:null},iridescenceMapTransform:{value:new Xe},iridescenceIOR:{value:1.3},iridescenceThicknessMinimum:{value:100},iridescenceThicknessMaximum:{value:400},iridescenceThicknessMap:{value:null},iridescenceThicknessMapTransform:{value:new Xe},sheen:{value:0},sheenColor:{value:new it(0)},sheenColorMap:{value:null},sheenColorMapTransform:{value:new Xe},sheenRoughness:{value:1},sheenRoughnessMap:{value:null},sheenRoughnessMapTransform:{value:new Xe},transmission:{value:0},transmissionMap:{value:null},transmissionMapTransform:{value:new Xe},transmissionSamplerSize:{value:new Ye},transmissionSamplerMap:{value:null},thickness:{value:0},thicknessMap:{value:null},thicknessMapTransform:{value:new Xe},attenuationDistance:{value:0},attenuationColor:{value:new it(0)},specularColor:{value:new it(1,1,1)},specularColorMap:{value:null},specularColorMapTransform:{value:new Xe},specularIntensity:{value:1},specularIntensityMap:{value:null},specularIntensityMapTransform:{value:new Xe},anisotropyVector:{value:new Ye},anisotropyMap:{value:null},anisotropyMapTransform:{value:new Xe}}]),vertexShader:je.meshphysical_vert,fragmentShader:je.meshphysical_frag};const ea={r:0,b:0,g:0},s_=new vt,bh=new Xe;bh.set(-1,0,0,0,1,0,0,0,1);function r_(n,e,t,i,s,r){const a=new it(0);let o=s===!0?0:1,l,c,d=null,f=0,u=null;function g(S){let M=S.isScene===!0?S.background:null;if(M&&M.isTexture){const b=S.backgroundBlurriness>0;M=e.get(M,b)}return M}function p(S){let M=!1;const b=g(S);b===null?m(a,o):b&&b.isColor&&(m(b,1),M=!0);const E=n.xr.getEnvironmentBlendMode();E==="additive"?t.buffers.color.setClear(0,0,0,1,r):E==="alpha-blend"&&t.buffers.color.setClear(0,0,0,0,r),(n.autoClear||M)&&(t.buffers.depth.setTest(!0),t.buffers.depth.setMask(!0),t.buffers.color.setMask(!0),n.clear(n.autoClearColor,n.autoClearDepth,n.autoClearStencil))}function _(S,M){const b=g(M);b&&(b.isCubeTexture||b.mapping===Ya)?(c===void 0&&(c=new In(new _r(1,1,1),new qn({name:"BackgroundCubeMaterial",uniforms:Gs(Gn.backgroundCube.uniforms),vertexShader:Gn.backgroundCube.vertexShader,fragmentShader:Gn.backgroundCube.fragmentShader,side:ln,depthTest:!1,depthWrite:!1,fog:!1,allowOverride:!1})),c.geometry.deleteAttribute("normal"),c.geometry.deleteAttribute("uv"),c.onBeforeRender=function(E,y,C){this.matrixWorld.copyPosition(C.matrixWorld)},Object.defineProperty(c.material,"envMap",{get:function(){return this.uniforms.envMap.value}}),i.update(c)),c.material.uniforms.envMap.value=b,c.material.uniforms.backgroundBlurriness.value=M.backgroundBlurriness,c.material.uniforms.backgroundIntensity.value=M.backgroundIntensity,c.material.uniforms.backgroundRotation.value.setFromMatrix4(s_.makeRotationFromEuler(M.backgroundRotation)).transpose(),b.isCubeTexture&&b.isRenderTargetTexture===!1&&c.material.uniforms.backgroundRotation.value.premultiply(bh),c.material.toneMapped=rt.getTransfer(b.colorSpace)!==mt,(d!==b||f!==b.version||u!==n.toneMapping)&&(c.material.needsUpdate=!0,d=b,f=b.version,u=n.toneMapping),c.layers.enableAll(),S.unshift(c,c.geometry,c.material,0,0,null)):b&&b.isTexture&&(l===void 0&&(l=new In(new Za(2,2),new qn({name:"BackgroundMaterial",uniforms:Gs(Gn.background.uniforms),vertexShader:Gn.background.vertexShader,fragmentShader:Gn.background.fragmentShader,side:Ai,depthTest:!1,depthWrite:!1,fog:!1,allowOverride:!1})),l.geometry.deleteAttribute("normal"),Object.defineProperty(l.material,"map",{get:function(){return this.uniforms.t2D.value}}),i.update(l)),l.material.uniforms.t2D.value=b,l.material.uniforms.backgroundIntensity.value=M.backgroundIntensity,l.material.toneMapped=rt.getTransfer(b.colorSpace)!==mt,b.matrixAutoUpdate===!0&&b.updateMatrix(),l.material.uniforms.uvTransform.value.copy(b.matrix),(d!==b||f!==b.version||u!==n.toneMapping)&&(l.material.needsUpdate=!0,d=b,f=b.version,u=n.toneMapping),l.layers.enableAll(),S.unshift(l,l.geometry,l.material,0,0,null))}function m(S,M){S.getRGB(ea,gh(n)),t.buffers.color.setClear(ea.r,ea.g,ea.b,M,r)}function h(){c!==void 0&&(c.geometry.dispose(),c.material.dispose(),c=void 0),l!==void 0&&(l.geometry.dispose(),l.material.dispose(),l=void 0)}return{getClearColor:function(){return a},setClearColor:function(S,M=1){a.set(S),o=M,m(a,o)},getClearAlpha:function(){return o},setClearAlpha:function(S){o=S,m(a,o)},render:p,addToRenderList:_,dispose:h}}function a_(n,e){const t=n.getParameter(n.MAX_VERTEX_ATTRIBS),i={},s=u(null);let r=s,a=!1;function o(P,L,B,q,O){let Y=!1;const K=f(P,q,B,L);r!==K&&(r=K,c(r.object)),Y=g(P,q,B,O),Y&&p(P,q,B,O),O!==null&&e.update(O,n.ELEMENT_ARRAY_BUFFER),(Y||a)&&(a=!1,b(P,L,B,q),O!==null&&n.bindBuffer(n.ELEMENT_ARRAY_BUFFER,e.get(O).buffer))}function l(){return n.createVertexArray()}function c(P){return n.bindVertexArray(P)}function d(P){return n.deleteVertexArray(P)}function f(P,L,B,q){const O=q.wireframe===!0;let Y=i[L.id];Y===void 0&&(Y={},i[L.id]=Y);const K=P.isInstancedMesh===!0?P.id:0;let ne=Y[K];ne===void 0&&(ne={},Y[K]=ne);let re=ne[B.id];re===void 0&&(re={},ne[B.id]=re);let xe=re[O];return xe===void 0&&(xe=u(l()),re[O]=xe),xe}function u(P){const L=[],B=[],q=[];for(let O=0;O<t;O++)L[O]=0,B[O]=0,q[O]=0;return{geometry:null,program:null,wireframe:!1,newAttributes:L,enabledAttributes:B,attributeDivisors:q,object:P,attributes:{},index:null}}function g(P,L,B,q){const O=r.attributes,Y=L.attributes;let K=0;const ne=B.getAttributes();for(const re in ne)if(ne[re].location>=0){const Se=O[re];let Ce=Y[re];if(Ce===void 0&&(re==="instanceMatrix"&&P.instanceMatrix&&(Ce=P.instanceMatrix),re==="instanceColor"&&P.instanceColor&&(Ce=P.instanceColor)),Se===void 0||Se.attribute!==Ce||Ce&&Se.data!==Ce.data)return!0;K++}return r.attributesNum!==K||r.index!==q}function p(P,L,B,q){const O={},Y=L.attributes;let K=0;const ne=B.getAttributes();for(const re in ne)if(ne[re].location>=0){let Se=Y[re];Se===void 0&&(re==="instanceMatrix"&&P.instanceMatrix&&(Se=P.instanceMatrix),re==="instanceColor"&&P.instanceColor&&(Se=P.instanceColor));const Ce={};Ce.attribute=Se,Se&&Se.data&&(Ce.data=Se.data),O[re]=Ce,K++}r.attributes=O,r.attributesNum=K,r.index=q}function _(){const P=r.newAttributes;for(let L=0,B=P.length;L<B;L++)P[L]=0}function m(P){h(P,0)}function h(P,L){const B=r.newAttributes,q=r.enabledAttributes,O=r.attributeDivisors;B[P]=1,q[P]===0&&(n.enableVertexAttribArray(P),q[P]=1),O[P]!==L&&(n.vertexAttribDivisor(P,L),O[P]=L)}function S(){const P=r.newAttributes,L=r.enabledAttributes;for(let B=0,q=L.length;B<q;B++)L[B]!==P[B]&&(n.disableVertexAttribArray(B),L[B]=0)}function M(P,L,B,q,O,Y,K){K===!0?n.vertexAttribIPointer(P,L,B,O,Y):n.vertexAttribPointer(P,L,B,q,O,Y)}function b(P,L,B,q){_();const O=q.attributes,Y=B.getAttributes(),K=L.defaultAttributeValues;for(const ne in Y){const re=Y[ne];if(re.location>=0){let xe=O[ne];if(xe===void 0&&(ne==="instanceMatrix"&&P.instanceMatrix&&(xe=P.instanceMatrix),ne==="instanceColor"&&P.instanceColor&&(xe=P.instanceColor)),xe!==void 0){const Se=xe.normalized,Ce=xe.itemSize,H=e.get(xe);if(H===void 0)continue;const ie=H.buffer,te=H.type,F=H.bytesPerElement,ee=te===n.INT||te===n.UNSIGNED_INT||xe.gpuType===sc;if(xe.isInterleavedBufferAttribute){const $=xe.data,fe=$.stride,Te=xe.offset;if($.isInstancedInterleavedBuffer){for(let le=0;le<re.locationSize;le++)h(re.location+le,$.meshPerAttribute);P.isInstancedMesh!==!0&&q._maxInstanceCount===void 0&&(q._maxInstanceCount=$.meshPerAttribute*$.count)}else for(let le=0;le<re.locationSize;le++)m(re.location+le);n.bindBuffer(n.ARRAY_BUFFER,ie);for(let le=0;le<re.locationSize;le++)M(re.location+le,Ce/re.locationSize,te,Se,fe*F,(Te+Ce/re.locationSize*le)*F,ee)}else{if(xe.isInstancedBufferAttribute){for(let $=0;$<re.locationSize;$++)h(re.location+$,xe.meshPerAttribute);P.isInstancedMesh!==!0&&q._maxInstanceCount===void 0&&(q._maxInstanceCount=xe.meshPerAttribute*xe.count)}else for(let $=0;$<re.locationSize;$++)m(re.location+$);n.bindBuffer(n.ARRAY_BUFFER,ie);for(let $=0;$<re.locationSize;$++)M(re.location+$,Ce/re.locationSize,te,Se,Ce*F,Ce/re.locationSize*$*F,ee)}}else if(K!==void 0){const Se=K[ne];if(Se!==void 0)switch(Se.length){case 2:n.vertexAttrib2fv(re.location,Se);break;case 3:n.vertexAttrib3fv(re.location,Se);break;case 4:n.vertexAttrib4fv(re.location,Se);break;default:n.vertexAttrib1fv(re.location,Se)}}}}S()}function E(){T();for(const P in i){const L=i[P];for(const B in L){const q=L[B];for(const O in q){const Y=q[O];for(const K in Y)d(Y[K].object),delete Y[K];delete q[O]}}delete i[P]}}function y(P){if(i[P.id]===void 0)return;const L=i[P.id];for(const B in L){const q=L[B];for(const O in q){const Y=q[O];for(const K in Y)d(Y[K].object),delete Y[K];delete q[O]}}delete i[P.id]}function C(P){for(const L in i){const B=i[L];for(const q in B){const O=B[q];if(O[P.id]===void 0)continue;const Y=O[P.id];for(const K in Y)d(Y[K].object),delete Y[K];delete O[P.id]}}}function x(P){for(const L in i){const B=i[L],q=P.isInstancedMesh===!0?P.id:0,O=B[q];if(O!==void 0){for(const Y in O){const K=O[Y];for(const ne in K)d(K[ne].object),delete K[ne];delete O[Y]}delete B[q],Object.keys(B).length===0&&delete i[L]}}}function T(){R(),a=!0,r!==s&&(r=s,c(r.object))}function R(){s.geometry=null,s.program=null,s.wireframe=!1}return{setup:o,reset:T,resetDefaultState:R,dispose:E,releaseStatesOfGeometry:y,releaseStatesOfObject:x,releaseStatesOfProgram:C,initAttributes:_,enableAttribute:m,disableUnusedAttributes:S}}function o_(n,e,t){let i;function s(l){i=l}function r(l,c){n.drawArrays(i,l,c),t.update(c,i,1)}function a(l,c,d){d!==0&&(n.drawArraysInstanced(i,l,c,d),t.update(c,i,d))}function o(l,c,d){if(d===0)return;e.get("WEBGL_multi_draw").multiDrawArraysWEBGL(i,l,0,c,0,d);let u=0;for(let g=0;g<d;g++)u+=c[g];t.update(u,i,1)}this.setMode=s,this.render=r,this.renderInstances=a,this.renderMultiDraw=o}function l_(n,e,t,i){let s;function r(){if(s!==void 0)return s;if(e.has("EXT_texture_filter_anisotropic")===!0){const C=e.get("EXT_texture_filter_anisotropic");s=n.getParameter(C.MAX_TEXTURE_MAX_ANISOTROPY_EXT)}else s=0;return s}function a(C){return!(C!==Dn&&i.convert(C)!==n.getParameter(n.IMPLEMENTATION_COLOR_READ_FORMAT))}function o(C){const x=C===ai&&(e.has("EXT_color_buffer_half_float")||e.has("EXT_color_buffer_float"));return!(C!==fn&&i.convert(C)!==n.getParameter(n.IMPLEMENTATION_COLOR_READ_TYPE)&&C!==Ln&&!x)}function l(C){if(C==="highp"){if(n.getShaderPrecisionFormat(n.VERTEX_SHADER,n.HIGH_FLOAT).precision>0&&n.getShaderPrecisionFormat(n.FRAGMENT_SHADER,n.HIGH_FLOAT).precision>0)return"highp";C="mediump"}return C==="mediump"&&n.getShaderPrecisionFormat(n.VERTEX_SHADER,n.MEDIUM_FLOAT).precision>0&&n.getShaderPrecisionFormat(n.FRAGMENT_SHADER,n.MEDIUM_FLOAT).precision>0?"mediump":"lowp"}let c=t.precision!==void 0?t.precision:"highp";const d=l(c);d!==c&&(Ve("WebGLRenderer:",c,"not supported, using",d,"instead."),c=d);const f=t.logarithmicDepthBuffer===!0,u=t.reversedDepthBuffer===!0&&e.has("EXT_clip_control");t.reversedDepthBuffer===!0&&u===!1&&Ve("WebGLRenderer: Unable to use reversed depth buffer due to missing EXT_clip_control extension. Fallback to default depth buffer.");const g=n.getParameter(n.MAX_TEXTURE_IMAGE_UNITS),p=n.getParameter(n.MAX_VERTEX_TEXTURE_IMAGE_UNITS),_=n.getParameter(n.MAX_TEXTURE_SIZE),m=n.getParameter(n.MAX_CUBE_MAP_TEXTURE_SIZE),h=n.getParameter(n.MAX_VERTEX_ATTRIBS),S=n.getParameter(n.MAX_VERTEX_UNIFORM_VECTORS),M=n.getParameter(n.MAX_VARYING_VECTORS),b=n.getParameter(n.MAX_FRAGMENT_UNIFORM_VECTORS),E=n.getParameter(n.MAX_SAMPLES),y=n.getParameter(n.SAMPLES);return{isWebGL2:!0,getMaxAnisotropy:r,getMaxPrecision:l,textureFormatReadable:a,textureTypeReadable:o,precision:c,logarithmicDepthBuffer:f,reversedDepthBuffer:u,maxTextures:g,maxVertexTextures:p,maxTextureSize:_,maxCubemapSize:m,maxAttributes:h,maxVertexUniforms:S,maxVaryings:M,maxFragmentUniforms:b,maxSamples:E,samples:y}}function c_(n){const e=this;let t=null,i=0,s=!1,r=!1;const a=new Oi,o=new Xe,l={value:null,needsUpdate:!1};this.uniform=l,this.numPlanes=0,this.numIntersection=0,this.init=function(f,u){const g=f.length!==0||u||i!==0||s;return s=u,i=f.length,g},this.beginShadows=function(){r=!0,d(null)},this.endShadows=function(){r=!1},this.setGlobalState=function(f,u){t=d(f,u,0)},this.setState=function(f,u,g){const p=f.clippingPlanes,_=f.clipIntersection,m=f.clipShadows,h=n.get(f);if(!s||p===null||p.length===0||r&&!m)r?d(null):c();else{const S=r?0:i,M=S*4;let b=h.clippingState||null;l.value=b,b=d(p,u,M,g);for(let E=0;E!==M;++E)b[E]=t[E];h.clippingState=b,this.numIntersection=_?this.numPlanes:0,this.numPlanes+=S}};function c(){l.value!==t&&(l.value=t,l.needsUpdate=i>0),e.numPlanes=i,e.numIntersection=0}function d(f,u,g,p){const _=f!==null?f.length:0;let m=null;if(_!==0){if(m=l.value,p!==!0||m===null){const h=g+_*4,S=u.matrixWorldInverse;o.getNormalMatrix(S),(m===null||m.length<h)&&(m=new Float32Array(h));for(let M=0,b=g;M!==_;++M,b+=4)a.copy(f[M]).applyMatrix4(S,o),a.normal.toArray(m,b),m[b+3]=a.constant}l.value=m,l.needsUpdate=!0}return e.numPlanes=_,e.numIntersection=0,m}}const wi=4,Id=[.125,.215,.35,.446,.526,.582],zi=20,d_=256,ir=new Ja,Nd=new it;let Uo=null,Fo=0,ko=0,Oo=!1;const u_=new U;class Ud{constructor(e){this._renderer=e,this._pingPongRenderTarget=null,this._lodMax=0,this._cubeSize=0,this._sizeLods=[],this._sigmas=[],this._lodMeshes=[],this._backgroundBox=null,this._cubemapMaterial=null,this._equirectMaterial=null,this._blurMaterial=null,this._ggxMaterial=null}fromScene(e,t=0,i=.1,s=100,r={}){const{size:a=256,position:o=u_}=r;Uo=this._renderer.getRenderTarget(),Fo=this._renderer.getActiveCubeFace(),ko=this._renderer.getActiveMipmapLevel(),Oo=this._renderer.xr.enabled,this._renderer.xr.enabled=!1,this._setSize(a);const l=this._allocateTargets();return l.depthBuffer=!0,this._sceneToCubeUV(e,i,s,l,o),t>0&&this._blur(l,0,0,t),this._applyPMREM(l),this._cleanup(l),l}fromEquirectangular(e,t=null){return this._fromTexture(e,t)}fromCubemap(e,t=null){return this._fromTexture(e,t)}compileCubemapShader(){this._cubemapMaterial===null&&(this._cubemapMaterial=Od(),this._compileMaterial(this._cubemapMaterial))}compileEquirectangularShader(){this._equirectMaterial===null&&(this._equirectMaterial=kd(),this._compileMaterial(this._equirectMaterial))}dispose(){this._dispose(),this._cubemapMaterial!==null&&this._cubemapMaterial.dispose(),this._equirectMaterial!==null&&this._equirectMaterial.dispose(),this._backgroundBox!==null&&(this._backgroundBox.geometry.dispose(),this._backgroundBox.material.dispose())}_setSize(e){this._lodMax=Math.floor(Math.log2(e)),this._cubeSize=Math.pow(2,this._lodMax)}_dispose(){this._blurMaterial!==null&&this._blurMaterial.dispose(),this._ggxMaterial!==null&&this._ggxMaterial.dispose(),this._pingPongRenderTarget!==null&&this._pingPongRenderTarget.dispose();for(let e=0;e<this._lodMeshes.length;e++)this._lodMeshes[e].geometry.dispose()}_cleanup(e){this._renderer.setRenderTarget(Uo,Fo,ko),this._renderer.xr.enabled=Oo,e.scissorTest=!1,xs(e,0,0,e.width,e.height)}_fromTexture(e,t){e.mapping===qi||e.mapping===Bs?this._setSize(e.image.length===0?16:e.image[0].width||e.image[0].image.width):this._setSize(e.image.width/4),Uo=this._renderer.getRenderTarget(),Fo=this._renderer.getActiveCubeFace(),ko=this._renderer.getActiveMipmapLevel(),Oo=this._renderer.xr.enabled,this._renderer.xr.enabled=!1;const i=t||this._allocateTargets();return this._textureToCubeUV(e,i),this._applyPMREM(i),this._cleanup(i),i}_allocateTargets(){const e=3*Math.max(this._cubeSize,112),t=4*this._cubeSize,i={magFilter:Zt,minFilter:Zt,generateMipmaps:!1,type:ai,format:Dn,colorSpace:Pa,depthBuffer:!1},s=Fd(e,t,i);if(this._pingPongRenderTarget===null||this._pingPongRenderTarget.width!==e||this._pingPongRenderTarget.height!==t){this._pingPongRenderTarget!==null&&this._dispose(),this._pingPongRenderTarget=Fd(e,t,i);const{_lodMax:r}=this;({lodMeshes:this._lodMeshes,sizeLods:this._sizeLods,sigmas:this._sigmas}=h_(r)),this._blurMaterial=p_(r,e,t),this._ggxMaterial=f_(r,e,t)}return s}_compileMaterial(e){const t=new In(new Vt,e);this._renderer.compile(t,ir)}_sceneToCubeUV(e,t,i,s,r){const l=new yn(90,1,t,i),c=[1,-1,1,1,1,1],d=[1,1,1,-1,-1,-1],f=this._renderer,u=f.autoClear,g=f.toneMapping;f.getClearColor(Nd),f.toneMapping=Hn,f.autoClear=!1,f.state.buffers.depth.getReversed()&&(f.setRenderTarget(s),f.clearDepth(),f.setRenderTarget(null)),this._backgroundBox===null&&(this._backgroundBox=new In(new _r,new oh({name:"PMREM.Background",side:ln,depthWrite:!1,depthTest:!1})));const _=this._backgroundBox,m=_.material;let h=!1;const S=e.background;S?S.isColor&&(m.color.copy(S),e.background=null,h=!0):(m.color.copy(Nd),h=!0);for(let M=0;M<6;M++){const b=M%3;b===0?(l.up.set(0,c[M],0),l.position.set(r.x,r.y,r.z),l.lookAt(r.x+d[M],r.y,r.z)):b===1?(l.up.set(0,0,c[M]),l.position.set(r.x,r.y,r.z),l.lookAt(r.x,r.y+d[M],r.z)):(l.up.set(0,c[M],0),l.position.set(r.x,r.y,r.z),l.lookAt(r.x,r.y,r.z+d[M]));const E=this._cubeSize;xs(s,b*E,M>2?E:0,E,E),f.setRenderTarget(s),h&&f.render(_,l),f.render(e,l)}f.toneMapping=g,f.autoClear=u,e.background=S}_textureToCubeUV(e,t){const i=this._renderer,s=e.mapping===qi||e.mapping===Bs;s?(this._cubemapMaterial===null&&(this._cubemapMaterial=Od()),this._cubemapMaterial.uniforms.flipEnvMap.value=e.isRenderTargetTexture===!1?-1:1):this._equirectMaterial===null&&(this._equirectMaterial=kd());const r=s?this._cubemapMaterial:this._equirectMaterial,a=this._lodMeshes[0];a.material=r;const o=r.uniforms;o.envMap.value=e;const l=this._cubeSize;xs(t,0,0,3*l,2*l),i.setRenderTarget(t),i.render(a,ir)}_applyPMREM(e){const t=this._renderer,i=t.autoClear;t.autoClear=!1;const s=this._lodMeshes.length;for(let r=1;r<s;r++)this._applyGGXFilter(e,r-1,r);t.autoClear=i}_applyGGXFilter(e,t,i){const s=this._renderer,r=this._pingPongRenderTarget,a=this._ggxMaterial,o=this._lodMeshes[i];o.material=a;const l=a.uniforms,c=i/(this._lodMeshes.length-1),d=t/(this._lodMeshes.length-1),f=Math.sqrt(c*c-d*d),u=0+c*1.25,g=f*u,{_lodMax:p}=this,_=this._sizeLods[i],m=3*_*(i>p-wi?i-p+wi:0),h=4*(this._cubeSize-_);l.envMap.value=e.texture,l.roughness.value=g,l.mipInt.value=p-t,xs(r,m,h,3*_,2*_),s.setRenderTarget(r),s.render(o,ir),l.envMap.value=r.texture,l.roughness.value=0,l.mipInt.value=p-i,xs(e,m,h,3*_,2*_),s.setRenderTarget(e),s.render(o,ir)}_blur(e,t,i,s,r){const a=this._pingPongRenderTarget;this._halfBlur(e,a,t,i,s,"latitudinal",r),this._halfBlur(a,e,i,i,s,"longitudinal",r)}_halfBlur(e,t,i,s,r,a,o){const l=this._renderer,c=this._blurMaterial;a!=="latitudinal"&&a!=="longitudinal"&&st("blur direction must be either latitudinal or longitudinal!");const d=3,f=this._lodMeshes[s];f.material=c;const u=c.uniforms,g=this._sizeLods[i]-1,p=isFinite(r)?Math.PI/(2*g):2*Math.PI/(2*zi-1),_=r/p,m=isFinite(r)?1+Math.floor(d*_):zi;m>zi&&Ve(`sigmaRadians, ${r}, is too large and will clip, as it requested ${m} samples when the maximum is set to ${zi}`);const h=[];let S=0;for(let C=0;C<zi;++C){const x=C/_,T=Math.exp(-x*x/2);h.push(T),C===0?S+=T:C<m&&(S+=2*T)}for(let C=0;C<h.length;C++)h[C]=h[C]/S;u.envMap.value=e.texture,u.samples.value=m,u.weights.value=h,u.latitudinal.value=a==="latitudinal",o&&(u.poleAxis.value=o);const{_lodMax:M}=this;u.dTheta.value=p,u.mipInt.value=M-i;const b=this._sizeLods[s],E=3*b*(s>M-wi?s-M+wi:0),y=4*(this._cubeSize-b);xs(t,E,y,3*b,2*b),l.setRenderTarget(t),l.render(f,ir)}}function h_(n){const e=[],t=[],i=[];let s=n;const r=n-wi+1+Id.length;for(let a=0;a<r;a++){const o=Math.pow(2,s);e.push(o);let l=1/o;a>n-wi?l=Id[a-n+wi-1]:a===0&&(l=0),t.push(l);const c=1/(o-2),d=-c,f=1+c,u=[d,d,f,d,f,f,d,d,f,f,d,f],g=6,p=6,_=3,m=2,h=1,S=new Float32Array(_*p*g),M=new Float32Array(m*p*g),b=new Float32Array(h*p*g);for(let y=0;y<g;y++){const C=y%3*2/3-1,x=y>2?0:-1,T=[C,x,0,C+2/3,x,0,C+2/3,x+1,0,C,x,0,C+2/3,x+1,0,C,x+1,0];S.set(T,_*p*y),M.set(u,m*p*y);const R=[y,y,y,y,y,y];b.set(R,h*p*y)}const E=new Vt;E.setAttribute("position",new Sn(S,_)),E.setAttribute("uv",new Sn(M,m)),E.setAttribute("faceIndex",new Sn(b,h)),i.push(new In(E,null)),s>wi&&s--}return{lodMeshes:i,sizeLods:e,sigmas:t}}function Fd(n,e,t){const i=new Wn(n,e,t);return i.texture.mapping=Ya,i.texture.name="PMREM.cubeUv",i.scissorTest=!0,i}function xs(n,e,t,i,s){n.viewport.set(e,t,i,s),n.scissor.set(e,t,i,s)}function f_(n,e,t){return new qn({name:"PMREMGGXConvolution",defines:{GGX_SAMPLES:d_,CUBEUV_TEXEL_WIDTH:1/e,CUBEUV_TEXEL_HEIGHT:1/t,CUBEUV_MAX_MIP:`${n}.0`},uniforms:{envMap:{value:null},roughness:{value:0},mipInt:{value:0}},vertexShader:Qa(),fragmentShader:`

			precision highp float;
			precision highp int;

			varying vec3 vOutputDirection;

			uniform sampler2D envMap;
			uniform float roughness;
			uniform float mipInt;

			#define ENVMAP_TYPE_CUBE_UV
			#include <cube_uv_reflection_fragment>

			#define PI 3.14159265359

			// Van der Corput radical inverse
			float radicalInverse_VdC(uint bits) {
				bits = (bits << 16u) | (bits >> 16u);
				bits = ((bits & 0x55555555u) << 1u) | ((bits & 0xAAAAAAAAu) >> 1u);
				bits = ((bits & 0x33333333u) << 2u) | ((bits & 0xCCCCCCCCu) >> 2u);
				bits = ((bits & 0x0F0F0F0Fu) << 4u) | ((bits & 0xF0F0F0F0u) >> 4u);
				bits = ((bits & 0x00FF00FFu) << 8u) | ((bits & 0xFF00FF00u) >> 8u);
				return float(bits) * 2.3283064365386963e-10; // / 0x100000000
			}

			// Hammersley sequence
			vec2 hammersley(uint i, uint N) {
				return vec2(float(i) / float(N), radicalInverse_VdC(i));
			}

			// GGX VNDF importance sampling (Eric Heitz 2018)
			// "Sampling the GGX Distribution of Visible Normals"
			// https://jcgt.org/published/0007/04/01/
			vec3 importanceSampleGGX_VNDF(vec2 Xi, vec3 V, float roughness) {
				float alpha = roughness * roughness;

				// Section 4.1: Orthonormal basis
				vec3 T1 = vec3(1.0, 0.0, 0.0);
				vec3 T2 = cross(V, T1);

				// Section 4.2: Parameterization of projected area
				float r = sqrt(Xi.x);
				float phi = 2.0 * PI * Xi.y;
				float t1 = r * cos(phi);
				float t2 = r * sin(phi);
				float s = 0.5 * (1.0 + V.z);
				t2 = (1.0 - s) * sqrt(1.0 - t1 * t1) + s * t2;

				// Section 4.3: Reprojection onto hemisphere
				vec3 Nh = t1 * T1 + t2 * T2 + sqrt(max(0.0, 1.0 - t1 * t1 - t2 * t2)) * V;

				// Section 3.4: Transform back to ellipsoid configuration
				return normalize(vec3(alpha * Nh.x, alpha * Nh.y, max(0.0, Nh.z)));
			}

			void main() {
				vec3 N = normalize(vOutputDirection);
				vec3 V = N; // Assume view direction equals normal for pre-filtering

				vec3 prefilteredColor = vec3(0.0);
				float totalWeight = 0.0;

				// For very low roughness, just sample the environment directly
				if (roughness < 0.001) {
					gl_FragColor = vec4(bilinearCubeUV(envMap, N, mipInt), 1.0);
					return;
				}

				// Tangent space basis for VNDF sampling
				vec3 up = abs(N.z) < 0.999 ? vec3(0.0, 0.0, 1.0) : vec3(1.0, 0.0, 0.0);
				vec3 tangent = normalize(cross(up, N));
				vec3 bitangent = cross(N, tangent);

				for(uint i = 0u; i < uint(GGX_SAMPLES); i++) {
					vec2 Xi = hammersley(i, uint(GGX_SAMPLES));

					// For PMREM, V = N, so in tangent space V is always (0, 0, 1)
					vec3 H_tangent = importanceSampleGGX_VNDF(Xi, vec3(0.0, 0.0, 1.0), roughness);

					// Transform H back to world space
					vec3 H = normalize(tangent * H_tangent.x + bitangent * H_tangent.y + N * H_tangent.z);
					vec3 L = normalize(2.0 * dot(V, H) * H - V);

					float NdotL = max(dot(N, L), 0.0);

					if(NdotL > 0.0) {
						// Sample environment at fixed mip level
						// VNDF importance sampling handles the distribution filtering
						vec3 sampleColor = bilinearCubeUV(envMap, L, mipInt);

						// Weight by NdotL for the split-sum approximation
						// VNDF PDF naturally accounts for the visible microfacet distribution
						prefilteredColor += sampleColor * NdotL;
						totalWeight += NdotL;
					}
				}

				if (totalWeight > 0.0) {
					prefilteredColor = prefilteredColor / totalWeight;
				}

				gl_FragColor = vec4(prefilteredColor, 1.0);
			}
		`,blending:ii,depthTest:!1,depthWrite:!1})}function p_(n,e,t){const i=new Float32Array(zi),s=new U(0,1,0);return new qn({name:"SphericalGaussianBlur",defines:{n:zi,CUBEUV_TEXEL_WIDTH:1/e,CUBEUV_TEXEL_HEIGHT:1/t,CUBEUV_MAX_MIP:`${n}.0`},uniforms:{envMap:{value:null},samples:{value:1},weights:{value:i},latitudinal:{value:!1},dTheta:{value:0},mipInt:{value:0},poleAxis:{value:s}},vertexShader:Qa(),fragmentShader:`

			precision mediump float;
			precision mediump int;

			varying vec3 vOutputDirection;

			uniform sampler2D envMap;
			uniform int samples;
			uniform float weights[ n ];
			uniform bool latitudinal;
			uniform float dTheta;
			uniform float mipInt;
			uniform vec3 poleAxis;

			#define ENVMAP_TYPE_CUBE_UV
			#include <cube_uv_reflection_fragment>

			vec3 getSample( float theta, vec3 axis ) {

				float cosTheta = cos( theta );
				// Rodrigues' axis-angle rotation
				vec3 sampleDirection = vOutputDirection * cosTheta
					+ cross( axis, vOutputDirection ) * sin( theta )
					+ axis * dot( axis, vOutputDirection ) * ( 1.0 - cosTheta );

				return bilinearCubeUV( envMap, sampleDirection, mipInt );

			}

			void main() {

				vec3 axis = latitudinal ? poleAxis : cross( poleAxis, vOutputDirection );

				if ( all( equal( axis, vec3( 0.0 ) ) ) ) {

					axis = vec3( vOutputDirection.z, 0.0, - vOutputDirection.x );

				}

				axis = normalize( axis );

				gl_FragColor = vec4( 0.0, 0.0, 0.0, 1.0 );
				gl_FragColor.rgb += weights[ 0 ] * getSample( 0.0, axis );

				for ( int i = 1; i < n; i++ ) {

					if ( i >= samples ) {

						break;

					}

					float theta = dTheta * float( i );
					gl_FragColor.rgb += weights[ i ] * getSample( -1.0 * theta, axis );
					gl_FragColor.rgb += weights[ i ] * getSample( theta, axis );

				}

			}
		`,blending:ii,depthTest:!1,depthWrite:!1})}function kd(){return new qn({name:"EquirectangularToCubeUV",uniforms:{envMap:{value:null}},vertexShader:Qa(),fragmentShader:`

			precision mediump float;
			precision mediump int;

			varying vec3 vOutputDirection;

			uniform sampler2D envMap;

			#include <common>

			void main() {

				vec3 outputDirection = normalize( vOutputDirection );
				vec2 uv = equirectUv( outputDirection );

				gl_FragColor = vec4( texture2D ( envMap, uv ).rgb, 1.0 );

			}
		`,blending:ii,depthTest:!1,depthWrite:!1})}function Od(){return new qn({name:"CubemapToCubeUV",uniforms:{envMap:{value:null},flipEnvMap:{value:-1}},vertexShader:Qa(),fragmentShader:`

			precision mediump float;
			precision mediump int;

			uniform float flipEnvMap;

			varying vec3 vOutputDirection;

			uniform samplerCube envMap;

			void main() {

				gl_FragColor = textureCube( envMap, vec3( flipEnvMap * vOutputDirection.x, vOutputDirection.yz ) );

			}
		`,blending:ii,depthTest:!1,depthWrite:!1})}function Qa(){return`

		precision mediump float;
		precision mediump int;

		attribute float faceIndex;

		varying vec3 vOutputDirection;

		// RH coordinate system; PMREM face-indexing convention
		vec3 getDirection( vec2 uv, float face ) {

			uv = 2.0 * uv - 1.0;

			vec3 direction = vec3( uv, 1.0 );

			if ( face == 0.0 ) {

				direction = direction.zyx; // ( 1, v, u ) pos x

			} else if ( face == 1.0 ) {

				direction = direction.xzy;
				direction.xz *= -1.0; // ( -u, 1, -v ) pos y

			} else if ( face == 2.0 ) {

				direction.x *= -1.0; // ( -u, v, 1 ) pos z

			} else if ( face == 3.0 ) {

				direction = direction.zyx;
				direction.xz *= -1.0; // ( -1, v, -u ) neg x

			} else if ( face == 4.0 ) {

				direction = direction.xzy;
				direction.xy *= -1.0; // ( -u, -1, v ) neg y

			} else if ( face == 5.0 ) {

				direction.z *= -1.0; // ( u, v, -1 ) neg z

			}

			return direction;

		}

		void main() {

			vOutputDirection = getDirection( uv, faceIndex );
			gl_Position = vec4( position, 1.0 );

		}
	`}class yh extends Wn{constructor(e=1,t={}){super(e,e,t),this.isWebGLCubeRenderTarget=!0;const i={width:e,height:e,depth:1},s=[i,i,i,i,i,i];this.texture=new dh(s),this._setTextureOptions(t),this.texture.isRenderTargetTexture=!0}fromEquirectangularTexture(e,t){this.texture.type=t.type,this.texture.colorSpace=t.colorSpace,this.texture.generateMipmaps=t.generateMipmaps,this.texture.minFilter=t.minFilter,this.texture.magFilter=t.magFilter;const i={uniforms:{tEquirect:{value:null}},vertexShader:`

				varying vec3 vWorldDirection;

				vec3 transformDirection( in vec3 dir, in mat4 matrix ) {

					return normalize( ( matrix * vec4( dir, 0.0 ) ).xyz );

				}

				void main() {

					vWorldDirection = transformDirection( position, modelMatrix );

					#include <begin_vertex>
					#include <project_vertex>

				}
			`,fragmentShader:`

				uniform sampler2D tEquirect;

				varying vec3 vWorldDirection;

				#include <common>

				void main() {

					vec3 direction = normalize( vWorldDirection );

					vec2 sampleUV = equirectUv( direction );

					gl_FragColor = texture2D( tEquirect, sampleUV );

				}
			`},s=new _r(5,5,5),r=new qn({name:"CubemapFromEquirect",uniforms:Gs(i.uniforms),vertexShader:i.vertexShader,fragmentShader:i.fragmentShader,side:ln,blending:ii});r.uniforms.tEquirect.value=t;const a=new In(s,r),o=t.minFilter;return t.minFilter===Hi&&(t.minFilter=Zt),new bm(1,10,this).update(e,a),t.minFilter=o,a.geometry.dispose(),a.material.dispose(),this}clear(e,t=!0,i=!0,s=!0){const r=e.getRenderTarget();for(let a=0;a<6;a++)e.setRenderTarget(this,a),e.clear(t,i,s);e.setRenderTarget(r)}}function m_(n){let e=new WeakMap,t=new WeakMap,i=null;function s(u,g=!1){return u==null?null:g?a(u):r(u)}function r(u){if(u&&u.isTexture){const g=u.mapping;if(g===ro||g===ao)if(e.has(u)){const p=e.get(u).texture;return o(p,u.mapping)}else{const p=u.image;if(p&&p.height>0){const _=new yh(p.height);return _.fromEquirectangularTexture(n,u),e.set(u,_),u.addEventListener("dispose",c),o(_.texture,u.mapping)}else return null}}return u}function a(u){if(u&&u.isTexture){const g=u.mapping,p=g===ro||g===ao,_=g===qi||g===Bs;if(p||_){let m=t.get(u);const h=m!==void 0?m.texture.pmremVersion:0;if(u.isRenderTargetTexture&&u.pmremVersion!==h)return i===null&&(i=new Ud(n)),m=p?i.fromEquirectangular(u,m):i.fromCubemap(u,m),m.texture.pmremVersion=u.pmremVersion,t.set(u,m),m.texture;if(m!==void 0)return m.texture;{const S=u.image;return p&&S&&S.height>0||_&&S&&l(S)?(i===null&&(i=new Ud(n)),m=p?i.fromEquirectangular(u):i.fromCubemap(u),m.texture.pmremVersion=u.pmremVersion,t.set(u,m),u.addEventListener("dispose",d),m.texture):null}}}return u}function o(u,g){return g===ro?u.mapping=qi:g===ao&&(u.mapping=Bs),u}function l(u){let g=0;const p=6;for(let _=0;_<p;_++)u[_]!==void 0&&g++;return g===p}function c(u){const g=u.target;g.removeEventListener("dispose",c);const p=e.get(g);p!==void 0&&(e.delete(g),p.dispose())}function d(u){const g=u.target;g.removeEventListener("dispose",d);const p=t.get(g);p!==void 0&&(t.delete(g),p.dispose())}function f(){e=new WeakMap,t=new WeakMap,i!==null&&(i.dispose(),i=null)}return{get:s,dispose:f}}function g_(n){const e={};function t(i){if(e[i]!==void 0)return e[i];const s=n.getExtension(i);return e[i]=s,s}return{has:function(i){return t(i)!==null},init:function(){t("EXT_color_buffer_float"),t("WEBGL_clip_cull_distance"),t("OES_texture_float_linear"),t("EXT_color_buffer_half_float"),t("WEBGL_multisampled_render_to_texture"),t("WEBGL_render_shared_exponent")},get:function(i){const s=t(i);return s===null&&Cs("WebGLRenderer: "+i+" extension not supported."),s}}}function __(n,e,t,i){const s={},r=new WeakMap;function a(f){const u=f.target;u.index!==null&&e.remove(u.index);for(const p in u.attributes)e.remove(u.attributes[p]);u.removeEventListener("dispose",a),delete s[u.id];const g=r.get(u);g&&(e.remove(g),r.delete(u)),i.releaseStatesOfGeometry(u),u.isInstancedBufferGeometry===!0&&delete u._maxInstanceCount,t.memory.geometries--}function o(f,u){return s[u.id]===!0||(u.addEventListener("dispose",a),s[u.id]=!0,t.memory.geometries++),u}function l(f){const u=f.attributes;for(const g in u)e.update(u[g],n.ARRAY_BUFFER)}function c(f){const u=[],g=f.index,p=f.attributes.position;let _=0;if(p===void 0)return;if(g!==null){const S=g.array;_=g.version;for(let M=0,b=S.length;M<b;M+=3){const E=S[M+0],y=S[M+1],C=S[M+2];u.push(E,y,y,C,C,E)}}else{const S=p.array;_=p.version;for(let M=0,b=S.length/3-1;M<b;M+=3){const E=M+0,y=M+1,C=M+2;u.push(E,y,y,C,C,E)}}const m=new(p.count>=65535?rh:sh)(u,1);m.version=_;const h=r.get(f);h&&e.remove(h),r.set(f,m)}function d(f){const u=r.get(f);if(u){const g=f.index;g!==null&&u.version<g.version&&c(f)}else c(f);return r.get(f)}return{get:o,update:l,getWireframeAttribute:d}}function v_(n,e,t){let i;function s(f){i=f}let r,a;function o(f){r=f.type,a=f.bytesPerElement}function l(f,u){n.drawElements(i,u,r,f*a),t.update(u,i,1)}function c(f,u,g){g!==0&&(n.drawElementsInstanced(i,u,r,f*a,g),t.update(u,i,g))}function d(f,u,g){if(g===0)return;e.get("WEBGL_multi_draw").multiDrawElementsWEBGL(i,u,0,r,f,0,g);let _=0;for(let m=0;m<g;m++)_+=u[m];t.update(_,i,1)}this.setMode=s,this.setIndex=o,this.render=l,this.renderInstances=c,this.renderMultiDraw=d}function x_(n){const e={geometries:0,textures:0},t={frame:0,calls:0,triangles:0,points:0,lines:0};function i(r,a,o){switch(t.calls++,a){case n.TRIANGLES:t.triangles+=o*(r/3);break;case n.LINES:t.lines+=o*(r/2);break;case n.LINE_STRIP:t.lines+=o*(r-1);break;case n.LINE_LOOP:t.lines+=o*r;break;case n.POINTS:t.points+=o*r;break;default:st("WebGLInfo: Unknown draw mode:",a);break}}function s(){t.calls=0,t.triangles=0,t.points=0,t.lines=0}return{memory:e,render:t,programs:null,autoReset:!0,reset:s,update:i}}function b_(n,e,t){const i=new WeakMap,s=new Pt;function r(a,o,l){const c=a.morphTargetInfluences,d=o.morphAttributes.position||o.morphAttributes.normal||o.morphAttributes.color,f=d!==void 0?d.length:0;let u=i.get(o);if(u===void 0||u.count!==f){let T=function(){C.dispose(),i.delete(o),o.removeEventListener("dispose",T)};u!==void 0&&u.texture.dispose();const g=o.morphAttributes.position!==void 0,p=o.morphAttributes.normal!==void 0,_=o.morphAttributes.color!==void 0,m=o.morphAttributes.position||[],h=o.morphAttributes.normal||[],S=o.morphAttributes.color||[];let M=0;g===!0&&(M=1),p===!0&&(M=2),_===!0&&(M=3);let b=o.attributes.position.count*M,E=1;b>e.maxTextureSize&&(E=Math.ceil(b/e.maxTextureSize),b=e.maxTextureSize);const y=new Float32Array(b*E*4*f),C=new nh(y,b,E,f);C.type=Ln,C.needsUpdate=!0;const x=M*4;for(let R=0;R<f;R++){const P=m[R],L=h[R],B=S[R],q=b*E*4*R;for(let O=0;O<P.count;O++){const Y=O*x;g===!0&&(s.fromBufferAttribute(P,O),y[q+Y+0]=s.x,y[q+Y+1]=s.y,y[q+Y+2]=s.z,y[q+Y+3]=0),p===!0&&(s.fromBufferAttribute(L,O),y[q+Y+4]=s.x,y[q+Y+5]=s.y,y[q+Y+6]=s.z,y[q+Y+7]=0),_===!0&&(s.fromBufferAttribute(B,O),y[q+Y+8]=s.x,y[q+Y+9]=s.y,y[q+Y+10]=s.z,y[q+Y+11]=B.itemSize===4?s.w:1)}}u={count:f,texture:C,size:new Ye(b,E)},i.set(o,u),o.addEventListener("dispose",T)}if(a.isInstancedMesh===!0&&a.morphTexture!==null)l.getUniforms().setValue(n,"morphTexture",a.morphTexture,t);else{let g=0;for(let _=0;_<c.length;_++)g+=c[_];const p=o.morphTargetsRelative?1:1-g;l.getUniforms().setValue(n,"morphTargetBaseInfluence",p),l.getUniforms().setValue(n,"morphTargetInfluences",c)}l.getUniforms().setValue(n,"morphTargetsTexture",u.texture,t),l.getUniforms().setValue(n,"morphTargetsTextureSize",u.size)}return{update:r}}function y_(n,e,t,i,s){let r=new WeakMap;function a(c){const d=s.render.frame,f=c.geometry,u=e.get(c,f);if(r.get(u)!==d&&(e.update(u),r.set(u,d)),c.isInstancedMesh&&(c.hasEventListener("dispose",l)===!1&&c.addEventListener("dispose",l),r.get(c)!==d&&(t.update(c.instanceMatrix,n.ARRAY_BUFFER),c.instanceColor!==null&&t.update(c.instanceColor,n.ARRAY_BUFFER),r.set(c,d))),c.isSkinnedMesh){const g=c.skeleton;r.get(g)!==d&&(g.update(),r.set(g,d))}return u}function o(){r=new WeakMap}function l(c){const d=c.target;d.removeEventListener("dispose",l),i.releaseStatesOfObject(d),t.remove(d.instanceMatrix),d.instanceColor!==null&&t.remove(d.instanceColor)}return{update:a,dispose:o}}const M_={[Gu]:"LINEAR_TONE_MAPPING",[$u]:"REINHARD_TONE_MAPPING",[Vu]:"CINEON_TONE_MAPPING",[Hu]:"ACES_FILMIC_TONE_MAPPING",[Xu]:"AGX_TONE_MAPPING",[qu]:"NEUTRAL_TONE_MAPPING",[Wu]:"CUSTOM_TONE_MAPPING"};function S_(n,e,t,i,s,r){const a=new Wn(e,t,{type:n,depthBuffer:s,stencilBuffer:r,samples:i?4:0,depthTexture:s?new zs(e,t):void 0}),o=new Wn(e,t,{type:ai,depthBuffer:!1,stencilBuffer:!1}),l=new Vt;l.setAttribute("position",new Ct([-1,3,0,-1,-1,0,3,-1,0],3)),l.setAttribute("uv",new Ct([0,2,0,0,2,0],2));const c=new mm({uniforms:{tDiffuse:{value:null}},vertexShader:`
			precision highp float;

			uniform mat4 modelViewMatrix;
			uniform mat4 projectionMatrix;

			attribute vec3 position;
			attribute vec2 uv;

			varying vec2 vUv;

			void main() {
				vUv = uv;
				gl_Position = projectionMatrix * modelViewMatrix * vec4( position, 1.0 );
			}`,fragmentShader:`
			precision highp float;

			uniform sampler2D tDiffuse;

			varying vec2 vUv;

			#include <tonemapping_pars_fragment>
			#include <colorspace_pars_fragment>

			void main() {
				gl_FragColor = texture2D( tDiffuse, vUv );

				#ifdef LINEAR_TONE_MAPPING
					gl_FragColor.rgb = LinearToneMapping( gl_FragColor.rgb );
				#elif defined( REINHARD_TONE_MAPPING )
					gl_FragColor.rgb = ReinhardToneMapping( gl_FragColor.rgb );
				#elif defined( CINEON_TONE_MAPPING )
					gl_FragColor.rgb = CineonToneMapping( gl_FragColor.rgb );
				#elif defined( ACES_FILMIC_TONE_MAPPING )
					gl_FragColor.rgb = ACESFilmicToneMapping( gl_FragColor.rgb );
				#elif defined( AGX_TONE_MAPPING )
					gl_FragColor.rgb = AgXToneMapping( gl_FragColor.rgb );
				#elif defined( NEUTRAL_TONE_MAPPING )
					gl_FragColor.rgb = NeutralToneMapping( gl_FragColor.rgb );
				#elif defined( CUSTOM_TONE_MAPPING )
					gl_FragColor.rgb = CustomToneMapping( gl_FragColor.rgb );
				#endif

				#ifdef SRGB_TRANSFER
					gl_FragColor = sRGBTransferOETF( gl_FragColor );
				#endif
			}`,depthTest:!1,depthWrite:!1}),d=new In(l,c),f=new Ja(-1,1,1,-1,0,1);let u=null,g=null,p=!1,_,m=null,h=[],S=!1;this.setSize=function(M,b){a.setSize(M,b),o.setSize(M,b);for(let E=0;E<h.length;E++){const y=h[E];y.setSize&&y.setSize(M,b)}},this.setEffects=function(M){h=M,S=h.length>0&&h[0].isRenderPass===!0;const b=a.width,E=a.height;for(let y=0;y<h.length;y++){const C=h[y];C.setSize&&C.setSize(b,E)}},this.begin=function(M,b){if(p||M.toneMapping===Hn&&h.length===0)return!1;if(m=b,b!==null){const E=b.width,y=b.height;(a.width!==E||a.height!==y)&&this.setSize(E,y)}return S===!1&&M.setRenderTarget(a),_=M.toneMapping,M.toneMapping=Hn,!0},this.hasRenderPass=function(){return S},this.end=function(M,b){M.toneMapping=_,p=!0;let E=a,y=o;for(let C=0;C<h.length;C++){const x=h[C];if(x.enabled!==!1&&(x.render(M,y,E,b),x.needsSwap!==!1)){const T=E;E=y,y=T}}if(u!==M.outputColorSpace||g!==M.toneMapping){u=M.outputColorSpace,g=M.toneMapping,c.defines={},rt.getTransfer(u)===mt&&(c.defines.SRGB_TRANSFER="");const C=M_[g];C&&(c.defines[C]=""),c.needsUpdate=!0}c.uniforms.tDiffuse.value=E.texture,M.setRenderTarget(m),M.render(d,f),m=null,p=!1},this.isCompositing=function(){return p},this.dispose=function(){a.depthTexture&&a.depthTexture.dispose(),a.dispose(),o.dispose(),l.dispose(),c.dispose()}}const Mh=new Jt,Vl=new zs(1,1),Sh=new nh,wh=new Gp,Eh=new dh,Bd=[],zd=[],Gd=new Float32Array(16),$d=new Float32Array(9),Vd=new Float32Array(4);function Xs(n,e,t){const i=n[0];if(i<=0||i>0)return n;const s=e*t;let r=Bd[s];if(r===void 0&&(r=new Float32Array(s),Bd[s]=r),e!==0){i.toArray(r,0);for(let a=1,o=0;a!==e;++a)o+=t,n[a].toArray(r,o)}return r}function Ot(n,e){if(n.length!==e.length)return!1;for(let t=0,i=n.length;t<i;t++)if(n[t]!==e[t])return!1;return!0}function Bt(n,e){for(let t=0,i=e.length;t<i;t++)n[t]=e[t]}function ja(n,e){let t=zd[e];t===void 0&&(t=new Int32Array(e),zd[e]=t);for(let i=0;i!==e;++i)t[i]=n.allocateTextureUnit();return t}function w_(n,e){const t=this.cache;t[0]!==e&&(n.uniform1f(this.addr,e),t[0]=e)}function E_(n,e){const t=this.cache;if(e.x!==void 0)(t[0]!==e.x||t[1]!==e.y)&&(n.uniform2f(this.addr,e.x,e.y),t[0]=e.x,t[1]=e.y);else{if(Ot(t,e))return;n.uniform2fv(this.addr,e),Bt(t,e)}}function T_(n,e){const t=this.cache;if(e.x!==void 0)(t[0]!==e.x||t[1]!==e.y||t[2]!==e.z)&&(n.uniform3f(this.addr,e.x,e.y,e.z),t[0]=e.x,t[1]=e.y,t[2]=e.z);else if(e.r!==void 0)(t[0]!==e.r||t[1]!==e.g||t[2]!==e.b)&&(n.uniform3f(this.addr,e.r,e.g,e.b),t[0]=e.r,t[1]=e.g,t[2]=e.b);else{if(Ot(t,e))return;n.uniform3fv(this.addr,e),Bt(t,e)}}function A_(n,e){const t=this.cache;if(e.x!==void 0)(t[0]!==e.x||t[1]!==e.y||t[2]!==e.z||t[3]!==e.w)&&(n.uniform4f(this.addr,e.x,e.y,e.z,e.w),t[0]=e.x,t[1]=e.y,t[2]=e.z,t[3]=e.w);else{if(Ot(t,e))return;n.uniform4fv(this.addr,e),Bt(t,e)}}function C_(n,e){const t=this.cache,i=e.elements;if(i===void 0){if(Ot(t,e))return;n.uniformMatrix2fv(this.addr,!1,e),Bt(t,e)}else{if(Ot(t,i))return;Vd.set(i),n.uniformMatrix2fv(this.addr,!1,Vd),Bt(t,i)}}function R_(n,e){const t=this.cache,i=e.elements;if(i===void 0){if(Ot(t,e))return;n.uniformMatrix3fv(this.addr,!1,e),Bt(t,e)}else{if(Ot(t,i))return;$d.set(i),n.uniformMatrix3fv(this.addr,!1,$d),Bt(t,i)}}function P_(n,e){const t=this.cache,i=e.elements;if(i===void 0){if(Ot(t,e))return;n.uniformMatrix4fv(this.addr,!1,e),Bt(t,e)}else{if(Ot(t,i))return;Gd.set(i),n.uniformMatrix4fv(this.addr,!1,Gd),Bt(t,i)}}function L_(n,e){const t=this.cache;t[0]!==e&&(n.uniform1i(this.addr,e),t[0]=e)}function D_(n,e){const t=this.cache;if(e.x!==void 0)(t[0]!==e.x||t[1]!==e.y)&&(n.uniform2i(this.addr,e.x,e.y),t[0]=e.x,t[1]=e.y);else{if(Ot(t,e))return;n.uniform2iv(this.addr,e),Bt(t,e)}}function I_(n,e){const t=this.cache;if(e.x!==void 0)(t[0]!==e.x||t[1]!==e.y||t[2]!==e.z)&&(n.uniform3i(this.addr,e.x,e.y,e.z),t[0]=e.x,t[1]=e.y,t[2]=e.z);else{if(Ot(t,e))return;n.uniform3iv(this.addr,e),Bt(t,e)}}function N_(n,e){const t=this.cache;if(e.x!==void 0)(t[0]!==e.x||t[1]!==e.y||t[2]!==e.z||t[3]!==e.w)&&(n.uniform4i(this.addr,e.x,e.y,e.z,e.w),t[0]=e.x,t[1]=e.y,t[2]=e.z,t[3]=e.w);else{if(Ot(t,e))return;n.uniform4iv(this.addr,e),Bt(t,e)}}function U_(n,e){const t=this.cache;t[0]!==e&&(n.uniform1ui(this.addr,e),t[0]=e)}function F_(n,e){const t=this.cache;if(e.x!==void 0)(t[0]!==e.x||t[1]!==e.y)&&(n.uniform2ui(this.addr,e.x,e.y),t[0]=e.x,t[1]=e.y);else{if(Ot(t,e))return;n.uniform2uiv(this.addr,e),Bt(t,e)}}function k_(n,e){const t=this.cache;if(e.x!==void 0)(t[0]!==e.x||t[1]!==e.y||t[2]!==e.z)&&(n.uniform3ui(this.addr,e.x,e.y,e.z),t[0]=e.x,t[1]=e.y,t[2]=e.z);else{if(Ot(t,e))return;n.uniform3uiv(this.addr,e),Bt(t,e)}}function O_(n,e){const t=this.cache;if(e.x!==void 0)(t[0]!==e.x||t[1]!==e.y||t[2]!==e.z||t[3]!==e.w)&&(n.uniform4ui(this.addr,e.x,e.y,e.z,e.w),t[0]=e.x,t[1]=e.y,t[2]=e.z,t[3]=e.w);else{if(Ot(t,e))return;n.uniform4uiv(this.addr,e),Bt(t,e)}}function B_(n,e,t){const i=this.cache,s=t.allocateTextureUnit();i[0]!==s&&(n.uniform1i(this.addr,s),i[0]=s);let r;this.type===n.SAMPLER_2D_SHADOW?(Vl.compareFunction=t.isReversedDepthBuffer()?hc:uc,r=Vl):r=Mh,t.setTexture2D(e||r,s)}function z_(n,e,t){const i=this.cache,s=t.allocateTextureUnit();i[0]!==s&&(n.uniform1i(this.addr,s),i[0]=s),t.setTexture3D(e||wh,s)}function G_(n,e,t){const i=this.cache,s=t.allocateTextureUnit();i[0]!==s&&(n.uniform1i(this.addr,s),i[0]=s),t.setTextureCube(e||Eh,s)}function $_(n,e,t){const i=this.cache,s=t.allocateTextureUnit();i[0]!==s&&(n.uniform1i(this.addr,s),i[0]=s),t.setTexture2DArray(e||Sh,s)}function V_(n){switch(n){case 5126:return w_;case 35664:return E_;case 35665:return T_;case 35666:return A_;case 35674:return C_;case 35675:return R_;case 35676:return P_;case 5124:case 35670:return L_;case 35667:case 35671:return D_;case 35668:case 35672:return I_;case 35669:case 35673:return N_;case 5125:return U_;case 36294:return F_;case 36295:return k_;case 36296:return O_;case 35678:case 36198:case 36298:case 36306:case 35682:return B_;case 35679:case 36299:case 36307:return z_;case 35680:case 36300:case 36308:case 36293:return G_;case 36289:case 36303:case 36311:case 36292:return $_}}function H_(n,e){n.uniform1fv(this.addr,e)}function W_(n,e){const t=Xs(e,this.size,2);n.uniform2fv(this.addr,t)}function X_(n,e){const t=Xs(e,this.size,3);n.uniform3fv(this.addr,t)}function q_(n,e){const t=Xs(e,this.size,4);n.uniform4fv(this.addr,t)}function Y_(n,e){const t=Xs(e,this.size,4);n.uniformMatrix2fv(this.addr,!1,t)}function K_(n,e){const t=Xs(e,this.size,9);n.uniformMatrix3fv(this.addr,!1,t)}function Z_(n,e){const t=Xs(e,this.size,16);n.uniformMatrix4fv(this.addr,!1,t)}function J_(n,e){n.uniform1iv(this.addr,e)}function Q_(n,e){n.uniform2iv(this.addr,e)}function j_(n,e){n.uniform3iv(this.addr,e)}function ev(n,e){n.uniform4iv(this.addr,e)}function tv(n,e){n.uniform1uiv(this.addr,e)}function nv(n,e){n.uniform2uiv(this.addr,e)}function iv(n,e){n.uniform3uiv(this.addr,e)}function sv(n,e){n.uniform4uiv(this.addr,e)}function rv(n,e,t){const i=this.cache,s=e.length,r=ja(t,s);Ot(i,r)||(n.uniform1iv(this.addr,r),Bt(i,r));let a;this.type===n.SAMPLER_2D_SHADOW?a=Vl:a=Mh;for(let o=0;o!==s;++o)t.setTexture2D(e[o]||a,r[o])}function av(n,e,t){const i=this.cache,s=e.length,r=ja(t,s);Ot(i,r)||(n.uniform1iv(this.addr,r),Bt(i,r));for(let a=0;a!==s;++a)t.setTexture3D(e[a]||wh,r[a])}function ov(n,e,t){const i=this.cache,s=e.length,r=ja(t,s);Ot(i,r)||(n.uniform1iv(this.addr,r),Bt(i,r));for(let a=0;a!==s;++a)t.setTextureCube(e[a]||Eh,r[a])}function lv(n,e,t){const i=this.cache,s=e.length,r=ja(t,s);Ot(i,r)||(n.uniform1iv(this.addr,r),Bt(i,r));for(let a=0;a!==s;++a)t.setTexture2DArray(e[a]||Sh,r[a])}function cv(n){switch(n){case 5126:return H_;case 35664:return W_;case 35665:return X_;case 35666:return q_;case 35674:return Y_;case 35675:return K_;case 35676:return Z_;case 5124:case 35670:return J_;case 35667:case 35671:return Q_;case 35668:case 35672:return j_;case 35669:case 35673:return ev;case 5125:return tv;case 36294:return nv;case 36295:return iv;case 36296:return sv;case 35678:case 36198:case 36298:case 36306:case 35682:return rv;case 35679:case 36299:case 36307:return av;case 35680:case 36300:case 36308:case 36293:return ov;case 36289:case 36303:case 36311:case 36292:return lv}}class dv{constructor(e,t,i){this.id=e,this.addr=i,this.cache=[],this.type=t.type,this.setValue=V_(t.type)}}class uv{constructor(e,t,i){this.id=e,this.addr=i,this.cache=[],this.type=t.type,this.size=t.size,this.setValue=cv(t.type)}}class hv{constructor(e){this.id=e,this.seq=[],this.map={}}setValue(e,t,i){const s=this.seq;for(let r=0,a=s.length;r!==a;++r){const o=s[r];o.setValue(e,t[o.id],i)}}}const Bo=/(\w+)(\])?(\[|\.)?/g;function Hd(n,e){n.seq.push(e),n.map[e.id]=e}function fv(n,e,t){const i=n.name,s=i.length;for(Bo.lastIndex=0;;){const r=Bo.exec(i),a=Bo.lastIndex;let o=r[1];const l=r[2]==="]",c=r[3];if(l&&(o=o|0),c===void 0||c==="["&&a+2===s){Hd(t,c===void 0?new dv(o,n,e):new uv(o,n,e));break}else{let f=t.map[o];f===void 0&&(f=new hv(o),Hd(t,f)),t=f}}}class ba{constructor(e,t){this.seq=[],this.map={};const i=e.getProgramParameter(t,e.ACTIVE_UNIFORMS);for(let a=0;a<i;++a){const o=e.getActiveUniform(t,a),l=e.getUniformLocation(t,o.name);fv(o,l,this)}const s=[],r=[];for(const a of this.seq)a.type===e.SAMPLER_2D_SHADOW||a.type===e.SAMPLER_CUBE_SHADOW||a.type===e.SAMPLER_2D_ARRAY_SHADOW?s.push(a):r.push(a);s.length>0&&(this.seq=s.concat(r))}setValue(e,t,i,s){const r=this.map[t];r!==void 0&&r.setValue(e,i,s)}setOptional(e,t,i){const s=t[i];s!==void 0&&this.setValue(e,i,s)}static upload(e,t,i,s){for(let r=0,a=t.length;r!==a;++r){const o=t[r],l=i[o.id];l.needsUpdate!==!1&&o.setValue(e,l.value,s)}}static seqWithValue(e,t){const i=[];for(let s=0,r=e.length;s!==r;++s){const a=e[s];a.id in t&&i.push(a)}return i}}function Wd(n,e,t){const i=n.createShader(e);return n.shaderSource(i,t),n.compileShader(i),i}const pv=37297;let mv=0;function gv(n,e){const t=n.split(`
`),i=[],s=Math.max(e-6,0),r=Math.min(e+6,t.length);for(let a=s;a<r;a++){const o=a+1;i.push(`${o===e?">":" "} ${o}: ${t[a]}`)}return i.join(`
`)}const Xd=new Xe;function _v(n){rt._getMatrix(Xd,rt.workingColorSpace,n);const e=`mat3( ${Xd.elements.map(t=>t.toFixed(4))} )`;switch(rt.getTransfer(n)){case La:return[e,"LinearTransferOETF"];case mt:return[e,"sRGBTransferOETF"];default:return Ve("WebGLProgram: Unsupported color space: ",n),[e,"LinearTransferOETF"]}}function qd(n,e,t){const i=n.getShaderParameter(e,n.COMPILE_STATUS),r=(n.getShaderInfoLog(e)||"").trim();if(i&&r==="")return"";const a=/ERROR: 0:(\d+)/.exec(r);if(a){const o=parseInt(a[1]);return t.toUpperCase()+`

`+r+`

`+gv(n.getShaderSource(e),o)}else return r}function vv(n,e){const t=_v(e);return[`vec4 ${n}( vec4 value ) {`,`	return ${t[1]}( vec4( value.rgb * ${t[0]}, value.a ) );`,"}"].join(`
`)}const xv={[Gu]:"Linear",[$u]:"Reinhard",[Vu]:"Cineon",[Hu]:"ACESFilmic",[Xu]:"AgX",[qu]:"Neutral",[Wu]:"Custom"};function bv(n,e){const t=xv[e];return t===void 0?(Ve("WebGLProgram: Unsupported toneMapping:",e),"vec3 "+n+"( vec3 color ) { return LinearToneMapping( color ); }"):"vec3 "+n+"( vec3 color ) { return "+t+"ToneMapping( color ); }"}const ta=new U;function yv(){rt.getLuminanceCoefficients(ta);const n=ta.x.toFixed(4),e=ta.y.toFixed(4),t=ta.z.toFixed(4);return["float luminance( const in vec3 rgb ) {",`	const vec3 weights = vec3( ${n}, ${e}, ${t} );`,"	return dot( weights, rgb );","}"].join(`
`)}function Mv(n){return[n.extensionClipCullDistance?"#extension GL_ANGLE_clip_cull_distance : require":"",n.extensionMultiDraw?"#extension GL_ANGLE_multi_draw : require":""].filter(ar).join(`
`)}function Sv(n){const e=[];for(const t in n){const i=n[t];i!==!1&&e.push("#define "+t+" "+i)}return e.join(`
`)}function wv(n,e){const t={},i=n.getProgramParameter(e,n.ACTIVE_ATTRIBUTES);for(let s=0;s<i;s++){const r=n.getActiveAttrib(e,s),a=r.name;let o=1;r.type===n.FLOAT_MAT2&&(o=2),r.type===n.FLOAT_MAT3&&(o=3),r.type===n.FLOAT_MAT4&&(o=4),t[a]={type:r.type,location:n.getAttribLocation(e,a),locationSize:o}}return t}function ar(n){return n!==""}function Yd(n,e){const t=e.numSpotLightShadows+e.numSpotLightMaps-e.numSpotLightShadowsWithMaps;return n.replace(/NUM_DIR_LIGHTS/g,e.numDirLights).replace(/NUM_SPOT_LIGHTS/g,e.numSpotLights).replace(/NUM_SPOT_LIGHT_MAPS/g,e.numSpotLightMaps).replace(/NUM_SPOT_LIGHT_COORDS/g,t).replace(/NUM_RECT_AREA_LIGHTS/g,e.numRectAreaLights).replace(/NUM_POINT_LIGHTS/g,e.numPointLights).replace(/NUM_HEMI_LIGHTS/g,e.numHemiLights).replace(/NUM_DIR_LIGHT_SHADOWS/g,e.numDirLightShadows).replace(/NUM_SPOT_LIGHT_SHADOWS_WITH_MAPS/g,e.numSpotLightShadowsWithMaps).replace(/NUM_SPOT_LIGHT_SHADOWS/g,e.numSpotLightShadows).replace(/NUM_POINT_LIGHT_SHADOWS/g,e.numPointLightShadows)}function Kd(n,e){return n.replace(/NUM_CLIPPING_PLANES/g,e.numClippingPlanes).replace(/UNION_CLIPPING_PLANES/g,e.numClippingPlanes-e.numClipIntersection)}const Ev=/^[ \t]*#include +<([\w\d./]+)>/gm;function Hl(n){return n.replace(Ev,Av)}const Tv=new Map;function Av(n,e){let t=je[e];if(t===void 0){const i=Tv.get(e);if(i!==void 0)t=je[i],Ve('WebGLRenderer: Shader chunk "%s" has been deprecated. Use "%s" instead.',e,i);else throw new Error("THREE.WebGLProgram: Can not resolve #include <"+e+">")}return Hl(t)}const Cv=/#pragma unroll_loop_start\s+for\s*\(\s*int\s+i\s*=\s*(\d+)\s*;\s*i\s*<\s*(\d+)\s*;\s*i\s*\+\+\s*\)\s*{([\s\S]+?)}\s+#pragma unroll_loop_end/g;function Zd(n){return n.replace(Cv,Rv)}function Rv(n,e,t,i){let s="";for(let r=parseInt(e);r<parseInt(t);r++)s+=i.replace(/\[\s*i\s*\]/g,"[ "+r+" ]").replace(/UNROLLED_LOOP_INDEX/g,r);return s}function Jd(n){let e=`precision ${n.precision} float;
	precision ${n.precision} int;
	precision ${n.precision} sampler2D;
	precision ${n.precision} samplerCube;
	precision ${n.precision} sampler3D;
	precision ${n.precision} sampler2DArray;
	precision ${n.precision} sampler2DShadow;
	precision ${n.precision} samplerCubeShadow;
	precision ${n.precision} sampler2DArrayShadow;
	precision ${n.precision} isampler2D;
	precision ${n.precision} isampler3D;
	precision ${n.precision} isamplerCube;
	precision ${n.precision} isampler2DArray;
	precision ${n.precision} usampler2D;
	precision ${n.precision} usampler3D;
	precision ${n.precision} usamplerCube;
	precision ${n.precision} usampler2DArray;
	`;return n.precision==="highp"?e+=`
#define HIGH_PRECISION`:n.precision==="mediump"?e+=`
#define MEDIUM_PRECISION`:n.precision==="lowp"&&(e+=`
#define LOW_PRECISION`),e}const Pv={[ma]:"SHADOWMAP_TYPE_PCF",[rr]:"SHADOWMAP_TYPE_VSM"};function Lv(n){return Pv[n.shadowMapType]||"SHADOWMAP_TYPE_BASIC"}const Dv={[qi]:"ENVMAP_TYPE_CUBE",[Bs]:"ENVMAP_TYPE_CUBE",[Ya]:"ENVMAP_TYPE_CUBE_UV"};function Iv(n){return n.envMap===!1?"ENVMAP_TYPE_CUBE":Dv[n.envMapMode]||"ENVMAP_TYPE_CUBE"}const Nv={[Bs]:"ENVMAP_MODE_REFRACTION"};function Uv(n){return n.envMap===!1?"ENVMAP_MODE_REFLECTION":Nv[n.envMapMode]||"ENVMAP_MODE_REFLECTION"}const Fv={[zu]:"ENVMAP_BLENDING_MULTIPLY",[rp]:"ENVMAP_BLENDING_MIX",[ap]:"ENVMAP_BLENDING_ADD"};function kv(n){return n.envMap===!1?"ENVMAP_BLENDING_NONE":Fv[n.combine]||"ENVMAP_BLENDING_NONE"}function Ov(n){const e=n.envMapCubeUVHeight;if(e===null)return null;const t=Math.log2(e)-2,i=1/e;return{texelWidth:1/(3*Math.max(Math.pow(2,t),112)),texelHeight:i,maxMip:t}}function Bv(n,e,t,i){const s=n.getContext(),r=t.defines;let a=t.vertexShader,o=t.fragmentShader;const l=Lv(t),c=Iv(t),d=Uv(t),f=kv(t),u=Ov(t),g=Mv(t),p=Sv(r),_=s.createProgram();let m,h,S=t.glslVersion?"#version "+t.glslVersion+`
`:"";t.isRawShaderMaterial?(m=["#define SHADER_TYPE "+t.shaderType,"#define SHADER_NAME "+t.shaderName,p].filter(ar).join(`
`),m.length>0&&(m+=`
`),h=["#define SHADER_TYPE "+t.shaderType,"#define SHADER_NAME "+t.shaderName,p].filter(ar).join(`
`),h.length>0&&(h+=`
`)):(m=[Jd(t),"#define SHADER_TYPE "+t.shaderType,"#define SHADER_NAME "+t.shaderName,p,t.extensionClipCullDistance?"#define USE_CLIP_DISTANCE":"",t.batching?"#define USE_BATCHING":"",t.batchingColor?"#define USE_BATCHING_COLOR":"",t.instancing?"#define USE_INSTANCING":"",t.instancingColor?"#define USE_INSTANCING_COLOR":"",t.instancingMorph?"#define USE_INSTANCING_MORPH":"",t.useFog&&t.fog?"#define USE_FOG":"",t.useFog&&t.fogExp2?"#define FOG_EXP2":"",t.map?"#define USE_MAP":"",t.envMap?"#define USE_ENVMAP":"",t.envMap?"#define "+d:"",t.lightMap?"#define USE_LIGHTMAP":"",t.aoMap?"#define USE_AOMAP":"",t.bumpMap?"#define USE_BUMPMAP":"",t.normalMap?"#define USE_NORMALMAP":"",t.normalMapObjectSpace?"#define USE_NORMALMAP_OBJECTSPACE":"",t.normalMapTangentSpace?"#define USE_NORMALMAP_TANGENTSPACE":"",t.displacementMap?"#define USE_DISPLACEMENTMAP":"",t.emissiveMap?"#define USE_EMISSIVEMAP":"",t.anisotropy?"#define USE_ANISOTROPY":"",t.anisotropyMap?"#define USE_ANISOTROPYMAP":"",t.clearcoatMap?"#define USE_CLEARCOATMAP":"",t.clearcoatRoughnessMap?"#define USE_CLEARCOAT_ROUGHNESSMAP":"",t.clearcoatNormalMap?"#define USE_CLEARCOAT_NORMALMAP":"",t.iridescenceMap?"#define USE_IRIDESCENCEMAP":"",t.iridescenceThicknessMap?"#define USE_IRIDESCENCE_THICKNESSMAP":"",t.specularMap?"#define USE_SPECULARMAP":"",t.specularColorMap?"#define USE_SPECULAR_COLORMAP":"",t.specularIntensityMap?"#define USE_SPECULAR_INTENSITYMAP":"",t.roughnessMap?"#define USE_ROUGHNESSMAP":"",t.metalnessMap?"#define USE_METALNESSMAP":"",t.alphaMap?"#define USE_ALPHAMAP":"",t.alphaHash?"#define USE_ALPHAHASH":"",t.transmission?"#define USE_TRANSMISSION":"",t.transmissionMap?"#define USE_TRANSMISSIONMAP":"",t.thicknessMap?"#define USE_THICKNESSMAP":"",t.sheenColorMap?"#define USE_SHEEN_COLORMAP":"",t.sheenRoughnessMap?"#define USE_SHEEN_ROUGHNESSMAP":"",t.mapUv?"#define MAP_UV "+t.mapUv:"",t.alphaMapUv?"#define ALPHAMAP_UV "+t.alphaMapUv:"",t.lightMapUv?"#define LIGHTMAP_UV "+t.lightMapUv:"",t.aoMapUv?"#define AOMAP_UV "+t.aoMapUv:"",t.emissiveMapUv?"#define EMISSIVEMAP_UV "+t.emissiveMapUv:"",t.bumpMapUv?"#define BUMPMAP_UV "+t.bumpMapUv:"",t.normalMapUv?"#define NORMALMAP_UV "+t.normalMapUv:"",t.displacementMapUv?"#define DISPLACEMENTMAP_UV "+t.displacementMapUv:"",t.metalnessMapUv?"#define METALNESSMAP_UV "+t.metalnessMapUv:"",t.roughnessMapUv?"#define ROUGHNESSMAP_UV "+t.roughnessMapUv:"",t.anisotropyMapUv?"#define ANISOTROPYMAP_UV "+t.anisotropyMapUv:"",t.clearcoatMapUv?"#define CLEARCOATMAP_UV "+t.clearcoatMapUv:"",t.clearcoatNormalMapUv?"#define CLEARCOAT_NORMALMAP_UV "+t.clearcoatNormalMapUv:"",t.clearcoatRoughnessMapUv?"#define CLEARCOAT_ROUGHNESSMAP_UV "+t.clearcoatRoughnessMapUv:"",t.iridescenceMapUv?"#define IRIDESCENCEMAP_UV "+t.iridescenceMapUv:"",t.iridescenceThicknessMapUv?"#define IRIDESCENCE_THICKNESSMAP_UV "+t.iridescenceThicknessMapUv:"",t.sheenColorMapUv?"#define SHEEN_COLORMAP_UV "+t.sheenColorMapUv:"",t.sheenRoughnessMapUv?"#define SHEEN_ROUGHNESSMAP_UV "+t.sheenRoughnessMapUv:"",t.specularMapUv?"#define SPECULARMAP_UV "+t.specularMapUv:"",t.specularColorMapUv?"#define SPECULAR_COLORMAP_UV "+t.specularColorMapUv:"",t.specularIntensityMapUv?"#define SPECULAR_INTENSITYMAP_UV "+t.specularIntensityMapUv:"",t.transmissionMapUv?"#define TRANSMISSIONMAP_UV "+t.transmissionMapUv:"",t.thicknessMapUv?"#define THICKNESSMAP_UV "+t.thicknessMapUv:"",t.vertexTangents&&t.flatShading===!1?"#define USE_TANGENT":"",t.vertexNormals?"#define HAS_NORMAL":"",t.vertexColors?"#define USE_COLOR":"",t.vertexAlphas?"#define USE_COLOR_ALPHA":"",t.vertexUv1s?"#define USE_UV1":"",t.vertexUv2s?"#define USE_UV2":"",t.vertexUv3s?"#define USE_UV3":"",t.pointsUvs?"#define USE_POINTS_UV":"",t.flatShading?"#define FLAT_SHADED":"",t.skinning?"#define USE_SKINNING":"",t.morphTargets?"#define USE_MORPHTARGETS":"",t.morphNormals&&t.flatShading===!1?"#define USE_MORPHNORMALS":"",t.morphColors?"#define USE_MORPHCOLORS":"",t.morphTargetsCount>0?"#define MORPHTARGETS_TEXTURE_STRIDE "+t.morphTextureStride:"",t.morphTargetsCount>0?"#define MORPHTARGETS_COUNT "+t.morphTargetsCount:"",t.doubleSided?"#define DOUBLE_SIDED":"",t.flipSided?"#define FLIP_SIDED":"",t.shadowMapEnabled?"#define USE_SHADOWMAP":"",t.shadowMapEnabled?"#define "+l:"",t.sizeAttenuation?"#define USE_SIZEATTENUATION":"",t.numLightProbes>0?"#define USE_LIGHT_PROBES":"",t.logarithmicDepthBuffer?"#define USE_LOGARITHMIC_DEPTH_BUFFER":"",t.reversedDepthBuffer?"#define USE_REVERSED_DEPTH_BUFFER":"","uniform mat4 modelMatrix;","uniform mat4 modelViewMatrix;","uniform mat4 projectionMatrix;","uniform mat4 viewMatrix;","uniform mat3 normalMatrix;","uniform vec3 cameraPosition;","uniform bool isOrthographic;","#ifdef USE_INSTANCING","	attribute mat4 instanceMatrix;","#endif","#ifdef USE_INSTANCING_COLOR","	attribute vec3 instanceColor;","#endif","#ifdef USE_INSTANCING_MORPH","	uniform sampler2D morphTexture;","#endif","attribute vec3 position;","attribute vec3 normal;","attribute vec2 uv;","#ifdef USE_UV1","	attribute vec2 uv1;","#endif","#ifdef USE_UV2","	attribute vec2 uv2;","#endif","#ifdef USE_UV3","	attribute vec2 uv3;","#endif","#ifdef USE_TANGENT","	attribute vec4 tangent;","#endif","#if defined( USE_COLOR_ALPHA )","	attribute vec4 color;","#elif defined( USE_COLOR )","	attribute vec3 color;","#endif","#ifdef USE_SKINNING","	attribute vec4 skinIndex;","	attribute vec4 skinWeight;","#endif",`
`].filter(ar).join(`
`),h=[Jd(t),"#define SHADER_TYPE "+t.shaderType,"#define SHADER_NAME "+t.shaderName,p,t.useFog&&t.fog?"#define USE_FOG":"",t.useFog&&t.fogExp2?"#define FOG_EXP2":"",t.alphaToCoverage?"#define ALPHA_TO_COVERAGE":"",t.map?"#define USE_MAP":"",t.matcap?"#define USE_MATCAP":"",t.envMap?"#define USE_ENVMAP":"",t.envMap?"#define "+c:"",t.envMap?"#define "+d:"",t.envMap?"#define "+f:"",u?"#define CUBEUV_TEXEL_WIDTH "+u.texelWidth:"",u?"#define CUBEUV_TEXEL_HEIGHT "+u.texelHeight:"",u?"#define CUBEUV_MAX_MIP "+u.maxMip+".0":"",t.lightMap?"#define USE_LIGHTMAP":"",t.aoMap?"#define USE_AOMAP":"",t.bumpMap?"#define USE_BUMPMAP":"",t.normalMap?"#define USE_NORMALMAP":"",t.normalMapObjectSpace?"#define USE_NORMALMAP_OBJECTSPACE":"",t.normalMapTangentSpace?"#define USE_NORMALMAP_TANGENTSPACE":"",t.packedNormalMap?"#define USE_PACKED_NORMALMAP":"",t.emissiveMap?"#define USE_EMISSIVEMAP":"",t.anisotropy?"#define USE_ANISOTROPY":"",t.anisotropyMap?"#define USE_ANISOTROPYMAP":"",t.clearcoat?"#define USE_CLEARCOAT":"",t.clearcoatMap?"#define USE_CLEARCOATMAP":"",t.clearcoatRoughnessMap?"#define USE_CLEARCOAT_ROUGHNESSMAP":"",t.clearcoatNormalMap?"#define USE_CLEARCOAT_NORMALMAP":"",t.dispersion?"#define USE_DISPERSION":"",t.iridescence?"#define USE_IRIDESCENCE":"",t.iridescenceMap?"#define USE_IRIDESCENCEMAP":"",t.iridescenceThicknessMap?"#define USE_IRIDESCENCE_THICKNESSMAP":"",t.specularMap?"#define USE_SPECULARMAP":"",t.specularColorMap?"#define USE_SPECULAR_COLORMAP":"",t.specularIntensityMap?"#define USE_SPECULAR_INTENSITYMAP":"",t.roughnessMap?"#define USE_ROUGHNESSMAP":"",t.metalnessMap?"#define USE_METALNESSMAP":"",t.alphaMap?"#define USE_ALPHAMAP":"",t.alphaTest?"#define USE_ALPHATEST":"",t.alphaHash?"#define USE_ALPHAHASH":"",t.sheen?"#define USE_SHEEN":"",t.sheenColorMap?"#define USE_SHEEN_COLORMAP":"",t.sheenRoughnessMap?"#define USE_SHEEN_ROUGHNESSMAP":"",t.transmission?"#define USE_TRANSMISSION":"",t.transmissionMap?"#define USE_TRANSMISSIONMAP":"",t.thicknessMap?"#define USE_THICKNESSMAP":"",t.vertexTangents&&t.flatShading===!1?"#define USE_TANGENT":"",t.vertexColors||t.instancingColor?"#define USE_COLOR":"",t.vertexAlphas||t.batchingColor?"#define USE_COLOR_ALPHA":"",t.vertexUv1s?"#define USE_UV1":"",t.vertexUv2s?"#define USE_UV2":"",t.vertexUv3s?"#define USE_UV3":"",t.pointsUvs?"#define USE_POINTS_UV":"",t.gradientMap?"#define USE_GRADIENTMAP":"",t.flatShading?"#define FLAT_SHADED":"",t.doubleSided?"#define DOUBLE_SIDED":"",t.flipSided?"#define FLIP_SIDED":"",t.shadowMapEnabled?"#define USE_SHADOWMAP":"",t.shadowMapEnabled?"#define "+l:"",t.premultipliedAlpha?"#define PREMULTIPLIED_ALPHA":"",t.numLightProbes>0?"#define USE_LIGHT_PROBES":"",t.numLightProbeGrids>0?"#define USE_LIGHT_PROBES_GRID":"",t.decodeVideoTexture?"#define DECODE_VIDEO_TEXTURE":"",t.decodeVideoTextureEmissive?"#define DECODE_VIDEO_TEXTURE_EMISSIVE":"",t.logarithmicDepthBuffer?"#define USE_LOGARITHMIC_DEPTH_BUFFER":"",t.reversedDepthBuffer?"#define USE_REVERSED_DEPTH_BUFFER":"","uniform mat4 viewMatrix;","uniform vec3 cameraPosition;","uniform bool isOrthographic;",t.toneMapping!==Hn?"#define TONE_MAPPING":"",t.toneMapping!==Hn?je.tonemapping_pars_fragment:"",t.toneMapping!==Hn?bv("toneMapping",t.toneMapping):"",t.dithering?"#define DITHERING":"",t.opaque?"#define OPAQUE":"",je.colorspace_pars_fragment,vv("linearToOutputTexel",t.outputColorSpace),yv(),t.useDepthPacking?"#define DEPTH_PACKING "+t.depthPacking:"",`
`].filter(ar).join(`
`)),a=Hl(a),a=Yd(a,t),a=Kd(a,t),o=Hl(o),o=Yd(o,t),o=Kd(o,t),a=Zd(a),o=Zd(o),t.isRawShaderMaterial!==!0&&(S=`#version 300 es
`,m=[g,"#define attribute in","#define varying out","#define texture2D texture"].join(`
`)+`
`+m,h=["#define varying in",t.glslVersion===Zc?"":"layout(location = 0) out highp vec4 pc_fragColor;",t.glslVersion===Zc?"":"#define gl_FragColor pc_fragColor","#define gl_FragDepthEXT gl_FragDepth","#define texture2D texture","#define textureCube texture","#define texture2DProj textureProj","#define texture2DLodEXT textureLod","#define texture2DProjLodEXT textureProjLod","#define textureCubeLodEXT textureLod","#define texture2DGradEXT textureGrad","#define texture2DProjGradEXT textureProjGrad","#define textureCubeGradEXT textureGrad"].join(`
`)+`
`+h);const M=S+m+a,b=S+h+o,E=Wd(s,s.VERTEX_SHADER,M),y=Wd(s,s.FRAGMENT_SHADER,b);s.attachShader(_,E),s.attachShader(_,y),t.index0AttributeName!==void 0?s.bindAttribLocation(_,0,t.index0AttributeName):t.hasPositionAttribute===!0&&s.bindAttribLocation(_,0,"position"),s.linkProgram(_);function C(P){if(n.debug.checkShaderErrors){const L=s.getProgramInfoLog(_)||"",B=s.getShaderInfoLog(E)||"",q=s.getShaderInfoLog(y)||"",O=L.trim(),Y=B.trim(),K=q.trim();let ne=!0,re=!0;if(s.getProgramParameter(_,s.LINK_STATUS)===!1)if(ne=!1,typeof n.debug.onShaderError=="function")n.debug.onShaderError(s,_,E,y);else{const xe=qd(s,E,"vertex"),Se=qd(s,y,"fragment");st("WebGLProgram: Shader Error "+s.getError()+" - VALIDATE_STATUS "+s.getProgramParameter(_,s.VALIDATE_STATUS)+`

Material Name: `+P.name+`
Material Type: `+P.type+`

Program Info Log: `+O+`
`+xe+`
`+Se)}else O!==""?Ve("WebGLProgram: Program Info Log:",O):(Y===""||K==="")&&(re=!1);re&&(P.diagnostics={runnable:ne,programLog:O,vertexShader:{log:Y,prefix:m},fragmentShader:{log:K,prefix:h}})}s.deleteShader(E),s.deleteShader(y),x=new ba(s,_),T=wv(s,_)}let x;this.getUniforms=function(){return x===void 0&&C(this),x};let T;this.getAttributes=function(){return T===void 0&&C(this),T};let R=t.rendererExtensionParallelShaderCompile===!1;return this.isReady=function(){return R===!1&&(R=s.getProgramParameter(_,pv)),R},this.destroy=function(){i.releaseStatesOfProgram(this),s.deleteProgram(_),this.program=void 0},this.type=t.shaderType,this.name=t.shaderName,this.id=mv++,this.cacheKey=e,this.usedTimes=1,this.program=_,this.vertexShader=E,this.fragmentShader=y,this}let zv=0;class Gv{constructor(){this.shaderCache=new Map,this.materialCache=new Map}update(e,t,i){const s=this._getShaderCacheForMaterial(e);return s.has(t)===!1&&(s.add(t),t.usedTimes++),s.has(i)===!1&&(s.add(i),i.usedTimes++),this}remove(e){const t=this.materialCache.get(e);for(const i of t)i.usedTimes--,i.usedTimes===0&&this.shaderCache.delete(i.code);return this.materialCache.delete(e),this}getVertexShaderStage(e){return this._getShaderStage(e.vertexShader)}getFragmentShaderStage(e){return this._getShaderStage(e.fragmentShader)}dispose(){this.shaderCache.clear(),this.materialCache.clear()}_getShaderCacheForMaterial(e){const t=this.materialCache;let i=t.get(e);return i===void 0&&(i=new Set,t.set(e,i)),i}_getShaderStage(e){const t=this.shaderCache;let i=t.get(e);return i===void 0&&(i=new $v(e),t.set(e,i)),i}}class $v{constructor(e){this.id=zv++,this.code=e,this.usedTimes=0}}function Vv(n){return n===Yi||n===Ca||n===Ra}function Hv(n,e,t,i,s,r){const a=new mc,o=new Gv,l=new Set,c=[],d=new Map,f=i.logarithmicDepthBuffer;let u=i.precision;const g={MeshDepthMaterial:"depth",MeshDistanceMaterial:"distance",MeshNormalMaterial:"normal",MeshBasicMaterial:"basic",MeshLambertMaterial:"lambert",MeshPhongMaterial:"phong",MeshToonMaterial:"toon",MeshStandardMaterial:"physical",MeshPhysicalMaterial:"physical",MeshMatcapMaterial:"matcap",LineBasicMaterial:"basic",LineDashedMaterial:"dashed",PointsMaterial:"points",ShadowMaterial:"shadow",SpriteMaterial:"sprite"};function p(x){return l.add(x),x===0?"uv":`uv${x}`}function _(x,T,R,P,L,B){const q=P.fog,O=L.geometry,Y=x.isMeshStandardMaterial||x.isMeshLambertMaterial||x.isMeshPhongMaterial?P.environment:null,K=x.isMeshStandardMaterial||x.isMeshLambertMaterial&&!x.envMap||x.isMeshPhongMaterial&&!x.envMap,ne=e.get(x.envMap||Y,K),re=ne&&ne.mapping===Ya?ne.image.height:null,xe=g[x.type];x.precision!==null&&(u=i.getMaxPrecision(x.precision),u!==x.precision&&Ve("WebGLProgram.getParameters:",x.precision,"not supported, using",u,"instead."));const Se=O.morphAttributes.position||O.morphAttributes.normal||O.morphAttributes.color,Ce=Se!==void 0?Se.length:0;let H=0;O.morphAttributes.position!==void 0&&(H=1),O.morphAttributes.normal!==void 0&&(H=2),O.morphAttributes.color!==void 0&&(H=3);let ie,te,F,ee;if(xe){const Le=Gn[xe];ie=Le.vertexShader,te=Le.fragmentShader}else{ie=x.vertexShader,te=x.fragmentShader;const Le=o.getVertexShaderStage(x),Lt=o.getFragmentShaderStage(x);o.update(x,Le,Lt),F=Le.id,ee=Lt.id}const $=n.getRenderTarget(),fe=n.state.buffers.depth.getReversed(),Te=L.isInstancedMesh===!0,le=L.isBatchedMesh===!0,ae=!!x.map,Ne=!!x.matcap,ze=!!ne,Pe=!!x.aoMap,We=!!x.lightMap,Je=!!x.bumpMap&&x.wireframe===!1,ft=!!x.normalMap,ot=!!x.displacementMap,St=!!x.emissiveMap,xt=!!x.metalnessMap,wt=!!x.roughnessMap,I=x.anisotropy>0,Xt=x.clearcoat>0,dt=x.dispersion>0,A=x.iridescence>0,v=x.sheen>0,k=x.transmission>0,V=I&&!!x.anisotropyMap,Z=Xt&&!!x.clearcoatMap,de=Xt&&!!x.clearcoatNormalMap,me=Xt&&!!x.clearcoatRoughnessMap,J=A&&!!x.iridescenceMap,j=A&&!!x.iridescenceThicknessMap,ge=v&&!!x.sheenColorMap,ke=v&&!!x.sheenRoughnessMap,be=!!x.specularMap,_e=!!x.specularColorMap,Ge=!!x.specularIntensityMap,He=k&&!!x.transmissionMap,Ke=k&&!!x.thicknessMap,D=!!x.gradientMap,pe=!!x.alphaMap,Q=x.alphaTest>0,ve=!!x.alphaHash,Ee=!!x.extensions;let se=Hn;x.toneMapped&&($===null||$.isXRRenderTarget===!0)&&(se=n.toneMapping);const Fe={shaderID:xe,shaderType:x.type,shaderName:x.name,vertexShader:ie,fragmentShader:te,defines:x.defines,customVertexShaderID:F,customFragmentShaderID:ee,isRawShaderMaterial:x.isRawShaderMaterial===!0,glslVersion:x.glslVersion,precision:u,batching:le,batchingColor:le&&L._colorsTexture!==null,instancing:Te,instancingColor:Te&&L.instanceColor!==null,instancingMorph:Te&&L.morphTexture!==null,outputColorSpace:$===null?n.outputColorSpace:$.isXRRenderTarget===!0?$.texture.colorSpace:rt.workingColorSpace,alphaToCoverage:!!x.alphaToCoverage,map:ae,matcap:Ne,envMap:ze,envMapMode:ze&&ne.mapping,envMapCubeUVHeight:re,aoMap:Pe,lightMap:We,bumpMap:Je,normalMap:ft,displacementMap:ot,emissiveMap:St,normalMapObjectSpace:ft&&x.normalMapType===cp,normalMapTangentSpace:ft&&x.normalMapType===Bl,packedNormalMap:ft&&x.normalMapType===Bl&&Vv(x.normalMap.format),metalnessMap:xt,roughnessMap:wt,anisotropy:I,anisotropyMap:V,clearcoat:Xt,clearcoatMap:Z,clearcoatNormalMap:de,clearcoatRoughnessMap:me,dispersion:dt,iridescence:A,iridescenceMap:J,iridescenceThicknessMap:j,sheen:v,sheenColorMap:ge,sheenRoughnessMap:ke,specularMap:be,specularColorMap:_e,specularIntensityMap:Ge,transmission:k,transmissionMap:He,thicknessMap:Ke,gradientMap:D,opaque:x.transparent===!1&&x.blending===As&&x.alphaToCoverage===!1,alphaMap:pe,alphaTest:Q,alphaHash:ve,combine:x.combine,mapUv:ae&&p(x.map.channel),aoMapUv:Pe&&p(x.aoMap.channel),lightMapUv:We&&p(x.lightMap.channel),bumpMapUv:Je&&p(x.bumpMap.channel),normalMapUv:ft&&p(x.normalMap.channel),displacementMapUv:ot&&p(x.displacementMap.channel),emissiveMapUv:St&&p(x.emissiveMap.channel),metalnessMapUv:xt&&p(x.metalnessMap.channel),roughnessMapUv:wt&&p(x.roughnessMap.channel),anisotropyMapUv:V&&p(x.anisotropyMap.channel),clearcoatMapUv:Z&&p(x.clearcoatMap.channel),clearcoatNormalMapUv:de&&p(x.clearcoatNormalMap.channel),clearcoatRoughnessMapUv:me&&p(x.clearcoatRoughnessMap.channel),iridescenceMapUv:J&&p(x.iridescenceMap.channel),iridescenceThicknessMapUv:j&&p(x.iridescenceThicknessMap.channel),sheenColorMapUv:ge&&p(x.sheenColorMap.channel),sheenRoughnessMapUv:ke&&p(x.sheenRoughnessMap.channel),specularMapUv:be&&p(x.specularMap.channel),specularColorMapUv:_e&&p(x.specularColorMap.channel),specularIntensityMapUv:Ge&&p(x.specularIntensityMap.channel),transmissionMapUv:He&&p(x.transmissionMap.channel),thicknessMapUv:Ke&&p(x.thicknessMap.channel),alphaMapUv:pe&&p(x.alphaMap.channel),vertexTangents:!!O.attributes.tangent&&(ft||I),vertexNormals:!!O.attributes.normal,vertexColors:x.vertexColors,vertexAlphas:x.vertexColors===!0&&!!O.attributes.color&&O.attributes.color.itemSize===4,pointsUvs:L.isPoints===!0&&!!O.attributes.uv&&(ae||pe),fog:!!q,useFog:x.fog===!0,fogExp2:!!q&&q.isFogExp2,flatShading:x.wireframe===!1&&(x.flatShading===!0||O.attributes.normal===void 0&&ft===!1&&(x.isMeshLambertMaterial||x.isMeshPhongMaterial||x.isMeshStandardMaterial||x.isMeshPhysicalMaterial)),sizeAttenuation:x.sizeAttenuation===!0,logarithmicDepthBuffer:f,reversedDepthBuffer:fe,skinning:L.isSkinnedMesh===!0,hasPositionAttribute:O.attributes.position!==void 0,morphTargets:O.morphAttributes.position!==void 0,morphNormals:O.morphAttributes.normal!==void 0,morphColors:O.morphAttributes.color!==void 0,morphTargetsCount:Ce,morphTextureStride:H,numDirLights:T.directional.length,numPointLights:T.point.length,numSpotLights:T.spot.length,numSpotLightMaps:T.spotLightMap.length,numRectAreaLights:T.rectArea.length,numHemiLights:T.hemi.length,numDirLightShadows:T.directionalShadowMap.length,numPointLightShadows:T.pointShadowMap.length,numSpotLightShadows:T.spotShadowMap.length,numSpotLightShadowsWithMaps:T.numSpotLightShadowsWithMaps,numLightProbes:T.numLightProbes,numLightProbeGrids:B.length,numClippingPlanes:r.numPlanes,numClipIntersection:r.numIntersection,dithering:x.dithering,shadowMapEnabled:n.shadowMap.enabled&&R.length>0,shadowMapType:n.shadowMap.type,toneMapping:se,decodeVideoTexture:ae&&x.map.isVideoTexture===!0&&rt.getTransfer(x.map.colorSpace)===mt,decodeVideoTextureEmissive:St&&x.emissiveMap.isVideoTexture===!0&&rt.getTransfer(x.emissiveMap.colorSpace)===mt,premultipliedAlpha:x.premultipliedAlpha,doubleSided:x.side===jn,flipSided:x.side===ln,useDepthPacking:x.depthPacking>=0,depthPacking:x.depthPacking||0,index0AttributeName:x.index0AttributeName,extensionClipCullDistance:Ee&&x.extensions.clipCullDistance===!0&&t.has("WEBGL_clip_cull_distance"),extensionMultiDraw:(Ee&&x.extensions.multiDraw===!0||le)&&t.has("WEBGL_multi_draw"),rendererExtensionParallelShaderCompile:t.has("KHR_parallel_shader_compile"),customProgramCacheKey:x.customProgramCacheKey()};return Fe.vertexUv1s=l.has(1),Fe.vertexUv2s=l.has(2),Fe.vertexUv3s=l.has(3),l.clear(),Fe}function m(x){const T=[];if(x.shaderID?T.push(x.shaderID):(T.push(x.customVertexShaderID),T.push(x.customFragmentShaderID)),x.defines!==void 0)for(const R in x.defines)T.push(R),T.push(x.defines[R]);return x.isRawShaderMaterial===!1&&(h(T,x),S(T,x),T.push(n.outputColorSpace)),T.push(x.customProgramCacheKey),T.join()}function h(x,T){x.push(T.precision),x.push(T.outputColorSpace),x.push(T.envMapMode),x.push(T.envMapCubeUVHeight),x.push(T.mapUv),x.push(T.alphaMapUv),x.push(T.lightMapUv),x.push(T.aoMapUv),x.push(T.bumpMapUv),x.push(T.normalMapUv),x.push(T.displacementMapUv),x.push(T.emissiveMapUv),x.push(T.metalnessMapUv),x.push(T.roughnessMapUv),x.push(T.anisotropyMapUv),x.push(T.clearcoatMapUv),x.push(T.clearcoatNormalMapUv),x.push(T.clearcoatRoughnessMapUv),x.push(T.iridescenceMapUv),x.push(T.iridescenceThicknessMapUv),x.push(T.sheenColorMapUv),x.push(T.sheenRoughnessMapUv),x.push(T.specularMapUv),x.push(T.specularColorMapUv),x.push(T.specularIntensityMapUv),x.push(T.transmissionMapUv),x.push(T.thicknessMapUv),x.push(T.combine),x.push(T.fogExp2),x.push(T.sizeAttenuation),x.push(T.morphTargetsCount),x.push(T.morphAttributeCount),x.push(T.numDirLights),x.push(T.numPointLights),x.push(T.numSpotLights),x.push(T.numSpotLightMaps),x.push(T.numHemiLights),x.push(T.numRectAreaLights),x.push(T.numDirLightShadows),x.push(T.numPointLightShadows),x.push(T.numSpotLightShadows),x.push(T.numSpotLightShadowsWithMaps),x.push(T.numLightProbes),x.push(T.shadowMapType),x.push(T.toneMapping),x.push(T.numClippingPlanes),x.push(T.numClipIntersection),x.push(T.depthPacking)}function S(x,T){a.disableAll(),T.instancing&&a.enable(0),T.instancingColor&&a.enable(1),T.instancingMorph&&a.enable(2),T.matcap&&a.enable(3),T.envMap&&a.enable(4),T.normalMapObjectSpace&&a.enable(5),T.normalMapTangentSpace&&a.enable(6),T.clearcoat&&a.enable(7),T.iridescence&&a.enable(8),T.alphaTest&&a.enable(9),T.vertexColors&&a.enable(10),T.vertexAlphas&&a.enable(11),T.vertexUv1s&&a.enable(12),T.vertexUv2s&&a.enable(13),T.vertexUv3s&&a.enable(14),T.vertexTangents&&a.enable(15),T.anisotropy&&a.enable(16),T.alphaHash&&a.enable(17),T.batching&&a.enable(18),T.dispersion&&a.enable(19),T.batchingColor&&a.enable(20),T.gradientMap&&a.enable(21),T.packedNormalMap&&a.enable(22),T.vertexNormals&&a.enable(23),x.push(a.mask),a.disableAll(),T.fog&&a.enable(0),T.useFog&&a.enable(1),T.flatShading&&a.enable(2),T.logarithmicDepthBuffer&&a.enable(3),T.reversedDepthBuffer&&a.enable(4),T.skinning&&a.enable(5),T.morphTargets&&a.enable(6),T.morphNormals&&a.enable(7),T.morphColors&&a.enable(8),T.premultipliedAlpha&&a.enable(9),T.shadowMapEnabled&&a.enable(10),T.doubleSided&&a.enable(11),T.flipSided&&a.enable(12),T.useDepthPacking&&a.enable(13),T.dithering&&a.enable(14),T.transmission&&a.enable(15),T.sheen&&a.enable(16),T.opaque&&a.enable(17),T.pointsUvs&&a.enable(18),T.decodeVideoTexture&&a.enable(19),T.decodeVideoTextureEmissive&&a.enable(20),T.alphaToCoverage&&a.enable(21),T.numLightProbeGrids>0&&a.enable(22),T.hasPositionAttribute&&a.enable(23),x.push(a.mask)}function M(x){const T=g[x.type];let R;if(T){const P=Gn[T];R=hm.clone(P.uniforms)}else R=x.uniforms;return R}function b(x,T){let R=d.get(T);return R!==void 0?++R.usedTimes:(R=new Bv(n,T,x,s),c.push(R),d.set(T,R)),R}function E(x){if(--x.usedTimes===0){const T=c.indexOf(x);c[T]=c[c.length-1],c.pop(),d.delete(x.cacheKey),x.destroy()}}function y(x){o.remove(x)}function C(){o.dispose()}return{getParameters:_,getProgramCacheKey:m,getUniforms:M,acquireProgram:b,releaseProgram:E,releaseShaderCache:y,programs:c,dispose:C}}function Wv(){let n=new WeakMap;function e(a){return n.has(a)}function t(a){let o=n.get(a);return o===void 0&&(o={},n.set(a,o)),o}function i(a){n.delete(a)}function s(a,o,l){n.get(a)[o]=l}function r(){n=new WeakMap}return{has:e,get:t,remove:i,update:s,dispose:r}}function Xv(n,e){return n.groupOrder!==e.groupOrder?n.groupOrder-e.groupOrder:n.renderOrder!==e.renderOrder?n.renderOrder-e.renderOrder:n.material.id!==e.material.id?n.material.id-e.material.id:n.materialVariant!==e.materialVariant?n.materialVariant-e.materialVariant:n.z!==e.z?n.z-e.z:n.id-e.id}function Qd(n,e){return n.groupOrder!==e.groupOrder?n.groupOrder-e.groupOrder:n.renderOrder!==e.renderOrder?n.renderOrder-e.renderOrder:n.z!==e.z?e.z-n.z:n.id-e.id}function jd(){const n=[];let e=0;const t=[],i=[],s=[];function r(){e=0,t.length=0,i.length=0,s.length=0}function a(u){let g=0;return u.isInstancedMesh&&(g+=2),u.isSkinnedMesh&&(g+=1),g}function o(u,g,p,_,m,h){let S=n[e];return S===void 0?(S={id:u.id,object:u,geometry:g,material:p,materialVariant:a(u),groupOrder:_,renderOrder:u.renderOrder,z:m,group:h},n[e]=S):(S.id=u.id,S.object=u,S.geometry=g,S.material=p,S.materialVariant=a(u),S.groupOrder=_,S.renderOrder=u.renderOrder,S.z=m,S.group=h),e++,S}function l(u,g,p,_,m,h){const S=o(u,g,p,_,m,h);p.transmission>0?i.push(S):p.transparent===!0?s.push(S):t.push(S)}function c(u,g,p,_,m,h){const S=o(u,g,p,_,m,h);p.transmission>0?i.unshift(S):p.transparent===!0?s.unshift(S):t.unshift(S)}function d(u,g,p){t.length>1&&t.sort(u||Xv),i.length>1&&i.sort(g||Qd),s.length>1&&s.sort(g||Qd),p&&(t.reverse(),i.reverse(),s.reverse())}function f(){for(let u=e,g=n.length;u<g;u++){const p=n[u];if(p.id===null)break;p.id=null,p.object=null,p.geometry=null,p.material=null,p.group=null}}return{opaque:t,transmissive:i,transparent:s,init:r,push:l,unshift:c,finish:f,sort:d}}function qv(){let n=new WeakMap;function e(i,s){const r=n.get(i);let a;return r===void 0?(a=new jd,n.set(i,[a])):s>=r.length?(a=new jd,r.push(a)):a=r[s],a}function t(){n=new WeakMap}return{get:e,dispose:t}}function Yv(){const n={};return{get:function(e){if(n[e.id]!==void 0)return n[e.id];let t;switch(e.type){case"DirectionalLight":t={direction:new U,color:new it};break;case"SpotLight":t={position:new U,direction:new U,color:new it,distance:0,coneCos:0,penumbraCos:0,decay:0};break;case"PointLight":t={position:new U,color:new it,distance:0,decay:0};break;case"HemisphereLight":t={direction:new U,skyColor:new it,groundColor:new it};break;case"RectAreaLight":t={color:new it,position:new U,halfWidth:new U,halfHeight:new U};break}return n[e.id]=t,t}}}function Kv(){const n={};return{get:function(e){if(n[e.id]!==void 0)return n[e.id];let t;switch(e.type){case"DirectionalLight":t={shadowIntensity:1,shadowBias:0,shadowNormalBias:0,shadowRadius:1,shadowMapSize:new Ye};break;case"SpotLight":t={shadowIntensity:1,shadowBias:0,shadowNormalBias:0,shadowRadius:1,shadowMapSize:new Ye};break;case"PointLight":t={shadowIntensity:1,shadowBias:0,shadowNormalBias:0,shadowRadius:1,shadowMapSize:new Ye,shadowCameraNear:1,shadowCameraFar:1e3};break}return n[e.id]=t,t}}}let Zv=0;function Jv(n,e){return(e.castShadow?2:0)-(n.castShadow?2:0)+(e.map?1:0)-(n.map?1:0)}function Qv(n){const e=new Yv,t=Kv(),i={version:0,hash:{directionalLength:-1,pointLength:-1,spotLength:-1,rectAreaLength:-1,hemiLength:-1,numDirectionalShadows:-1,numPointShadows:-1,numSpotShadows:-1,numSpotMaps:-1,numLightProbes:-1},ambient:[0,0,0],probe:[],directional:[],directionalShadow:[],directionalShadowMap:[],directionalShadowMatrix:[],spot:[],spotLightMap:[],spotShadow:[],spotShadowMap:[],spotLightMatrix:[],rectArea:[],rectAreaLTC1:null,rectAreaLTC2:null,point:[],pointShadow:[],pointShadowMap:[],pointShadowMatrix:[],hemi:[],numSpotLightShadowsWithMaps:0,numLightProbes:0};for(let c=0;c<9;c++)i.probe.push(new U);const s=new U,r=new vt,a=new vt;function o(c){let d=0,f=0,u=0;for(let T=0;T<9;T++)i.probe[T].set(0,0,0);let g=0,p=0,_=0,m=0,h=0,S=0,M=0,b=0,E=0,y=0,C=0;c.sort(Jv);for(let T=0,R=c.length;T<R;T++){const P=c[T],L=P.color,B=P.intensity,q=P.distance;let O=null;if(P.shadow&&P.shadow.map&&(P.shadow.map.texture.format===Yi?O=P.shadow.map.texture:O=P.shadow.map.depthTexture||P.shadow.map.texture),P.isAmbientLight)d+=L.r*B,f+=L.g*B,u+=L.b*B;else if(P.isLightProbe){for(let Y=0;Y<9;Y++)i.probe[Y].addScaledVector(P.sh.coefficients[Y],B);C++}else if(P.isDirectionalLight){const Y=e.get(P);if(Y.color.copy(P.color).multiplyScalar(P.intensity),P.castShadow){const K=P.shadow,ne=t.get(P);ne.shadowIntensity=K.intensity,ne.shadowBias=K.bias,ne.shadowNormalBias=K.normalBias,ne.shadowRadius=K.radius,ne.shadowMapSize=K.mapSize,i.directionalShadow[g]=ne,i.directionalShadowMap[g]=O,i.directionalShadowMatrix[g]=P.shadow.matrix,S++}i.directional[g]=Y,g++}else if(P.isSpotLight){const Y=e.get(P);Y.position.setFromMatrixPosition(P.matrixWorld),Y.color.copy(L).multiplyScalar(B),Y.distance=q,Y.coneCos=Math.cos(P.angle),Y.penumbraCos=Math.cos(P.angle*(1-P.penumbra)),Y.decay=P.decay,i.spot[_]=Y;const K=P.shadow;if(P.map&&(i.spotLightMap[E]=P.map,E++,K.updateMatrices(P),P.castShadow&&y++),i.spotLightMatrix[_]=K.matrix,P.castShadow){const ne=t.get(P);ne.shadowIntensity=K.intensity,ne.shadowBias=K.bias,ne.shadowNormalBias=K.normalBias,ne.shadowRadius=K.radius,ne.shadowMapSize=K.mapSize,i.spotShadow[_]=ne,i.spotShadowMap[_]=O,b++}_++}else if(P.isRectAreaLight){const Y=e.get(P);Y.color.copy(L).multiplyScalar(B),Y.halfWidth.set(P.width*.5,0,0),Y.halfHeight.set(0,P.height*.5,0),i.rectArea[m]=Y,m++}else if(P.isPointLight){const Y=e.get(P);if(Y.color.copy(P.color).multiplyScalar(P.intensity),Y.distance=P.distance,Y.decay=P.decay,P.castShadow){const K=P.shadow,ne=t.get(P);ne.shadowIntensity=K.intensity,ne.shadowBias=K.bias,ne.shadowNormalBias=K.normalBias,ne.shadowRadius=K.radius,ne.shadowMapSize=K.mapSize,ne.shadowCameraNear=K.camera.near,ne.shadowCameraFar=K.camera.far,i.pointShadow[p]=ne,i.pointShadowMap[p]=O,i.pointShadowMatrix[p]=P.shadow.matrix,M++}i.point[p]=Y,p++}else if(P.isHemisphereLight){const Y=e.get(P);Y.skyColor.copy(P.color).multiplyScalar(B),Y.groundColor.copy(P.groundColor).multiplyScalar(B),i.hemi[h]=Y,h++}}m>0&&(n.has("OES_texture_float_linear")===!0?(i.rectAreaLTC1=ye.LTC_FLOAT_1,i.rectAreaLTC2=ye.LTC_FLOAT_2):(i.rectAreaLTC1=ye.LTC_HALF_1,i.rectAreaLTC2=ye.LTC_HALF_2)),i.ambient[0]=d,i.ambient[1]=f,i.ambient[2]=u;const x=i.hash;(x.directionalLength!==g||x.pointLength!==p||x.spotLength!==_||x.rectAreaLength!==m||x.hemiLength!==h||x.numDirectionalShadows!==S||x.numPointShadows!==M||x.numSpotShadows!==b||x.numSpotMaps!==E||x.numLightProbes!==C)&&(i.directional.length=g,i.spot.length=_,i.rectArea.length=m,i.point.length=p,i.hemi.length=h,i.directionalShadow.length=S,i.directionalShadowMap.length=S,i.pointShadow.length=M,i.pointShadowMap.length=M,i.spotShadow.length=b,i.spotShadowMap.length=b,i.directionalShadowMatrix.length=S,i.pointShadowMatrix.length=M,i.spotLightMatrix.length=b+E-y,i.spotLightMap.length=E,i.numSpotLightShadowsWithMaps=y,i.numLightProbes=C,x.directionalLength=g,x.pointLength=p,x.spotLength=_,x.rectAreaLength=m,x.hemiLength=h,x.numDirectionalShadows=S,x.numPointShadows=M,x.numSpotShadows=b,x.numSpotMaps=E,x.numLightProbes=C,i.version=Zv++)}function l(c,d){let f=0,u=0,g=0,p=0,_=0;const m=d.matrixWorldInverse;for(let h=0,S=c.length;h<S;h++){const M=c[h];if(M.isDirectionalLight){const b=i.directional[f];b.direction.setFromMatrixPosition(M.matrixWorld),s.setFromMatrixPosition(M.target.matrixWorld),b.direction.sub(s),b.direction.transformDirection(m),f++}else if(M.isSpotLight){const b=i.spot[g];b.position.setFromMatrixPosition(M.matrixWorld),b.position.applyMatrix4(m),b.direction.setFromMatrixPosition(M.matrixWorld),s.setFromMatrixPosition(M.target.matrixWorld),b.direction.sub(s),b.direction.transformDirection(m),g++}else if(M.isRectAreaLight){const b=i.rectArea[p];b.position.setFromMatrixPosition(M.matrixWorld),b.position.applyMatrix4(m),a.identity(),r.copy(M.matrixWorld),r.premultiply(m),a.extractRotation(r),b.halfWidth.set(M.width*.5,0,0),b.halfHeight.set(0,M.height*.5,0),b.halfWidth.applyMatrix4(a),b.halfHeight.applyMatrix4(a),p++}else if(M.isPointLight){const b=i.point[u];b.position.setFromMatrixPosition(M.matrixWorld),b.position.applyMatrix4(m),u++}else if(M.isHemisphereLight){const b=i.hemi[_];b.direction.setFromMatrixPosition(M.matrixWorld),b.direction.transformDirection(m),_++}}}return{setup:o,setupView:l,state:i}}function eu(n){const e=new Qv(n),t=[],i=[],s=[];function r(u){f.camera=u,t.length=0,i.length=0,s.length=0}function a(u){t.push(u)}function o(u){i.push(u)}function l(u){s.push(u)}function c(){e.setup(t)}function d(u){e.setupView(t,u)}const f={lightsArray:t,shadowsArray:i,lightProbeGridArray:s,camera:null,lights:e,transmissionRenderTarget:{},textureUnits:0};return{init:r,state:f,setupLights:c,setupLightsView:d,pushLight:a,pushShadow:o,pushLightProbeGrid:l}}function jv(n){let e=new WeakMap;function t(s,r=0){const a=e.get(s);let o;return a===void 0?(o=new eu(n),e.set(s,[o])):r>=a.length?(o=new eu(n),a.push(o)):o=a[r],o}function i(){e=new WeakMap}return{get:t,dispose:i}}const ex=`void main() {
	gl_Position = vec4( position, 1.0 );
}`,tx=`uniform sampler2D shadow_pass;
uniform vec2 resolution;
uniform float radius;
void main() {
	const float samples = float( VSM_SAMPLES );
	float mean = 0.0;
	float squared_mean = 0.0;
	float uvStride = samples <= 1.0 ? 0.0 : 2.0 / ( samples - 1.0 );
	float uvStart = samples <= 1.0 ? 0.0 : - 1.0;
	for ( float i = 0.0; i < samples; i ++ ) {
		float uvOffset = uvStart + i * uvStride;
		#ifdef HORIZONTAL_PASS
			vec2 distribution = texture2D( shadow_pass, ( gl_FragCoord.xy + vec2( uvOffset, 0.0 ) * radius ) / resolution ).rg;
			mean += distribution.x;
			squared_mean += distribution.y * distribution.y + distribution.x * distribution.x;
		#else
			float depth = texture2D( shadow_pass, ( gl_FragCoord.xy + vec2( 0.0, uvOffset ) * radius ) / resolution ).r;
			mean += depth;
			squared_mean += depth * depth;
		#endif
	}
	mean = mean / samples;
	squared_mean = squared_mean / samples;
	float std_dev = sqrt( max( 0.0, squared_mean - mean * mean ) );
	gl_FragColor = vec4( mean, std_dev, 0.0, 1.0 );
}`,nx=[new U(1,0,0),new U(-1,0,0),new U(0,1,0),new U(0,-1,0),new U(0,0,1),new U(0,0,-1)],ix=[new U(0,-1,0),new U(0,-1,0),new U(0,0,1),new U(0,0,-1),new U(0,-1,0),new U(0,-1,0)],tu=new vt,sr=new U,zo=new U;function sx(n,e,t){let i=new gc;const s=new Ye,r=new Ye,a=new Pt,o=new gm,l=new _m,c={},d=t.maxTextureSize,f={[Ai]:ln,[ln]:Ai,[jn]:jn},u=new qn({defines:{VSM_SAMPLES:8},uniforms:{shadow_pass:{value:null},resolution:{value:new Ye},radius:{value:4}},vertexShader:ex,fragmentShader:tx}),g=u.clone();g.defines.HORIZONTAL_PASS=1;const p=new Vt;p.setAttribute("position",new Sn(new Float32Array([-1,-1,.5,3,-1,.5,-1,3,.5]),3));const _=new In(p,u),m=this;this.enabled=!1,this.autoUpdate=!0,this.needsUpdate=!1,this.type=ma;let h=this.type;this.render=function(y,C,x){if(m.enabled===!1||m.autoUpdate===!1&&m.needsUpdate===!1||y.length===0)return;this.type===zf&&(Ve("WebGLShadowMap: PCFSoftShadowMap has been deprecated. Using PCFShadowMap instead."),this.type=ma);const T=n.getRenderTarget(),R=n.getActiveCubeFace(),P=n.getActiveMipmapLevel(),L=n.state;L.setBlending(ii),L.buffers.depth.getReversed()===!0?L.buffers.color.setClear(0,0,0,0):L.buffers.color.setClear(1,1,1,1),L.buffers.depth.setTest(!0),L.setScissorTest(!1);const B=h!==this.type;B&&C.traverse(function(q){q.material&&(Array.isArray(q.material)?q.material.forEach(O=>O.needsUpdate=!0):q.material.needsUpdate=!0)});for(let q=0,O=y.length;q<O;q++){const Y=y[q],K=Y.shadow;if(K===void 0){Ve("WebGLShadowMap:",Y,"has no shadow.");continue}if(K.autoUpdate===!1&&K.needsUpdate===!1)continue;s.copy(K.mapSize);const ne=K.getFrameExtents();s.multiply(ne),r.copy(K.mapSize),(s.x>d||s.y>d)&&(s.x>d&&(r.x=Math.floor(d/ne.x),s.x=r.x*ne.x,K.mapSize.x=r.x),s.y>d&&(r.y=Math.floor(d/ne.y),s.y=r.y*ne.y,K.mapSize.y=r.y));const re=n.state.buffers.depth.getReversed();if(K.camera._reversedDepth=re,K.map===null||B===!0){if(K.map!==null&&(K.map.depthTexture!==null&&(K.map.depthTexture.dispose(),K.map.depthTexture=null),K.map.dispose()),this.type===rr){if(Y.isPointLight){Ve("WebGLShadowMap: VSM shadow maps are not supported for PointLights. Use PCF or BasicShadowMap instead.");continue}K.map=new Wn(s.x,s.y,{format:Yi,type:ai,minFilter:Zt,magFilter:Zt,generateMipmaps:!1}),K.map.texture.name=Y.name+".shadowMap",K.map.depthTexture=new zs(s.x,s.y,Ln),K.map.depthTexture.name=Y.name+".shadowMapDepth",K.map.depthTexture.format=oi,K.map.depthTexture.compareFunction=null,K.map.depthTexture.minFilter=Wt,K.map.depthTexture.magFilter=Wt}else Y.isPointLight?(K.map=new yh(s.x),K.map.depthTexture=new dm(s.x,Xn)):(K.map=new Wn(s.x,s.y),K.map.depthTexture=new zs(s.x,s.y,Xn)),K.map.depthTexture.name=Y.name+".shadowMap",K.map.depthTexture.format=oi,this.type===ma?(K.map.depthTexture.compareFunction=re?hc:uc,K.map.depthTexture.minFilter=Zt,K.map.depthTexture.magFilter=Zt):(K.map.depthTexture.compareFunction=null,K.map.depthTexture.minFilter=Wt,K.map.depthTexture.magFilter=Wt);K.camera.updateProjectionMatrix()}const xe=K.map.isWebGLCubeRenderTarget?6:1;for(let Se=0;Se<xe;Se++){if(K.map.isWebGLCubeRenderTarget)n.setRenderTarget(K.map,Se),n.clear();else{Se===0&&(n.setRenderTarget(K.map),n.clear());const Ce=K.getViewport(Se);a.set(r.x*Ce.x,r.y*Ce.y,r.x*Ce.z,r.y*Ce.w),L.viewport(a)}if(Y.isPointLight){const Ce=K.camera,H=K.matrix,ie=Y.distance||Ce.far;ie!==Ce.far&&(Ce.far=ie,Ce.updateProjectionMatrix()),sr.setFromMatrixPosition(Y.matrixWorld),Ce.position.copy(sr),zo.copy(Ce.position),zo.add(nx[Se]),Ce.up.copy(ix[Se]),Ce.lookAt(zo),Ce.updateMatrixWorld(),H.makeTranslation(-sr.x,-sr.y,-sr.z),tu.multiplyMatrices(Ce.projectionMatrix,Ce.matrixWorldInverse),K._frustum.setFromProjectionMatrix(tu,Ce.coordinateSystem,Ce.reversedDepth)}else K.updateMatrices(Y);i=K.getFrustum(),b(C,x,K.camera,Y,this.type)}K.isPointLightShadow!==!0&&this.type===rr&&S(K,x),K.needsUpdate=!1}h=this.type,m.needsUpdate=!1,n.setRenderTarget(T,R,P)};function S(y,C){const x=e.update(_);u.defines.VSM_SAMPLES!==y.blurSamples&&(u.defines.VSM_SAMPLES=y.blurSamples,g.defines.VSM_SAMPLES=y.blurSamples,u.needsUpdate=!0,g.needsUpdate=!0),y.mapPass===null&&(y.mapPass=new Wn(s.x,s.y,{format:Yi,type:ai})),u.uniforms.shadow_pass.value=y.map.depthTexture,u.uniforms.resolution.value=y.mapSize,u.uniforms.radius.value=y.radius,n.setRenderTarget(y.mapPass),n.clear(),n.renderBufferDirect(C,null,x,u,_,null),g.uniforms.shadow_pass.value=y.mapPass.texture,g.uniforms.resolution.value=y.mapSize,g.uniforms.radius.value=y.radius,n.setRenderTarget(y.map),n.clear(),n.renderBufferDirect(C,null,x,g,_,null)}function M(y,C,x,T){let R=null;const P=x.isPointLight===!0?y.customDistanceMaterial:y.customDepthMaterial;if(P!==void 0)R=P;else if(R=x.isPointLight===!0?l:o,n.localClippingEnabled&&C.clipShadows===!0&&Array.isArray(C.clippingPlanes)&&C.clippingPlanes.length!==0||C.displacementMap&&C.displacementScale!==0||C.alphaMap&&C.alphaTest>0||C.map&&C.alphaTest>0||C.alphaToCoverage===!0){const L=R.uuid,B=C.uuid;let q=c[L];q===void 0&&(q={},c[L]=q);let O=q[B];O===void 0&&(O=R.clone(),q[B]=O,C.addEventListener("dispose",E)),R=O}if(R.visible=C.visible,R.wireframe=C.wireframe,T===rr?R.side=C.shadowSide!==null?C.shadowSide:C.side:R.side=C.shadowSide!==null?C.shadowSide:f[C.side],R.alphaMap=C.alphaMap,R.alphaTest=C.alphaToCoverage===!0?.5:C.alphaTest,R.map=C.map,R.clipShadows=C.clipShadows,R.clippingPlanes=C.clippingPlanes,R.clipIntersection=C.clipIntersection,R.displacementMap=C.displacementMap,R.displacementScale=C.displacementScale,R.displacementBias=C.displacementBias,R.wireframeLinewidth=C.wireframeLinewidth,R.linewidth=C.linewidth,x.isPointLight===!0&&R.isMeshDistanceMaterial===!0){const L=n.properties.get(R);L.light=x}return R}function b(y,C,x,T,R){if(y.visible===!1)return;if(y.layers.test(C.layers)&&(y.isMesh||y.isLine||y.isPoints)&&(y.castShadow||y.receiveShadow&&R===rr)&&(!y.frustumCulled||i.intersectsObject(y))){y.modelViewMatrix.multiplyMatrices(x.matrixWorldInverse,y.matrixWorld);const B=e.update(y),q=y.material;if(Array.isArray(q)){const O=B.groups;for(let Y=0,K=O.length;Y<K;Y++){const ne=O[Y],re=q[ne.materialIndex];if(re&&re.visible){const xe=M(y,re,T,R);y.onBeforeShadow(n,y,C,x,B,xe,ne),n.renderBufferDirect(x,null,B,xe,y,ne),y.onAfterShadow(n,y,C,x,B,xe,ne)}}}else if(q.visible){const O=M(y,q,T,R);y.onBeforeShadow(n,y,C,x,B,O,null),n.renderBufferDirect(x,null,B,O,y,null),y.onAfterShadow(n,y,C,x,B,O,null)}}const L=y.children;for(let B=0,q=L.length;B<q;B++)b(L[B],C,x,T,R)}function E(y){y.target.removeEventListener("dispose",E);for(const x in c){const T=c[x],R=y.target.uuid;R in T&&(T[R].dispose(),delete T[R])}}}function rx(n,e){function t(){let D=!1;const pe=new Pt;let Q=null;const ve=new Pt(0,0,0,0);return{setMask:function(Ee){Q!==Ee&&!D&&(n.colorMask(Ee,Ee,Ee,Ee),Q=Ee)},setLocked:function(Ee){D=Ee},setClear:function(Ee,se,Fe,Le,Lt){Lt===!0&&(Ee*=Le,se*=Le,Fe*=Le),pe.set(Ee,se,Fe,Le),ve.equals(pe)===!1&&(n.clearColor(Ee,se,Fe,Le),ve.copy(pe))},reset:function(){D=!1,Q=null,ve.set(-1,0,0,0)}}}function i(){let D=!1,pe=!1,Q=null,ve=null,Ee=null;return{setReversed:function(se){if(pe!==se){const Fe=e.get("EXT_clip_control");se?Fe.clipControlEXT(Fe.LOWER_LEFT_EXT,Fe.ZERO_TO_ONE_EXT):Fe.clipControlEXT(Fe.LOWER_LEFT_EXT,Fe.NEGATIVE_ONE_TO_ONE_EXT),pe=se;const Le=Ee;Ee=null,this.setClear(Le)}},getReversed:function(){return pe},setTest:function(se){se?$(n.DEPTH_TEST):fe(n.DEPTH_TEST)},setMask:function(se){Q!==se&&!D&&(n.depthMask(se),Q=se)},setFunc:function(se){if(pe&&(se=xp[se]),ve!==se){switch(se){case el:n.depthFunc(n.NEVER);break;case tl:n.depthFunc(n.ALWAYS);break;case nl:n.depthFunc(n.LESS);break;case Os:n.depthFunc(n.LEQUAL);break;case il:n.depthFunc(n.EQUAL);break;case sl:n.depthFunc(n.GEQUAL);break;case rl:n.depthFunc(n.GREATER);break;case al:n.depthFunc(n.NOTEQUAL);break;default:n.depthFunc(n.LEQUAL)}ve=se}},setLocked:function(se){D=se},setClear:function(se){Ee!==se&&(Ee=se,pe&&(se=1-se),n.clearDepth(se))},reset:function(){D=!1,Q=null,ve=null,Ee=null,pe=!1}}}function s(){let D=!1,pe=null,Q=null,ve=null,Ee=null,se=null,Fe=null,Le=null,Lt=null;return{setTest:function(Et){D||(Et?$(n.STENCIL_TEST):fe(n.STENCIL_TEST))},setMask:function(Et){pe!==Et&&!D&&(n.stencilMask(Et),pe=Et)},setFunc:function(Et,Un,Fn){(Q!==Et||ve!==Un||Ee!==Fn)&&(n.stencilFunc(Et,Un,Fn),Q=Et,ve=Un,Ee=Fn)},setOp:function(Et,Un,Fn){(se!==Et||Fe!==Un||Le!==Fn)&&(n.stencilOp(Et,Un,Fn),se=Et,Fe=Un,Le=Fn)},setLocked:function(Et){D=Et},setClear:function(Et){Lt!==Et&&(n.clearStencil(Et),Lt=Et)},reset:function(){D=!1,pe=null,Q=null,ve=null,Ee=null,se=null,Fe=null,Le=null,Lt=null}}}const r=new t,a=new i,o=new s,l=new WeakMap,c=new WeakMap;let d={},f={},u={},g=new WeakMap,p=[],_=null,m=!1,h=null,S=null,M=null,b=null,E=null,y=null,C=null,x=new it(0,0,0),T=0,R=!1,P=null,L=null,B=null,q=null,O=null;const Y=n.getParameter(n.MAX_COMBINED_TEXTURE_IMAGE_UNITS);let K=!1,ne=0;const re=n.getParameter(n.VERSION);re.indexOf("WebGL")!==-1?(ne=parseFloat(/^WebGL (\d)/.exec(re)[1]),K=ne>=1):re.indexOf("OpenGL ES")!==-1&&(ne=parseFloat(/^OpenGL ES (\d)/.exec(re)[1]),K=ne>=2);let xe=null,Se={};const Ce=n.getParameter(n.SCISSOR_BOX),H=n.getParameter(n.VIEWPORT),ie=new Pt().fromArray(Ce),te=new Pt().fromArray(H);function F(D,pe,Q,ve){const Ee=new Uint8Array(4),se=n.createTexture();n.bindTexture(D,se),n.texParameteri(D,n.TEXTURE_MIN_FILTER,n.NEAREST),n.texParameteri(D,n.TEXTURE_MAG_FILTER,n.NEAREST);for(let Fe=0;Fe<Q;Fe++)D===n.TEXTURE_3D||D===n.TEXTURE_2D_ARRAY?n.texImage3D(pe,0,n.RGBA,1,1,ve,0,n.RGBA,n.UNSIGNED_BYTE,Ee):n.texImage2D(pe+Fe,0,n.RGBA,1,1,0,n.RGBA,n.UNSIGNED_BYTE,Ee);return se}const ee={};ee[n.TEXTURE_2D]=F(n.TEXTURE_2D,n.TEXTURE_2D,1),ee[n.TEXTURE_CUBE_MAP]=F(n.TEXTURE_CUBE_MAP,n.TEXTURE_CUBE_MAP_POSITIVE_X,6),ee[n.TEXTURE_2D_ARRAY]=F(n.TEXTURE_2D_ARRAY,n.TEXTURE_2D_ARRAY,1,1),ee[n.TEXTURE_3D]=F(n.TEXTURE_3D,n.TEXTURE_3D,1,1),r.setClear(0,0,0,1),a.setClear(1),o.setClear(0),$(n.DEPTH_TEST),a.setFunc(Os),Je(!1),ft(Wc),$(n.CULL_FACE),Pe(ii);function $(D){d[D]!==!0&&(n.enable(D),d[D]=!0)}function fe(D){d[D]!==!1&&(n.disable(D),d[D]=!1)}function Te(D,pe){return u[D]!==pe?(n.bindFramebuffer(D,pe),u[D]=pe,D===n.DRAW_FRAMEBUFFER&&(u[n.FRAMEBUFFER]=pe),D===n.FRAMEBUFFER&&(u[n.DRAW_FRAMEBUFFER]=pe),!0):!1}function le(D,pe){let Q=p,ve=!1;if(D){Q=g.get(pe),Q===void 0&&(Q=[],g.set(pe,Q));const Ee=D.textures;if(Q.length!==Ee.length||Q[0]!==n.COLOR_ATTACHMENT0){for(let se=0,Fe=Ee.length;se<Fe;se++)Q[se]=n.COLOR_ATTACHMENT0+se;Q.length=Ee.length,ve=!0}}else Q[0]!==n.BACK&&(Q[0]=n.BACK,ve=!0);ve&&n.drawBuffers(Q)}function ae(D){return _!==D?(n.useProgram(D),_=D,!0):!1}const Ne={[Bi]:n.FUNC_ADD,[$f]:n.FUNC_SUBTRACT,[Vf]:n.FUNC_REVERSE_SUBTRACT};Ne[Hf]=n.MIN,Ne[Wf]=n.MAX;const ze={[Xf]:n.ZERO,[qf]:n.ONE,[Yf]:n.SRC_COLOR,[Qo]:n.SRC_ALPHA,[ep]:n.SRC_ALPHA_SATURATE,[Qf]:n.DST_COLOR,[Zf]:n.DST_ALPHA,[Kf]:n.ONE_MINUS_SRC_COLOR,[jo]:n.ONE_MINUS_SRC_ALPHA,[jf]:n.ONE_MINUS_DST_COLOR,[Jf]:n.ONE_MINUS_DST_ALPHA,[tp]:n.CONSTANT_COLOR,[np]:n.ONE_MINUS_CONSTANT_COLOR,[ip]:n.CONSTANT_ALPHA,[sp]:n.ONE_MINUS_CONSTANT_ALPHA};function Pe(D,pe,Q,ve,Ee,se,Fe,Le,Lt,Et){if(D===ii){m===!0&&(fe(n.BLEND),m=!1);return}if(m===!1&&($(n.BLEND),m=!0),D!==Gf){if(D!==h||Et!==R){if((S!==Bi||E!==Bi)&&(n.blendEquation(n.FUNC_ADD),S=Bi,E=Bi),Et)switch(D){case As:n.blendFuncSeparate(n.ONE,n.ONE_MINUS_SRC_ALPHA,n.ONE,n.ONE_MINUS_SRC_ALPHA);break;case Xc:n.blendFunc(n.ONE,n.ONE);break;case qc:n.blendFuncSeparate(n.ZERO,n.ONE_MINUS_SRC_COLOR,n.ZERO,n.ONE);break;case Yc:n.blendFuncSeparate(n.DST_COLOR,n.ONE_MINUS_SRC_ALPHA,n.ZERO,n.ONE);break;default:st("WebGLState: Invalid blending: ",D);break}else switch(D){case As:n.blendFuncSeparate(n.SRC_ALPHA,n.ONE_MINUS_SRC_ALPHA,n.ONE,n.ONE_MINUS_SRC_ALPHA);break;case Xc:n.blendFuncSeparate(n.SRC_ALPHA,n.ONE,n.ONE,n.ONE);break;case qc:st("WebGLState: SubtractiveBlending requires material.premultipliedAlpha = true");break;case Yc:st("WebGLState: MultiplyBlending requires material.premultipliedAlpha = true");break;default:st("WebGLState: Invalid blending: ",D);break}M=null,b=null,y=null,C=null,x.set(0,0,0),T=0,h=D,R=Et}return}Ee=Ee||pe,se=se||Q,Fe=Fe||ve,(pe!==S||Ee!==E)&&(n.blendEquationSeparate(Ne[pe],Ne[Ee]),S=pe,E=Ee),(Q!==M||ve!==b||se!==y||Fe!==C)&&(n.blendFuncSeparate(ze[Q],ze[ve],ze[se],ze[Fe]),M=Q,b=ve,y=se,C=Fe),(Le.equals(x)===!1||Lt!==T)&&(n.blendColor(Le.r,Le.g,Le.b,Lt),x.copy(Le),T=Lt),h=D,R=!1}function We(D,pe){D.side===jn?fe(n.CULL_FACE):$(n.CULL_FACE);let Q=D.side===ln;pe&&(Q=!Q),Je(Q),D.blending===As&&D.transparent===!1?Pe(ii):Pe(D.blending,D.blendEquation,D.blendSrc,D.blendDst,D.blendEquationAlpha,D.blendSrcAlpha,D.blendDstAlpha,D.blendColor,D.blendAlpha,D.premultipliedAlpha),a.setFunc(D.depthFunc),a.setTest(D.depthTest),a.setMask(D.depthWrite),r.setMask(D.colorWrite);const ve=D.stencilWrite;o.setTest(ve),ve&&(o.setMask(D.stencilWriteMask),o.setFunc(D.stencilFunc,D.stencilRef,D.stencilFuncMask),o.setOp(D.stencilFail,D.stencilZFail,D.stencilZPass)),St(D.polygonOffset,D.polygonOffsetFactor,D.polygonOffsetUnits),D.alphaToCoverage===!0?$(n.SAMPLE_ALPHA_TO_COVERAGE):fe(n.SAMPLE_ALPHA_TO_COVERAGE)}function Je(D){P!==D&&(D?n.frontFace(n.CW):n.frontFace(n.CCW),P=D)}function ft(D){D!==Of?($(n.CULL_FACE),D!==L&&(D===Wc?n.cullFace(n.BACK):D===Bf?n.cullFace(n.FRONT):n.cullFace(n.FRONT_AND_BACK))):fe(n.CULL_FACE),L=D}function ot(D){D!==B&&(K&&n.lineWidth(D),B=D)}function St(D,pe,Q){D?($(n.POLYGON_OFFSET_FILL),(q!==pe||O!==Q)&&(q=pe,O=Q,a.getReversed()&&(pe=-pe),n.polygonOffset(pe,Q))):fe(n.POLYGON_OFFSET_FILL)}function xt(D){D?$(n.SCISSOR_TEST):fe(n.SCISSOR_TEST)}function wt(D){D===void 0&&(D=n.TEXTURE0+Y-1),xe!==D&&(n.activeTexture(D),xe=D)}function I(D,pe,Q){Q===void 0&&(xe===null?Q=n.TEXTURE0+Y-1:Q=xe);let ve=Se[Q];ve===void 0&&(ve={type:void 0,texture:void 0},Se[Q]=ve),(ve.type!==D||ve.texture!==pe)&&(xe!==Q&&(n.activeTexture(Q),xe=Q),n.bindTexture(D,pe||ee[D]),ve.type=D,ve.texture=pe)}function Xt(){const D=Se[xe];D!==void 0&&D.type!==void 0&&(n.bindTexture(D.type,null),D.type=void 0,D.texture=void 0)}function dt(){try{n.compressedTexImage2D(...arguments)}catch(D){st("WebGLState:",D)}}function A(){try{n.compressedTexImage3D(...arguments)}catch(D){st("WebGLState:",D)}}function v(){try{n.texSubImage2D(...arguments)}catch(D){st("WebGLState:",D)}}function k(){try{n.texSubImage3D(...arguments)}catch(D){st("WebGLState:",D)}}function V(){try{n.compressedTexSubImage2D(...arguments)}catch(D){st("WebGLState:",D)}}function Z(){try{n.compressedTexSubImage3D(...arguments)}catch(D){st("WebGLState:",D)}}function de(){try{n.texStorage2D(...arguments)}catch(D){st("WebGLState:",D)}}function me(){try{n.texStorage3D(...arguments)}catch(D){st("WebGLState:",D)}}function J(){try{n.texImage2D(...arguments)}catch(D){st("WebGLState:",D)}}function j(){try{n.texImage3D(...arguments)}catch(D){st("WebGLState:",D)}}function ge(D){return f[D]!==void 0?f[D]:n.getParameter(D)}function ke(D,pe){f[D]!==pe&&(n.pixelStorei(D,pe),f[D]=pe)}function be(D){ie.equals(D)===!1&&(n.scissor(D.x,D.y,D.z,D.w),ie.copy(D))}function _e(D){te.equals(D)===!1&&(n.viewport(D.x,D.y,D.z,D.w),te.copy(D))}function Ge(D,pe){let Q=c.get(pe);Q===void 0&&(Q=new WeakMap,c.set(pe,Q));let ve=Q.get(D);ve===void 0&&(ve=n.getUniformBlockIndex(pe,D.name),Q.set(D,ve))}function He(D,pe){const ve=c.get(pe).get(D);l.get(pe)!==ve&&(n.uniformBlockBinding(pe,ve,D.__bindingPointIndex),l.set(pe,ve))}function Ke(){n.disable(n.BLEND),n.disable(n.CULL_FACE),n.disable(n.DEPTH_TEST),n.disable(n.POLYGON_OFFSET_FILL),n.disable(n.SCISSOR_TEST),n.disable(n.STENCIL_TEST),n.disable(n.SAMPLE_ALPHA_TO_COVERAGE),n.blendEquation(n.FUNC_ADD),n.blendFunc(n.ONE,n.ZERO),n.blendFuncSeparate(n.ONE,n.ZERO,n.ONE,n.ZERO),n.blendColor(0,0,0,0),n.colorMask(!0,!0,!0,!0),n.clearColor(0,0,0,0),n.depthMask(!0),n.depthFunc(n.LESS),a.setReversed(!1),n.clearDepth(1),n.stencilMask(4294967295),n.stencilFunc(n.ALWAYS,0,4294967295),n.stencilOp(n.KEEP,n.KEEP,n.KEEP),n.clearStencil(0),n.cullFace(n.BACK),n.frontFace(n.CCW),n.polygonOffset(0,0),n.activeTexture(n.TEXTURE0),n.bindFramebuffer(n.FRAMEBUFFER,null),n.bindFramebuffer(n.DRAW_FRAMEBUFFER,null),n.bindFramebuffer(n.READ_FRAMEBUFFER,null),n.useProgram(null),n.lineWidth(1),n.scissor(0,0,n.canvas.width,n.canvas.height),n.viewport(0,0,n.canvas.width,n.canvas.height),n.pixelStorei(n.PACK_ALIGNMENT,4),n.pixelStorei(n.UNPACK_ALIGNMENT,4),n.pixelStorei(n.UNPACK_FLIP_Y_WEBGL,!1),n.pixelStorei(n.UNPACK_PREMULTIPLY_ALPHA_WEBGL,!1),n.pixelStorei(n.UNPACK_COLORSPACE_CONVERSION_WEBGL,n.BROWSER_DEFAULT_WEBGL),n.pixelStorei(n.PACK_ROW_LENGTH,0),n.pixelStorei(n.PACK_SKIP_PIXELS,0),n.pixelStorei(n.PACK_SKIP_ROWS,0),n.pixelStorei(n.UNPACK_ROW_LENGTH,0),n.pixelStorei(n.UNPACK_IMAGE_HEIGHT,0),n.pixelStorei(n.UNPACK_SKIP_PIXELS,0),n.pixelStorei(n.UNPACK_SKIP_ROWS,0),n.pixelStorei(n.UNPACK_SKIP_IMAGES,0),d={},f={},xe=null,Se={},u={},g=new WeakMap,p=[],_=null,m=!1,h=null,S=null,M=null,b=null,E=null,y=null,C=null,x=new it(0,0,0),T=0,R=!1,P=null,L=null,B=null,q=null,O=null,ie.set(0,0,n.canvas.width,n.canvas.height),te.set(0,0,n.canvas.width,n.canvas.height),r.reset(),a.reset(),o.reset()}return{buffers:{color:r,depth:a,stencil:o},enable:$,disable:fe,bindFramebuffer:Te,drawBuffers:le,useProgram:ae,setBlending:Pe,setMaterial:We,setFlipSided:Je,setCullFace:ft,setLineWidth:ot,setPolygonOffset:St,setScissorTest:xt,activeTexture:wt,bindTexture:I,unbindTexture:Xt,compressedTexImage2D:dt,compressedTexImage3D:A,texImage2D:J,texImage3D:j,pixelStorei:ke,getParameter:ge,updateUBOMapping:Ge,uniformBlockBinding:He,texStorage2D:de,texStorage3D:me,texSubImage2D:v,texSubImage3D:k,compressedTexSubImage2D:V,compressedTexSubImage3D:Z,scissor:be,viewport:_e,reset:Ke}}function ax(n,e,t,i,s,r,a){const o=e.has("WEBGL_multisampled_render_to_texture")?e.get("WEBGL_multisampled_render_to_texture"):null,l=typeof navigator>"u"?!1:/OculusBrowser/g.test(navigator.userAgent),c=new Ye,d=new WeakMap,f=new Set;let u;const g=new WeakMap;let p=!1;try{p=typeof OffscreenCanvas<"u"&&new OffscreenCanvas(1,1).getContext("2d")!==null}catch{}function _(A,v){return p?new OffscreenCanvas(A,v):Da("canvas")}function m(A,v,k){let V=1;const Z=dt(A);if((Z.width>k||Z.height>k)&&(V=k/Math.max(Z.width,Z.height)),V<1)if(typeof HTMLImageElement<"u"&&A instanceof HTMLImageElement||typeof HTMLCanvasElement<"u"&&A instanceof HTMLCanvasElement||typeof ImageBitmap<"u"&&A instanceof ImageBitmap||typeof VideoFrame<"u"&&A instanceof VideoFrame){const de=Math.floor(V*Z.width),me=Math.floor(V*Z.height);u===void 0&&(u=_(de,me));const J=v?_(de,me):u;return J.width=de,J.height=me,J.getContext("2d").drawImage(A,0,0,de,me),Ve("WebGLRenderer: Texture has been resized from ("+Z.width+"x"+Z.height+") to ("+de+"x"+me+")."),J}else return"data"in A&&Ve("WebGLRenderer: Image in DataTexture is too big ("+Z.width+"x"+Z.height+")."),A;return A}function h(A){return A.generateMipmaps}function S(A){n.generateMipmap(A)}function M(A){return A.isWebGLCubeRenderTarget?n.TEXTURE_CUBE_MAP:A.isWebGL3DRenderTarget?n.TEXTURE_3D:A.isWebGLArrayRenderTarget||A.isCompressedArrayTexture?n.TEXTURE_2D_ARRAY:n.TEXTURE_2D}function b(A,v,k,V,Z,de=!1){if(A!==null){if(n[A]!==void 0)return n[A];Ve("WebGLRenderer: Attempt to use non-existing WebGL internal format '"+A+"'")}let me;V&&(me=e.get("EXT_texture_norm16"),me||Ve("WebGLRenderer: Unable to use normalized textures without EXT_texture_norm16 extension"));let J=v;if(v===n.RED&&(k===n.FLOAT&&(J=n.R32F),k===n.HALF_FLOAT&&(J=n.R16F),k===n.UNSIGNED_BYTE&&(J=n.R8),k===n.UNSIGNED_SHORT&&me&&(J=me.R16_EXT),k===n.SHORT&&me&&(J=me.R16_SNORM_EXT)),v===n.RED_INTEGER&&(k===n.UNSIGNED_BYTE&&(J=n.R8UI),k===n.UNSIGNED_SHORT&&(J=n.R16UI),k===n.UNSIGNED_INT&&(J=n.R32UI),k===n.BYTE&&(J=n.R8I),k===n.SHORT&&(J=n.R16I),k===n.INT&&(J=n.R32I)),v===n.RG&&(k===n.FLOAT&&(J=n.RG32F),k===n.HALF_FLOAT&&(J=n.RG16F),k===n.UNSIGNED_BYTE&&(J=n.RG8),k===n.UNSIGNED_SHORT&&me&&(J=me.RG16_EXT),k===n.SHORT&&me&&(J=me.RG16_SNORM_EXT)),v===n.RG_INTEGER&&(k===n.UNSIGNED_BYTE&&(J=n.RG8UI),k===n.UNSIGNED_SHORT&&(J=n.RG16UI),k===n.UNSIGNED_INT&&(J=n.RG32UI),k===n.BYTE&&(J=n.RG8I),k===n.SHORT&&(J=n.RG16I),k===n.INT&&(J=n.RG32I)),v===n.RGB_INTEGER&&(k===n.UNSIGNED_BYTE&&(J=n.RGB8UI),k===n.UNSIGNED_SHORT&&(J=n.RGB16UI),k===n.UNSIGNED_INT&&(J=n.RGB32UI),k===n.BYTE&&(J=n.RGB8I),k===n.SHORT&&(J=n.RGB16I),k===n.INT&&(J=n.RGB32I)),v===n.RGBA_INTEGER&&(k===n.UNSIGNED_BYTE&&(J=n.RGBA8UI),k===n.UNSIGNED_SHORT&&(J=n.RGBA16UI),k===n.UNSIGNED_INT&&(J=n.RGBA32UI),k===n.BYTE&&(J=n.RGBA8I),k===n.SHORT&&(J=n.RGBA16I),k===n.INT&&(J=n.RGBA32I)),v===n.RGB&&(k===n.UNSIGNED_SHORT&&me&&(J=me.RGB16_EXT),k===n.SHORT&&me&&(J=me.RGB16_SNORM_EXT),k===n.UNSIGNED_INT_5_9_9_9_REV&&(J=n.RGB9_E5),k===n.UNSIGNED_INT_10F_11F_11F_REV&&(J=n.R11F_G11F_B10F)),v===n.RGBA){const j=de?La:rt.getTransfer(Z);k===n.FLOAT&&(J=n.RGBA32F),k===n.HALF_FLOAT&&(J=n.RGBA16F),k===n.UNSIGNED_BYTE&&(J=j===mt?n.SRGB8_ALPHA8:n.RGBA8),k===n.UNSIGNED_SHORT&&me&&(J=me.RGBA16_EXT),k===n.SHORT&&me&&(J=me.RGBA16_SNORM_EXT),k===n.UNSIGNED_SHORT_4_4_4_4&&(J=n.RGBA4),k===n.UNSIGNED_SHORT_5_5_5_1&&(J=n.RGB5_A1)}return(J===n.R16F||J===n.R32F||J===n.RG16F||J===n.RG32F||J===n.RGBA16F||J===n.RGBA32F)&&e.get("EXT_color_buffer_float"),J}function E(A,v){let k;return A?v===null||v===Xn||v===ur?k=n.DEPTH24_STENCIL8:v===Ln?k=n.DEPTH32F_STENCIL8:v===dr&&(k=n.DEPTH24_STENCIL8,Ve("DepthTexture: 16 bit depth attachment is not supported with stencil. Using 24-bit attachment.")):v===null||v===Xn||v===ur?k=n.DEPTH_COMPONENT24:v===Ln?k=n.DEPTH_COMPONENT32F:v===dr&&(k=n.DEPTH_COMPONENT16),k}function y(A,v){return h(A)===!0||A.isFramebufferTexture&&A.minFilter!==Wt&&A.minFilter!==Zt?Math.log2(Math.max(v.width,v.height))+1:A.mipmaps!==void 0&&A.mipmaps.length>0?A.mipmaps.length:A.isCompressedTexture&&Array.isArray(A.image)?v.mipmaps.length:1}function C(A){const v=A.target;v.removeEventListener("dispose",C),T(v),v.isVideoTexture&&d.delete(v),v.isHTMLTexture&&f.delete(v)}function x(A){const v=A.target;v.removeEventListener("dispose",x),P(v)}function T(A){const v=i.get(A);if(v.__webglInit===void 0)return;const k=A.source,V=g.get(k);if(V){const Z=V[v.__cacheKey];Z.usedTimes--,Z.usedTimes===0&&R(A),Object.keys(V).length===0&&g.delete(k)}i.remove(A)}function R(A){const v=i.get(A);n.deleteTexture(v.__webglTexture);const k=A.source,V=g.get(k);delete V[v.__cacheKey],a.memory.textures--}function P(A){const v=i.get(A);if(A.depthTexture&&(A.depthTexture.dispose(),i.remove(A.depthTexture)),A.isWebGLCubeRenderTarget)for(let V=0;V<6;V++){if(Array.isArray(v.__webglFramebuffer[V]))for(let Z=0;Z<v.__webglFramebuffer[V].length;Z++)n.deleteFramebuffer(v.__webglFramebuffer[V][Z]);else n.deleteFramebuffer(v.__webglFramebuffer[V]);v.__webglDepthbuffer&&n.deleteRenderbuffer(v.__webglDepthbuffer[V])}else{if(Array.isArray(v.__webglFramebuffer))for(let V=0;V<v.__webglFramebuffer.length;V++)n.deleteFramebuffer(v.__webglFramebuffer[V]);else n.deleteFramebuffer(v.__webglFramebuffer);if(v.__webglDepthbuffer&&n.deleteRenderbuffer(v.__webglDepthbuffer),v.__webglMultisampledFramebuffer&&n.deleteFramebuffer(v.__webglMultisampledFramebuffer),v.__webglColorRenderbuffer)for(let V=0;V<v.__webglColorRenderbuffer.length;V++)v.__webglColorRenderbuffer[V]&&n.deleteRenderbuffer(v.__webglColorRenderbuffer[V]);v.__webglDepthRenderbuffer&&n.deleteRenderbuffer(v.__webglDepthRenderbuffer)}const k=A.textures;for(let V=0,Z=k.length;V<Z;V++){const de=i.get(k[V]);de.__webglTexture&&(n.deleteTexture(de.__webglTexture),a.memory.textures--),i.remove(k[V])}i.remove(A)}let L=0;function B(){L=0}function q(){return L}function O(A){L=A}function Y(){const A=L;return A>=s.maxTextures&&Ve("WebGLTextures: Trying to use "+A+" texture units while this GPU supports only "+s.maxTextures),L+=1,A}function K(A){const v=[];return v.push(A.wrapS),v.push(A.wrapT),v.push(A.wrapR||0),v.push(A.magFilter),v.push(A.minFilter),v.push(A.anisotropy),v.push(A.internalFormat),v.push(A.format),v.push(A.type),v.push(A.generateMipmaps),v.push(A.premultiplyAlpha),v.push(A.flipY),v.push(A.unpackAlignment),v.push(A.colorSpace),v.join()}function ne(A,v){const k=i.get(A);if(A.isVideoTexture&&I(A),A.isRenderTargetTexture===!1&&A.isExternalTexture!==!0&&A.version>0&&k.__version!==A.version){const V=A.image;if(V===null)Ve("WebGLRenderer: Texture marked for update but no image data found.");else if(V.complete===!1)Ve("WebGLRenderer: Texture marked for update but image is incomplete");else{fe(k,A,v);return}}else A.isExternalTexture&&(k.__webglTexture=A.sourceTexture?A.sourceTexture:null);t.bindTexture(n.TEXTURE_2D,k.__webglTexture,n.TEXTURE0+v)}function re(A,v){const k=i.get(A);if(A.isRenderTargetTexture===!1&&A.version>0&&k.__version!==A.version){fe(k,A,v);return}else A.isExternalTexture&&(k.__webglTexture=A.sourceTexture?A.sourceTexture:null);t.bindTexture(n.TEXTURE_2D_ARRAY,k.__webglTexture,n.TEXTURE0+v)}function xe(A,v){const k=i.get(A);if(A.isRenderTargetTexture===!1&&A.version>0&&k.__version!==A.version){fe(k,A,v);return}t.bindTexture(n.TEXTURE_3D,k.__webglTexture,n.TEXTURE0+v)}function Se(A,v){const k=i.get(A);if(A.isCubeDepthTexture!==!0&&A.version>0&&k.__version!==A.version){Te(k,A,v);return}t.bindTexture(n.TEXTURE_CUBE_MAP,k.__webglTexture,n.TEXTURE0+v)}const Ce={[ol]:n.REPEAT,[ei]:n.CLAMP_TO_EDGE,[ll]:n.MIRRORED_REPEAT},H={[Wt]:n.NEAREST,[op]:n.NEAREST_MIPMAP_NEAREST,[Mr]:n.NEAREST_MIPMAP_LINEAR,[Zt]:n.LINEAR,[oo]:n.LINEAR_MIPMAP_NEAREST,[Hi]:n.LINEAR_MIPMAP_LINEAR},ie={[dp]:n.NEVER,[mp]:n.ALWAYS,[up]:n.LESS,[uc]:n.LEQUAL,[hp]:n.EQUAL,[hc]:n.GEQUAL,[fp]:n.GREATER,[pp]:n.NOTEQUAL};function te(A,v){if(v.type===Ln&&e.has("OES_texture_float_linear")===!1&&(v.magFilter===Zt||v.magFilter===oo||v.magFilter===Mr||v.magFilter===Hi||v.minFilter===Zt||v.minFilter===oo||v.minFilter===Mr||v.minFilter===Hi)&&Ve("WebGLRenderer: Unable to use linear filtering with floating point textures. OES_texture_float_linear not supported on this device."),n.texParameteri(A,n.TEXTURE_WRAP_S,Ce[v.wrapS]),n.texParameteri(A,n.TEXTURE_WRAP_T,Ce[v.wrapT]),(A===n.TEXTURE_3D||A===n.TEXTURE_2D_ARRAY)&&n.texParameteri(A,n.TEXTURE_WRAP_R,Ce[v.wrapR]),n.texParameteri(A,n.TEXTURE_MAG_FILTER,H[v.magFilter]),n.texParameteri(A,n.TEXTURE_MIN_FILTER,H[v.minFilter]),v.compareFunction&&(n.texParameteri(A,n.TEXTURE_COMPARE_MODE,n.COMPARE_REF_TO_TEXTURE),n.texParameteri(A,n.TEXTURE_COMPARE_FUNC,ie[v.compareFunction])),e.has("EXT_texture_filter_anisotropic")===!0){if(v.magFilter===Wt||v.minFilter!==Mr&&v.minFilter!==Hi||v.type===Ln&&e.has("OES_texture_float_linear")===!1)return;if(v.anisotropy>1||i.get(v).__currentAnisotropy){const k=e.get("EXT_texture_filter_anisotropic");n.texParameterf(A,k.TEXTURE_MAX_ANISOTROPY_EXT,Math.min(v.anisotropy,s.getMaxAnisotropy())),i.get(v).__currentAnisotropy=v.anisotropy}}}function F(A,v){let k=!1;A.__webglInit===void 0&&(A.__webglInit=!0,v.addEventListener("dispose",C));const V=v.source;let Z=g.get(V);Z===void 0&&(Z={},g.set(V,Z));const de=K(v);if(de!==A.__cacheKey){Z[de]===void 0&&(Z[de]={texture:n.createTexture(),usedTimes:0},a.memory.textures++,k=!0),Z[de].usedTimes++;const me=Z[A.__cacheKey];me!==void 0&&(Z[A.__cacheKey].usedTimes--,me.usedTimes===0&&R(v)),A.__cacheKey=de,A.__webglTexture=Z[de].texture}return k}function ee(A,v,k){return Math.floor(Math.floor(A/k)/v)}function $(A,v,k,V){const de=A.updateRanges;if(de.length===0)t.texSubImage2D(n.TEXTURE_2D,0,0,0,v.width,v.height,k,V,v.data);else{de.sort((ke,be)=>ke.start-be.start);let me=0;for(let ke=1;ke<de.length;ke++){const be=de[me],_e=de[ke],Ge=be.start+be.count,He=ee(_e.start,v.width,4),Ke=ee(be.start,v.width,4);_e.start<=Ge+1&&He===Ke&&ee(_e.start+_e.count-1,v.width,4)===He?be.count=Math.max(be.count,_e.start+_e.count-be.start):(++me,de[me]=_e)}de.length=me+1;const J=t.getParameter(n.UNPACK_ROW_LENGTH),j=t.getParameter(n.UNPACK_SKIP_PIXELS),ge=t.getParameter(n.UNPACK_SKIP_ROWS);t.pixelStorei(n.UNPACK_ROW_LENGTH,v.width);for(let ke=0,be=de.length;ke<be;ke++){const _e=de[ke],Ge=Math.floor(_e.start/4),He=Math.ceil(_e.count/4),Ke=Ge%v.width,D=Math.floor(Ge/v.width),pe=He,Q=1;t.pixelStorei(n.UNPACK_SKIP_PIXELS,Ke),t.pixelStorei(n.UNPACK_SKIP_ROWS,D),t.texSubImage2D(n.TEXTURE_2D,0,Ke,D,pe,Q,k,V,v.data)}A.clearUpdateRanges(),t.pixelStorei(n.UNPACK_ROW_LENGTH,J),t.pixelStorei(n.UNPACK_SKIP_PIXELS,j),t.pixelStorei(n.UNPACK_SKIP_ROWS,ge)}}function fe(A,v,k){let V=n.TEXTURE_2D;(v.isDataArrayTexture||v.isCompressedArrayTexture)&&(V=n.TEXTURE_2D_ARRAY),v.isData3DTexture&&(V=n.TEXTURE_3D);const Z=F(A,v),de=v.source;t.bindTexture(V,A.__webglTexture,n.TEXTURE0+k);const me=i.get(de);if(de.version!==me.__version||Z===!0){if(t.activeTexture(n.TEXTURE0+k),(typeof ImageBitmap<"u"&&v.image instanceof ImageBitmap)===!1){const Q=rt.getPrimaries(rt.workingColorSpace),ve=v.colorSpace===Mi?null:rt.getPrimaries(v.colorSpace),Ee=v.colorSpace===Mi||Q===ve?n.NONE:n.BROWSER_DEFAULT_WEBGL;t.pixelStorei(n.UNPACK_FLIP_Y_WEBGL,v.flipY),t.pixelStorei(n.UNPACK_PREMULTIPLY_ALPHA_WEBGL,v.premultiplyAlpha),t.pixelStorei(n.UNPACK_COLORSPACE_CONVERSION_WEBGL,Ee)}t.pixelStorei(n.UNPACK_ALIGNMENT,v.unpackAlignment);let j=m(v.image,!1,s.maxTextureSize);j=Xt(v,j);const ge=r.convert(v.format,v.colorSpace),ke=r.convert(v.type);let be=b(v.internalFormat,ge,ke,v.normalized,v.colorSpace,v.isVideoTexture);te(V,v);let _e;const Ge=v.mipmaps,He=v.isVideoTexture!==!0,Ke=me.__version===void 0||Z===!0,D=de.dataReady,pe=y(v,j);if(v.isDepthTexture)be=E(v.format===Wi,v.type),Ke&&(He?t.texStorage2D(n.TEXTURE_2D,1,be,j.width,j.height):t.texImage2D(n.TEXTURE_2D,0,be,j.width,j.height,0,ge,ke,null));else if(v.isDataTexture)if(Ge.length>0){He&&Ke&&t.texStorage2D(n.TEXTURE_2D,pe,be,Ge[0].width,Ge[0].height);for(let Q=0,ve=Ge.length;Q<ve;Q++)_e=Ge[Q],He?D&&t.texSubImage2D(n.TEXTURE_2D,Q,0,0,_e.width,_e.height,ge,ke,_e.data):t.texImage2D(n.TEXTURE_2D,Q,be,_e.width,_e.height,0,ge,ke,_e.data);v.generateMipmaps=!1}else He?(Ke&&t.texStorage2D(n.TEXTURE_2D,pe,be,j.width,j.height),D&&$(v,j,ge,ke)):t.texImage2D(n.TEXTURE_2D,0,be,j.width,j.height,0,ge,ke,j.data);else if(v.isCompressedTexture)if(v.isCompressedArrayTexture){He&&Ke&&t.texStorage3D(n.TEXTURE_2D_ARRAY,pe,be,Ge[0].width,Ge[0].height,j.depth);for(let Q=0,ve=Ge.length;Q<ve;Q++)if(_e=Ge[Q],v.format!==Dn)if(ge!==null)if(He){if(D)if(v.layerUpdates.size>0){const Ee=Dd(_e.width,_e.height,v.format,v.type);for(const se of v.layerUpdates){const Fe=_e.data.subarray(se*Ee/_e.data.BYTES_PER_ELEMENT,(se+1)*Ee/_e.data.BYTES_PER_ELEMENT);t.compressedTexSubImage3D(n.TEXTURE_2D_ARRAY,Q,0,0,se,_e.width,_e.height,1,ge,Fe)}v.clearLayerUpdates()}else t.compressedTexSubImage3D(n.TEXTURE_2D_ARRAY,Q,0,0,0,_e.width,_e.height,j.depth,ge,_e.data)}else t.compressedTexImage3D(n.TEXTURE_2D_ARRAY,Q,be,_e.width,_e.height,j.depth,0,_e.data,0,0);else Ve("WebGLRenderer: Attempt to load unsupported compressed texture format in .uploadTexture()");else He?D&&t.texSubImage3D(n.TEXTURE_2D_ARRAY,Q,0,0,0,_e.width,_e.height,j.depth,ge,ke,_e.data):t.texImage3D(n.TEXTURE_2D_ARRAY,Q,be,_e.width,_e.height,j.depth,0,ge,ke,_e.data)}else{He&&Ke&&t.texStorage2D(n.TEXTURE_2D,pe,be,Ge[0].width,Ge[0].height);for(let Q=0,ve=Ge.length;Q<ve;Q++)_e=Ge[Q],v.format!==Dn?ge!==null?He?D&&t.compressedTexSubImage2D(n.TEXTURE_2D,Q,0,0,_e.width,_e.height,ge,_e.data):t.compressedTexImage2D(n.TEXTURE_2D,Q,be,_e.width,_e.height,0,_e.data):Ve("WebGLRenderer: Attempt to load unsupported compressed texture format in .uploadTexture()"):He?D&&t.texSubImage2D(n.TEXTURE_2D,Q,0,0,_e.width,_e.height,ge,ke,_e.data):t.texImage2D(n.TEXTURE_2D,Q,be,_e.width,_e.height,0,ge,ke,_e.data)}else if(v.isDataArrayTexture)if(He){if(Ke&&t.texStorage3D(n.TEXTURE_2D_ARRAY,pe,be,j.width,j.height,j.depth),D)if(v.layerUpdates.size>0){const Q=Dd(j.width,j.height,v.format,v.type);for(const ve of v.layerUpdates){const Ee=j.data.subarray(ve*Q/j.data.BYTES_PER_ELEMENT,(ve+1)*Q/j.data.BYTES_PER_ELEMENT);t.texSubImage3D(n.TEXTURE_2D_ARRAY,0,0,0,ve,j.width,j.height,1,ge,ke,Ee)}v.clearLayerUpdates()}else t.texSubImage3D(n.TEXTURE_2D_ARRAY,0,0,0,0,j.width,j.height,j.depth,ge,ke,j.data)}else t.texImage3D(n.TEXTURE_2D_ARRAY,0,be,j.width,j.height,j.depth,0,ge,ke,j.data);else if(v.isData3DTexture)He?(Ke&&t.texStorage3D(n.TEXTURE_3D,pe,be,j.width,j.height,j.depth),D&&t.texSubImage3D(n.TEXTURE_3D,0,0,0,0,j.width,j.height,j.depth,ge,ke,j.data)):t.texImage3D(n.TEXTURE_3D,0,be,j.width,j.height,j.depth,0,ge,ke,j.data);else if(v.isFramebufferTexture){if(Ke)if(He)t.texStorage2D(n.TEXTURE_2D,pe,be,j.width,j.height);else{let Q=j.width,ve=j.height;for(let Ee=0;Ee<pe;Ee++)t.texImage2D(n.TEXTURE_2D,Ee,be,Q,ve,0,ge,ke,null),Q>>=1,ve>>=1}}else if(v.isHTMLTexture){if("texElementImage2D"in n){const Q=n.canvas;if(Q.hasAttribute("layoutsubtree")||Q.setAttribute("layoutsubtree","true"),j.parentNode!==Q){Q.appendChild(j),f.add(v),Q.onpaint=ve=>{const Ee=ve.changedElements;for(const se of f)Ee.includes(se.image)&&(se.needsUpdate=!0)},Q.requestPaint();return}if(n.texElementImage2D.length===3)n.texElementImage2D(n.TEXTURE_2D,n.RGBA8,j);else{const Ee=n.RGBA,se=n.RGBA,Fe=n.UNSIGNED_BYTE;n.texElementImage2D(n.TEXTURE_2D,0,Ee,se,Fe,j)}n.texParameteri(n.TEXTURE_2D,n.TEXTURE_MIN_FILTER,n.LINEAR),n.texParameteri(n.TEXTURE_2D,n.TEXTURE_WRAP_S,n.CLAMP_TO_EDGE),n.texParameteri(n.TEXTURE_2D,n.TEXTURE_WRAP_T,n.CLAMP_TO_EDGE)}}else if(Ge.length>0){if(He&&Ke){const Q=dt(Ge[0]);t.texStorage2D(n.TEXTURE_2D,pe,be,Q.width,Q.height)}for(let Q=0,ve=Ge.length;Q<ve;Q++)_e=Ge[Q],He?D&&t.texSubImage2D(n.TEXTURE_2D,Q,0,0,ge,ke,_e):t.texImage2D(n.TEXTURE_2D,Q,be,ge,ke,_e);v.generateMipmaps=!1}else if(He){if(Ke){const Q=dt(j);t.texStorage2D(n.TEXTURE_2D,pe,be,Q.width,Q.height)}D&&t.texSubImage2D(n.TEXTURE_2D,0,0,0,ge,ke,j)}else t.texImage2D(n.TEXTURE_2D,0,be,ge,ke,j);h(v)&&S(V),me.__version=de.version,v.onUpdate&&v.onUpdate(v)}A.__version=v.version}function Te(A,v,k){if(v.image.length!==6)return;const V=F(A,v),Z=v.source;t.bindTexture(n.TEXTURE_CUBE_MAP,A.__webglTexture,n.TEXTURE0+k);const de=i.get(Z);if(Z.version!==de.__version||V===!0){t.activeTexture(n.TEXTURE0+k);const me=rt.getPrimaries(rt.workingColorSpace),J=v.colorSpace===Mi?null:rt.getPrimaries(v.colorSpace),j=v.colorSpace===Mi||me===J?n.NONE:n.BROWSER_DEFAULT_WEBGL;t.pixelStorei(n.UNPACK_FLIP_Y_WEBGL,v.flipY),t.pixelStorei(n.UNPACK_PREMULTIPLY_ALPHA_WEBGL,v.premultiplyAlpha),t.pixelStorei(n.UNPACK_ALIGNMENT,v.unpackAlignment),t.pixelStorei(n.UNPACK_COLORSPACE_CONVERSION_WEBGL,j);const ge=v.isCompressedTexture||v.image[0].isCompressedTexture,ke=v.image[0]&&v.image[0].isDataTexture,be=[];for(let se=0;se<6;se++)!ge&&!ke?be[se]=m(v.image[se],!0,s.maxCubemapSize):be[se]=ke?v.image[se].image:v.image[se],be[se]=Xt(v,be[se]);const _e=be[0],Ge=r.convert(v.format,v.colorSpace),He=r.convert(v.type),Ke=b(v.internalFormat,Ge,He,v.normalized,v.colorSpace),D=v.isVideoTexture!==!0,pe=de.__version===void 0||V===!0,Q=Z.dataReady;let ve=y(v,_e);te(n.TEXTURE_CUBE_MAP,v);let Ee;if(ge){D&&pe&&t.texStorage2D(n.TEXTURE_CUBE_MAP,ve,Ke,_e.width,_e.height);for(let se=0;se<6;se++){Ee=be[se].mipmaps;for(let Fe=0;Fe<Ee.length;Fe++){const Le=Ee[Fe];v.format!==Dn?Ge!==null?D?Q&&t.compressedTexSubImage2D(n.TEXTURE_CUBE_MAP_POSITIVE_X+se,Fe,0,0,Le.width,Le.height,Ge,Le.data):t.compressedTexImage2D(n.TEXTURE_CUBE_MAP_POSITIVE_X+se,Fe,Ke,Le.width,Le.height,0,Le.data):Ve("WebGLRenderer: Attempt to load unsupported compressed texture format in .setTextureCube()"):D?Q&&t.texSubImage2D(n.TEXTURE_CUBE_MAP_POSITIVE_X+se,Fe,0,0,Le.width,Le.height,Ge,He,Le.data):t.texImage2D(n.TEXTURE_CUBE_MAP_POSITIVE_X+se,Fe,Ke,Le.width,Le.height,0,Ge,He,Le.data)}}}else{if(Ee=v.mipmaps,D&&pe){Ee.length>0&&ve++;const se=dt(be[0]);t.texStorage2D(n.TEXTURE_CUBE_MAP,ve,Ke,se.width,se.height)}for(let se=0;se<6;se++)if(ke){D?Q&&t.texSubImage2D(n.TEXTURE_CUBE_MAP_POSITIVE_X+se,0,0,0,be[se].width,be[se].height,Ge,He,be[se].data):t.texImage2D(n.TEXTURE_CUBE_MAP_POSITIVE_X+se,0,Ke,be[se].width,be[se].height,0,Ge,He,be[se].data);for(let Fe=0;Fe<Ee.length;Fe++){const Lt=Ee[Fe].image[se].image;D?Q&&t.texSubImage2D(n.TEXTURE_CUBE_MAP_POSITIVE_X+se,Fe+1,0,0,Lt.width,Lt.height,Ge,He,Lt.data):t.texImage2D(n.TEXTURE_CUBE_MAP_POSITIVE_X+se,Fe+1,Ke,Lt.width,Lt.height,0,Ge,He,Lt.data)}}else{D?Q&&t.texSubImage2D(n.TEXTURE_CUBE_MAP_POSITIVE_X+se,0,0,0,Ge,He,be[se]):t.texImage2D(n.TEXTURE_CUBE_MAP_POSITIVE_X+se,0,Ke,Ge,He,be[se]);for(let Fe=0;Fe<Ee.length;Fe++){const Le=Ee[Fe];D?Q&&t.texSubImage2D(n.TEXTURE_CUBE_MAP_POSITIVE_X+se,Fe+1,0,0,Ge,He,Le.image[se]):t.texImage2D(n.TEXTURE_CUBE_MAP_POSITIVE_X+se,Fe+1,Ke,Ge,He,Le.image[se])}}}h(v)&&S(n.TEXTURE_CUBE_MAP),de.__version=Z.version,v.onUpdate&&v.onUpdate(v)}A.__version=v.version}function le(A,v,k,V,Z,de){const me=r.convert(k.format,k.colorSpace),J=r.convert(k.type),j=b(k.internalFormat,me,J,k.normalized,k.colorSpace),ge=i.get(v),ke=i.get(k);if(ke.__renderTarget=v,!ge.__hasExternalTextures){const be=Math.max(1,v.width>>de),_e=Math.max(1,v.height>>de);Z===n.TEXTURE_3D||Z===n.TEXTURE_2D_ARRAY?t.texImage3D(Z,de,j,be,_e,v.depth,0,me,J,null):t.texImage2D(Z,de,j,be,_e,0,me,J,null)}t.bindFramebuffer(n.FRAMEBUFFER,A),wt(v)?o.framebufferTexture2DMultisampleEXT(n.FRAMEBUFFER,V,Z,ke.__webglTexture,0,xt(v)):(Z===n.TEXTURE_2D||Z>=n.TEXTURE_CUBE_MAP_POSITIVE_X&&Z<=n.TEXTURE_CUBE_MAP_NEGATIVE_Z)&&n.framebufferTexture2D(n.FRAMEBUFFER,V,Z,ke.__webglTexture,de),t.bindFramebuffer(n.FRAMEBUFFER,null)}function ae(A,v,k){if(n.bindRenderbuffer(n.RENDERBUFFER,A),v.depthBuffer){const V=v.depthTexture,Z=V&&V.isDepthTexture?V.type:null,de=E(v.stencilBuffer,Z),me=v.stencilBuffer?n.DEPTH_STENCIL_ATTACHMENT:n.DEPTH_ATTACHMENT;wt(v)?o.renderbufferStorageMultisampleEXT(n.RENDERBUFFER,xt(v),de,v.width,v.height):k?n.renderbufferStorageMultisample(n.RENDERBUFFER,xt(v),de,v.width,v.height):n.renderbufferStorage(n.RENDERBUFFER,de,v.width,v.height),n.framebufferRenderbuffer(n.FRAMEBUFFER,me,n.RENDERBUFFER,A)}else{const V=v.textures;for(let Z=0;Z<V.length;Z++){const de=V[Z],me=r.convert(de.format,de.colorSpace),J=r.convert(de.type),j=b(de.internalFormat,me,J,de.normalized,de.colorSpace);wt(v)?o.renderbufferStorageMultisampleEXT(n.RENDERBUFFER,xt(v),j,v.width,v.height):k?n.renderbufferStorageMultisample(n.RENDERBUFFER,xt(v),j,v.width,v.height):n.renderbufferStorage(n.RENDERBUFFER,j,v.width,v.height)}}n.bindRenderbuffer(n.RENDERBUFFER,null)}function Ne(A,v,k){const V=v.isWebGLCubeRenderTarget===!0;if(t.bindFramebuffer(n.FRAMEBUFFER,A),!(v.depthTexture&&v.depthTexture.isDepthTexture))throw new Error("THREE.WebGLTextures: renderTarget.depthTexture must be an instance of THREE.DepthTexture.");const Z=i.get(v.depthTexture);if(Z.__renderTarget=v,(!Z.__webglTexture||v.depthTexture.image.width!==v.width||v.depthTexture.image.height!==v.height)&&(v.depthTexture.image.width=v.width,v.depthTexture.image.height=v.height,v.depthTexture.needsUpdate=!0),V){if(Z.__webglInit===void 0&&(Z.__webglInit=!0,v.depthTexture.addEventListener("dispose",C)),Z.__webglTexture===void 0){Z.__webglTexture=n.createTexture(),t.bindTexture(n.TEXTURE_CUBE_MAP,Z.__webglTexture),te(n.TEXTURE_CUBE_MAP,v.depthTexture);const ge=r.convert(v.depthTexture.format),ke=r.convert(v.depthTexture.type);let be;v.depthTexture.format===oi?be=n.DEPTH_COMPONENT24:v.depthTexture.format===Wi&&(be=n.DEPTH24_STENCIL8);for(let _e=0;_e<6;_e++)n.texImage2D(n.TEXTURE_CUBE_MAP_POSITIVE_X+_e,0,be,v.width,v.height,0,ge,ke,null)}}else ne(v.depthTexture,0);const de=Z.__webglTexture,me=xt(v),J=V?n.TEXTURE_CUBE_MAP_POSITIVE_X+k:n.TEXTURE_2D,j=v.depthTexture.format===Wi?n.DEPTH_STENCIL_ATTACHMENT:n.DEPTH_ATTACHMENT;if(v.depthTexture.format===oi)wt(v)?o.framebufferTexture2DMultisampleEXT(n.FRAMEBUFFER,j,J,de,0,me):n.framebufferTexture2D(n.FRAMEBUFFER,j,J,de,0);else if(v.depthTexture.format===Wi)wt(v)?o.framebufferTexture2DMultisampleEXT(n.FRAMEBUFFER,j,J,de,0,me):n.framebufferTexture2D(n.FRAMEBUFFER,j,J,de,0);else throw new Error("THREE.WebGLTextures: Unknown depthTexture format.")}function ze(A){const v=i.get(A),k=A.isWebGLCubeRenderTarget===!0;if(v.__boundDepthTexture!==A.depthTexture){const V=A.depthTexture;if(v.__depthDisposeCallback&&v.__depthDisposeCallback(),V){const Z=()=>{delete v.__boundDepthTexture,delete v.__depthDisposeCallback,V.removeEventListener("dispose",Z)};V.addEventListener("dispose",Z),v.__depthDisposeCallback=Z}v.__boundDepthTexture=V}if(A.depthTexture&&!v.__autoAllocateDepthBuffer)if(k)for(let V=0;V<6;V++)Ne(v.__webglFramebuffer[V],A,V);else{const V=A.texture.mipmaps;V&&V.length>0?Ne(v.__webglFramebuffer[0],A,0):Ne(v.__webglFramebuffer,A,0)}else if(k){v.__webglDepthbuffer=[];for(let V=0;V<6;V++)if(t.bindFramebuffer(n.FRAMEBUFFER,v.__webglFramebuffer[V]),v.__webglDepthbuffer[V]===void 0)v.__webglDepthbuffer[V]=n.createRenderbuffer(),ae(v.__webglDepthbuffer[V],A,!1);else{const Z=A.stencilBuffer?n.DEPTH_STENCIL_ATTACHMENT:n.DEPTH_ATTACHMENT,de=v.__webglDepthbuffer[V];n.bindRenderbuffer(n.RENDERBUFFER,de),n.framebufferRenderbuffer(n.FRAMEBUFFER,Z,n.RENDERBUFFER,de)}}else{const V=A.texture.mipmaps;if(V&&V.length>0?t.bindFramebuffer(n.FRAMEBUFFER,v.__webglFramebuffer[0]):t.bindFramebuffer(n.FRAMEBUFFER,v.__webglFramebuffer),v.__webglDepthbuffer===void 0)v.__webglDepthbuffer=n.createRenderbuffer(),ae(v.__webglDepthbuffer,A,!1);else{const Z=A.stencilBuffer?n.DEPTH_STENCIL_ATTACHMENT:n.DEPTH_ATTACHMENT,de=v.__webglDepthbuffer;n.bindRenderbuffer(n.RENDERBUFFER,de),n.framebufferRenderbuffer(n.FRAMEBUFFER,Z,n.RENDERBUFFER,de)}}t.bindFramebuffer(n.FRAMEBUFFER,null)}function Pe(A,v,k){const V=i.get(A);v!==void 0&&le(V.__webglFramebuffer,A,A.texture,n.COLOR_ATTACHMENT0,n.TEXTURE_2D,0),k!==void 0&&ze(A)}function We(A){const v=A.texture,k=i.get(A),V=i.get(v);A.addEventListener("dispose",x);const Z=A.textures,de=A.isWebGLCubeRenderTarget===!0,me=Z.length>1;if(me||(V.__webglTexture===void 0&&(V.__webglTexture=n.createTexture()),V.__version=v.version,a.memory.textures++),de){k.__webglFramebuffer=[];for(let J=0;J<6;J++)if(v.mipmaps&&v.mipmaps.length>0){k.__webglFramebuffer[J]=[];for(let j=0;j<v.mipmaps.length;j++)k.__webglFramebuffer[J][j]=n.createFramebuffer()}else k.__webglFramebuffer[J]=n.createFramebuffer()}else{if(v.mipmaps&&v.mipmaps.length>0){k.__webglFramebuffer=[];for(let J=0;J<v.mipmaps.length;J++)k.__webglFramebuffer[J]=n.createFramebuffer()}else k.__webglFramebuffer=n.createFramebuffer();if(me)for(let J=0,j=Z.length;J<j;J++){const ge=i.get(Z[J]);ge.__webglTexture===void 0&&(ge.__webglTexture=n.createTexture(),a.memory.textures++)}if(A.samples>0&&wt(A)===!1){k.__webglMultisampledFramebuffer=n.createFramebuffer(),k.__webglColorRenderbuffer=[],t.bindFramebuffer(n.FRAMEBUFFER,k.__webglMultisampledFramebuffer);for(let J=0;J<Z.length;J++){const j=Z[J];k.__webglColorRenderbuffer[J]=n.createRenderbuffer(),n.bindRenderbuffer(n.RENDERBUFFER,k.__webglColorRenderbuffer[J]);const ge=r.convert(j.format,j.colorSpace),ke=r.convert(j.type),be=b(j.internalFormat,ge,ke,j.normalized,j.colorSpace,A.isXRRenderTarget===!0),_e=xt(A);n.renderbufferStorageMultisample(n.RENDERBUFFER,_e,be,A.width,A.height),n.framebufferRenderbuffer(n.FRAMEBUFFER,n.COLOR_ATTACHMENT0+J,n.RENDERBUFFER,k.__webglColorRenderbuffer[J])}n.bindRenderbuffer(n.RENDERBUFFER,null),A.depthBuffer&&(k.__webglDepthRenderbuffer=n.createRenderbuffer(),ae(k.__webglDepthRenderbuffer,A,!0)),t.bindFramebuffer(n.FRAMEBUFFER,null)}}if(de){t.bindTexture(n.TEXTURE_CUBE_MAP,V.__webglTexture),te(n.TEXTURE_CUBE_MAP,v);for(let J=0;J<6;J++)if(v.mipmaps&&v.mipmaps.length>0)for(let j=0;j<v.mipmaps.length;j++)le(k.__webglFramebuffer[J][j],A,v,n.COLOR_ATTACHMENT0,n.TEXTURE_CUBE_MAP_POSITIVE_X+J,j);else le(k.__webglFramebuffer[J],A,v,n.COLOR_ATTACHMENT0,n.TEXTURE_CUBE_MAP_POSITIVE_X+J,0);h(v)&&S(n.TEXTURE_CUBE_MAP),t.unbindTexture()}else if(me){for(let J=0,j=Z.length;J<j;J++){const ge=Z[J],ke=i.get(ge);let be=n.TEXTURE_2D;(A.isWebGL3DRenderTarget||A.isWebGLArrayRenderTarget)&&(be=A.isWebGL3DRenderTarget?n.TEXTURE_3D:n.TEXTURE_2D_ARRAY),t.bindTexture(be,ke.__webglTexture),te(be,ge),le(k.__webglFramebuffer,A,ge,n.COLOR_ATTACHMENT0+J,be,0),h(ge)&&S(be)}t.unbindTexture()}else{let J=n.TEXTURE_2D;if((A.isWebGL3DRenderTarget||A.isWebGLArrayRenderTarget)&&(J=A.isWebGL3DRenderTarget?n.TEXTURE_3D:n.TEXTURE_2D_ARRAY),t.bindTexture(J,V.__webglTexture),te(J,v),v.mipmaps&&v.mipmaps.length>0)for(let j=0;j<v.mipmaps.length;j++)le(k.__webglFramebuffer[j],A,v,n.COLOR_ATTACHMENT0,J,j);else le(k.__webglFramebuffer,A,v,n.COLOR_ATTACHMENT0,J,0);h(v)&&S(J),t.unbindTexture()}A.depthBuffer&&ze(A)}function Je(A){const v=A.textures;for(let k=0,V=v.length;k<V;k++){const Z=v[k];if(h(Z)){const de=M(A),me=i.get(Z).__webglTexture;t.bindTexture(de,me),S(de),t.unbindTexture()}}}const ft=[],ot=[];function St(A){if(A.samples>0){if(wt(A)===!1){const v=A.textures,k=A.width,V=A.height;let Z=n.COLOR_BUFFER_BIT;const de=A.stencilBuffer?n.DEPTH_STENCIL_ATTACHMENT:n.DEPTH_ATTACHMENT,me=i.get(A),J=v.length>1;if(J)for(let ge=0;ge<v.length;ge++)t.bindFramebuffer(n.FRAMEBUFFER,me.__webglMultisampledFramebuffer),n.framebufferRenderbuffer(n.FRAMEBUFFER,n.COLOR_ATTACHMENT0+ge,n.RENDERBUFFER,null),t.bindFramebuffer(n.FRAMEBUFFER,me.__webglFramebuffer),n.framebufferTexture2D(n.DRAW_FRAMEBUFFER,n.COLOR_ATTACHMENT0+ge,n.TEXTURE_2D,null,0);t.bindFramebuffer(n.READ_FRAMEBUFFER,me.__webglMultisampledFramebuffer);const j=A.texture.mipmaps;j&&j.length>0?t.bindFramebuffer(n.DRAW_FRAMEBUFFER,me.__webglFramebuffer[0]):t.bindFramebuffer(n.DRAW_FRAMEBUFFER,me.__webglFramebuffer);for(let ge=0;ge<v.length;ge++){if(A.resolveDepthBuffer&&(A.depthBuffer&&(Z|=n.DEPTH_BUFFER_BIT),A.stencilBuffer&&A.resolveStencilBuffer&&(Z|=n.STENCIL_BUFFER_BIT)),J){n.framebufferRenderbuffer(n.READ_FRAMEBUFFER,n.COLOR_ATTACHMENT0,n.RENDERBUFFER,me.__webglColorRenderbuffer[ge]);const ke=i.get(v[ge]).__webglTexture;n.framebufferTexture2D(n.DRAW_FRAMEBUFFER,n.COLOR_ATTACHMENT0,n.TEXTURE_2D,ke,0)}n.blitFramebuffer(0,0,k,V,0,0,k,V,Z,n.NEAREST),l===!0&&(ft.length=0,ot.length=0,ft.push(n.COLOR_ATTACHMENT0+ge),A.depthBuffer&&A.resolveDepthBuffer===!1&&(ft.push(de),ot.push(de),n.invalidateFramebuffer(n.DRAW_FRAMEBUFFER,ot)),n.invalidateFramebuffer(n.READ_FRAMEBUFFER,ft))}if(t.bindFramebuffer(n.READ_FRAMEBUFFER,null),t.bindFramebuffer(n.DRAW_FRAMEBUFFER,null),J)for(let ge=0;ge<v.length;ge++){t.bindFramebuffer(n.FRAMEBUFFER,me.__webglMultisampledFramebuffer),n.framebufferRenderbuffer(n.FRAMEBUFFER,n.COLOR_ATTACHMENT0+ge,n.RENDERBUFFER,me.__webglColorRenderbuffer[ge]);const ke=i.get(v[ge]).__webglTexture;t.bindFramebuffer(n.FRAMEBUFFER,me.__webglFramebuffer),n.framebufferTexture2D(n.DRAW_FRAMEBUFFER,n.COLOR_ATTACHMENT0+ge,n.TEXTURE_2D,ke,0)}t.bindFramebuffer(n.DRAW_FRAMEBUFFER,me.__webglMultisampledFramebuffer)}else if(A.depthBuffer&&A.resolveDepthBuffer===!1&&l){const v=A.stencilBuffer?n.DEPTH_STENCIL_ATTACHMENT:n.DEPTH_ATTACHMENT;n.invalidateFramebuffer(n.DRAW_FRAMEBUFFER,[v])}}}function xt(A){return Math.min(s.maxSamples,A.samples)}function wt(A){const v=i.get(A);return A.samples>0&&e.has("WEBGL_multisampled_render_to_texture")===!0&&v.__useRenderToTexture!==!1}function I(A){const v=a.render.frame;d.get(A)!==v&&(d.set(A,v),A.update())}function Xt(A,v){const k=A.colorSpace,V=A.format,Z=A.type;return A.isCompressedTexture===!0||A.isVideoTexture===!0||k!==Pa&&k!==Mi&&(rt.getTransfer(k)===mt?(V!==Dn||Z!==fn)&&Ve("WebGLTextures: sRGB encoded textures have to use RGBAFormat and UnsignedByteType."):st("WebGLTextures: Unsupported texture color space:",k)),v}function dt(A){return typeof HTMLImageElement<"u"&&A instanceof HTMLImageElement?(c.width=A.naturalWidth||A.width,c.height=A.naturalHeight||A.height):typeof VideoFrame<"u"&&A instanceof VideoFrame?(c.width=A.displayWidth,c.height=A.displayHeight):(c.width=A.width,c.height=A.height),c}this.allocateTextureUnit=Y,this.resetTextureUnits=B,this.getTextureUnits=q,this.setTextureUnits=O,this.setTexture2D=ne,this.setTexture2DArray=re,this.setTexture3D=xe,this.setTextureCube=Se,this.rebindTextures=Pe,this.setupRenderTarget=We,this.updateRenderTargetMipmap=Je,this.updateMultisampleRenderTarget=St,this.setupDepthRenderbuffer=ze,this.setupFrameBufferTexture=le,this.useMultisampledRTT=wt,this.isReversedDepthBuffer=function(){return t.buffers.depth.getReversed()}}function ox(n,e){function t(i,s=Mi){let r;const a=rt.getTransfer(s);if(i===fn)return n.UNSIGNED_BYTE;if(i===rc)return n.UNSIGNED_SHORT_4_4_4_4;if(i===ac)return n.UNSIGNED_SHORT_5_5_5_1;if(i===Ju)return n.UNSIGNED_INT_5_9_9_9_REV;if(i===Qu)return n.UNSIGNED_INT_10F_11F_11F_REV;if(i===Ku)return n.BYTE;if(i===Zu)return n.SHORT;if(i===dr)return n.UNSIGNED_SHORT;if(i===sc)return n.INT;if(i===Xn)return n.UNSIGNED_INT;if(i===Ln)return n.FLOAT;if(i===ai)return n.HALF_FLOAT;if(i===ju)return n.ALPHA;if(i===eh)return n.RGB;if(i===Dn)return n.RGBA;if(i===oi)return n.DEPTH_COMPONENT;if(i===Wi)return n.DEPTH_STENCIL;if(i===oc)return n.RED;if(i===lc)return n.RED_INTEGER;if(i===Yi)return n.RG;if(i===cc)return n.RG_INTEGER;if(i===dc)return n.RGBA_INTEGER;if(i===ga||i===_a||i===va||i===xa)if(a===mt)if(r=e.get("WEBGL_compressed_texture_s3tc_srgb"),r!==null){if(i===ga)return r.COMPRESSED_SRGB_S3TC_DXT1_EXT;if(i===_a)return r.COMPRESSED_SRGB_ALPHA_S3TC_DXT1_EXT;if(i===va)return r.COMPRESSED_SRGB_ALPHA_S3TC_DXT3_EXT;if(i===xa)return r.COMPRESSED_SRGB_ALPHA_S3TC_DXT5_EXT}else return null;else if(r=e.get("WEBGL_compressed_texture_s3tc"),r!==null){if(i===ga)return r.COMPRESSED_RGB_S3TC_DXT1_EXT;if(i===_a)return r.COMPRESSED_RGBA_S3TC_DXT1_EXT;if(i===va)return r.COMPRESSED_RGBA_S3TC_DXT3_EXT;if(i===xa)return r.COMPRESSED_RGBA_S3TC_DXT5_EXT}else return null;if(i===cl||i===dl||i===ul||i===hl)if(r=e.get("WEBGL_compressed_texture_pvrtc"),r!==null){if(i===cl)return r.COMPRESSED_RGB_PVRTC_4BPPV1_IMG;if(i===dl)return r.COMPRESSED_RGB_PVRTC_2BPPV1_IMG;if(i===ul)return r.COMPRESSED_RGBA_PVRTC_4BPPV1_IMG;if(i===hl)return r.COMPRESSED_RGBA_PVRTC_2BPPV1_IMG}else return null;if(i===fl||i===pl||i===ml||i===gl||i===_l||i===Ca||i===vl)if(r=e.get("WEBGL_compressed_texture_etc"),r!==null){if(i===fl||i===pl)return a===mt?r.COMPRESSED_SRGB8_ETC2:r.COMPRESSED_RGB8_ETC2;if(i===ml)return a===mt?r.COMPRESSED_SRGB8_ALPHA8_ETC2_EAC:r.COMPRESSED_RGBA8_ETC2_EAC;if(i===gl)return r.COMPRESSED_R11_EAC;if(i===_l)return r.COMPRESSED_SIGNED_R11_EAC;if(i===Ca)return r.COMPRESSED_RG11_EAC;if(i===vl)return r.COMPRESSED_SIGNED_RG11_EAC}else return null;if(i===xl||i===bl||i===yl||i===Ml||i===Sl||i===wl||i===El||i===Tl||i===Al||i===Cl||i===Rl||i===Pl||i===Ll||i===Dl)if(r=e.get("WEBGL_compressed_texture_astc"),r!==null){if(i===xl)return a===mt?r.COMPRESSED_SRGB8_ALPHA8_ASTC_4x4_KHR:r.COMPRESSED_RGBA_ASTC_4x4_KHR;if(i===bl)return a===mt?r.COMPRESSED_SRGB8_ALPHA8_ASTC_5x4_KHR:r.COMPRESSED_RGBA_ASTC_5x4_KHR;if(i===yl)return a===mt?r.COMPRESSED_SRGB8_ALPHA8_ASTC_5x5_KHR:r.COMPRESSED_RGBA_ASTC_5x5_KHR;if(i===Ml)return a===mt?r.COMPRESSED_SRGB8_ALPHA8_ASTC_6x5_KHR:r.COMPRESSED_RGBA_ASTC_6x5_KHR;if(i===Sl)return a===mt?r.COMPRESSED_SRGB8_ALPHA8_ASTC_6x6_KHR:r.COMPRESSED_RGBA_ASTC_6x6_KHR;if(i===wl)return a===mt?r.COMPRESSED_SRGB8_ALPHA8_ASTC_8x5_KHR:r.COMPRESSED_RGBA_ASTC_8x5_KHR;if(i===El)return a===mt?r.COMPRESSED_SRGB8_ALPHA8_ASTC_8x6_KHR:r.COMPRESSED_RGBA_ASTC_8x6_KHR;if(i===Tl)return a===mt?r.COMPRESSED_SRGB8_ALPHA8_ASTC_8x8_KHR:r.COMPRESSED_RGBA_ASTC_8x8_KHR;if(i===Al)return a===mt?r.COMPRESSED_SRGB8_ALPHA8_ASTC_10x5_KHR:r.COMPRESSED_RGBA_ASTC_10x5_KHR;if(i===Cl)return a===mt?r.COMPRESSED_SRGB8_ALPHA8_ASTC_10x6_KHR:r.COMPRESSED_RGBA_ASTC_10x6_KHR;if(i===Rl)return a===mt?r.COMPRESSED_SRGB8_ALPHA8_ASTC_10x8_KHR:r.COMPRESSED_RGBA_ASTC_10x8_KHR;if(i===Pl)return a===mt?r.COMPRESSED_SRGB8_ALPHA8_ASTC_10x10_KHR:r.COMPRESSED_RGBA_ASTC_10x10_KHR;if(i===Ll)return a===mt?r.COMPRESSED_SRGB8_ALPHA8_ASTC_12x10_KHR:r.COMPRESSED_RGBA_ASTC_12x10_KHR;if(i===Dl)return a===mt?r.COMPRESSED_SRGB8_ALPHA8_ASTC_12x12_KHR:r.COMPRESSED_RGBA_ASTC_12x12_KHR}else return null;if(i===Il||i===Nl||i===Ul)if(r=e.get("EXT_texture_compression_bptc"),r!==null){if(i===Il)return a===mt?r.COMPRESSED_SRGB_ALPHA_BPTC_UNORM_EXT:r.COMPRESSED_RGBA_BPTC_UNORM_EXT;if(i===Nl)return r.COMPRESSED_RGB_BPTC_SIGNED_FLOAT_EXT;if(i===Ul)return r.COMPRESSED_RGB_BPTC_UNSIGNED_FLOAT_EXT}else return null;if(i===Fl||i===kl||i===Ra||i===Ol)if(r=e.get("EXT_texture_compression_rgtc"),r!==null){if(i===Fl)return r.COMPRESSED_RED_RGTC1_EXT;if(i===kl)return r.COMPRESSED_SIGNED_RED_RGTC1_EXT;if(i===Ra)return r.COMPRESSED_RED_GREEN_RGTC2_EXT;if(i===Ol)return r.COMPRESSED_SIGNED_RED_GREEN_RGTC2_EXT}else return null;return i===ur?n.UNSIGNED_INT_24_8:n[i]!==void 0?n[i]:null}return{convert:t}}const lx=`
void main() {

	gl_Position = vec4( position, 1.0 );

}`,cx=`
uniform sampler2DArray depthColor;
uniform float depthWidth;
uniform float depthHeight;

void main() {

	vec2 coord = vec2( gl_FragCoord.x / depthWidth, gl_FragCoord.y / depthHeight );

	if ( coord.x >= 1.0 ) {

		gl_FragDepth = texture( depthColor, vec3( coord.x - 1.0, coord.y, 1 ) ).r;

	} else {

		gl_FragDepth = texture( depthColor, vec3( coord.x, coord.y, 0 ) ).r;

	}

}`;class dx{constructor(){this.texture=null,this.mesh=null,this.depthNear=0,this.depthFar=0}init(e,t){if(this.texture===null){const i=new uh(e.texture);(e.depthNear!==t.depthNear||e.depthFar!==t.depthFar)&&(this.depthNear=e.depthNear,this.depthFar=e.depthFar),this.texture=i}}getMesh(e){if(this.texture!==null&&this.mesh===null){const t=e.cameras[0].viewport,i=new qn({vertexShader:lx,fragmentShader:cx,uniforms:{depthColor:{value:this.texture},depthWidth:{value:t.z},depthHeight:{value:t.w}}});this.mesh=new In(new Za(20,20),i)}return this.mesh}reset(){this.texture=null,this.mesh=null}getDepthTexture(){return this.texture}}class ux extends Ri{constructor(e,t){super();const i=this;let s=null,r=1,a=null,o="local-floor",l=1,c=null,d=null,f=null,u=null,g=null,p=null;const _=typeof XRWebGLBinding<"u",m=new dx,h={},S=t.getContextAttributes();let M=null,b=null;const E=[],y=[],C=new Ye;let x=null;const T=new yn;T.viewport=new Pt;const R=new yn;R.viewport=new Pt;const P=[T,R],L=new ym;let B=null,q=null;this.cameraAutoUpdate=!0,this.enabled=!1,this.isPresenting=!1,this.getController=function(F){let ee=E[F];return ee===void 0&&(ee=new po,E[F]=ee),ee.getTargetRaySpace()},this.getControllerGrip=function(F){let ee=E[F];return ee===void 0&&(ee=new po,E[F]=ee),ee.getGripSpace()},this.getHand=function(F){let ee=E[F];return ee===void 0&&(ee=new po,E[F]=ee),ee.getHandSpace()};function O(F){const ee=y.indexOf(F.inputSource);if(ee===-1)return;const $=E[ee];$!==void 0&&($.update(F.inputSource,F.frame,c||a),$.dispatchEvent({type:F.type,data:F.inputSource}))}function Y(){s.removeEventListener("select",O),s.removeEventListener("selectstart",O),s.removeEventListener("selectend",O),s.removeEventListener("squeeze",O),s.removeEventListener("squeezestart",O),s.removeEventListener("squeezeend",O),s.removeEventListener("end",Y),s.removeEventListener("inputsourceschange",K);for(let F=0;F<E.length;F++){const ee=y[F];ee!==null&&(y[F]=null,E[F].disconnect(ee))}B=null,q=null,m.reset();for(const F in h)delete h[F];e.setRenderTarget(M),g=null,u=null,f=null,s=null,b=null,te.stop(),i.isPresenting=!1,e.setPixelRatio(x),e.setSize(C.width,C.height,!1),i.dispatchEvent({type:"sessionend"})}this.setFramebufferScaleFactor=function(F){r=F,i.isPresenting===!0&&Ve("WebXRManager: Cannot change framebuffer scale while presenting.")},this.setReferenceSpaceType=function(F){o=F,i.isPresenting===!0&&Ve("WebXRManager: Cannot change reference space type while presenting.")},this.getReferenceSpace=function(){return c||a},this.setReferenceSpace=function(F){c=F},this.getBaseLayer=function(){return u!==null?u:g},this.getBinding=function(){return f===null&&_&&(f=new XRWebGLBinding(s,t)),f},this.getFrame=function(){return p},this.getSession=function(){return s},this.setSession=async function(F){if(s=F,s!==null){if(M=e.getRenderTarget(),s.addEventListener("select",O),s.addEventListener("selectstart",O),s.addEventListener("selectend",O),s.addEventListener("squeeze",O),s.addEventListener("squeezestart",O),s.addEventListener("squeezeend",O),s.addEventListener("end",Y),s.addEventListener("inputsourceschange",K),S.xrCompatible!==!0&&await t.makeXRCompatible(),x=e.getPixelRatio(),e.getSize(C),_&&"createProjectionLayer"in XRWebGLBinding.prototype){let $=null,fe=null,Te=null;S.depth&&(Te=S.stencil?t.DEPTH24_STENCIL8:t.DEPTH_COMPONENT24,$=S.stencil?Wi:oi,fe=S.stencil?ur:Xn);const le={colorFormat:t.RGBA8,depthFormat:Te,scaleFactor:r};f=this.getBinding(),u=f.createProjectionLayer(le),s.updateRenderState({layers:[u]}),e.setPixelRatio(1),e.setSize(u.textureWidth,u.textureHeight,!1),b=new Wn(u.textureWidth,u.textureHeight,{format:Dn,type:fn,depthTexture:new zs(u.textureWidth,u.textureHeight,fe,void 0,void 0,void 0,void 0,void 0,void 0,$),stencilBuffer:S.stencil,colorSpace:e.outputColorSpace,samples:S.antialias?4:0,resolveDepthBuffer:u.ignoreDepthValues===!1,resolveStencilBuffer:u.ignoreDepthValues===!1})}else{const $={antialias:S.antialias,alpha:!0,depth:S.depth,stencil:S.stencil,framebufferScaleFactor:r};g=new XRWebGLLayer(s,t,$),s.updateRenderState({baseLayer:g}),e.setPixelRatio(1),e.setSize(g.framebufferWidth,g.framebufferHeight,!1),b=new Wn(g.framebufferWidth,g.framebufferHeight,{format:Dn,type:fn,colorSpace:e.outputColorSpace,stencilBuffer:S.stencil,resolveDepthBuffer:g.ignoreDepthValues===!1,resolveStencilBuffer:g.ignoreDepthValues===!1})}b.isXRRenderTarget=!0,this.setFoveation(l),c=null,a=await s.requestReferenceSpace(o),te.setContext(s),te.start(),i.isPresenting=!0,i.dispatchEvent({type:"sessionstart"})}},this.getEnvironmentBlendMode=function(){if(s!==null)return s.environmentBlendMode},this.getDepthTexture=function(){return m.getDepthTexture()};function K(F){for(let ee=0;ee<F.removed.length;ee++){const $=F.removed[ee],fe=y.indexOf($);fe>=0&&(y[fe]=null,E[fe].disconnect($))}for(let ee=0;ee<F.added.length;ee++){const $=F.added[ee];let fe=y.indexOf($);if(fe===-1){for(let le=0;le<E.length;le++)if(le>=y.length){y.push($),fe=le;break}else if(y[le]===null){y[le]=$,fe=le;break}if(fe===-1)break}const Te=E[fe];Te&&Te.connect($)}}const ne=new U,re=new U;function xe(F,ee,$){ne.setFromMatrixPosition(ee.matrixWorld),re.setFromMatrixPosition($.matrixWorld);const fe=ne.distanceTo(re),Te=ee.projectionMatrix.elements,le=$.projectionMatrix.elements,ae=Te[14]/(Te[10]-1),Ne=Te[14]/(Te[10]+1),ze=(Te[9]+1)/Te[5],Pe=(Te[9]-1)/Te[5],We=(Te[8]-1)/Te[0],Je=(le[8]+1)/le[0],ft=ae*We,ot=ae*Je,St=fe/(-We+Je),xt=St*-We;if(ee.matrixWorld.decompose(F.position,F.quaternion,F.scale),F.translateX(xt),F.translateZ(St),F.matrixWorld.compose(F.position,F.quaternion,F.scale),F.matrixWorldInverse.copy(F.matrixWorld).invert(),Te[10]===-1)F.projectionMatrix.copy(ee.projectionMatrix),F.projectionMatrixInverse.copy(ee.projectionMatrixInverse);else{const wt=ae+St,I=Ne+St,Xt=ft-xt,dt=ot+(fe-xt),A=ze*Ne/I*wt,v=Pe*Ne/I*wt;F.projectionMatrix.makePerspective(Xt,dt,A,v,wt,I),F.projectionMatrixInverse.copy(F.projectionMatrix).invert()}}function Se(F,ee){ee===null?F.matrixWorld.copy(F.matrix):F.matrixWorld.multiplyMatrices(ee.matrixWorld,F.matrix),F.matrixWorldInverse.copy(F.matrixWorld).invert()}this.updateCamera=function(F){if(s===null)return;let ee=F.near,$=F.far;m.texture!==null&&(m.depthNear>0&&(ee=m.depthNear),m.depthFar>0&&($=m.depthFar)),L.near=R.near=T.near=ee,L.far=R.far=T.far=$,(B!==L.near||q!==L.far)&&(s.updateRenderState({depthNear:L.near,depthFar:L.far}),B=L.near,q=L.far),L.layers.mask=F.layers.mask|6,T.layers.mask=L.layers.mask&-5,R.layers.mask=L.layers.mask&-3;const fe=F.parent,Te=L.cameras;Se(L,fe);for(let le=0;le<Te.length;le++)Se(Te[le],fe);Te.length===2?xe(L,T,R):L.projectionMatrix.copy(T.projectionMatrix),Ce(F,L,fe)};function Ce(F,ee,$){$===null?F.matrix.copy(ee.matrixWorld):(F.matrix.copy($.matrixWorld),F.matrix.invert(),F.matrix.multiply(ee.matrixWorld)),F.matrix.decompose(F.position,F.quaternion,F.scale),F.updateMatrixWorld(!0),F.projectionMatrix.copy(ee.projectionMatrix),F.projectionMatrixInverse.copy(ee.projectionMatrixInverse),F.isPerspectiveCamera&&(F.fov=fr*2*Math.atan(1/F.projectionMatrix.elements[5]),F.zoom=1)}this.getCamera=function(){return L},this.getFoveation=function(){if(!(u===null&&g===null))return l},this.setFoveation=function(F){l=F,u!==null&&(u.fixedFoveation=F),g!==null&&g.fixedFoveation!==void 0&&(g.fixedFoveation=F)},this.hasDepthSensing=function(){return m.texture!==null},this.getDepthSensingMesh=function(){return m.getMesh(L)},this.getCameraTexture=function(F){return h[F]};let H=null;function ie(F,ee){if(d=ee.getViewerPose(c||a),p=ee,d!==null){const $=d.views;g!==null&&(e.setRenderTargetFramebuffer(b,g.framebuffer),e.setRenderTarget(b));let fe=!1;$.length!==L.cameras.length&&(L.cameras.length=0,fe=!0);for(let Ne=0;Ne<$.length;Ne++){const ze=$[Ne];let Pe=null;if(g!==null)Pe=g.getViewport(ze);else{const Je=f.getViewSubImage(u,ze);Pe=Je.viewport,Ne===0&&(e.setRenderTargetTextures(b,Je.colorTexture,Je.depthStencilTexture),e.setRenderTarget(b))}let We=P[Ne];We===void 0&&(We=new yn,We.layers.enable(Ne),We.viewport=new Pt,P[Ne]=We),We.matrix.fromArray(ze.transform.matrix),We.matrix.decompose(We.position,We.quaternion,We.scale),We.projectionMatrix.fromArray(ze.projectionMatrix),We.projectionMatrixInverse.copy(We.projectionMatrix).invert(),We.viewport.set(Pe.x,Pe.y,Pe.width,Pe.height),Ne===0&&(L.matrix.copy(We.matrix),L.matrix.decompose(L.position,L.quaternion,L.scale)),fe===!0&&L.cameras.push(We)}const Te=s.enabledFeatures;if(Te&&Te.includes("depth-sensing")&&s.depthUsage=="gpu-optimized"&&_){f=i.getBinding();const Ne=f.getDepthInformation($[0]);Ne&&Ne.isValid&&Ne.texture&&m.init(Ne,s.renderState)}if(Te&&Te.includes("camera-access")&&_){e.state.unbindTexture(),f=i.getBinding();for(let Ne=0;Ne<$.length;Ne++){const ze=$[Ne].camera;if(ze){let Pe=h[ze];Pe||(Pe=new uh,h[ze]=Pe);const We=f.getCameraImage(ze);Pe.sourceTexture=We}}}}for(let $=0;$<E.length;$++){const fe=y[$],Te=E[$];fe!==null&&Te!==void 0&&Te.update(fe,ee,c||a)}H&&H(F,ee),ee.detectedPlanes&&i.dispatchEvent({type:"planesdetected",data:ee}),p=null}const te=new xh;te.setAnimationLoop(ie),this.setAnimationLoop=function(F){H=F},this.dispose=function(){}}}const hx=new vt,Th=new Xe;Th.set(-1,0,0,0,1,0,0,0,1);function fx(n,e){function t(m,h){m.matrixAutoUpdate===!0&&m.updateMatrix(),h.value.copy(m.matrix)}function i(m,h){h.color.getRGB(m.fogColor.value,gh(n)),h.isFog?(m.fogNear.value=h.near,m.fogFar.value=h.far):h.isFogExp2&&(m.fogDensity.value=h.density)}function s(m,h,S,M,b){h.isNodeMaterial?h.uniformsNeedUpdate=!1:h.isMeshBasicMaterial?r(m,h):h.isMeshLambertMaterial?(r(m,h),h.envMap&&(m.envMapIntensity.value=h.envMapIntensity)):h.isMeshToonMaterial?(r(m,h),f(m,h)):h.isMeshPhongMaterial?(r(m,h),d(m,h),h.envMap&&(m.envMapIntensity.value=h.envMapIntensity)):h.isMeshStandardMaterial?(r(m,h),u(m,h),h.isMeshPhysicalMaterial&&g(m,h,b)):h.isMeshMatcapMaterial?(r(m,h),p(m,h)):h.isMeshDepthMaterial?r(m,h):h.isMeshDistanceMaterial?(r(m,h),_(m,h)):h.isMeshNormalMaterial?r(m,h):h.isLineBasicMaterial?(a(m,h),h.isLineDashedMaterial&&o(m,h)):h.isPointsMaterial?l(m,h,S,M):h.isSpriteMaterial?c(m,h):h.isShadowMaterial?(m.color.value.copy(h.color),m.opacity.value=h.opacity):h.isShaderMaterial&&(h.uniformsNeedUpdate=!1)}function r(m,h){m.opacity.value=h.opacity,h.color&&m.diffuse.value.copy(h.color),h.emissive&&m.emissive.value.copy(h.emissive).multiplyScalar(h.emissiveIntensity),h.map&&(m.map.value=h.map,t(h.map,m.mapTransform)),h.alphaMap&&(m.alphaMap.value=h.alphaMap,t(h.alphaMap,m.alphaMapTransform)),h.bumpMap&&(m.bumpMap.value=h.bumpMap,t(h.bumpMap,m.bumpMapTransform),m.bumpScale.value=h.bumpScale,h.side===ln&&(m.bumpScale.value*=-1)),h.normalMap&&(m.normalMap.value=h.normalMap,t(h.normalMap,m.normalMapTransform),m.normalScale.value.copy(h.normalScale),h.side===ln&&m.normalScale.value.negate()),h.displacementMap&&(m.displacementMap.value=h.displacementMap,t(h.displacementMap,m.displacementMapTransform),m.displacementScale.value=h.displacementScale,m.displacementBias.value=h.displacementBias),h.emissiveMap&&(m.emissiveMap.value=h.emissiveMap,t(h.emissiveMap,m.emissiveMapTransform)),h.specularMap&&(m.specularMap.value=h.specularMap,t(h.specularMap,m.specularMapTransform)),h.alphaTest>0&&(m.alphaTest.value=h.alphaTest);const S=e.get(h),M=S.envMap,b=S.envMapRotation;M&&(m.envMap.value=M,m.envMapRotation.value.setFromMatrix4(hx.makeRotationFromEuler(b)).transpose(),M.isCubeTexture&&M.isRenderTargetTexture===!1&&m.envMapRotation.value.premultiply(Th),m.reflectivity.value=h.reflectivity,m.ior.value=h.ior,m.refractionRatio.value=h.refractionRatio),h.lightMap&&(m.lightMap.value=h.lightMap,m.lightMapIntensity.value=h.lightMapIntensity,t(h.lightMap,m.lightMapTransform)),h.aoMap&&(m.aoMap.value=h.aoMap,m.aoMapIntensity.value=h.aoMapIntensity,t(h.aoMap,m.aoMapTransform))}function a(m,h){m.diffuse.value.copy(h.color),m.opacity.value=h.opacity,h.map&&(m.map.value=h.map,t(h.map,m.mapTransform))}function o(m,h){m.dashSize.value=h.dashSize,m.totalSize.value=h.dashSize+h.gapSize,m.scale.value=h.scale}function l(m,h,S,M){m.diffuse.value.copy(h.color),m.opacity.value=h.opacity,m.size.value=h.size*S,m.scale.value=M*.5,h.map&&(m.map.value=h.map,t(h.map,m.uvTransform)),h.alphaMap&&(m.alphaMap.value=h.alphaMap,t(h.alphaMap,m.alphaMapTransform)),h.alphaTest>0&&(m.alphaTest.value=h.alphaTest)}function c(m,h){m.diffuse.value.copy(h.color),m.opacity.value=h.opacity,m.rotation.value=h.rotation,h.map&&(m.map.value=h.map,t(h.map,m.mapTransform)),h.alphaMap&&(m.alphaMap.value=h.alphaMap,t(h.alphaMap,m.alphaMapTransform)),h.alphaTest>0&&(m.alphaTest.value=h.alphaTest)}function d(m,h){m.specular.value.copy(h.specular),m.shininess.value=Math.max(h.shininess,1e-4)}function f(m,h){h.gradientMap&&(m.gradientMap.value=h.gradientMap)}function u(m,h){m.metalness.value=h.metalness,h.metalnessMap&&(m.metalnessMap.value=h.metalnessMap,t(h.metalnessMap,m.metalnessMapTransform)),m.roughness.value=h.roughness,h.roughnessMap&&(m.roughnessMap.value=h.roughnessMap,t(h.roughnessMap,m.roughnessMapTransform)),h.envMap&&(m.envMapIntensity.value=h.envMapIntensity)}function g(m,h,S){m.ior.value=h.ior,h.sheen>0&&(m.sheenColor.value.copy(h.sheenColor).multiplyScalar(h.sheen),m.sheenRoughness.value=h.sheenRoughness,h.sheenColorMap&&(m.sheenColorMap.value=h.sheenColorMap,t(h.sheenColorMap,m.sheenColorMapTransform)),h.sheenRoughnessMap&&(m.sheenRoughnessMap.value=h.sheenRoughnessMap,t(h.sheenRoughnessMap,m.sheenRoughnessMapTransform))),h.clearcoat>0&&(m.clearcoat.value=h.clearcoat,m.clearcoatRoughness.value=h.clearcoatRoughness,h.clearcoatMap&&(m.clearcoatMap.value=h.clearcoatMap,t(h.clearcoatMap,m.clearcoatMapTransform)),h.clearcoatRoughnessMap&&(m.clearcoatRoughnessMap.value=h.clearcoatRoughnessMap,t(h.clearcoatRoughnessMap,m.clearcoatRoughnessMapTransform)),h.clearcoatNormalMap&&(m.clearcoatNormalMap.value=h.clearcoatNormalMap,t(h.clearcoatNormalMap,m.clearcoatNormalMapTransform),m.clearcoatNormalScale.value.copy(h.clearcoatNormalScale),h.side===ln&&m.clearcoatNormalScale.value.negate())),h.dispersion>0&&(m.dispersion.value=h.dispersion),h.iridescence>0&&(m.iridescence.value=h.iridescence,m.iridescenceIOR.value=h.iridescenceIOR,m.iridescenceThicknessMinimum.value=h.iridescenceThicknessRange[0],m.iridescenceThicknessMaximum.value=h.iridescenceThicknessRange[1],h.iridescenceMap&&(m.iridescenceMap.value=h.iridescenceMap,t(h.iridescenceMap,m.iridescenceMapTransform)),h.iridescenceThicknessMap&&(m.iridescenceThicknessMap.value=h.iridescenceThicknessMap,t(h.iridescenceThicknessMap,m.iridescenceThicknessMapTransform))),h.transmission>0&&(m.transmission.value=h.transmission,m.transmissionSamplerMap.value=S.texture,m.transmissionSamplerSize.value.set(S.width,S.height),h.transmissionMap&&(m.transmissionMap.value=h.transmissionMap,t(h.transmissionMap,m.transmissionMapTransform)),m.thickness.value=h.thickness,h.thicknessMap&&(m.thicknessMap.value=h.thicknessMap,t(h.thicknessMap,m.thicknessMapTransform)),m.attenuationDistance.value=h.attenuationDistance,m.attenuationColor.value.copy(h.attenuationColor)),h.anisotropy>0&&(m.anisotropyVector.value.set(h.anisotropy*Math.cos(h.anisotropyRotation),h.anisotropy*Math.sin(h.anisotropyRotation)),h.anisotropyMap&&(m.anisotropyMap.value=h.anisotropyMap,t(h.anisotropyMap,m.anisotropyMapTransform))),m.specularIntensity.value=h.specularIntensity,m.specularColor.value.copy(h.specularColor),h.specularColorMap&&(m.specularColorMap.value=h.specularColorMap,t(h.specularColorMap,m.specularColorMapTransform)),h.specularIntensityMap&&(m.specularIntensityMap.value=h.specularIntensityMap,t(h.specularIntensityMap,m.specularIntensityMapTransform))}function p(m,h){h.matcap&&(m.matcap.value=h.matcap)}function _(m,h){const S=e.get(h).light;m.referencePosition.value.setFromMatrixPosition(S.matrixWorld),m.nearDistance.value=S.shadow.camera.near,m.farDistance.value=S.shadow.camera.far}return{refreshFogUniforms:i,refreshMaterialUniforms:s}}function px(n,e,t,i){let s={},r={},a=[];const o=n.getParameter(n.MAX_UNIFORM_BUFFER_BINDINGS);function l(b,E){const y=E.program;i.uniformBlockBinding(b,y)}function c(b,E){let y=s[b.id];y===void 0&&(m(b),y=d(b),s[b.id]=y,b.addEventListener("dispose",S));const C=E.program;i.updateUBOMapping(b,C);const x=e.render.frame;r[b.id]!==x&&(u(b),r[b.id]=x)}function d(b){const E=f();b.__bindingPointIndex=E;const y=n.createBuffer(),C=b.__size,x=b.usage;return n.bindBuffer(n.UNIFORM_BUFFER,y),n.bufferData(n.UNIFORM_BUFFER,C,x),n.bindBuffer(n.UNIFORM_BUFFER,null),n.bindBufferBase(n.UNIFORM_BUFFER,E,y),y}function f(){for(let b=0;b<o;b++)if(a.indexOf(b)===-1)return a.push(b),b;return st("WebGLRenderer: Maximum number of simultaneously usable uniforms groups reached."),0}function u(b){const E=s[b.id],y=b.uniforms,C=b.__cache;n.bindBuffer(n.UNIFORM_BUFFER,E);for(let x=0,T=y.length;x<T;x++){const R=y[x];if(Array.isArray(R))for(let P=0,L=R.length;P<L;P++)g(R[P],x,P,C);else g(R,x,0,C)}n.bindBuffer(n.UNIFORM_BUFFER,null)}function g(b,E,y,C){if(_(b,E,y,C)===!0){const x=b.__offset,T=b.value;if(Array.isArray(T)){let R=0;for(let P=0;P<T.length;P++){const L=T[P],B=h(L);p(L,b.__data,R),typeof L!="number"&&typeof L!="boolean"&&!L.isMatrix3&&!ArrayBuffer.isView(L)&&(R+=B.storage/Float32Array.BYTES_PER_ELEMENT)}}else p(T,b.__data,0);n.bufferSubData(n.UNIFORM_BUFFER,x,b.__data)}}function p(b,E,y){typeof b=="number"||typeof b=="boolean"?E[0]=b:b.isMatrix3?(E[0]=b.elements[0],E[1]=b.elements[1],E[2]=b.elements[2],E[3]=0,E[4]=b.elements[3],E[5]=b.elements[4],E[6]=b.elements[5],E[7]=0,E[8]=b.elements[6],E[9]=b.elements[7],E[10]=b.elements[8],E[11]=0):ArrayBuffer.isView(b)?E.set(new b.constructor(b.buffer,b.byteOffset,E.length)):b.toArray(E,y)}function _(b,E,y,C){const x=b.value,T=E+"_"+y;if(C[T]===void 0)return typeof x=="number"||typeof x=="boolean"?C[T]=x:ArrayBuffer.isView(x)?C[T]=x.slice():C[T]=x.clone(),!0;{const R=C[T];if(typeof x=="number"||typeof x=="boolean"){if(R!==x)return C[T]=x,!0}else{if(ArrayBuffer.isView(x))return!0;if(R.equals(x)===!1)return R.copy(x),!0}}return!1}function m(b){const E=b.uniforms;let y=0;const C=16;for(let T=0,R=E.length;T<R;T++){const P=Array.isArray(E[T])?E[T]:[E[T]];for(let L=0,B=P.length;L<B;L++){const q=P[L],O=Array.isArray(q.value)?q.value:[q.value];for(let Y=0,K=O.length;Y<K;Y++){const ne=O[Y],re=h(ne),xe=y%C,Se=xe%re.boundary,Ce=xe+Se;y+=Se,Ce!==0&&C-Ce<re.storage&&(y+=C-Ce),q.__data=new Float32Array(re.storage/Float32Array.BYTES_PER_ELEMENT),q.__offset=y,y+=re.storage}}}const x=y%C;return x>0&&(y+=C-x),b.__size=y,b.__cache={},this}function h(b){const E={boundary:0,storage:0};return typeof b=="number"||typeof b=="boolean"?(E.boundary=4,E.storage=4):b.isVector2?(E.boundary=8,E.storage=8):b.isVector3||b.isColor?(E.boundary=16,E.storage=12):b.isVector4?(E.boundary=16,E.storage=16):b.isMatrix3?(E.boundary=48,E.storage=48):b.isMatrix4?(E.boundary=64,E.storage=64):b.isTexture?Ve("WebGLRenderer: Texture samplers can not be part of an uniforms group."):ArrayBuffer.isView(b)?(E.boundary=16,E.storage=b.byteLength):Ve("WebGLRenderer: Unsupported uniform value type.",b),E}function S(b){const E=b.target;E.removeEventListener("dispose",S);const y=a.indexOf(E.__bindingPointIndex);a.splice(y,1),n.deleteBuffer(s[E.id]),delete s[E.id],delete r[E.id]}function M(){for(const b in s)n.deleteBuffer(s[b]);a=[],s={},r={}}return{bind:l,update:c,dispose:M}}const mx=new Uint16Array([12469,15057,12620,14925,13266,14620,13807,14376,14323,13990,14545,13625,14713,13328,14840,12882,14931,12528,14996,12233,15039,11829,15066,11525,15080,11295,15085,10976,15082,10705,15073,10495,13880,14564,13898,14542,13977,14430,14158,14124,14393,13732,14556,13410,14702,12996,14814,12596,14891,12291,14937,11834,14957,11489,14958,11194,14943,10803,14921,10506,14893,10278,14858,9960,14484,14039,14487,14025,14499,13941,14524,13740,14574,13468,14654,13106,14743,12678,14818,12344,14867,11893,14889,11509,14893,11180,14881,10751,14852,10428,14812,10128,14765,9754,14712,9466,14764,13480,14764,13475,14766,13440,14766,13347,14769,13070,14786,12713,14816,12387,14844,11957,14860,11549,14868,11215,14855,10751,14825,10403,14782,10044,14729,9651,14666,9352,14599,9029,14967,12835,14966,12831,14963,12804,14954,12723,14936,12564,14917,12347,14900,11958,14886,11569,14878,11247,14859,10765,14828,10401,14784,10011,14727,9600,14660,9289,14586,8893,14508,8533,15111,12234,15110,12234,15104,12216,15092,12156,15067,12010,15028,11776,14981,11500,14942,11205,14902,10752,14861,10393,14812,9991,14752,9570,14682,9252,14603,8808,14519,8445,14431,8145,15209,11449,15208,11451,15202,11451,15190,11438,15163,11384,15117,11274,15055,10979,14994,10648,14932,10343,14871,9936,14803,9532,14729,9218,14645,8742,14556,8381,14461,8020,14365,7603,15273,10603,15272,10607,15267,10619,15256,10631,15231,10614,15182,10535,15118,10389,15042,10167,14963,9787,14883,9447,14800,9115,14710,8665,14615,8318,14514,7911,14411,7507,14279,7198,15314,9675,15313,9683,15309,9712,15298,9759,15277,9797,15229,9773,15166,9668,15084,9487,14995,9274,14898,8910,14800,8539,14697,8234,14590,7790,14479,7409,14367,7067,14178,6621,15337,8619,15337,8631,15333,8677,15325,8769,15305,8871,15264,8940,15202,8909,15119,8775,15022,8565,14916,8328,14804,8009,14688,7614,14569,7287,14448,6888,14321,6483,14088,6171,15350,7402,15350,7419,15347,7480,15340,7613,15322,7804,15287,7973,15229,8057,15148,8012,15046,7846,14933,7611,14810,7357,14682,7069,14552,6656,14421,6316,14251,5948,14007,5528,15356,5942,15356,5977,15353,6119,15348,6294,15332,6551,15302,6824,15249,7044,15171,7122,15070,7050,14949,6861,14818,6611,14679,6349,14538,6067,14398,5651,14189,5311,13935,4958,15359,4123,15359,4153,15356,4296,15353,4646,15338,5160,15311,5508,15263,5829,15188,6042,15088,6094,14966,6001,14826,5796,14678,5543,14527,5287,14377,4985,14133,4586,13869,4257,15360,1563,15360,1642,15358,2076,15354,2636,15341,3350,15317,4019,15273,4429,15203,4732,15105,4911,14981,4932,14836,4818,14679,4621,14517,4386,14359,4156,14083,3795,13808,3437,15360,122,15360,137,15358,285,15355,636,15344,1274,15322,2177,15281,2765,15215,3223,15120,3451,14995,3569,14846,3567,14681,3466,14511,3305,14344,3121,14037,2800,13753,2467,15360,0,15360,1,15359,21,15355,89,15346,253,15325,479,15287,796,15225,1148,15133,1492,15008,1749,14856,1882,14685,1886,14506,1783,14324,1608,13996,1398,13702,1183]);let Bn=null;function gx(){return Bn===null&&(Bn=new lh(mx,16,16,Yi,ai),Bn.name="DFG_LUT",Bn.minFilter=Zt,Bn.magFilter=Zt,Bn.wrapS=ei,Bn.wrapT=ei,Bn.generateMipmaps=!1,Bn.needsUpdate=!0),Bn}class _x{constructor(e={}){const{canvas:t=_p(),context:i=null,depth:s=!0,stencil:r=!1,alpha:a=!1,antialias:o=!1,premultipliedAlpha:l=!0,preserveDrawingBuffer:c=!1,powerPreference:d="default",failIfMajorPerformanceCaveat:f=!1,reversedDepthBuffer:u=!1,outputBufferType:g=fn}=e;this.isWebGLRenderer=!0;let p;if(i!==null){if(typeof WebGLRenderingContext<"u"&&i instanceof WebGLRenderingContext)throw new Error("THREE.WebGLRenderer: WebGL 1 is not supported since r163.");p=i.getContextAttributes().alpha}else p=a;const _=g,m=new Set([dc,cc,lc]),h=new Set([fn,Xn,dr,ur,rc,ac]),S=new Uint32Array(4),M=new Int32Array(4),b=new U;let E=null,y=null;const C=[],x=[];let T=null;this.domElement=t,this.debug={checkShaderErrors:!0,onShaderError:null},this.autoClear=!0,this.autoClearColor=!0,this.autoClearDepth=!0,this.autoClearStencil=!0,this.sortObjects=!0,this.clippingPlanes=[],this.localClippingEnabled=!1,this.toneMapping=Hn,this.toneMappingExposure=1,this.transmissionResolutionScale=1;const R=this;let P=!1,L=null,B=null,q=null,O=null;this._outputColorSpace=bn;let Y=0,K=0,ne=null,re=-1,xe=null;const Se=new Pt,Ce=new Pt;let H=null;const ie=new it(0);let te=0,F=t.width,ee=t.height,$=1,fe=null,Te=null;const le=new Pt(0,0,F,ee),ae=new Pt(0,0,F,ee);let Ne=!1;const ze=new gc;let Pe=!1,We=!1;const Je=new vt,ft=new U,ot=new Pt,St={background:null,fog:null,environment:null,overrideMaterial:null,isScene:!0};let xt=!1;function wt(){return ne===null?$:1}let I=i;function Xt(w,N){return t.getContext(w,N)}try{const w={alpha:!0,depth:s,stencil:r,antialias:o,premultipliedAlpha:l,preserveDrawingBuffer:c,powerPreference:d,failIfMajorPerformanceCaveat:f};if("setAttribute"in t&&t.setAttribute("data-engine",`three.js r${ic}`),t.addEventListener("webglcontextlost",Lt,!1),t.addEventListener("webglcontextrestored",Et,!1),t.addEventListener("webglcontextcreationerror",Un,!1),I===null){const N="webgl2";if(I=Xt(N,w),I===null)throw Xt(N)?new Error("THREE.WebGLRenderer: Error creating WebGL context with your selected attributes."):new Error("THREE.WebGLRenderer: Error creating WebGL context.")}}catch(w){throw st("WebGLRenderer: "+w.message),w}let dt,A,v,k,V,Z,de,me,J,j,ge,ke,be,_e,Ge,He,Ke,D,pe,Q,ve,Ee,se;function Fe(){dt=new g_(I),dt.init(),ve=new ox(I,dt),A=new l_(I,dt,e,ve),v=new rx(I,dt),A.reversedDepthBuffer&&u&&v.buffers.depth.setReversed(!0),B=I.createFramebuffer(),q=I.createFramebuffer(),O=I.createFramebuffer(),k=new x_(I),V=new Wv,Z=new ax(I,dt,v,V,A,ve,k),de=new m_(R),me=new Sm(I),Ee=new a_(I,me),J=new __(I,me,k,Ee),j=new y_(I,J,me,Ee,k),D=new b_(I,A,Z),Ge=new c_(V),ge=new Hv(R,de,dt,A,Ee,Ge),ke=new fx(R,V),be=new qv,_e=new jv(dt),Ke=new r_(R,de,v,j,p,l),He=new sx(R,j,A),se=new px(I,k,A,v),pe=new o_(I,dt,k),Q=new v_(I,dt,k),k.programs=ge.programs,R.capabilities=A,R.extensions=dt,R.properties=V,R.renderLists=be,R.shadowMap=He,R.state=v,R.info=k}Fe(),_!==fn&&(T=new S_(_,t.width,t.height,o,s,r));const Le=new ux(R,I);this.xr=Le,this.getContext=function(){return I},this.getContextAttributes=function(){return I.getContextAttributes()},this.forceContextLoss=function(){const w=dt.get("WEBGL_lose_context");w&&w.loseContext()},this.forceContextRestore=function(){const w=dt.get("WEBGL_lose_context");w&&w.restoreContext()},this.getPixelRatio=function(){return $},this.setPixelRatio=function(w){w!==void 0&&($=w,this.setSize(F,ee,!1))},this.getSize=function(w){return w.set(F,ee)},this.setSize=function(w,N,W=!0){if(Le.isPresenting){Ve("WebGLRenderer: Can't change size while VR device is presenting.");return}F=w,ee=N,t.width=Math.floor(w*$),t.height=Math.floor(N*$),W===!0&&(t.style.width=w+"px",t.style.height=N+"px"),T!==null&&T.setSize(t.width,t.height),this.setViewport(0,0,w,N)},this.getDrawingBufferSize=function(w){return w.set(F*$,ee*$).floor()},this.setDrawingBufferSize=function(w,N,W){F=w,ee=N,$=W,t.width=Math.floor(w*W),t.height=Math.floor(N*W),this.setViewport(0,0,w,N)},this.setEffects=function(w){if(_===fn){st("WebGLRenderer: setEffects() requires outputBufferType set to HalfFloatType or FloatType.");return}if(w){for(let N=0;N<w.length;N++)if(w[N].isOutputPass===!0){Ve("WebGLRenderer: OutputPass is not needed in setEffects(). Tone mapping and color space conversion are applied automatically.");break}}T.setEffects(w||[])},this.getCurrentViewport=function(w){return w.copy(Se)},this.getViewport=function(w){return w.copy(le)},this.setViewport=function(w,N,W,z){w.isVector4?le.set(w.x,w.y,w.z,w.w):le.set(w,N,W,z),v.viewport(Se.copy(le).multiplyScalar($).round())},this.getScissor=function(w){return w.copy(ae)},this.setScissor=function(w,N,W,z){w.isVector4?ae.set(w.x,w.y,w.z,w.w):ae.set(w,N,W,z),v.scissor(Ce.copy(ae).multiplyScalar($).round())},this.getScissorTest=function(){return Ne},this.setScissorTest=function(w){v.setScissorTest(Ne=w)},this.setOpaqueSort=function(w){fe=w},this.setTransparentSort=function(w){Te=w},this.getClearColor=function(w){return w.copy(Ke.getClearColor())},this.setClearColor=function(){Ke.setClearColor(...arguments)},this.getClearAlpha=function(){return Ke.getClearAlpha()},this.setClearAlpha=function(){Ke.setClearAlpha(...arguments)},this.clear=function(w=!0,N=!0,W=!0){let z=0;if(w){let G=!1;if(ne!==null){const we=ne.texture.format;G=m.has(we)}if(G){const we=ne.texture.type,Re=h.has(we),Me=Ke.getClearColor(),De=Ke.getClearAlpha(),Oe=Me.r,Ze=Me.g,et=Me.b;Re?(S[0]=Oe,S[1]=Ze,S[2]=et,S[3]=De,I.clearBufferuiv(I.COLOR,0,S)):(M[0]=Oe,M[1]=Ze,M[2]=et,M[3]=De,I.clearBufferiv(I.COLOR,0,M))}else z|=I.COLOR_BUFFER_BIT}N&&(z|=I.DEPTH_BUFFER_BIT,this.state.buffers.depth.setMask(!0)),W&&(z|=I.STENCIL_BUFFER_BIT,this.state.buffers.stencil.setMask(4294967295)),z!==0&&I.clear(z)},this.clearColor=function(){this.clear(!0,!1,!1)},this.clearDepth=function(){this.clear(!1,!0,!1)},this.clearStencil=function(){this.clear(!1,!1,!0)},this.setNodesHandler=function(w){w.setRenderer(this),L=w},this.dispose=function(){t.removeEventListener("webglcontextlost",Lt,!1),t.removeEventListener("webglcontextrestored",Et,!1),t.removeEventListener("webglcontextcreationerror",Un,!1),Ke.dispose(),be.dispose(),_e.dispose(),V.dispose(),de.dispose(),j.dispose(),Ee.dispose(),se.dispose(),ge.dispose(),Le.dispose(),Le.removeEventListener("sessionstart",Lc),Le.removeEventListener("sessionend",Dc),Li.stop()};function Lt(w){w.preventDefault(),Ia("WebGLRenderer: Context Lost."),P=!0}function Et(){Ia("WebGLRenderer: Context Restored."),P=!1;const w=k.autoReset,N=He.enabled,W=He.autoUpdate,z=He.needsUpdate,G=He.type;Fe(),k.autoReset=w,He.enabled=N,He.autoUpdate=W,He.needsUpdate=z,He.type=G}function Un(w){st("WebGLRenderer: A WebGL context could not be created. Reason: ",w.statusMessage)}function Fn(w){const N=w.target;N.removeEventListener("dispose",Fn),df(N)}function df(w){uf(w),V.remove(w)}function uf(w){const N=V.get(w).programs;N!==void 0&&(N.forEach(function(W){ge.releaseProgram(W)}),w.isShaderMaterial&&ge.releaseShaderCache(w))}this.renderBufferDirect=function(w,N,W,z,G,we){N===null&&(N=St);const Re=G.isMesh&&G.matrixWorld.determinantAffine()<0,Me=pf(w,N,W,z,G);v.setMaterial(z,Re);let De=W.index,Oe=1;if(z.wireframe===!0){if(De=J.getWireframeAttribute(W),De===void 0)return;Oe=2}const Ze=W.drawRange,et=W.attributes.position;let Be=Ze.start*Oe,bt=(Ze.start+Ze.count)*Oe;we!==null&&(Be=Math.max(Be,we.start*Oe),bt=Math.min(bt,(we.start+we.count)*Oe)),De!==null?(Be=Math.max(Be,0),bt=Math.min(bt,De.count)):et!=null&&(Be=Math.max(Be,0),bt=Math.min(bt,et.count));const Nt=bt-Be;if(Nt<0||Nt===1/0)return;Ee.setup(G,z,Me,W,De);let Dt,yt=pe;if(De!==null&&(Dt=me.get(De),yt=Q,yt.setIndex(Dt)),G.isMesh)z.wireframe===!0?(v.setLineWidth(z.wireframeLinewidth*wt()),yt.setMode(I.LINES)):yt.setMode(I.TRIANGLES);else if(G.isLine){let qt=z.linewidth;qt===void 0&&(qt=1),v.setLineWidth(qt*wt()),G.isLineSegments?yt.setMode(I.LINES):G.isLineLoop?yt.setMode(I.LINE_LOOP):yt.setMode(I.LINE_STRIP)}else G.isPoints?yt.setMode(I.POINTS):G.isSprite&&yt.setMode(I.TRIANGLES);if(G.isBatchedMesh)if(dt.get("WEBGL_multi_draw"))yt.renderMultiDraw(G._multiDrawStarts,G._multiDrawCounts,G._multiDrawCount);else{const qt=G._multiDrawStarts,Ae=G._multiDrawCounts,cn=G._multiDrawCount,lt=De?me.get(De).bytesPerElement:1,gn=V.get(z).currentProgram.getUniforms();for(let kn=0;kn<cn;kn++)gn.setValue(I,"_gl_DrawID",kn),yt.render(qt[kn]/lt,Ae[kn])}else if(G.isInstancedMesh)yt.renderInstances(Be,Nt,G.count);else if(W.isInstancedBufferGeometry){const qt=W._maxInstanceCount!==void 0?W._maxInstanceCount:1/0,Ae=Math.min(W.instanceCount,qt);yt.renderInstances(Be,Nt,Ae)}else yt.render(Be,Nt)};function Pc(w,N,W){w.transparent===!0&&w.side===jn&&w.forceSinglePass===!1?(w.side=ln,w.needsUpdate=!0,br(w,N,W),w.side=Ai,w.needsUpdate=!0,br(w,N,W),w.side=jn):br(w,N,W)}this.compile=function(w,N,W=null){W===null&&(W=w),y=_e.get(W),y.init(N),x.push(y),W.traverseVisible(function(G){G.isLight&&G.layers.test(N.layers)&&(y.pushLight(G),G.castShadow&&y.pushShadow(G))}),w!==W&&w.traverseVisible(function(G){G.isLight&&G.layers.test(N.layers)&&(y.pushLight(G),G.castShadow&&y.pushShadow(G))}),y.setupLights();const z=new Set;return w.traverse(function(G){if(!(G.isMesh||G.isPoints||G.isLine||G.isSprite))return;const we=G.material;if(we)if(Array.isArray(we))for(let Re=0;Re<we.length;Re++){const Me=we[Re];Pc(Me,W,G),z.add(Me)}else Pc(we,W,G),z.add(we)}),y=x.pop(),z},this.compileAsync=function(w,N,W=null){const z=this.compile(w,N,W);return new Promise(G=>{function we(){if(z.forEach(function(Re){V.get(Re).currentProgram.isReady()&&z.delete(Re)}),z.size===0){G(w);return}setTimeout(we,10)}dt.get("KHR_parallel_shader_compile")!==null?we():setTimeout(we,10)})};let eo=null;function hf(w){eo&&eo(w)}function Lc(){Li.stop()}function Dc(){Li.start()}const Li=new xh;Li.setAnimationLoop(hf),typeof self<"u"&&Li.setContext(self),this.setAnimationLoop=function(w){eo=w,Le.setAnimationLoop(w),w===null?Li.stop():Li.start()},Le.addEventListener("sessionstart",Lc),Le.addEventListener("sessionend",Dc),this.render=function(w,N){if(N!==void 0&&N.isCamera!==!0){st("WebGLRenderer.render: camera is not an instance of THREE.Camera.");return}if(P===!0)return;L!==null&&L.renderStart(w,N);const W=Le.enabled===!0&&Le.isPresenting===!0,z=T!==null&&(ne===null||W)&&T.begin(R,ne);if(w.matrixWorldAutoUpdate===!0&&w.updateMatrixWorld(),N.parent===null&&N.matrixWorldAutoUpdate===!0&&N.updateMatrixWorld(),Le.enabled===!0&&Le.isPresenting===!0&&(T===null||T.isCompositing()===!1)&&(Le.cameraAutoUpdate===!0&&Le.updateCamera(N),N=Le.getCamera()),w.isScene===!0&&w.onBeforeRender(R,w,N,ne),y=_e.get(w,x.length),y.init(N),y.state.textureUnits=Z.getTextureUnits(),x.push(y),Je.multiplyMatrices(N.projectionMatrix,N.matrixWorldInverse),ze.setFromProjectionMatrix(Je,Vn,N.reversedDepth),We=this.localClippingEnabled,Pe=Ge.init(this.clippingPlanes,We),E=be.get(w,C.length),E.init(),C.push(E),Le.enabled===!0&&Le.isPresenting===!0){const Re=R.xr.getDepthSensingMesh();Re!==null&&to(Re,N,-1/0,R.sortObjects)}to(w,N,0,R.sortObjects),E.finish(),R.sortObjects===!0&&E.sort(fe,Te,N.reversedDepth),xt=Le.enabled===!1||Le.isPresenting===!1||Le.hasDepthSensing()===!1,xt&&Ke.addToRenderList(E,w),this.info.render.frame++,this.info.autoReset===!0&&this.info.reset(),Pe===!0&&Ge.beginShadows();const G=y.state.shadowsArray;if(He.render(G,w,N),Pe===!0&&Ge.endShadows(),(z&&T.hasRenderPass())===!1){const Re=E.opaque,Me=E.transmissive;if(y.setupLights(),N.isArrayCamera){const De=N.cameras;if(Me.length>0)for(let Oe=0,Ze=De.length;Oe<Ze;Oe++){const et=De[Oe];Nc(Re,Me,w,et)}xt&&Ke.render(w);for(let Oe=0,Ze=De.length;Oe<Ze;Oe++){const et=De[Oe];Ic(E,w,et,et.viewport)}}else Me.length>0&&Nc(Re,Me,w,N),xt&&Ke.render(w),Ic(E,w,N)}ne!==null&&K===0&&(Z.updateMultisampleRenderTarget(ne),Z.updateRenderTargetMipmap(ne)),z&&T.end(R),w.isScene===!0&&w.onAfterRender(R,w,N),Ee.resetDefaultState(),re=-1,xe=null,x.pop(),x.length>0?(y=x[x.length-1],Z.setTextureUnits(y.state.textureUnits),Pe===!0&&Ge.setGlobalState(R.clippingPlanes,y.state.camera)):y=null,C.pop(),C.length>0?E=C[C.length-1]:E=null,L!==null&&L.renderEnd()};function to(w,N,W,z){if(w.visible===!1)return;if(w.layers.test(N.layers)){if(w.isGroup)W=w.renderOrder;else if(w.isLOD)w.autoUpdate===!0&&w.update(N);else if(w.isLightProbeGrid)y.pushLightProbeGrid(w);else if(w.isLight)y.pushLight(w),w.castShadow&&y.pushShadow(w);else if(w.isSprite){if(!w.frustumCulled||ze.intersectsSprite(w)){z&&ot.setFromMatrixPosition(w.matrixWorld).applyMatrix4(Je);const Re=j.update(w),Me=w.material;Me.visible&&E.push(w,Re,Me,W,ot.z,null)}}else if((w.isMesh||w.isLine||w.isPoints)&&(!w.frustumCulled||ze.intersectsObject(w))){const Re=j.update(w),Me=w.material;if(z&&(w.boundingSphere!==void 0?(w.boundingSphere===null&&w.computeBoundingSphere(),ot.copy(w.boundingSphere.center)):(Re.boundingSphere===null&&Re.computeBoundingSphere(),ot.copy(Re.boundingSphere.center)),ot.applyMatrix4(w.matrixWorld).applyMatrix4(Je)),Array.isArray(Me)){const De=Re.groups;for(let Oe=0,Ze=De.length;Oe<Ze;Oe++){const et=De[Oe],Be=Me[et.materialIndex];Be&&Be.visible&&E.push(w,Re,Be,W,ot.z,et)}}else Me.visible&&E.push(w,Re,Me,W,ot.z,null)}}const we=w.children;for(let Re=0,Me=we.length;Re<Me;Re++)to(we[Re],N,W,z)}function Ic(w,N,W,z){const{opaque:G,transmissive:we,transparent:Re}=w;y.setupLightsView(W),Pe===!0&&Ge.setGlobalState(R.clippingPlanes,W),z&&v.viewport(Se.copy(z)),G.length>0&&xr(G,N,W),we.length>0&&xr(we,N,W),Re.length>0&&xr(Re,N,W),v.buffers.depth.setTest(!0),v.buffers.depth.setMask(!0),v.buffers.color.setMask(!0),v.setPolygonOffset(!1)}function Nc(w,N,W,z){if((W.isScene===!0?W.overrideMaterial:null)!==null)return;if(y.state.transmissionRenderTarget[z.id]===void 0){const Be=dt.has("EXT_color_buffer_half_float")||dt.has("EXT_color_buffer_float");y.state.transmissionRenderTarget[z.id]=new Wn(1,1,{generateMipmaps:!0,type:Be?ai:fn,minFilter:Hi,samples:Math.max(4,A.samples),stencilBuffer:r,resolveDepthBuffer:!1,resolveStencilBuffer:!1,colorSpace:rt.workingColorSpace})}const we=y.state.transmissionRenderTarget[z.id],Re=z.viewport||Se;we.setSize(Re.z*R.transmissionResolutionScale,Re.w*R.transmissionResolutionScale);const Me=R.getRenderTarget(),De=R.getActiveCubeFace(),Oe=R.getActiveMipmapLevel();R.setRenderTarget(we),R.getClearColor(ie),te=R.getClearAlpha(),te<1&&R.setClearColor(16777215,.5),R.clear(),xt&&Ke.render(W);const Ze=R.toneMapping;R.toneMapping=Hn;const et=z.viewport;if(z.viewport!==void 0&&(z.viewport=void 0),y.setupLightsView(z),Pe===!0&&Ge.setGlobalState(R.clippingPlanes,z),xr(w,W,z),Z.updateMultisampleRenderTarget(we),Z.updateRenderTargetMipmap(we),dt.has("WEBGL_multisampled_render_to_texture")===!1){let Be=!1;for(let bt=0,Nt=N.length;bt<Nt;bt++){const Dt=N[bt],{object:yt,geometry:qt,material:Ae,group:cn}=Dt;if(Ae.side===jn&&yt.layers.test(z.layers)){const lt=Ae.side;Ae.side=ln,Ae.needsUpdate=!0,Uc(yt,W,z,qt,Ae,cn),Ae.side=lt,Ae.needsUpdate=!0,Be=!0}}Be===!0&&(Z.updateMultisampleRenderTarget(we),Z.updateRenderTargetMipmap(we))}R.setRenderTarget(Me,De,Oe),R.setClearColor(ie,te),et!==void 0&&(z.viewport=et),R.toneMapping=Ze}function xr(w,N,W){const z=N.isScene===!0?N.overrideMaterial:null;for(let G=0,we=w.length;G<we;G++){const Re=w[G],{object:Me,geometry:De,group:Oe}=Re;let Ze=Re.material;Ze.allowOverride===!0&&z!==null&&(Ze=z),Me.layers.test(W.layers)&&Uc(Me,N,W,De,Ze,Oe)}}function Uc(w,N,W,z,G,we){w.onBeforeRender(R,N,W,z,G,we),w.modelViewMatrix.multiplyMatrices(W.matrixWorldInverse,w.matrixWorld),w.normalMatrix.getNormalMatrix(w.modelViewMatrix),G.onBeforeRender(R,N,W,z,w,we),G.transparent===!0&&G.side===jn&&G.forceSinglePass===!1?(G.side=ln,G.needsUpdate=!0,R.renderBufferDirect(W,N,z,G,w,we),G.side=Ai,G.needsUpdate=!0,R.renderBufferDirect(W,N,z,G,w,we),G.side=jn):R.renderBufferDirect(W,N,z,G,w,we),w.onAfterRender(R,N,W,z,G,we)}function br(w,N,W){N.isScene!==!0&&(N=St);const z=V.get(w),G=y.state.lights,we=y.state.shadowsArray,Re=G.state.version,Me=ge.getParameters(w,G.state,we,N,W,y.state.lightProbeGridArray),De=ge.getProgramCacheKey(Me);let Oe=z.programs;z.environment=w.isMeshStandardMaterial||w.isMeshLambertMaterial||w.isMeshPhongMaterial?N.environment:null,z.fog=N.fog;const Ze=w.isMeshStandardMaterial||w.isMeshLambertMaterial&&!w.envMap||w.isMeshPhongMaterial&&!w.envMap;z.envMap=de.get(w.envMap||z.environment,Ze),z.envMapRotation=z.environment!==null&&w.envMap===null?N.environmentRotation:w.envMapRotation,Oe===void 0&&(w.addEventListener("dispose",Fn),Oe=new Map,z.programs=Oe);let et=Oe.get(De);if(et!==void 0){if(z.currentProgram===et&&z.lightsStateVersion===Re)return kc(w,Me),et}else Me.uniforms=ge.getUniforms(w),L!==null&&w.isNodeMaterial&&L.build(w,W,Me),w.onBeforeCompile(Me,R),et=ge.acquireProgram(Me,De),Oe.set(De,et),z.uniforms=Me.uniforms;const Be=z.uniforms;return(!w.isShaderMaterial&&!w.isRawShaderMaterial||w.clipping===!0)&&(Be.clippingPlanes=Ge.uniform),kc(w,Me),z.needsLights=gf(w),z.lightsStateVersion=Re,z.needsLights&&(Be.ambientLightColor.value=G.state.ambient,Be.lightProbe.value=G.state.probe,Be.directionalLights.value=G.state.directional,Be.directionalLightShadows.value=G.state.directionalShadow,Be.spotLights.value=G.state.spot,Be.spotLightShadows.value=G.state.spotShadow,Be.rectAreaLights.value=G.state.rectArea,Be.ltc_1.value=G.state.rectAreaLTC1,Be.ltc_2.value=G.state.rectAreaLTC2,Be.pointLights.value=G.state.point,Be.pointLightShadows.value=G.state.pointShadow,Be.hemisphereLights.value=G.state.hemi,Be.directionalShadowMatrix.value=G.state.directionalShadowMatrix,Be.spotLightMatrix.value=G.state.spotLightMatrix,Be.spotLightMap.value=G.state.spotLightMap,Be.pointShadowMatrix.value=G.state.pointShadowMatrix),z.lightProbeGrid=y.state.lightProbeGridArray.length>0,z.currentProgram=et,z.uniformsList=null,et}function Fc(w){if(w.uniformsList===null){const N=w.currentProgram.getUniforms();w.uniformsList=ba.seqWithValue(N.seq,w.uniforms)}return w.uniformsList}function kc(w,N){const W=V.get(w);W.outputColorSpace=N.outputColorSpace,W.batching=N.batching,W.batchingColor=N.batchingColor,W.instancing=N.instancing,W.instancingColor=N.instancingColor,W.instancingMorph=N.instancingMorph,W.skinning=N.skinning,W.morphTargets=N.morphTargets,W.morphNormals=N.morphNormals,W.morphColors=N.morphColors,W.morphTargetsCount=N.morphTargetsCount,W.numClippingPlanes=N.numClippingPlanes,W.numIntersection=N.numClipIntersection,W.vertexAlphas=N.vertexAlphas,W.vertexTangents=N.vertexTangents,W.toneMapping=N.toneMapping}function ff(w,N){if(w.length===0)return null;if(w.length===1)return w[0].texture!==null?w[0]:null;b.setFromMatrixPosition(N.matrixWorld);for(let W=0,z=w.length;W<z;W++){const G=w[W];if(G.texture!==null&&G.boundingBox.containsPoint(b))return G}return null}function pf(w,N,W,z,G){N.isScene!==!0&&(N=St),Z.resetTextureUnits();const we=N.fog,Re=z.isMeshStandardMaterial||z.isMeshLambertMaterial||z.isMeshPhongMaterial?N.environment:null,Me=ne===null?R.outputColorSpace:ne.isXRRenderTarget===!0?ne.texture.colorSpace:rt.workingColorSpace,De=z.isMeshStandardMaterial||z.isMeshLambertMaterial&&!z.envMap||z.isMeshPhongMaterial&&!z.envMap,Oe=de.get(z.envMap||Re,De),Ze=z.vertexColors===!0&&!!W.attributes.color&&W.attributes.color.itemSize===4,et=!!W.attributes.tangent&&(!!z.normalMap||z.anisotropy>0),Be=!!W.morphAttributes.position,bt=!!W.morphAttributes.normal,Nt=!!W.morphAttributes.color;let Dt=Hn;z.toneMapped&&(ne===null||ne.isXRRenderTarget===!0)&&(Dt=R.toneMapping);const yt=W.morphAttributes.position||W.morphAttributes.normal||W.morphAttributes.color,qt=yt!==void 0?yt.length:0,Ae=V.get(z),cn=y.state.lights;if(Pe===!0&&(We===!0||w!==xe)){const Tt=w===xe&&z.id===re;Ge.setState(z,w,Tt)}let lt=!1;z.version===Ae.__version?(Ae.needsLights&&Ae.lightsStateVersion!==cn.state.version||Ae.outputColorSpace!==Me||G.isBatchedMesh&&Ae.batching===!1||!G.isBatchedMesh&&Ae.batching===!0||G.isBatchedMesh&&Ae.batchingColor===!0&&G.colorTexture===null||G.isBatchedMesh&&Ae.batchingColor===!1&&G.colorTexture!==null||G.isInstancedMesh&&Ae.instancing===!1||!G.isInstancedMesh&&Ae.instancing===!0||G.isSkinnedMesh&&Ae.skinning===!1||!G.isSkinnedMesh&&Ae.skinning===!0||G.isInstancedMesh&&Ae.instancingColor===!0&&G.instanceColor===null||G.isInstancedMesh&&Ae.instancingColor===!1&&G.instanceColor!==null||G.isInstancedMesh&&Ae.instancingMorph===!0&&G.morphTexture===null||G.isInstancedMesh&&Ae.instancingMorph===!1&&G.morphTexture!==null||Ae.envMap!==Oe||z.fog===!0&&Ae.fog!==we||Ae.numClippingPlanes!==void 0&&(Ae.numClippingPlanes!==Ge.numPlanes||Ae.numIntersection!==Ge.numIntersection)||Ae.vertexAlphas!==Ze||Ae.vertexTangents!==et||Ae.morphTargets!==Be||Ae.morphNormals!==bt||Ae.morphColors!==Nt||Ae.toneMapping!==Dt||Ae.morphTargetsCount!==qt||!!Ae.lightProbeGrid!=y.state.lightProbeGridArray.length>0)&&(lt=!0):(lt=!0,Ae.__version=z.version);let gn=Ae.currentProgram;lt===!0&&(gn=br(z,N,G),L&&z.isNodeMaterial&&L.onUpdateProgram(z,gn,Ae));let kn=!1,li=!1,Qi=!1;const Mt=gn.getUniforms(),Ut=Ae.uniforms;if(v.useProgram(gn.program)&&(kn=!0,li=!0,Qi=!0),z.id!==re&&(re=z.id,li=!0),Ae.needsLights){const Tt=ff(y.state.lightProbeGridArray,G);Ae.lightProbeGrid!==Tt&&(Ae.lightProbeGrid=Tt,li=!0)}if(kn||xe!==w){v.buffers.depth.getReversed()&&w.reversedDepth!==!0&&(w._reversedDepth=!0,w.updateProjectionMatrix()),Mt.setValue(I,"projectionMatrix",w.projectionMatrix),Mt.setValue(I,"viewMatrix",w.matrixWorldInverse);const di=Mt.map.cameraPosition;di!==void 0&&di.setValue(I,ft.setFromMatrixPosition(w.matrixWorld)),A.logarithmicDepthBuffer&&Mt.setValue(I,"logDepthBufFC",2/(Math.log(w.far+1)/Math.LN2)),(z.isMeshPhongMaterial||z.isMeshToonMaterial||z.isMeshLambertMaterial||z.isMeshBasicMaterial||z.isMeshStandardMaterial||z.isShaderMaterial)&&Mt.setValue(I,"isOrthographic",w.isOrthographicCamera===!0),xe!==w&&(xe=w,li=!0,Qi=!0)}if(Ae.needsLights&&(cn.state.directionalShadowMap.length>0&&Mt.setValue(I,"directionalShadowMap",cn.state.directionalShadowMap,Z),cn.state.spotShadowMap.length>0&&Mt.setValue(I,"spotShadowMap",cn.state.spotShadowMap,Z),cn.state.pointShadowMap.length>0&&Mt.setValue(I,"pointShadowMap",cn.state.pointShadowMap,Z)),G.isSkinnedMesh){Mt.setOptional(I,G,"bindMatrix"),Mt.setOptional(I,G,"bindMatrixInverse");const Tt=G.skeleton;Tt&&(Tt.boneTexture===null&&Tt.computeBoneTexture(),Mt.setValue(I,"boneTexture",Tt.boneTexture,Z))}G.isBatchedMesh&&(Mt.setOptional(I,G,"batchingTexture"),Mt.setValue(I,"batchingTexture",G._matricesTexture,Z),Mt.setOptional(I,G,"batchingIdTexture"),Mt.setValue(I,"batchingIdTexture",G._indirectTexture,Z),Mt.setOptional(I,G,"batchingColorTexture"),G._colorsTexture!==null&&Mt.setValue(I,"batchingColorTexture",G._colorsTexture,Z));const ci=W.morphAttributes;if((ci.position!==void 0||ci.normal!==void 0||ci.color!==void 0)&&D.update(G,W,gn),(li||Ae.receiveShadow!==G.receiveShadow)&&(Ae.receiveShadow=G.receiveShadow,Mt.setValue(I,"receiveShadow",G.receiveShadow)),(z.isMeshStandardMaterial||z.isMeshLambertMaterial||z.isMeshPhongMaterial)&&z.envMap===null&&N.environment!==null&&(Ut.envMapIntensity.value=N.environmentIntensity),Ut.dfgLUT!==void 0&&(Ut.dfgLUT.value=gx()),li){if(Mt.setValue(I,"toneMappingExposure",R.toneMappingExposure),Ae.needsLights&&mf(Ut,Qi),we&&z.fog===!0&&ke.refreshFogUniforms(Ut,we),ke.refreshMaterialUniforms(Ut,z,$,ee,y.state.transmissionRenderTarget[w.id]),Ae.needsLights&&Ae.lightProbeGrid){const Tt=Ae.lightProbeGrid;Ut.probesSH.value=Tt.texture,Ut.probesMin.value.copy(Tt.boundingBox.min),Ut.probesMax.value.copy(Tt.boundingBox.max),Ut.probesResolution.value.copy(Tt.resolution)}ba.upload(I,Fc(Ae),Ut,Z)}if(z.isShaderMaterial&&z.uniformsNeedUpdate===!0&&(ba.upload(I,Fc(Ae),Ut,Z),z.uniformsNeedUpdate=!1),z.isSpriteMaterial&&Mt.setValue(I,"center",G.center),Mt.setValue(I,"modelViewMatrix",G.modelViewMatrix),Mt.setValue(I,"normalMatrix",G.normalMatrix),Mt.setValue(I,"modelMatrix",G.matrixWorld),z.uniformsGroups!==void 0){const Tt=z.uniformsGroups;for(let di=0,ji=Tt.length;di<ji;di++){const Oc=Tt[di];se.update(Oc,gn),se.bind(Oc,gn)}}return gn}function mf(w,N){w.ambientLightColor.needsUpdate=N,w.lightProbe.needsUpdate=N,w.directionalLights.needsUpdate=N,w.directionalLightShadows.needsUpdate=N,w.pointLights.needsUpdate=N,w.pointLightShadows.needsUpdate=N,w.spotLights.needsUpdate=N,w.spotLightShadows.needsUpdate=N,w.rectAreaLights.needsUpdate=N,w.hemisphereLights.needsUpdate=N}function gf(w){return w.isMeshLambertMaterial||w.isMeshToonMaterial||w.isMeshPhongMaterial||w.isMeshStandardMaterial||w.isShadowMaterial||w.isShaderMaterial&&w.lights===!0}this.getActiveCubeFace=function(){return Y},this.getActiveMipmapLevel=function(){return K},this.getRenderTarget=function(){return ne},this.setRenderTargetTextures=function(w,N,W){const z=V.get(w);z.__autoAllocateDepthBuffer=w.resolveDepthBuffer===!1,z.__autoAllocateDepthBuffer===!1&&(z.__useRenderToTexture=!1),V.get(w.texture).__webglTexture=N,V.get(w.depthTexture).__webglTexture=z.__autoAllocateDepthBuffer?void 0:W,z.__hasExternalTextures=!0},this.setRenderTargetFramebuffer=function(w,N){const W=V.get(w);W.__webglFramebuffer=N,W.__useDefaultFramebuffer=N===void 0},this.setRenderTarget=function(w,N=0,W=0){ne=w,Y=N,K=W;let z=null,G=!1,we=!1;if(w){const Me=V.get(w);if(Me.__useDefaultFramebuffer!==void 0){v.bindFramebuffer(I.FRAMEBUFFER,Me.__webglFramebuffer),Se.copy(w.viewport),Ce.copy(w.scissor),H=w.scissorTest,v.viewport(Se),v.scissor(Ce),v.setScissorTest(H),re=-1;return}else if(Me.__webglFramebuffer===void 0)Z.setupRenderTarget(w);else if(Me.__hasExternalTextures)Z.rebindTextures(w,V.get(w.texture).__webglTexture,V.get(w.depthTexture).__webglTexture);else if(w.depthBuffer){const Ze=w.depthTexture;if(Me.__boundDepthTexture!==Ze){if(Ze!==null&&V.has(Ze)&&(w.width!==Ze.image.width||w.height!==Ze.image.height))throw new Error("THREE.WebGLRenderer: Attached DepthTexture is initialized to the incorrect size.");Z.setupDepthRenderbuffer(w)}}const De=w.texture;(De.isData3DTexture||De.isDataArrayTexture||De.isCompressedArrayTexture)&&(we=!0);const Oe=V.get(w).__webglFramebuffer;w.isWebGLCubeRenderTarget?(Array.isArray(Oe[N])?z=Oe[N][W]:z=Oe[N],G=!0):w.samples>0&&Z.useMultisampledRTT(w)===!1?z=V.get(w).__webglMultisampledFramebuffer:Array.isArray(Oe)?z=Oe[W]:z=Oe,Se.copy(w.viewport),Ce.copy(w.scissor),H=w.scissorTest}else Se.copy(le).multiplyScalar($).floor(),Ce.copy(ae).multiplyScalar($).floor(),H=Ne;if(W!==0&&(z=B),v.bindFramebuffer(I.FRAMEBUFFER,z)&&v.drawBuffers(w,z),v.viewport(Se),v.scissor(Ce),v.setScissorTest(H),G){const Me=V.get(w.texture);I.framebufferTexture2D(I.FRAMEBUFFER,I.COLOR_ATTACHMENT0,I.TEXTURE_CUBE_MAP_POSITIVE_X+N,Me.__webglTexture,W)}else if(we){const Me=N;for(let De=0;De<w.textures.length;De++){const Oe=V.get(w.textures[De]);I.framebufferTextureLayer(I.FRAMEBUFFER,I.COLOR_ATTACHMENT0+De,Oe.__webglTexture,W,Me)}}else if(w!==null&&W!==0){const Me=V.get(w.texture);I.framebufferTexture2D(I.FRAMEBUFFER,I.COLOR_ATTACHMENT0,I.TEXTURE_2D,Me.__webglTexture,W)}re=-1},this.readRenderTargetPixels=function(w,N,W,z,G,we,Re,Me=0){if(!(w&&w.isWebGLRenderTarget)){st("WebGLRenderer.readRenderTargetPixels: renderTarget is not THREE.WebGLRenderTarget.");return}let De=V.get(w).__webglFramebuffer;if(w.isWebGLCubeRenderTarget&&Re!==void 0&&(De=De[Re]),De){v.bindFramebuffer(I.FRAMEBUFFER,De);try{const Oe=w.textures[Me],Ze=Oe.format,et=Oe.type;if(w.textures.length>1&&I.readBuffer(I.COLOR_ATTACHMENT0+Me),!A.textureFormatReadable(Ze)){st("WebGLRenderer.readRenderTargetPixels: renderTarget is not in RGBA or implementation defined format.");return}if(!A.textureTypeReadable(et)){st("WebGLRenderer.readRenderTargetPixels: renderTarget is not in UnsignedByteType or implementation defined type.");return}N>=0&&N<=w.width-z&&W>=0&&W<=w.height-G&&I.readPixels(N,W,z,G,ve.convert(Ze),ve.convert(et),we)}finally{const Oe=ne!==null?V.get(ne).__webglFramebuffer:null;v.bindFramebuffer(I.FRAMEBUFFER,Oe)}}},this.readRenderTargetPixelsAsync=async function(w,N,W,z,G,we,Re,Me=0){if(!(w&&w.isWebGLRenderTarget))throw new Error("THREE.WebGLRenderer.readRenderTargetPixels: renderTarget is not THREE.WebGLRenderTarget.");let De=V.get(w).__webglFramebuffer;if(w.isWebGLCubeRenderTarget&&Re!==void 0&&(De=De[Re]),De)if(N>=0&&N<=w.width-z&&W>=0&&W<=w.height-G){v.bindFramebuffer(I.FRAMEBUFFER,De);const Oe=w.textures[Me],Ze=Oe.format,et=Oe.type;if(w.textures.length>1&&I.readBuffer(I.COLOR_ATTACHMENT0+Me),!A.textureFormatReadable(Ze))throw new Error("THREE.WebGLRenderer.readRenderTargetPixelsAsync: renderTarget is not in RGBA or implementation defined format.");if(!A.textureTypeReadable(et))throw new Error("THREE.WebGLRenderer.readRenderTargetPixelsAsync: renderTarget is not in UnsignedByteType or implementation defined type.");const Be=I.createBuffer();I.bindBuffer(I.PIXEL_PACK_BUFFER,Be),I.bufferData(I.PIXEL_PACK_BUFFER,we.byteLength,I.STREAM_READ),I.readPixels(N,W,z,G,ve.convert(Ze),ve.convert(et),0);const bt=ne!==null?V.get(ne).__webglFramebuffer:null;v.bindFramebuffer(I.FRAMEBUFFER,bt);const Nt=I.fenceSync(I.SYNC_GPU_COMMANDS_COMPLETE,0);return I.flush(),await vp(I,Nt,4),I.bindBuffer(I.PIXEL_PACK_BUFFER,Be),I.getBufferSubData(I.PIXEL_PACK_BUFFER,0,we),I.deleteBuffer(Be),I.deleteSync(Nt),we}else throw new Error("THREE.WebGLRenderer.readRenderTargetPixelsAsync: requested read bounds are out of range.")},this.copyFramebufferToTexture=function(w,N=null,W=0){const z=Math.pow(2,-W),G=Math.floor(w.image.width*z),we=Math.floor(w.image.height*z),Re=N!==null?N.x:0,Me=N!==null?N.y:0;Z.setTexture2D(w,0),I.copyTexSubImage2D(I.TEXTURE_2D,W,0,0,Re,Me,G,we),v.unbindTexture()},this.copyTextureToTexture=function(w,N,W=null,z=null,G=0,we=0){let Re,Me,De,Oe,Ze,et,Be,bt,Nt;const Dt=w.isCompressedTexture?w.mipmaps[we]:w.image;if(W!==null)Re=W.max.x-W.min.x,Me=W.max.y-W.min.y,De=W.isBox3?W.max.z-W.min.z:1,Oe=W.min.x,Ze=W.min.y,et=W.isBox3?W.min.z:0;else{const Ut=Math.pow(2,-G);Re=Math.floor(Dt.width*Ut),Me=Math.floor(Dt.height*Ut),w.isDataArrayTexture?De=Dt.depth:w.isData3DTexture?De=Math.floor(Dt.depth*Ut):De=1,Oe=0,Ze=0,et=0}z!==null?(Be=z.x,bt=z.y,Nt=z.z):(Be=0,bt=0,Nt=0);const yt=ve.convert(N.format),qt=ve.convert(N.type);let Ae;N.isData3DTexture?(Z.setTexture3D(N,0),Ae=I.TEXTURE_3D):N.isDataArrayTexture||N.isCompressedArrayTexture?(Z.setTexture2DArray(N,0),Ae=I.TEXTURE_2D_ARRAY):(Z.setTexture2D(N,0),Ae=I.TEXTURE_2D),v.activeTexture(I.TEXTURE0),v.pixelStorei(I.UNPACK_FLIP_Y_WEBGL,N.flipY),v.pixelStorei(I.UNPACK_PREMULTIPLY_ALPHA_WEBGL,N.premultiplyAlpha),v.pixelStorei(I.UNPACK_ALIGNMENT,N.unpackAlignment);const cn=v.getParameter(I.UNPACK_ROW_LENGTH),lt=v.getParameter(I.UNPACK_IMAGE_HEIGHT),gn=v.getParameter(I.UNPACK_SKIP_PIXELS),kn=v.getParameter(I.UNPACK_SKIP_ROWS),li=v.getParameter(I.UNPACK_SKIP_IMAGES);v.pixelStorei(I.UNPACK_ROW_LENGTH,Dt.width),v.pixelStorei(I.UNPACK_IMAGE_HEIGHT,Dt.height),v.pixelStorei(I.UNPACK_SKIP_PIXELS,Oe),v.pixelStorei(I.UNPACK_SKIP_ROWS,Ze),v.pixelStorei(I.UNPACK_SKIP_IMAGES,et);const Qi=w.isDataArrayTexture||w.isData3DTexture,Mt=N.isDataArrayTexture||N.isData3DTexture;if(w.isDepthTexture){const Ut=V.get(w),ci=V.get(N),Tt=V.get(Ut.__renderTarget),di=V.get(ci.__renderTarget);v.bindFramebuffer(I.READ_FRAMEBUFFER,Tt.__webglFramebuffer),v.bindFramebuffer(I.DRAW_FRAMEBUFFER,di.__webglFramebuffer);for(let ji=0;ji<De;ji++)Qi&&(I.framebufferTextureLayer(I.READ_FRAMEBUFFER,I.COLOR_ATTACHMENT0,V.get(w).__webglTexture,G,et+ji),I.framebufferTextureLayer(I.DRAW_FRAMEBUFFER,I.COLOR_ATTACHMENT0,V.get(N).__webglTexture,we,Nt+ji)),I.blitFramebuffer(Oe,Ze,Re,Me,Be,bt,Re,Me,I.DEPTH_BUFFER_BIT,I.NEAREST);v.bindFramebuffer(I.READ_FRAMEBUFFER,null),v.bindFramebuffer(I.DRAW_FRAMEBUFFER,null)}else if(G!==0||w.isRenderTargetTexture||V.has(w)){const Ut=V.get(w),ci=V.get(N);v.bindFramebuffer(I.READ_FRAMEBUFFER,q),v.bindFramebuffer(I.DRAW_FRAMEBUFFER,O);for(let Tt=0;Tt<De;Tt++)Qi?I.framebufferTextureLayer(I.READ_FRAMEBUFFER,I.COLOR_ATTACHMENT0,Ut.__webglTexture,G,et+Tt):I.framebufferTexture2D(I.READ_FRAMEBUFFER,I.COLOR_ATTACHMENT0,I.TEXTURE_2D,Ut.__webglTexture,G),Mt?I.framebufferTextureLayer(I.DRAW_FRAMEBUFFER,I.COLOR_ATTACHMENT0,ci.__webglTexture,we,Nt+Tt):I.framebufferTexture2D(I.DRAW_FRAMEBUFFER,I.COLOR_ATTACHMENT0,I.TEXTURE_2D,ci.__webglTexture,we),G!==0?I.blitFramebuffer(Oe,Ze,Re,Me,Be,bt,Re,Me,I.COLOR_BUFFER_BIT,I.NEAREST):Mt?I.copyTexSubImage3D(Ae,we,Be,bt,Nt+Tt,Oe,Ze,Re,Me):I.copyTexSubImage2D(Ae,we,Be,bt,Oe,Ze,Re,Me);v.bindFramebuffer(I.READ_FRAMEBUFFER,null),v.bindFramebuffer(I.DRAW_FRAMEBUFFER,null)}else Mt?w.isDataTexture||w.isData3DTexture?I.texSubImage3D(Ae,we,Be,bt,Nt,Re,Me,De,yt,qt,Dt.data):N.isCompressedArrayTexture?I.compressedTexSubImage3D(Ae,we,Be,bt,Nt,Re,Me,De,yt,Dt.data):I.texSubImage3D(Ae,we,Be,bt,Nt,Re,Me,De,yt,qt,Dt):w.isDataTexture?I.texSubImage2D(I.TEXTURE_2D,we,Be,bt,Re,Me,yt,qt,Dt.data):w.isCompressedTexture?I.compressedTexSubImage2D(I.TEXTURE_2D,we,Be,bt,Dt.width,Dt.height,yt,Dt.data):I.texSubImage2D(I.TEXTURE_2D,we,Be,bt,Re,Me,yt,qt,Dt);v.pixelStorei(I.UNPACK_ROW_LENGTH,cn),v.pixelStorei(I.UNPACK_IMAGE_HEIGHT,lt),v.pixelStorei(I.UNPACK_SKIP_PIXELS,gn),v.pixelStorei(I.UNPACK_SKIP_ROWS,kn),v.pixelStorei(I.UNPACK_SKIP_IMAGES,li),we===0&&N.generateMipmaps&&I.generateMipmap(Ae),v.unbindTexture()},this.initRenderTarget=function(w){V.get(w).__webglFramebuffer===void 0&&Z.setupRenderTarget(w)},this.initTexture=function(w){w.isCubeTexture?Z.setTextureCube(w,0):w.isData3DTexture?Z.setTexture3D(w,0):w.isDataArrayTexture||w.isCompressedArrayTexture?Z.setTexture2DArray(w,0):Z.setTexture2D(w,0),v.unbindTexture()},this.resetState=function(){Y=0,K=0,ne=null,v.reset(),Ee.reset()},typeof __THREE_DEVTOOLS__<"u"&&__THREE_DEVTOOLS__.dispatchEvent(new CustomEvent("observe",{detail:this}))}get coordinateSystem(){return Vn}get outputColorSpace(){return this._outputColorSpace}set outputColorSpace(e){this._outputColorSpace=e;const t=this.getContext();t.drawingBufferColorSpace=rt._getDrawingBufferColorSpace(e),t.unpackColorSpace=rt._getUnpackColorSpace()}}function Ah(){var n;try{const e=document.createElement("canvas").getContext("webgl2");return(n=e==null?void 0:e.getExtension("WEBGL_lose_context"))==null||n.loseContext(),!!e}catch{return!1}}class iM{constructor(e,{ortho:t=!1,fov:i=40,dprCap:s=1.75}={}){this.host=e,this.ortho=t,this.visible=!0,this.dirty=!0,this.lost=!1,this.canvas=document.createElement("canvas"),this.canvas.setAttribute("role","img"),this.renderer=new _x({canvas:this.canvas,antialias:!0,alpha:!0,powerPreference:"low-power"}),e.appendChild(this.canvas),this.renderer.setPixelRatio(Math.min(window.devicePixelRatio||1,s)),this.renderer.setClearColor(0,0),this.scene=new Kp,this.camera=t?new Ja(-1,1,1,-1,-50,50):new yn(i,1,.1,400),this.disposables=[],this.canvas.addEventListener("webglcontextlost",r=>{r.preventDefault(),this.lost=!0,this.onLost&&this.onLost()}),this.canvas.addEventListener("webglcontextrestored",()=>{this.lost=!1,this.dirty=!0}),this.ro=new ResizeObserver(()=>this.resize()),this.ro.observe(e),this.io=new IntersectionObserver(r=>{this.visible=r[r.length-1].isIntersecting,this.visible&&(this.dirty=!0)}),this.io.observe(e),this.resize()}track(e){return this.disposables.push(e),e}resize(){const e=Math.max(1,this.host.clientWidth),t=Math.max(1,this.host.clientHeight);this.w=e,this.h=t,(this.canvas.width!==Math.floor(e*this.renderer.getPixelRatio())||this.canvas.height!==Math.floor(t*this.renderer.getPixelRatio()))&&this.renderer.setSize(e,t,!1),this.canvas.style.width="100%",this.canvas.style.height="100%",this.ortho||(this.camera.aspect=e/t,this.camera.updateProjectionMatrix()),this.onResize&&this.onResize(e,t),this.dirty=!0}render(){this.visible&&!this.lost&&this.renderer.render(this.scene,this.camera)}dispose(){this.ro.disconnect(),this.io.disconnect(),this.scene.traverse(e=>{e.isInstancedMesh&&e.dispose(),e.geometry&&e.geometry.dispose(),e.material&&(Array.isArray(e.material)?e.material:[e.material]).forEach(t=>t.dispose())});for(const e of this.disposables)e.dispose&&e.dispose();this.renderer.dispose(),this.renderer.forceContextLoss(),this.canvas.remove()}}const _c="netclaw.edge.viz.layout.v1",vx=["s","m","l"],Ch=["locked","dynamic","manual"];function xx(n,e){const t={v:1,mode:"locked",order:e.slice(),sizes:{}};let i=null;try{i=n&&n.getItem(_c)}catch{i=null}if(!i)return t;try{const s=JSON.parse(i);if(!s||s.v!==1)return t;if(Ch.includes(s.mode)&&(t.mode=s.mode),Array.isArray(s.order)){const r=new Set,a=[];for(const o of s.order)e.includes(o)&&!r.has(o)&&(r.add(o),a.push(o));for(const o of e)r.has(o)||a.push(o);t.order=a}if(s.sizes&&typeof s.sizes=="object")for(const[r,a]of Object.entries(s.sizes))e.includes(r)&&vx.includes(a)&&(t.sizes[r]=a)}catch{}return t}function bx(n,e){try{return n&&n.setItem(_c,JSON.stringify({v:1,mode:e.mode,order:e.order,sizes:e.sizes})),!0}catch{return!1}}function nu(n,e,t){const i=n.filter(s=>s!==e);return i.splice(Math.max(0,Math.min(t,i.length)),0,e),i}class yx{constructor(e,t,{storage:i,onResize:s}={}){this.grid=e,this.defs=t,this.ids=t.map(r=>r.id),this.onResize=s||(()=>{});try{this.storage=i===void 0?window.localStorage:i,this.storage&&this.storage.getItem(_c)}catch{this.storage=null}this.st=xx(this.storage,this.ids),this.cards={},this.sig={},this.lastMove=0,this.drag=null;for(const r of t){const a=document.getElementById(r.card);a&&(this.cards[r.id]=a,this.decorate(a,r))}this.live=document.getElementById("layout-live"),this.bar(),this.apply()}persist(){bx(this.storage,this.st)}defSize(e){return this.defs.find(t=>t.id===e).size}sizeOf(e){return this.st.sizes[e]||this.defSize(e)}say(e){this.live&&(this.live.textContent=e)}decorate(e,t){e.dataset.panel=t.id;const i=document.createElement("div");i.className="ptools";const s=(o,l,c,d)=>{const f=document.createElement("button");return f.type="button",f.textContent=o,f.title=l,f.setAttribute("aria-label",`${l}: ${t.title}`),d&&(f.className=d),f.addEventListener("click",c),i.appendChild(f),f};s("S","Small",()=>this.setSize(t.id,"s")),s("M","Medium",()=>this.setSize(t.id,"m")),s("L","Large",()=>this.setSize(t.id,"l")),s("◀","Move earlier",()=>this.step(t.id,-1),"mv"),s("▶","Move later",()=>this.step(t.id,1),"mv");const r=s("⠿","Drag to reorder",()=>{},"grip");r.draggable=!0,r.addEventListener("dragstart",o=>{if(this.st.mode!=="manual"){o.preventDefault();return}this.drag=t.id,e.classList.add("dragging");try{o.dataTransfer.setData("text/plain",t.id),o.dataTransfer.effectAllowed="move"}catch{}}),r.addEventListener("dragend",()=>{this.drag=null,e.classList.remove("dragging"),this.grid.querySelectorAll(".dropt").forEach(o=>o.classList.remove("dropt"))}),e.addEventListener("dragover",o=>{this.drag&&this.drag!==t.id&&(o.preventDefault(),e.classList.add("dropt"))}),e.addEventListener("dragleave",()=>e.classList.remove("dropt")),e.addEventListener("drop",o=>{o.preventDefault(),e.classList.remove("dropt"),this.drag&&this.drag!==t.id&&this.reorder(this.drag,this.st.order.indexOf(t.id)),this.drag=null});const a=e.querySelector("h2");a?a.after(i):e.prepend(i)}bar(){const e=document.getElementById("layout-mode"),t=document.getElementById("layout-reset");e&&(e.value=this.st.mode==="dynamic"?"dynamic":this.st.mode==="manual"?"manual":"locked",e.addEventListener("change",()=>this.setMode(e.value))),t&&t.addEventListener("click",()=>this.reset());const i=document.getElementById("layout-warn");i&&!this.storage&&(i.hidden=!1,i.textContent="Layout cannot be saved in this browser (storage unavailable); changes last until you reload.")}setMode(e){Ch.includes(e)&&(this.st.mode=e,this.persist(),this.apply(),this.say(`Layout mode: ${e}`))}setSize(e,t){if(this.st.mode==="locked"){this.say("Layout is locked. Choose Manual or Dynamic mode to change it.");return}this.st.sizes[e]=t,this.persist(),this.apply(),this.say(`${e} size ${t}`)}step(e,t){if(this.st.mode!=="manual"){this.say(this.st.mode==="locked"?"Layout is locked.":"Dynamic mode orders the panels itself; switch to Manual to move them.");return}this.reorder(e,this.st.order.indexOf(e)+t)}reorder(e,t){this.st.order=nu(this.st.order,e,t),this.persist(),this.apply(),this.say(`${e} is now panel ${this.st.order.indexOf(e)+1} of ${this.ids.length}`)}reset(){this.st={v:1,mode:"locked",order:this.ids.slice(),sizes:{}},this.persist();const e=document.getElementById("layout-mode");e&&(e.value="locked"),this.apply(),this.say("Layout reset to default")}apply(){const e=document.getElementById("layout-mode");e&&(e.value=this.st.mode),this.grid.dataset.layout=this.st.mode;for(const t of this.st.order){const i=this.cards[t];i&&(this.grid.appendChild(i),i.classList.remove("w4","w6","w12"),i.classList.add({s:"w4",m:"w6",l:"w12"}[this.sizeOf(t)]),i.querySelectorAll(".ptools button").forEach(s=>{s.disabled=this.st.mode==="locked",(s.classList.contains("mv")||s.classList.contains("grip"))&&(s.disabled=this.st.mode!=="manual")}))}requestAnimationFrame(()=>this.onResize())}note(e,t=Date.now()){const i=[];for(const r of this.defs){if(!(r.id in e))continue;const a=e[r.id];this.sig[r.id]!==void 0&&this.sig[r.id]!==a&&i.push(r.id),this.sig[r.id]=a}if(this.st.mode!=="dynamic"||!i.length||t-this.lastMove<4e3)return null;const s=i[0];return this.st.order[0]===s?(this.flash(s),this.lastMove=t,s):(this.st.order=nu(this.st.order,s,0),this.lastMove=t,this.persist(),this.apply(),this.flash(s),s)}flash(e){const t=this.cards[e];t&&(t.classList.remove("flash"),t.offsetWidth,t.classList.add("flash"),setTimeout(()=>t.classList.remove("flash"),1600))}}const Wl={up:"up",down:"down",unknown:"unknown"},$n={bgp:{label:"BGP",short:"B"},ospf:{label:"OSPF",short:"O"},eigrp:{label:"EIGRP",short:"E"},isis:{label:"IS-IS",short:"I"},lldp:{label:"LLDP",short:"L"},cdp:{label:"CDP",short:"C"},hsrp:{label:"HSRP",short:"H"},vrrp:{label:"VRRP",short:"V"}},Xl={"172.31.254.3":{key:"frr",label:"FRR",kind:"frr",note:"172.31.254.3"},"172.31.254.2":{key:"border",label:"Border",kind:"border",note:"172.31.254.2"}};function ti(n){return n==null||!Number.isFinite(n)||n<0?null:(n=Math.round(n),n<90?`${n}s`:n<5400?`${Math.round(n/60)}m`:n<172800?`${Math.floor(n/3600)}h${String(Math.round(n%3600/60)).padStart(2,"0")}m`:`${Math.floor(n/86400)}d${Math.floor(n%86400/3600)}h`)}function na(n){const e=ti(n.uptime_s),t=ti(n.hold_remaining_s??n.ttl_s??n.holdtime);return e?`up ${e}`:t?`uptime not reported · hold ${t}`:"uptime not reported"}const Mx=n=>{const e=[];for(const[t,i]of Object.entries(n||{}))for(const s of i&&i.multi||[i])e.push([t,s]);return e};function Rh({protocols:n,vrf:e,cdp:t,fhrp:i}={}){var u,g;const s=new Map,r=[],a=[],o={key:"switch",label:"Switch",kind:"switch",note:"this Catalyst"};s.set("switch",o);const l=(p,_,m={})=>{const h=Xl[p],S=h?h.key:m.vrf?`${m.vrf}:${p}`:p;return s.has(S)||s.set(S,h?{...h}:{key:S,label:_||p,kind:m.vrf?"vrfpeer":"peer",note:p,...m}),S},c=(p,_,m,h,S,M)=>r.push({id:`${p}|${_}|${r.length}`,a:"switch",b:p,proto:_,state:m,detail:h,timing:S,...M?{iface:M}:{}});let d=!1;if(n&&n.available!==!1){d=!0;for(const[_,m]of Mx(n.protocols)){const h=$n[_]?_:null;if(h){if(!m||m.error||!Array.isArray(m.neighbours)){a.push({proto:h,label:m&&m.name||$n[h].label,state:"unknown",text:`not readable: ${m&&m.error||"no data"}`});continue}a.push({proto:h,label:m.name||$n[h].label,state:m.total&&m.up===m.total?"up":m.total?"down":"unknown",text:m.total?`${m.up}/${m.total} neighbours up`:"readable, no neighbours"});for(const S of m.neighbours){const M=S.address||S.id,b=l(M,S.name||S.id);c(b,h,S.up===!0?"up":S.up===!1?"down":"unknown",`${m.name||$n[h].label} neighbour ${S.id}${S.address&&S.address!==S.id?` (${S.address})`:""}: ${S.state||"state not reported"}${S.interface?` on ${S.interface}`:""}`,na(S),S.interface)}}}const p=n.lldp;if(p)if(p.error||p.enabled==null)a.push({proto:"lldp",label:"LLDP",state:"unknown",text:`not readable: ${p.error||"no data"}`});else if(!p.enabled)a.push({proto:"lldp",label:"LLDP",state:"unknown",text:"LLDP is not enabled on the switch"});else{a.push({proto:"lldp",label:"LLDP",state:(p.neighbours||[]).length?"up":"unknown",text:`${(p.neighbours||[]).length} neighbours learned`});for(const _ of p.neighbours||[]){const m=l(_.mgmt||_.system||_.chassis||_.port_id,_.system||_.mgmt||_.chassis);c(m,"lldp","up",`LLDP neighbour ${_.system||_.chassis||"?"} on ${_.local_if}, remote port ${_.port_id||"?"}`,na(_),_.local_if)}}}if(t)if(t.available===!1)a.push({proto:"cdp",label:"CDP",state:"unknown",text:`not readable: ${t.error||"no data"}`});else if(t.running===!1)a.push({proto:"cdp",label:"CDP",state:"unknown",text:"CDP is not running on the switch"});else{d=!0,a.push({proto:"cdp",label:"CDP",state:(t.neighbors||[]).length?"up":"unknown",text:`${(t.neighbors||[]).length} neighbours learned`});for(const p of t.neighbors||[]){const _=l(p.ip||p.device,p.device);c(_,"cdp","up",`CDP neighbour ${p.device} on ${p.local||"?"}, remote port ${p.remote||"?"}${p.platform?`, ${p.platform}`:""}`,na(p),p.local)}}if(i&&i.available!==!1){d=!0;const p=i.switch||[],_=i.border||[],m=E=>E==="hsrp"?"active":"master",h=E=>E.group!=null?E.group:E.vrid;i.switch_error&&a.push({proto:"hsrp",label:"HSRP/VRRP",state:"unknown",text:`switch not readable: ${i.switch_error}`}),i.border_error&&a.push({proto:"hsrp",label:"Border",state:"unknown",text:i.border_error});const S=E=>{var y;return E.virtual_ip||((y=E.virtual_ips)==null?void 0:y[0])},M=(E,y)=>E.protocol===y.protocol&&h(E)===h(y)&&(!S(E)||!S(y)||S(E)===S(y)),b=p.map(E=>[E,_.find(y=>M(E,y))]);for(const E of _)p.some(y=>M(y,E))||b.push([null,E]);for(const[E,y]of b){const C=(E||y).protocol,x=h(E||y),T=[E,y].filter(B=>B&&B.state===m(C)).length,R=T===0&&(((u=y==null?void 0:y.active)==null?void 0:u.ip)||((g=y==null?void 0:y.master)==null?void 0:g.ip)),P=!E||!y||R||i.border_error?"unknown":T===1?"up":"down",L=`${E?`switch ${E.state}`:"switch: not in group"} · ${y?`Border ${y.state}`:"Border: not in group"}${T>1?" · TWO LEADERS":R?" · external leader reported":T===0&&E&&y?" · NO LEADER":""}`;a.push({proto:C,label:`${$n[C].label} ${x}`,state:P,text:L}),E&&y&&c(l(i.border_ip||"172.31.254.2","Border"),C,P,`${$n[C].label} group ${x} on ${E.interface||"?"}: ${L}`,`priority switch ${E.priority} / Border ${y.priority}`,E.interface)}}if(e&&e.available!==!1){d=!0;for(const p of e.vrfs||[])for(const _ of p.ospf||[]){if(_.error||!Array.isArray(_.neighbours)){a.push({proto:"ospf",label:`${_.name} (VRF ${p.name})`,state:"unknown",text:`not readable: ${_.error||"no data"}`});continue}a.push({proto:"ospf",label:`${_.name}`,state:_.total&&_.up===_.total?"up":_.total?"down":"unknown",text:_.total?`${_.up}/${_.total} neighbours up`:"readable, no neighbours"});for(const m of _.neighbours){const h=m.address||m.id,S=l(h,m.id,{vrf:p.name});c(S,"ospf",m.up===!0?"up":m.up===!1?"down":"unknown",`VRF ${p.name} OSPF neighbour ${m.id}: ${m.state||"state not reported"}${m.interface?` on ${m.interface}`:""}`,na(m),m.interface)}}}const f=new Map;for(const p of r){const _=p.b,m=f.get(_)||0;p.lane=m,f.set(_,m+1)}for(const p of r)p.lanes=f.get(p.b);return{nodes:[...s.values()],edges:r,status:a,present:d}}function Ph(n,e,t){const i=new Map,s=e/2,r=t/2,a=Math.min(e,t)*.38;i.set("switch",{x:s,y:r});const o=n.filter(c=>c.key!=="switch").sort((c,d)=>(c.kind==="frr"?-2:c.kind==="border"?-1:0)-(d.kind==="frr"?-2:d.kind==="border"?-1:0)||String(c.key).localeCompare(String(d.key))),l=o.length;return o.forEach((c,d)=>{const f=-Math.PI/2+d/Math.max(1,l)*Math.PI*2;i.set(c.key,{x:s+Math.cos(f)*a*1.35,y:r+Math.sin(f)*a})}),i}const Sx=[["hundredgige","hu"],["twentyfivegige","twe"],["fortygigabitethernet","fo"],["tengigabitethernet","te"],["gigabitethernet","gi"],["fastethernet","fa"],["appgigabitethernet","ap"],["port-channel","po"],["ethernet","et"],["management","mg"]];function ut(n){const t=String(n||"").trim().toLowerCase().replace(/\s+/g,"").match(/^([a-z][a-z-]*?)(\d[\d/.:]*)$/);if(!t)return null;let i=t[1];for(const[s,r]of Sx)if(i===s){i=r;break}return i==="tw"&&(i="twe"),i==="ten"&&(i="te"),i+t[2]}const iu={blocked:4,alternate:3,backup:3,root:2,designated:1};function Lh(n){const e={byPort:new Map,complete:!1,note:null,available:!1,running:null};if(!n||n.available===!1)return e.note=`no data: ${n&&n.error||"spanning-tree card unavailable"}`,e;if(e.available=!0,e.running=n.running!==!1,n.running===!1)return e.note="spanning tree is not running on this switch",e;const t=Array.isArray(n.ports)?n.ports:null;e.complete=!!t;const i=t||[...n.blocked||[],...(n.inconsistent||[]).map(s=>({vlan:s.vlan,port:s.port,role:"",state:"inconsistent",broken:s.type}))];for(const s of i){const r=ut(s.port);if(!r)continue;const a=String(s.state||"").toLowerCase(),o=String(s.role||"").toLowerCase(),l=a==="blocking"||a==="discarding"||a==="broken"||a==="inconsistent"||o==="alternate"||o==="backup"?"blocked":o==="root"?"root":o==="designated"?"designated":"other",c=e.byPort.get(r)||{port:s.port,role:o,state:a,kind:l,vlans:[],detail:[]};c.vlans.push(s.vlan),c.detail.push(`${s.vlan}: ${o||"role ?"} ${a||"state ?"}${s.broken?` (${s.broken})`:""}`),(iu[l]||0)>(iu[c.kind]||0)&&(c.kind=l,c.role=o,c.state=a),e.byPort.set(r,c)}return e.note=e.complete?`${e.byPort.size} ports with a spanning-tree role`:`the card reports only blocked/inconsistent ports (${e.byPort.size}); root and designated roles of other ports are not available, so they are left unmarked, not assumed healthy`,e}function vc(n,e){const t=new Map,i=[],s=(a,o,l,c)=>{const d=ut(a);if(!d||!o)return;const f=t.get(d)||{port:a,names:[],items:[]};f.names.includes(o)||f.names.push(o),f.items.push(`${l}: ${o}${c?` (${c})`:""}`),t.set(d,f)};if(!n||n.available===!1)i.push(`CDP: no data${n&&n.error?` (${n.error})`:""}`);else if(n.running===!1)i.push("CDP: not running");else for(const a of n.neighbors||[])s(a.local,a.device,"CDP",`remote port ${a.remote||"?"}`);const r=e&&e.available!==!1?e.lldp:null;if(!r)i.push(`LLDP: no data${e&&e.error?` (${e.error})`:""}`);else if(r.error||r.enabled==null)i.push(`LLDP: unreadable (${r.error||"no data"})`);else if(!r.enabled)i.push("LLDP: not enabled");else for(const a of r.neighbours||[])s(a.local_if,a.system||a.chassis||a.port_id,"LLDP",`remote port ${a.port_id||"?"}`);return{byPort:t,sources:i}}const wx=n=>n==null?"unknown":n>=95?"critical":n>=85?"warning":"ok",Ex=["ok","good","normal","green","present","on","ready","active","standby","member"];function su(n){const e=String(n??"").trim().toLowerCase();return e?e==="not present"?"absent":Ex.includes(e)?"ok":e==="unknown"?"unknown":"fault":"unknown"}function Tx(n){const e=String(n.state==null?"":n.state).trim().toUpperCase();return["RED","CRITICAL","SHUTDOWN"].includes(e)||n.red!=null&&n.value!=null&&n.value>=n.red?"critical":["YELLOW","WARNING","MAJOR","MINOR"].includes(e)||n.yellow!=null&&n.value!=null&&n.value>=n.yellow?"warning":["OK","GREEN","NORMAL"].includes(e)?"ok":"unknown"}function Dh(n){const e=n.value!=null&&Number.isFinite(n.value),t=n.yellow!=null&&n.red!=null&&n.red>n.yellow,i=Math.max(t?n.red*1.2:100,e?n.value*1.1:0,1),s=r=>Math.max(0,Math.min(1,r/i));return{known:e,hasBands:t,max:i,valueF:e?s(n.value):null,yellowF:t?s(n.yellow):null,redF:t?s(n.red):null,level:Tx(n)}}const _i=n=>n==null?"no data":n>=1e6?`${(n/1e6).toFixed(2)}M`:n>=1e3?`${(n/1e3).toFixed(1)}k`:String(Math.round(n)),ia=n=>n==null?"price unknown":`$${n<1?n.toFixed(3):n.toFixed(2)}`;function Ax(n){if(!n||n.available===!1)return{ok:!1,reason:n&&n.error||"no data"};const e=(n.hours||[]).map(r=>({h:r.h,in:r.in||0,out:r.out||0})),t=e.reduce((r,a)=>Math.max(r,a.in+a.out),0),i=(n.week_roles||[]).map(r=>({name:r.name,in:r.in,out:r.out,turns:r.turns,cost:r.cost==null?null:r.cost})),s=i.reduce((r,a)=>Math.max(r,a.cost||0),0);return{ok:!0,empty:!!n.empty||!t&&!i.length,hours:e,max:t,roles:i,costMax:s,today:n.today||{},week:n.week||{},source:n.token_source,prices:n.prices_status||"ESTIMATE",writable:n.store_writable!==!1}}const Cx=n=>{const e=typeof n=="number"?n:parseInt(n,10);return n==null||Number.isNaN(e)?"unknown":e<=3?"high":e<=4?"warn":"info"};function Rx(n,e){const t=[];for(const s of n.traps||[])t.push({kind:"trap",at:s.at,label:s.name||`undecoded trap ${s.oid||"?"}`,sev:Cx(s.severity),decoded:!!s.name,detail:`${s.name||"undecoded"}${s.mib?` · ${s.mib}`:""}${s.source?` · from ${s.source}`:""}`});for(const s of n.monitors||[])s.last_hit&&t.push({kind:"monitor",at:s.last_hit,label:s.title,sev:"warn",decoded:!0,detail:`monitor “${s.title}” last hit · ${s.hits_24h} hit${s.hits_24h===1?"":"s"} in 24 h${s.enabled?"":" · monitor disabled"}`});t.sort((s,r)=>s.at-r.at);const i=t.length?Math.min(t[0].at,e-600):e-600;return{events:t,t0:i,t1:e}}function Ls(n){return Number.isFinite(n)?n>=1e9?`${(n/1e9).toFixed(2)} GB`:n>=1e6?`${(n/1e6).toFixed(1)} MB`:n>=1e3?`${(n/1e3).toFixed(1)} kB`:`${Math.round(n)} B`:"no data"}const bi=n=>Array.isArray(n)?n:[],ru=(n,e,t)=>bi(n).slice(0,t).map(i=>({key:i.key==="~other"?"(other)":String(i.key==null?"?":i.key),bytes:Number(i.bytes)||0,flows:i.flows,frac:e>0?Math.min(1,(Number(i.bytes)||0)/e):0}));function Ih(n){if(!n||n.available!==!0)return{state:"unreadable",note:n&&n.error||"unavailable"};const e=n.summary||{},t=n.health||{},i=Object.keys(t.exporters||{}),s={exporters:i,templates:t.templates||0,decodeErrors:t.decode_errors||0,unknownDrops:t.unknown_template_drops||0,lastAge:t.last_record_age_s==null?null:t.last_record_age_s};if(n.enabled===!1)return{...s,state:"off",note:"collector off (NETCLAW_EDGE_FLOW_PORT=0): no flows are being received"};if(n.disabled)return{...s,state:"off",note:`collector not listening: ${String(n.disabled).slice(0,120)}`};const r=Number(e.flows)||0,a=Number(e.bytes)||0;if(!r&&!a&&!(t.records_total>0))return{...s,state:"empty",note:i.length?"exporter configured, no flows yet (template or records have not arrived)":"collector listening, but no exporter has sent anything yet"};const o=s.decodeErrors||s.unknownDrops?"warning":i.length?"ok":"unknown";return{...s,state:"live",health:o,window:e.window_min,flows:r,bytes:a,packets:Number(e.packets)||0,perMin:Number(e.flows_per_min)||0,talkers:ru(e.talkers,a,8),conversations:ru(e.conversations,a,6),dscp:bi(e.dscp).slice(0,8).map(l=>({key:`DSCP ${l.dscp}`,bytes:Number(l.bytes)||0,frac:a>0?Math.min(1,(Number(l.bytes)||0)/a):0})),note:r===0?"no flows in the current window (older records exist)":""}}const Px=n=>n==null||!Number.isFinite(n)?"unknown":n>=5?"critical":n>=1?"warning":"ok";function Lx(n){if(!n||n.available!==!0)return{state:"unreadable",note:n&&n.error||"unavailable"};const e=bi(n.uplinks_without_policy).map(String),t=bi(n.errors).map(String),i=bi(n.policies).map(r=>({iface:String(r.interface||"?"),dir:String(r.direction||""),name:String(r.policy||"?"),classes:bi(r.classes).map(a=>({name:String(a.name),packets:Number(a.packets)||0,bytes:Number(a.bytes)||0,drops:Number(a.drops)||0,pct:a.drop_pct==null?null:Number(a.drop_pct),level:Px(a.drop_pct==null?null:Number(a.drop_pct)),priority:!!a.priority,match:bi(a.matches).map(String).join(", "),sets:bi(a.sets).map(String).join(", ")}))})),s={uplinks:e,errors:t,mls:n.mls_qos?!!n.mls_qos.enabled:null,classMaps:n.class_maps};return i.length?{...s,state:"live",policies:i}:{...s,state:"none",note:"no policy attached: no service-policy is applied to any interface"}}const Dx="http://www.w3.org/2000/svg",ht=n=>document.getElementById(n),oe=(n,e,t)=>{const i=document.createElement(n);return e&&(i.className=e),t!=null&&(i.textContent=t),i},Qe=(n,e={},t)=>{const i=document.createElementNS(Dx,n);for(const[s,r]of Object.entries(e))i.setAttribute(s,r);return t!=null&&(i.textContent=t),i},Ix=["protocols","vrf","cdp","stp","hardware","tokens","monitors","netflow","qos","qosq","trends","time","l2stability","controlplane","physical","identity","ioxapp","stptree","portfacts","fhrp"],Nx={protocols:20,vrf:30,cdp:30,stp:30,hardware:30,tokens:60,monitors:15,netflow:15,qos:20,qosq:20,trends:60,time:20,l2stability:45,controlplane:45,physical:45,identity:90,ioxapp:45,stptree:30,portfacts:30,fhrp:20},Nh={up:"#3fb950",down:"#dc3c3d",unknown:"#8b949e"},ya={up:"●",down:"✕",unknown:"?"},Ux={high:"#dc3c3d",warn:"#d28e05",info:"#338ced",unknown:"#8b949e"},au={high:"high",warn:"warning",info:"info",unknown:"severity unknown"},xc={ok:"#3fb950",warning:"#d28e05",critical:"#dc3c3d",unknown:"#8b949e"},ka={ok:"✓",warning:"!",critical:"✕",unknown:"?"},qe={data:{},err:{},at:{},listeners:[],query:{}};async function ou(n,e){const t=await fetch(n,{signal:e,credentials:"same-origin",headers:{Accept:"application/json"}});if(t.status===401)throw location.href="/",new Error("signed out");if(t.status===429)throw new Error("rate limited, will retry");if(!t.ok)throw new Error(`HTTP ${t.status}`);return t.json()}const bs=new Map;async function bc(n){const e=qe.query[n]||"",t=bs.get(n);if((t==null?void 0:t.query)===e)return t.task;t==null||t.controller.abort();const i=new AbortController,s={query:e,controller:i};bs.set(n,s);const r=setTimeout(()=>i.abort(),45e3);return s.task=(async()=>{try{let a;try{a=await ou(`/edge/viz/api/ext/${n}${e}`,i.signal)}catch(o){if(i.signal.aborted)throw o;await new Promise(l=>setTimeout(l,1500)),a=await ou(`/edge/viz/api/ext/${n}${e}`,i.signal)}if(bs.get(n)!==s)return;qe.data[n]=a,qe.err[n]=null,qe.at[n]=Date.now()}catch(a){if(bs.get(n)!==s)return;qe.err[n]=a.message,qe.data[n]={available:!1,error:`could not load: ${a.message}`}}finally{clearTimeout(r),bs.get(n)===s&&bs.delete(n)}for(const a of qe.listeners)try{a(n)}catch(o){console.error(o)}})(),s.task}function Fx(){const n=new Map;function e(){n.forEach(clearTimeout),n.clear(),!document.hidden&&Ix.forEach((t,i)=>{const s=Nx[t]*1e3,r=(qe.at[t]||0)+s-Date.now(),a=()=>{document.hidden||(bc(t),n.set(t,setTimeout(a,s)))};n.set(t,setTimeout(a,Math.max(r,400+i*350)))})}return document.addEventListener("visibilitychange",e),e(),()=>{document.removeEventListener("visibilitychange",e),n.forEach(clearTimeout),n.clear()}}const $s=n=>n&&n.available===!1?n.error||"unavailable":null;let vn=null;function lu(n,e,t){if(vn=vn||ht("xtip"),!vn)return;vn.textContent="",n.forEach((a,o)=>vn.appendChild(oe(o?"span":"b","",a))),vn.hidden=!1;const i=e.target.getBoundingClientRect?e.target.getBoundingClientRect():{left:e.clientX,top:e.clientY,width:0},s=e.clientX!=null&&e.clientX?e.clientX:i.left+i.width/2,r=e.clientY!=null&&e.clientY?e.clientY:i.top;vn.style.left=Math.min(s+14,window.innerWidth-vn.offsetWidth-8)+"px",vn.style.top=Math.min(r+14,window.innerHeight-vn.offsetHeight-8)+"px"}const cu=()=>{vn&&(vn.hidden=!0)};function yc(n,e){n.setAttribute("tabindex","0"),n.setAttribute("role","img"),n.setAttribute("aria-label",e.join(". ")),n.addEventListener("pointermove",t=>lu(e,t)),n.addEventListener("pointerleave",cu),n.addEventListener("focus",t=>lu(e,t)),n.addEventListener("blur",cu)}function wn(n,e){n.textContent="";const t=oe("div","nodata");t.appendChild(oe("b","","No data")),t.append(" · "+e),n.appendChild(t)}const kx={switch:"#1f6feb",border:"#338ced",frr:"#00a888",peer:"#6e7681",vrfpeer:"#9887ef"};function Ox(n,e,t){const i=kx[e.kind]||"#6e7681",s={fill:i,"fill-opacity":".25",stroke:i,"stroke-width":"2"};if(e.kind==="switch")n.appendChild(Qe("rect",{...s,x:t.x-34,y:t.y-16,width:68,height:32,rx:5}));else if(e.kind==="border")n.appendChild(Qe("polygon",{...s,points:`${t.x},${t.y-22} ${t.x+30},${t.y} ${t.x},${t.y+22} ${t.x-30},${t.y}`}));else if(e.kind==="frr"){const r=[0,1,2,3,4,5].map(a=>`${t.x+Math.cos(Math.PI/3*a)*24},${t.y+Math.sin(Math.PI/3*a)*20}`).join(" ");n.appendChild(Qe("polygon",{...s,points:r}))}else n.appendChild(Qe("circle",{...s,cx:t.x,cy:t.y,r:15,...e.kind==="vrfpeer"?{"stroke-dasharray":"4 2"}:{}}))}function Bx(){const n=ht("protograph"),e=ht("protolegend"),t=ht("protostatus"),i=ht("prototab").tBodies[0],s=qe.data.protocols,r=qe.data.cdp,a=qe.data.vrf,o=qe.data.fhrp;if(n.textContent="",t.textContent="",i.textContent="",!s&&!r&&!a&&!o){wn(n,"waiting for the first read"),ht("protosrc").textContent="loading";return}const l=Rh({protocols:s,vrf:a,cdp:r,fhrp:o}),c=[["protocols",s],["vrf",a],["cdp",r],["fhrp",o]].filter(([,p])=>$s(p)).map(([p,_])=>`${p}: ${$s(_)}`);ht("protosrc").textContent=l.present?`${l.edges.length} adjacencies`:"no data";for(const p of l.status){const _=oe("span","sc "+p.state);_.append(oe("b","",`${ya[p.state]} ${p.label}`)," "+p.text),t.appendChild(_)}for(const p of c)t.appendChild(oe("span","sc unknown",`? ${p}`));if(!l.present){wn(n,c.join(" · ")||"no protocol source returned data");return}const d=760,f=330,u=Ph(l.nodes,d,f),g=Qe("svg",{viewBox:`0 0 ${d} ${f}`,class:"pgraph",role:"group","aria-label":`Protocol neighbour graph: ${l.nodes.length} nodes, ${l.edges.length} adjacencies`});for(const p of l.edges){const _=u.get(p.a),m=u.get(p.b);if(!_||!m)continue;const h=m.x-_.x,S=m.y-_.y,M=Math.hypot(h,S)||1,b=(p.lane-(p.lanes-1)/2)*16,E=-S/M*b,y=h/M*b,C=_.x+E,x=_.y+y,T=m.x+E,R=m.y+y,P=p.lanes>1?.3+.4*(p.lane/(p.lanes-1)):.5,L=C+(T-C)*P,B=x+(R-x)*P,q=Nh[p.state],O=Qe("g",{class:"pedge "+p.state});O.appendChild(Qe("line",{x1:C,y1:x,x2:T,y2:R,stroke:q,"stroke-width":p.state==="up"?2.4:2,"stroke-dasharray":p.state==="up"?"":p.state==="down"?"7 4":"2 4","stroke-linecap":"round"}));const Y=`${$n[p.proto].short} ${ya[p.state]}`;O.appendChild(Qe("rect",{x:L-17,y:B-8,width:34,height:16,rx:8,fill:"#0d1117",stroke:q})),O.appendChild(Qe("text",{x:L,y:B+4,"text-anchor":"middle",fill:"#e6edf3","font-size":10},Y)),O.appendChild(Qe("line",{x1:C,y1:x,x2:T,y2:R,stroke:"transparent","stroke-width":14})),yc(O,[`${$n[p.proto].label}: ${Wl[p.state]}`,p.detail,p.timing]),g.appendChild(O)}for(const p of l.nodes){const _=u.get(p.key),m=Qe("g",{class:"pnode"});Ox(m,p,_),m.appendChild(Qe("text",{x:_.x,y:_.y+(p.kind==="switch",4),"text-anchor":"middle",fill:"#e6edf3","font-size":10,"font-weight":600},String(p.label).slice(0,12))),p.note&&p.note!==p.label&&m.appendChild(Qe("text",{x:_.x,y:_.y+34,"text-anchor":"middle",fill:_t.muted,"font-size":9},String(p.note).slice(0,18))),p.vrf&&m.appendChild(Qe("text",{x:_.x,y:_.y-21,"text-anchor":"middle",fill:"#9887ef","font-size":9},`VRF ${p.vrf}`)),g.appendChild(m)}n.appendChild(g),l.edges.length||n.appendChild(oe("div","mut pad","No adjacencies were reported by any readable protocol (see the status chips above for what could not be read)."));for(const p of l.edges){const _=oe("tr"),m=l.nodes.find(h=>h.key===p.b);_.append(oe("td","",m.vrf?`${m.label} (VRF ${m.vrf})`:m.label),oe("td","",$n[p.proto].label),oe("td","st "+p.state,`${ya[p.state]} ${Wl[p.state]}`),oe("td","",p.timing)),i.appendChild(_)}e.dataset.ready="1"}function zx(){const n=ht("protolegend");n.textContent="";for(const e of["up","down","unknown"]){const t=oe("span"),i=Qe("svg",{width:34,height:10,"aria-hidden":"true"});i.appendChild(Qe("line",{x1:1,y1:5,x2:33,y2:5,stroke:Nh[e],"stroke-width":2.4,"stroke-dasharray":e==="up"?"":e==="down"?"7 4":"2 4"})),t.append(i,` ${ya[e]} ${Wl[e]}`),n.appendChild(t)}for(const[e,t]of Object.entries($n))n.appendChild(oe("span","mut",`${t.short} = ${t.label}`));n.appendChild(oe("span","mut","nodes: ▭ switch · ◇ Border · ⬡ FRR · ○ peer · ◌ VRF peer"))}function Gx(n,e,t){const i=oe("div","hbar");i.setAttribute("role","meter"),i.setAttribute("aria-valuemin","0"),i.setAttribute("aria-valuemax","100"),i.setAttribute("aria-valuenow",String(Math.round(n*100))),i.setAttribute("aria-label",t);const s=oe("i");s.style.width=Math.round(n*100)+"%",s.style.background=e,i.appendChild(s);for(const r of[.85,.95]){const a=oe("u");a.style.left=r*100+"%",i.appendChild(a)}return i}function ws(n,e,t){const i=oe("div","tile "+e),s=oe("b","",`${ka[e]} ${n}`);i.appendChild(s);for(const r of t)i.appendChild(oe("span","",r));return i}function $x(n){const e=Dh(n),t=260,i=26,s=Qe("svg",{viewBox:`0 0 ${t} ${i}`,class:"tgauge",role:"img","aria-label":`${n.sensor}: ${e.known?n.value+" degrees Celsius":"no reading"}, ${e.level}${e.hasBands?`, yellow at ${n.yellow}, red at ${n.red}`:", thresholds not reported"}`}),r=9,a=8,o=l=>l*t;if(e.hasBands?(s.appendChild(Qe("rect",{x:0,y:r,width:o(e.yellowF),height:a,fill:"#3fb95066"})),s.appendChild(Qe("rect",{x:o(e.yellowF),y:r,width:o(e.redF-e.yellowF),height:a,fill:"#d28e0599"})),s.appendChild(Qe("rect",{x:o(e.redF),y:r,width:t-o(e.redF),height:a,fill:"#dc3c3d99"})),s.appendChild(Qe("text",{x:o(e.yellowF),y:24,"font-size":8,fill:_t.muted,"text-anchor":"middle"},`${n.yellow}°`)),s.appendChild(Qe("text",{x:o(e.redF),y:24,"font-size":8,fill:_t.muted,"text-anchor":"middle"},`${n.red}°`))):s.appendChild(Qe("rect",{x:0,y:r,width:t,height:a,fill:"#2a3139"})),e.known){const l=o(e.valueF);s.appendChild(Qe("polygon",{points:`${l-5},2 ${l+5},2 ${l},10`,fill:xc[e.level],stroke:"#e6edf3","stroke-width":1}))}else s.appendChild(Qe("rect",{x:0,y:r,width:t,height:a,fill:"none",stroke:"#8b949e","stroke-dasharray":"3 3"}));return s}function Vx(){const n=qe.data.hardware,e=ht("hwbody");if(e.textContent="",!n){wn(e,"waiting for the first read"),ht("hwsrc").textContent="loading";return}if($s(n)){wn(e,$s(n)),ht("hwsrc").textContent="no data";return}ht("hwsrc").textContent=n.psu_redundancy?`PSU redundancy: ${n.psu_redundancy}`:"";const t=(s,r)=>{const a=oe("div","hwsec");a.appendChild(oe("h3","",s)),a.appendChild(r),e.appendChild(a)},i=(s,r,a)=>{const o=oe("div");return r==null?o.appendChild(oe("div","nodata",`${s}: no data (${(n.errors||{})[s.toLowerCase()]||"unreadable"})`)):r.length?a(o,r):o.appendChild(oe("div","mut",`${s}: none reported`)),o};t("Flash and disks",i("Disks",n.disks,(s,r)=>r.forEach(a=>{const o=wx(a.pct),l=oe("div","hrow");l.append(oe("span","mono",a.name),Gx(a.pct/100,xc[o],`${a.name} ${a.pct}% used`),oe("span","lv "+o,`${ka[o]} ${a.pct}% · ${Math.round(a.free/1048576)} MB free of ${Math.round(a.size/1048576)} MB`)),s.appendChild(l)}))),t("Power supplies",i("PSUs",n.psus,(s,r)=>{const a=oe("div","tiles");r.forEach(o=>{const l=o.present?su(o.status):"absent",c=l==="ok"?"ok":l==="fault"?"critical":"unknown";a.appendChild(o.present?ws(`PSU ${o.slot}`,c,[o.status,o.model||"model not reported",o.watts!=null?`${o.watts} W`:"watts not reported"]):ws(`PSU ${o.slot}`,"unknown",["empty slot (Not Present)"]))}),s.appendChild(a)})),t("Fans",i("Fans",n.fans,(s,r)=>{const a=oe("div","tiles");r.forEach(o=>{const l=su(o.status),c=l==="ok"?"ok":l==="fault"?"critical":"unknown";a.appendChild(ws(o.name,l==="absent"?"unknown":c,[o.status||"status not reported"]))}),s.appendChild(a)})),t("Temperature",i("Temps",n.temps,(s,r)=>r.forEach(a=>{const o=Dh(a),l=oe("div","hrow");l.append(oe("span","mono",a.sensor),$x(a),oe("span","lv "+o.level,`${ka[o.level]} ${o.known?a.value+" °C":"no reading"} · ${a.state||"state not reported"}${o.hasBands?"":" · thresholds not reported"}`)),s.appendChild(l)}))),(n.stack||[]).length&&t("Stack",(()=>{const s=oe("div","tiles");return n.stack.forEach(r=>{const a=String(r.state).toLowerCase()==="ready";s.appendChild(ws(`Switch ${r.num}`,a?"ok":"critical",[`${r.role||""} · ${r.state}`]))}),s})())}function Hx(){const n=qe.data.tokens,e=ht("tokbody");if(e.textContent="",!n){wn(e,"waiting for the first read"),ht("toksrc").textContent="loading";return}const t=Ax(n);if(!t.ok){wn(e,t.reason),ht("toksrc").textContent="no data";return}ht("toksrc").textContent=`source: ${t.source||"unknown"} · cost is an ${t.prices}`;const i=oe("div","kpis"),s=(_,m)=>{const h=oe("div");h.append(oe("b","",_),m),i.appendChild(h)};if(s("Today",`${_i((t.today.in||0)+(t.today.out||0))} tokens · ${t.today.turns||0} turns · ${ia(t.today.cost)}`),s("7 days",`${_i((t.week.in||0)+(t.week.out||0))} tokens · ${t.week.turns||0} turns · ${ia(t.week.cost)}${t.week.cost_partial?" (partial)":""}`),t.writable||s("Usage store","⚠ not writable: new usage is not being recorded"),e.appendChild(i),t.empty){e.appendChild(oe("div","nodata","No LLM usage has been recorded yet (nothing is shown rather than a zero chart)."));return}const r=720,a=150,o=40,l=18,c=(r-o)/t.hours.length,d=Qe("svg",{viewBox:`0 0 ${r} ${a}`,class:"tokchart",role:"img","aria-label":`Tokens in and out per hour, last 24 hours. Peak ${_i(t.max)} tokens in one hour.`}),f=_=>a-l-(t.max?_/t.max:0)*(a-l-6);for(const _ of[0,.5,1]){const m=f(t.max*_);d.appendChild(Qe("line",{x1:o,x2:r,y1:m,y2:m,stroke:"#2a3139"})),d.appendChild(Qe("text",{x:o-4,y:m+3,"text-anchor":"end","font-size":9,fill:_t.muted},_i(t.max*_)))}t.hours.forEach((_,m)=>{const h=o+m*c+1,S=Math.max(2,c-2),M=Qe("g"),b=f(_.in),E=f(_.in+_.out);_.in&&M.appendChild(Qe("rect",{x:h,y:b,width:S,height:a-l-b,fill:_t.blue})),_.out&&M.appendChild(Qe("rect",{x:h,y:E,width:S,height:b-E,fill:_t.orange,stroke:"#0d1117","stroke-width":.5})),M.appendChild(Qe("rect",{x:h,y:0,width:S,height:a-l,fill:"transparent"}));const y=new Date(_.h*1e3);yc(M,[`${y.getHours()}:00`,`in ${_i(_.in)} · out ${_i(_.out)} tokens`]),d.appendChild(M),m%4===0&&d.appendChild(Qe("text",{x:h+S/2,y:a-5,"text-anchor":"middle","font-size":9,fill:_t.muted},`${String(y.getHours()).padStart(2,"0")}h`))}),e.appendChild(d);const u=oe("div","legend"),g=(_,m)=>{const h=oe("span"),S=oe("i","sq");S.style.background=_,h.append(S," "+m),u.appendChild(h)};g(_t.blue,"tokens in (bottom)"),g(_t.orange,"tokens out (top)"),u.appendChild(oe("span","mut","hours with nothing recorded are empty")),e.appendChild(u);const p=oe("h3","","Estimated cost by role (7 days)");e.appendChild(p),t.roles.length||e.appendChild(oe("div","nodata","No per-role usage recorded."));for(const _ of t.roles){const m=oe("div","hrow"),h=oe("div","hbar cost"),S=oe("i");_.cost==null?(S.style.width="100%",S.className="hatch"):(S.style.width=(t.costMax?Math.max(2,_.cost/t.costMax*100):2)+"%",S.style.background=_t.aqua),h.appendChild(S),h.setAttribute("role","meter"),h.setAttribute("aria-label",`${_.name}: ${ia(_.cost)}`),m.append(oe("span","mono",_.name),h,oe("span","lv",`${_.cost==null?"? price unknown":ia(_.cost)} · ${_i(_.in)} in / ${_i(_.out)} out · ${_.turns} turns`)),e.appendChild(m)}}function Wx(){const n=qe.data.monitors,e=ht("monbody"),t=ht("montab").tBodies[0],i=ht("monsubs");if(e.textContent="",t.textContent="",i.textContent="",!n){wn(e,"waiting for the first read"),ht("monsrc").textContent="loading";return}if($s(n)){wn(e,$s(n)),ht("monsrc").textContent="no data";return}const s=n.now||Date.now()/1e3,r=Rx(n,s);if(ht("monsrc").textContent=`${(n.traps||[]).length} recent traps · ${(n.monitors||[]).filter(a=>a.last_hit).length}/${(n.monitors||[]).length} monitors have hit${n.monitors_running===!1?" · monitor engine not running":""}`,!r.events.length)e.appendChild(oe("div","nodata","No traps decoded and no monitor hits recorded yet. (That is the absence of events seen, not proof that nothing happened: check the subscription states below.)"));else{const d=Math.max(60,r.t1-r.t0),f=p=>10+(p-r.t0)/d*736,u=Qe("svg",{viewBox:"0 0 760 96",class:"tline",role:"group","aria-label":`Timeline of ${r.events.length} recent events`});u.appendChild(Qe("line",{x1:10,x2:746,y1:66,y2:66,stroke:"#2a3139","stroke-width":2}));for(let p=0;p<=4;p++){const _=r.t0+d*p/4,m=f(_);u.appendChild(Qe("line",{x1:m,x2:m,y1:62,y2:70,stroke:"#2a3139"})),u.appendChild(Qe("text",{x:m,y:86,"text-anchor":p===0?"start":p===4?"end":"middle","font-size":9,fill:_t.muted},p===4?"now":`${ti(s-_)} ago`))}r.events.forEach((p,_)=>{const m=f(p.at),h=p.kind==="trap"?50-_%3*13:66,S=Ux[p.sev],M=Qe("g");M.appendChild(Qe("line",{x1:m,x2:m,y1:h,y2:66,stroke:S,"stroke-opacity":.5})),p.kind==="trap"?M.appendChild(Qe("circle",{cx:m,cy:h,r:5,fill:p.decoded?S:"none",stroke:S,"stroke-width":2,"stroke-dasharray":p.decoded?"":"2 2"})):M.appendChild(Qe("polygon",{points:`${m},${h-7} ${m+7},${h} ${m},${h+7} ${m-7},${h}`,fill:S,stroke:"#0d1117"})),yc(M,[`${p.kind==="trap"?"Trap":"Monitor hit"}: ${p.label}`,`${ti(s-p.at)||"?"} ago · ${au[p.sev]}`,p.detail]),u.appendChild(M)}),e.appendChild(u);const g=oe("div","legend");g.append(oe("span","","● trap (decoded: filled; undecoded: hollow dashed)"),oe("span","","◆ monitor hit (last hit only)"),oe("span","mut","colour = severity, also in the table")),e.appendChild(g);for(const p of[...r.events].reverse()){const _=oe("tr");_.append(oe("td","",`${ti(s-p.at)||"?"} ago`),oe("td","",p.kind==="trap"?"● trap":"◆ monitor"),oe("td","sev "+p.sev,au[p.sev]),oe("td","",p.label),oe("td","mut",p.detail)),t.appendChild(_)}}for(const a of n.subscriptions||[]){const o=a.state==="active"?"ok":a.state==="disabled"?"unknown":a.never_data?"critical":"warning";i.appendChild(ws(`${a.id}`,o,[`${a.kind} · ${a.state}${a.never_data?" (never produced data)":""}`,a.last_age_s!=null?`last sample ${ti(a.last_age_s)} ago`:"no sample yet",a.error?`error: ${String(a.error).slice(0,80)}`:""]))}(n.subscriptions||[]).length||i.appendChild(oe("div","nodata","No subscriptions are defined."))}function Uh(n,e,t){const i=oe("div","hbar");i.setAttribute("role","meter"),i.setAttribute("aria-valuemin","0"),i.setAttribute("aria-valuemax","100"),i.setAttribute("aria-valuenow",String(Math.round(n*100))),i.setAttribute("aria-label",t);const s=oe("i");return s.style.width=Math.max(n>0?2:0,Math.round(n*100))+"%",s.style.background=e,i.appendChild(s),i}function Xx(){const n=qe.data.netflow,e=ht("nfbody");if(e.textContent="",!n){wn(e,"waiting for the first read"),ht("nfsrc").textContent="loading";return}const t=Ih(n);if(t.state==="unreadable"){wn(e,t.note),ht("nfsrc").textContent="no data";return}const i=oe("div","chips"),s=(d,f)=>i.appendChild(oe("span","sc "+d,f));if(t.state==="off"){ht("nfsrc").textContent="collector off",e.appendChild(oe("div","nodata",t.note));return}const r=t.state==="live"?t.health:t.exporters.length?"ok":"unknown";if(s(r==="ok"?"up":r==="warning"?"down":"unknown",`${r==="ok"?"●":r==="warning"?"!":"?"} ${t.exporters.length} exporter${t.exporters.length===1?"":"s"} · ${t.templates} template${t.templates===1?"":"s"}${t.decodeErrors||t.unknownDrops?` · ${t.decodeErrors} bad, ${t.unknownDrops} unknown-template drops`:""}`),t.exporters.length&&i.appendChild(oe("span","mut",t.exporters.slice(0,4).join(", "))),e.appendChild(i),t.state==="empty"){ht("nfsrc").textContent="no flows yet",e.appendChild(oe("div","nodata",t.note));return}ht("nfsrc").textContent=`last ${t.window||"?"} min`;const a=oe("div","kpis"),o=(d,f)=>{const u=oe("div");u.append(oe("b","",d),f),a.appendChild(u)};o("Flows/min",t.perMin.toFixed(1)),o("Flows",String(t.flows)),o("Bytes",Ls(t.bytes)),t.lastAge!=null&&o("Last record",`${ti(t.lastAge)||"0s"} ago`),e.appendChild(a),t.note&&e.appendChild(oe("div","mut",t.note));const l=(d,f,u,g)=>{const p=oe("div","hwsec");p.appendChild(oe("h3","",d)),f.length||p.appendChild(oe("div","mut","none in this window"));for(const _ of f){const m=oe("div","hrow");m.append(oe("span","mono",_.key),Uh(_.frac,u,`${_.key}: ${Math.round(_.frac*100)}% of bytes`),oe("span","lv",g(_))),p.appendChild(m)}e.appendChild(p)},c=d=>`${Ls(d.bytes)} · ${(d.frac*100).toFixed(1)}%`;l("Top talkers",t.talkers,_t.blue,c),l("Top conversations",t.conversations,_t.aqua,d=>`${c(d)}${d.flows!=null?` · ${d.flows} flows`:""}`),l("DSCP mix",t.dscp,_t.orange,c)}function qx(){const n=qe.data.qos,e=ht("qosbody");if(e.textContent="",!n){wn(e,"waiting for the first read"),ht("qossrc").textContent="loading";return}const t=Lx(n);if(t.state==="unreadable"){wn(e,t.note),ht("qossrc").textContent="no data";return}if(ht("qossrc").textContent=t.state==="none"?"no policy attached":`${t.policies.length} attachment${t.policies.length===1?"":"s"}${t.mls==null?"":` · mls qos ${t.mls?"on":"off"}`}`,t.state==="none")e.appendChild(oe("div","nodata",t.note));else for(const s of t.policies){const r=oe("div","hwsec");r.appendChild(oe("h3","",`${s.iface} ${s.dir} · ${s.name}`)),s.classes.length||r.appendChild(oe("div","mut","no classes reported"));for(const a of s.classes){const o=oe("div","hrow"),l=a.pct==null?0:Math.min(100,a.pct),c=Uh(l/100,xc[a.level],`${a.name}: ${a.pct==null?"drop rate unknown":a.pct+"% dropped"}`);o.append(oe("span","mono",a.name+(a.priority?" (priority)":"")),c,oe("span","lv "+a.level,`${ka[a.level]} ${a.packets} pkts · ${Ls(a.bytes)} · ${a.drops} drops${a.pct==null?" (rate unknown)":` (${a.pct}%)`}${a.match?" · match "+a.match:""}${a.sets?" · set "+a.sets:""}`)),r.appendChild(o)}e.appendChild(r)}const i=oe("div","hwsec");if(i.appendChild(oe("h3","","Uplinks without a policy")),t.uplinks.length){const s=oe("div","tiles");t.uplinks.forEach(r=>s.appendChild(ws(r,"warning",["no service-policy"]))),i.appendChild(s)}else i.appendChild(oe("div","mut","none: every uplink has a policy (or none could be identified)"));e.appendChild(i),t.errors.length&&e.appendChild(oe("div","mut",`Not readable: ${t.errors.join("; ")}`))}function du(n){if(n==="netflow")return Xx();if(n==="qos")return qx();n==="protocols"||n==="vrf"||n==="cdp"||n==="fhrp"?Bx():n==="hardware"?Vx():n==="tokens"?Hx():n==="monitors"&&Wx()}const Yx="http://www.w3.org/2000/svg",he=n=>document.getElementById(n),X=(n,e,t)=>{const i=document.createElement(n);return e&&(i.className=e),t!=null&&(i.textContent=t),i},Ue=(n,e={},t)=>{const i=document.createElementNS(Yx,n);for(const[s,r]of Object.entries(e))i.setAttribute(s,String(r));return t!=null&&(i.textContent=t),i},Kx=600,at={card:"#161b22",line:"#2a3139",tx:"#e6edf3",mut:"#8b949e"},uu={critical:"#dc3c3d",warning:"#d29922",info:"#338ced",ok:"#3fb950",unknown:"#8b949e"},Zx={critical:"✕",warning:"!",info:"i",ok:"✓",unknown:"?"},Rn=n=>n==null||!Number.isFinite(n)?"no data":n>=1e9?`${(n/1e9).toFixed(2)} Gbit/s`:n>=1e6?`${(n/1e6).toFixed(1)} Mbit/s`:n>=1e3?`${(n/1e3).toFixed(1)} kbit/s`:`${Math.round(n)} bit/s`,hu=n=>n==null||!Number.isFinite(n)?"no data":n>=1e6?`${(n/1e6).toFixed(2)} Mpkt/s`:n>=1e3?`${(n/1e3).toFixed(1)} kpkt/s`:`${n<10?n.toFixed(2):Math.round(n)} pkt/s`,Gt=n=>n==null||!Number.isFinite(n)?"no data":n>=1e9?`${(n/1e9).toFixed(2)} GB`:n>=1e6?`${(n/1e6).toFixed(1)} MB`:n>=1e3?`${(n/1e3).toFixed(1)} kB`:`${Math.round(n)} B`,Jx=n=>new Date(n).toLocaleTimeString([],{hour:"2-digit",minute:"2-digit"}),Qx=()=>{const n=he("reduced");return!!(n&&n.checked||window.matchMedia&&window.matchMedia("(prefers-reduced-motion: reduce)").matches)};let xn=null;function jx(){return xn||(xn=he("vtip"),xn||(xn=X("div","tip"),xn.id="vtip",xn.setAttribute("role","tooltip"),xn.hidden=!0,document.body.appendChild(xn)),xn)}function Xi(n,e,t){const i=jx();i.textContent="",n.forEach((s,r)=>i.appendChild(X(r?"span":"b","",s))),i.hidden=!1,i.style.left=Math.max(4,Math.min(e+14,window.innerWidth-i.offsetWidth-8))+"px",i.style.top=Math.max(4,Math.min(t+14,window.innerHeight-i.offsetHeight-8))+"px"}const Ei=()=>{xn&&(xn.hidden=!0)};function Nn(n,e,t="img"){n.setAttribute("tabindex","0"),n.setAttribute("role",t),n.setAttribute("aria-label",e.join(". "));const i=s=>{if(s.clientX||s.clientY)return[s.clientX,s.clientY];const r=n.getBoundingClientRect();return[r.left+r.width/2,r.top]};return n.addEventListener("pointermove",s=>Xi(e,s.clientX,s.clientY)),n.addEventListener("pointerleave",Ei),n.addEventListener("focus",s=>{const[r,a]=i(s);Xi(e,r,a)}),n.addEventListener("blur",Ei),n}const Ds=new Set;let cr=0,ql=0,Vs=null;function eb(){Vs||typeof IntersectionObserver>"u"||(Vs=new IntersectionObserver(n=>{for(const e of n){const t=e.target.__viz;t&&(t.visible=e.isIntersecting,t.visible&&(t.dirty=!0))}Is()},{rootMargin:"80px"}))}function Fh(n){return eb(),n.visible=!0,n.dirty=!0,Ds.add(n),n.invalidate=()=>{n.dirty=!0,Is()},Vs&&(n.host.__viz=n,Vs.observe(n.host)),Is(),n}function sM(n){Ds.delete(n),Vs&&n.host&&Vs.unobserve(n.host)}function Is(){!cr&&!document.hidden&&(ql=performance.now(),cr=requestAnimationFrame(kh))}function kh(n){if(cr=0,document.hidden)return;const e=Math.min(.1,(n-ql)/1e3);ql=n;const t=Qx(),i=[...Ds].filter(o=>o.visible),s=i.filter(o=>o.wantsParticles&&o.active&&o.active()),r=t?0:Math.floor(Kx/Math.max(1,s.length));let a=!1;for(const o of i)try{o.frame(e,t,r)&&(a=!0)}catch(l){console.error(l)}a&&!cr&&(cr=requestAnimationFrame(kh))}typeof document<"u"&&(document.addEventListener("visibilitychange",()=>{if(!document.hidden){for(const n of Ds)n.dirty=!0;Is()}}),window.addEventListener("resize",()=>{for(const n of Ds)n.dirty=!0;Is()}),document.addEventListener("change",n=>{if(n.target&&n.target.id==="reduced"){for(const e of Ds)e.dirty=!0;Is()}}));function Oh(n,e,t){const i={w:1,h:1,dpr:1};let s=!0;const r=()=>{const a=e.getBoundingClientRect(),o=Math.min(2,window.devicePixelRatio||1);i.w=Math.max(1,Math.round(a.width)),i.h=Math.max(1,Math.round(a.height)),i.dpr=o,n.width=Math.round(i.w*o),n.height=Math.round(i.h*o),n.style.width=i.w+"px",n.style.height=i.h+"px",t&&!s&&t(i),s=!1};return typeof ResizeObserver<"u"&&new ResizeObserver(r).observe(e),r(),i}function Bh(n,e,t,i){n.textContent="";const s=X("thead"),r=X("tr");e.forEach(o=>r.appendChild(X("th","",o))),s.appendChild(r),n.appendChild(s);const a=X("tbody");if(!t.length){const o=X("tr"),l=X("td","mut",i||"no data");l.colSpan=e.length,o.appendChild(l),a.appendChild(o)}for(const o of t){const l=X("tr");o.forEach((c,d)=>l.appendChild(X("td",d>0&&/^[\d.,\s]+[A-Za-z/%]*$/.test(String(c))?"r":"",c))),l.tabIndex=-1,a.appendChild(l)}n.appendChild(a)}function Qt(n,e){n.textContent="";const t=X("div","nodata");t.append(X("b","","no data: "),e),n.appendChild(t)}const zh="This is this switch's view of the tree; other switches' ports are not visible from here.",tb=96,nb=8,ib=3;function Oa(n){if(typeof n=="boolean")return null;let e;if(typeof n=="number")e=Number.isInteger(n)?n:NaN;else if(typeof n=="string"&&/^[0-9]{1,4}$/.test(n))e=parseInt(n,10);else return null;return e>=1&&e<=4094?e:null}const sb=n=>{const e=Oa(n);return e==null?"":`?vlan=${e}`},zn={root:"#d9a520",designated:"#3fb950",blocked:"#dc3c3d",learning:"#e0a010",disabled:"#6e7681",broken:"#ff6a3d",other:"#8b949e",neighbour:"#338ced",unseen:"#6e7681",bridge:"#1f6feb"};function Ti(n,e){const t=String(n||"").toLowerCase(),i=String(e||"").toLowerCase();return i==="broken"?{kind:"broken",color:zn.broken,dashed:!0,flow:"none",pulse:!0,barrier:!0,glyph:"✕",label:"inconsistent"}:i==="blocking"||i==="discarding"?{kind:"blocked",color:zn.blocked,dashed:!0,flow:"none",pulse:!1,barrier:!0,glyph:"⊘",label:`${t||"port"} ${i}`}:i==="learning"||i==="listening"?{kind:"learning",color:zn.learning,dashed:!1,flow:"none",pulse:!0,barrier:!1,glyph:"◐",label:`${t||"port"} ${i}`}:i==="disabled"||t==="disabled"?{kind:"disabled",color:zn.disabled,dashed:!0,flow:"none",pulse:!1,barrier:!1,glyph:"–",label:"disabled"}:t==="root"&&i==="forwarding"?{kind:"root",color:zn.root,dashed:!1,flow:"toward-root",pulse:!1,barrier:!1,glyph:"↑",label:"root port, forwarding"}:t==="designated"&&i==="forwarding"?{kind:"designated",color:zn.designated,dashed:!1,flow:"away",pulse:!1,barrier:!1,glyph:"↓",label:"designated, forwarding"}:i==="forwarding"?{kind:"other",color:zn.other,dashed:!1,flow:"away",pulse:!1,barrier:!1,glyph:"●",label:`${t||"port"} forwarding`}:{kind:"other",color:zn.other,dashed:!0,flow:"none",pulse:!1,barrier:!1,glyph:"?",label:`${t||"unknown role"} ${i||"unknown state"}`.trim()}}const pt=(n,e=120)=>n==null?"":String(n).replace(/[\u0000-\u001f\u007f]/g," ").slice(0,e),en=n=>typeof n=="number"&&Number.isFinite(n)?n:null;function rb(n,e){const t=Ti(n.role,n.state);return n.why?n.why:t.kind==="blocked"?`This port is ${n.state} for VLAN ${e}: spanning tree is holding it back so there is no loop.`:t.kind==="root"?`This is the root port for VLAN ${e}: the best path from this switch toward the root bridge.`:t.kind==="designated"?`This is a designated port for VLAN ${e}: this switch forwards traffic toward whatever is on the other end.`:`Role ${n.role||"unknown"}, state ${n.state||"unknown"} in VLAN ${e}.`}function ab(n){const e={state:"loading",message:"waiting for the first read of the spanning tree",vlan:null,vlans:[],mode:"",sentence:"",findings:[],ports:[],scope:zh};if(!n)return e;if(n.available===!1)return{...e,state:"unavailable",message:`no data: ${pt(n.error,200)||"unavailable"}`};const t=(Array.isArray(n.vlans)?n.vlans:[]).map(d=>({id:Oa(d&&d.id),name:pt(d&&d.name,40),stp:!!(d&&d.stp),ports:en(d&&d.ports)||0,blocking:en(d&&d.blocking)||0})).filter(d=>d.id!=null).slice(0,400),i={...e,vlans:t,vlan:Oa(n.vlan),mode:pt(n.mode,24),findings:(Array.isArray(n.findings)?n.findings:[]).slice(0,20).map(d=>({severity:["critical","warning","info","ok"].includes(d&&d.severity)?d.severity:"info",text:pt(d&&d.text,240),evidence:pt(d&&d.evidence,240)}))};if(n.running===!1)return{...i,state:"not-running",message:"Spanning tree is not running on this switch, so there is no tree to draw.",sentence:pt(n.sentence,300)};const s=n.tree;if(!s)return{...i,state:"unavailable",message:"no data: the tree for this VLAN was not returned"};if(i.sentence=pt(n.sentence||s.sentence,600),s.exists===!1)return{...i,state:"no-stp",message:i.sentence||`STP is disabled on VLAN ${i.vlan}.`};const r=(Array.isArray(s.ports)?s.ports:[]).slice(0,200).map(d=>({port:pt(d.port,48),short:pt(d.short||d.port,24),role:pt(d.role,16).toLowerCase(),state:pt(d.state,16).toLowerCase(),cost:en(d.cost),prio:en(d.prio),nbr:en(d.nbr),type:pt(d.type,40),edge:!!d.edge,p2p:!!d.p2p,shared:!!d.shared,bpduGuard:d.bpdu_guard===!0,rootGuard:d.root_guard===!0,loopGuard:d.loop_guard===!0,guardsKnown:d.bpdu_guard===!0||d.bpdu_guard===!1,designatedPort:pt(d.designated_port,16),designatedCost:en(d.designated_cost),bpduSent:en(d.bpdu_sent),bpduReceived:en(d.bpdu_received),broken:pt(d.broken,60),why:pt(d.why,400),neighbours:(Array.isArray(d.neighbours)?d.neighbours:[]).slice(0,12).map(f=>({name:pt(f.name,60),port:pt(f.port,48),via:pt(f.via,8),platform:pt(f.platform,60),mgmt:pt(f.mgmt,40)}))})),a=s.root||{},o=s.upstream||null,l=s.tc||{},c={...i,state:"ok",message:"",weAreRoot:!!s.we_are_root,protocol:pt(s.protocol,12),instance:pt(s.instance,16),root:{priority:en(a.priority),basePriority:en(a.base_priority),address:pt(a.address,20),port:pt(a.port,48),cost:en(a.cost)},bridge:{priority:en(s.bridge&&s.bridge.priority),address:pt(s.bridge&&s.bridge.address,20)},upstream:o?{address:pt(o.address,20),isRoot:!!o.is_root,name:pt(o.name,60),port:pt(o.port,48),costToRoot:en(o.path_cost_to_root),priority:en(o.priority)}:null,tc:{count:en(l.count),age:pt(l.age,20),from:pt(l.from,40)},counts:s.counts||null,ports:r,unread:(Array.isArray(s.unread)?s.unread:[]).map(d=>pt(d,40))};return!c.weAreRoot&&!c.root.address&&(c.state="no-root",c.message="This switch is not seeing a root bridge yet; spanning tree may still be converging."),c}function rM(n,{narrow:e=!1}={}){const t=e?nb:tb,i=[],s=[],r={id:"switch",kind:"switch",x:0,y:0,z:0},a=n.ports.find(M=>Ti(M.role,M.state).kind==="root"||M.role==="root"),o=n.ports.filter(M=>M!==a),l=o.slice(0,Math.max(0,t-(a?1:0))),c=o.length-l.length,d=l.length,f=16,u=Math.max(1,Math.ceil(d/f)),g=Math.min(d,f),p=e?2.4:g>8?1.7:Math.min(2.6,Math.max(1.5,30/Math.max(1,g)));r.w=Math.max(7,(g-1)*p+5),r.h=1.6,r.d=e?1.2:Math.max(2.4,u*1.1+1.4),i.push(r);let _=0;if(!n.weAreRoot){const M=n.upstream,b=!!(M&&M.isRoot),E={id:"upstream",kind:b?"root":"bridge",x:0,y:4.4,z:0,label:M&&M.name||(M?`bridge ${M.address}`:"unseen"),sub:M&&M.port?M.port:"",unseen:!M};if(b&&(E.label=M.name||"root bridge",E.sub=`${n.root.address} · priority ${n.root.priority==null?"?":n.root.priority}`),i.push(E),_=4.4,!b){const y={id:"hops",kind:"unseen",x:0,y:7,z:0,label:"switches not visible from here",sub:"",side:!0},C={id:"root",kind:"root",x:0,y:9.8,z:0,label:n.root.address?`root bridge ${n.root.address}`:"root bridge (not seen)",sub:`priority ${n.root.priority==null?"?":n.root.priority}`,unseen:!n.root.address};i.push(y,C),_=9.8,s.push({id:"l-up-hops",from:"upstream",to:"hops",kind:"path",dashed:!0},{id:"l-hops-root",from:"hops",to:"root",kind:"path",dashed:!0})}a?s.push({id:"l-root-port",from:"switch",to:"upstream",kind:"root-path",port:a.port,style:Ti(a.role,a.state)}):s.push({id:"l-noroot",from:"switch",to:"upstream",kind:"path",dashed:!0})}n.weAreRoot&&(_=5.5),r.topY=_;const m=[];a&&m.push({id:`p:${a.port}`,port:a,x:0,y:r.h/2,z:0,face:"top"});const h=M=>{const b=Math.floor(M/f),E=M%f,y=Math.min(f,d-b*f);return{r:b,x:(E-(y-1)/2)*p,t:y>1?(E-(y-1)/2)/((y-1)/2):0,z:e?0:(b-(u-1)/2)*1.1}};l.forEach((M,b)=>{const E=h(b);m.push({id:`p:${M.port}`,port:M,x:E.x,y:-r.h/2,z:E.z,face:"bottom"})});const S=e||u>1?0:Math.min(7,2+d*.25);return l.forEach((M,b)=>{const E=m.find(B=>B.port===M),y=h(b),C=y.t,x=M.neighbours.slice(0,ib),T=M.neighbours.length-x.length,R=E.x*1.15+C*1.2,P=e?0:u>1?y.z*2.4+1.5:(1-Math.abs(C))*-S+(b%2?1.2:-1.2),L=x.length?x:[null];L.forEach((B,q)=>{const O=(q-(L.length-1)/2)*2.4,Y=`n:${M.port}:${q}`;i.push({id:Y,kind:B?"neighbour":"unseen",x:R+O,y:-6.2-y.r*1.7-q%2*.9,z:P,label:B?B.name:"unseen",sub:B?`${B.port}${B.via?` (${B.via})`:""}`:"no CDP/LLDP neighbour heard",port:M.port,more:q===L.length-1?T:0}),s.push({id:`l:${M.port}:${q}`,from:E.id,to:Y,kind:"port",port:M.port,style:Ti(M.role,M.state),shared:L.length>1})})}),{nodes:i,links:s,ports:m,switch:r,hidden:c,shown:m.length,bounds:ob(i,r,_)}}function ob(n,e,t){let i=-e.w/2,s=e.w/2,r=-2.2,a=Math.max(3,t+3),o=-2,l=2;for(const c of n)i=Math.min(i,c.x-2),s=Math.max(s,c.x+2),r=Math.min(r,c.y-2),a=Math.max(a,c.y+2),o=Math.min(o,c.z),l=Math.max(l,c.z);return{minx:i,maxx:s,miny:r,maxy:a,minz:o,maxz:l,w:s-i,h:a-r,d:l-o,cx:(i+s)/2,cy:(r+a)/2,cz:(o+l)/2}}function aM(n,e,t=9){const i=[];for(let s=0;s<t;s++){const r=s/t,a=(s+.55)/t;i.push([n[0]+(e[0]-n[0])*r,n[1]+(e[1]-n[1])*r,n[2]+(e[2]-n[2])*r,n[0]+(e[0]-n[0])*a,n[1]+(e[1]-n[1])*a,n[2]+(e[2]-n[2])*a])}return i}function oM(n,{budget:e=200,narrow:t=!1}={}){const i=n.filter(a=>a.style&&a.style.flow!=="none");if(!i.length||e<=0)return[];const s=Math.max(1,Math.min(t?2:5,Math.floor(e/i.length))),r=[];for(const a of i)for(let l=0;l<s;l++)r.push({link:a.id,dir:1,offset:l/s,color:a.style.color});return r.slice(0,e)}function lb(n){const e={forwarding:0,blocking:0,learning:0,other:0};for(const t of n.ports){const i=Ti(t.role,t.state).kind;t.state==="forwarding"?e.forwarding++:i==="blocked"?e.blocking++:i==="learning"?e.learning++:e.other++}return`${e.forwarding} forwarding · ${e.blocking} blocked · ${e.learning} learning${e.other?` · ${e.other} other`:""}`}const cb={critical:"bad",warning:"warn",info:"",ok:"ok"},db=[["root","root port, forwarding: gold, flows toward the root"],["designated","designated, forwarding: green, flows away from this switch"],["blocked","alternate / blocked: red, dashed, barrier, no traffic"],["learning","learning / listening: amber, pulsing"],["disabled","disabled: grey"],["broken","inconsistent: orange, barrier"],["unseen","unseen: nothing heard on that port or beyond that hop"]],fu=()=>window.matchMedia("(max-width:600px)").matches;class ub{constructor(){this.stage=he("stpstage"),this.msg=he("stp-msg"),this.sel=null,this.vm=null,this.scene=null,this.sig="",this.gl=Ah(),this.vlan=null,this.narrow=fu(),this.picker=he("stp-vlan"),this.picker.addEventListener("change",()=>this.setVlan(this.picker.value)),he("stp-prev").addEventListener("click",()=>this.step(-1)),he("stp-next").addEventListener("click",()=>this.step(1)),he("stp-reset").addEventListener("click",()=>{this.scene&&this.scene.resetView()}),he("c-stp").addEventListener("keydown",e=>{/^(INPUT|SELECT|TEXTAREA)$/.test(e.target.tagName)||(e.key==="["?this.step(-1):e.key==="]"&&this.step(1))}),this.buildLegend(),window.matchMedia("(max-width:600px)").addEventListener("change",()=>{this.narrow=fu(),this.recreate()}),qe.listeners.push(e=>{e==="stptree"&&this.onData()}),this.onData()}buildLegend(){const e=he("stplegend");e.textContent="";for(const[t,i]of db){const s=X("span"),r=X("i","sq");r.style.background=zn[t]||zn.other,(t==="blocked"||t==="unseen"||t==="disabled"||t==="broken")&&(r.style.opacity=".7"),s.append(r," ",i),e.appendChild(s)}e.appendChild(X("span","mut","crown = root bridge · claw = this switch (you are here)"))}makeScene(){this.scene||!this.gl||Ms(async()=>{const{StpScene:e,showTip:t,hideTip:i}=await import("./stpscene-CqOra-Dq.js");return{StpScene:e,showTip:t,hideTip:i}},__vite__mapDeps([0,1])).then(({StpScene:e,showTip:t,hideTip:i})=>{if(!this.scene)try{this.scene=new e(this.stage,{narrow:this.narrow,onPick:s=>this.select(s),onHover:(s,r,a)=>{if(!s){i();return}t(this.describe(s),r,a)}}),this.scene.v.canvas.tabIndex=0,this.scene.v.canvas.addEventListener("keydown",s=>this.key(s)),this.sig="",this.draw()}catch(s){console.error(s),this.gl=!1,this.scene=null,this.msg.textContent="3D view could not start on this device; the table below has every port.",this.msg.hidden=!1,he("stpdet-tab").open=!0}}).catch(e=>{console.error(e),this.gl=!1,this.msg.textContent="3D view could not load; the table below has every port.",this.msg.hidden=!1})}recreate(){this.scene&&(this.scene.dispose(),this.scene=null),this.sig="",this.makeScene()}setVlan(e){const t=Oa(e);t!=null&&(this.vlan=t,qe.query.stptree=sb(t),this.sel=null,he("stp-why").textContent=`Reading VLAN ${t}…`,bc("stptree"))}stpVlans(){return(this.vm&&this.vm.vlans||[]).filter(e=>e.stp).map(e=>e.id)}step(e){const t=this.stpVlans();if(!t.length)return;const i=t.indexOf(this.vm.vlan),s=t[i<0?0:(i+e+t.length)%t.length];this.setVlan(s)}onData(){const e=this.vm=ab(qe.data.stptree);e.vlan!=null&&this.vlan==null&&(this.vlan=e.vlan),this.fillPicker(),this.text(),this.table(),this.findings(),he("stpsrc").textContent=e.state==="ok"||e.state==="no-root"?`${e.mode||"STP"} · VLAN ${e.vlan}`:e.state==="loading"?"loading":e.state==="no-stp"?`VLAN ${e.vlan} · no spanning tree`:e.state==="not-running"?"spanning tree not running":"no data";const t=JSON.stringify([e.state,e.vlan,e.ports.map(i=>[i.port,i.role,i.state,i.neighbours.map(s=>s.name+s.port)]),e.root,e.weAreRoot,e.upstream]);this.makeScene(),t!==this.sig&&(this.sig=t,this.draw()),this.sel&&this.sel.type==="port"&&!e.ports.some(i=>i.port===this.sel.port)&&(this.sel=null),this.detail()}draw(){const e=this.vm,t=e.state==="ok"||e.state==="no-root";t?this.gl?this.msg.hidden=!0:(this.msg.hidden=!1,this.msg.textContent="3D view needs WebGL, which is not available here. The table below has every port and neighbour.",he("stpdet-tab").open=!0):(this.msg.hidden=!1,this.msg.textContent=e.message),this.scene&&(this.scene.setModel(t?e:null),this.scene.setSelected(this.sel),this.canvasLabel())}canvasLabel(){this.scene&&this.scene.v.canvas.setAttribute("aria-label",`Spanning-tree tree for VLAN ${this.vm.vlan}. ${this.vm.sentence} Use the left and right arrow keys to step through ports; the table below lists every port.`)}fillPicker(){const e=this.vm,t=this.picker,i=e.vlan,s=JSON.stringify(e.vlans.map(a=>[a.id,a.stp,a.name]));if(t.dataset.sig!==s){t.dataset.sig=s,t.textContent="";for(const a of e.vlans){const o=X("option","",`VLAN ${a.id}${a.name?" · "+a.name:""}${a.stp?"":" (no spanning tree)"}`);o.value=String(a.id),t.appendChild(o)}if(!e.vlans.length){const a=X("option","",i?`VLAN ${i}`:"no VLANs read yet");a.value=i?String(i):"",t.appendChild(a)}}i!=null&&(t.value=String(i));const r=this.stpVlans();he("stp-prev").disabled=he("stp-next").disabled=r.length<2,he("stp-mode").textContent=e.mode?`${e.mode}${e.protocol?" ("+e.protocol+")":""}`:""}text(){const e=this.vm,t=he("stp-why");t.textContent=(e.state==="ok"||e.state==="no-root")&&e.sentence||e.message,t.className="stpwhy"+(e.state==="unavailable"?" warn":""),he("stp-scope").textContent=zh,he("stp-counts").textContent=e.state==="ok"||e.state==="no-root"?lb(e)+(e.tc.count!=null?` · ${e.tc.count} topology change(s)${e.tc.age?", last "+e.tc.age+" ago":""}`:""):""}findings(){const e=he("stp-findings");e.textContent="";for(const t of this.vm.findings){const i=X("div","row");i.append(X("span","chip "+(cb[t.severity]||""),t.severity)," ",t.text,...t.evidence?[X("span","mut",` (${t.evidence})`)]:[]),e.appendChild(i)}}table(){const e=he("stptab");e.textContent="";const t=this.vm,i=X("thead"),s=X("tr");for(const o of["Port","Role","State","Cost","Priority","Flags","Neighbour"])s.appendChild(X("th",o==="Cost"||o==="Priority"?"r":"",o));i.appendChild(s),e.appendChild(i);const r=X("tbody");if(!t.ports.length){const o=X("tr"),l=X("td","mut",t.state==="ok"?"no ports run spanning tree in this VLAN":t.message||"no data");l.colSpan=7,o.appendChild(l),r.appendChild(o)}for(const o of t.ports){const l=X("tr"),c=Ti(o.role,o.state),d=X("button","tnode",o.short);d.type="button",d.setAttribute("aria-label",`Show details for ${o.port}`),d.addEventListener("click",()=>this.select({type:"port",port:o.port}));const f=X("td");f.appendChild(d);const u=[o.edge?"edge (PortFast)":"",o.p2p?"point-to-point":"",o.shared?"shared":"",o.bpduGuard?"BPDU guard":"",o.rootGuard?"root guard":"",o.loopGuard?"loop guard":""].filter(Boolean).join(", ");l.append(f,X("td","",o.role||"unknown"),X("td","st "+(c.kind==="blocked"||c.kind==="broken"?"down":c.kind==="learning"?"":"up"),`${c.glyph} ${o.state||"unknown"}`),X("td","r",o.cost==null?"?":o.cost),X("td","r",o.prio==null?"?":`${o.prio}${o.nbr!=null?"."+o.nbr:""}`),X("td","",u||"none reported"),X("td","",o.neighbours.length?o.neighbours.map(g=>`${g.name}${g.port?" "+g.port:""}${g.via?" ("+g.via+")":""}`).join("; "):"unseen")),this.sel&&this.sel.type==="port"&&this.sel.port===o.port&&(l.className="sel"),r.appendChild(l)}e.appendChild(r);const a=this.scene&&this.scene.layout?this.scene.layout.hidden:0;he("stp-more").textContent=a>0?`${a} more port(s) are listed in the table but not drawn on this small screen.`:""}describe(e){const t=this.vm;if(e.type==="port"){const i=t.ports.find(r=>r.port===e.port);if(!i)return["port"];const s=Ti(i.role,i.state);return[`${i.short} · ${s.label}`,i.neighbours.length?`neighbour ${i.neighbours[0].name} ${i.neighbours[0].port}`:"no neighbour heard","click for details"]}return e.type==="switch"?["This switch","you are here",t.weAreRoot?"the root bridge for this VLAN":`root port ${t.root.port||"unknown"}`]:e.type==="node"?e.id==="root"||e.id==="upstream"&&t.upstream&&t.upstream.isRoot?["Root bridge",t.root.address||"not seen",`priority ${t.root.priority==null?"?":t.root.priority}`]:e.id==="hops"?["Switches between here and the root","this switch cannot see them"]:["Upstream bridge",t.upstream?t.upstream.name||t.upstream.address:"unseen"]:[""]}key(e){const t=this.vm?this.vm.ports:[];if(!t.length)return;const i=this.sel&&this.sel.type==="port"?t.findIndex(r=>r.port===this.sel.port):-1,s=r=>{this.select({type:"port",port:t[(r%t.length+t.length)%t.length].port},!0),e.preventDefault()};e.key==="ArrowRight"||e.key==="ArrowDown"?s(i+1):e.key==="ArrowLeft"||e.key==="ArrowUp"?s(i<0?t.length-1:i-1):e.key==="Home"?s(0):e.key==="End"?s(t.length-1):e.key==="Escape"&&this.select(null)}select(e,t){const i=e&&this.sel&&!t&&e.type===this.sel.type&&(e.port||e.id)===(this.sel.port||this.sel.id);this.sel=i?null:e,this.scene&&this.scene.setSelected(this.sel),this.detail(),this.table()}detail(){const e=he("stpdetail");e.textContent="";const t=this.vm,i=this.sel;if(!i){e.appendChild(X("p","mut",t.state==="ok"||t.state==="no-root"?"Click a port, a neighbour or this switch in the picture (or use the table, or the arrow keys on the picture) to see what it is doing and why.":t.message||""));return}if(i.type==="port"){const s=t.ports.find(l=>l.port===i.port);if(!s)return;const r=Ti(s.role,s.state);e.appendChild(X("h3","",`${s.port}`));const a=X("dl"),o=(l,c)=>a.append(X("dt","",l),X("dd","",c));o("role",s.role||"unknown"),o("state",`${r.glyph} ${s.state||"unknown"}`),o("path cost",s.cost==null?"unknown":String(s.cost)),o("port priority",s.prio==null?"unknown":`${s.prio}${s.nbr!=null?" (port id "+s.prio+"."+s.nbr+")":""}`),o("link type",s.shared?"shared":s.p2p?"point-to-point":"unknown"),o("edge / PortFast",s.edge?"yes":"no (or not reported)"),o("BPDU guard",s.guardsKnown?s.bpduGuard?"on":"not reported":"unknown"),o("root guard",s.guardsKnown?s.rootGuard?"on":"not reported":"unknown"),o("loop guard",s.guardsKnown?s.loopGuard?"on":"not reported":"unknown"),s.designatedPort&&o("designated port id",s.designatedPort),s.designatedCost!=null&&o("designated path cost",String(s.designatedCost)),s.bpduSent!=null&&o("BPDUs sent / received",`${s.bpduSent} / ${s.bpduReceived==null?"?":s.bpduReceived}`),s.broken&&o("inconsistency",s.broken),e.appendChild(a),e.appendChild(X("h3","",s.neighbours.length?"Neighbour on this port":"Neighbour")),s.neighbours.length||e.appendChild(X("p","mut","Unseen: no CDP or LLDP neighbour was heard on this port. Spanning tree still runs on it."));for(const l of s.neighbours)e.appendChild(X("div","tlink",`${l.name}${l.port?" · port "+l.port:""} (${l.via||"unknown"})${l.platform?" · "+l.platform:""}${l.mgmt?" · "+l.mgmt:""}`));e.appendChild(X("h3","","In plain words")),e.appendChild(X("p","",rb(s,t.vlan)))}else if(i.type==="switch"){e.appendChild(X("h3","","This switch · you are here"));const s=X("dl"),r=(a,o)=>s.append(X("dt","",a),X("dd","",o));r("bridge id",`${t.bridge.priority==null?"?":t.bridge.priority} ${t.bridge.address||""}`.trim()),r("root bridge",t.weAreRoot?"this switch":t.root.address||"not seen"),t.weAreRoot||(r("root port",t.root.port||"none"),r("cost to root",t.root.cost==null?"unknown":String(t.root.cost))),t.tc.count!=null&&r("topology changes",`${t.tc.count}${t.tc.age?", last "+t.tc.age+" ago":""}${t.tc.from?" from "+t.tc.from:""}`),e.appendChild(s),e.appendChild(X("p","",t.sentence))}else if(i.type==="node"){const s=i.id==="root"||i.id==="upstream"&&t.upstream&&t.upstream.isRoot;e.appendChild(X("h3","",s?"Root bridge":i.id==="hops"?"Switches this switch cannot see":"Upstream bridge"));const r=X("dl"),a=(o,l)=>r.append(X("dt","",o),X("dd","",l));s?(a("bridge address",t.root.address||"not seen"),a("priority",t.root.priority==null?"unknown":String(t.root.priority)),a("default priority?",t.root.basePriority===32768?"yes (32768): elected by lowest MAC":t.root.basePriority==null?"unknown":`no (${t.root.basePriority})`)):i.id==="upstream"&&t.upstream&&(a("name",t.upstream.name||"not heard on CDP/LLDP"),a("bridge address",t.upstream.address),a("its path cost to the root",t.upstream.costToRoot==null?"unknown":String(t.upstream.costToRoot))),e.appendChild(r),e.appendChild(X("p","mut",i.id==="hops"?"The root is more than one switch away. A switch only learns the root and the bridge next to its root port, so the switches in between are not drawn.":s?"The root bridge is the one switch every other switch measures its path against.":"The bridge on the other end of this switch’s root port."))}}}let sa=null;function hb(){return sa||!he("c-stp")||(qe.query.stptree="",sa=new ub,bc("stptree")),sa}const Fi=(n,e,t)=>{const i=document.createElement(n);return e&&(i.className=e),t!=null&&(i.textContent=t),i},pu={root:["■ R","root port"],designated:["● D","designated"],blocked:["◆✕","blocked"],other:["? ","role/state not classified"]};class fb{constructor(e,{getFace:t,list:i,note:s}){this.mode="traffic",this.getFace=t,this.listEl=i,this.noteEl=s,this.chips=new Map,this.marks=new Map,this.layer=Fi("div","fpov"),this.layer.setAttribute("aria-hidden","true"),e.appendChild(this.layer),this.ext={},this.names=[]}setMode(e){this.mode=e,this.refresh()}setCustom(e){this.custom=e,this.mode=e?"custom":"traffic",this.refresh()}setData(e){this.ext=e,this.refresh()}setNames(e){e.join("|")!==this.names.join("|")&&(this.names=e,this.refresh())}refresh(){const{mode:e}=this,t=this.ext;this.marks=new Map;const i=[],s=[];if(e==="custom")this.marks=this.custom||new Map,this.legend=[];else if(e==="stp"){const a=Lh(t.stp);i.push(a.note);for(const[o,l]of a.byPort){const[c,d]=pu[l.kind]||pu.other;this.marks.set(o,{text:c,cls:"stp-"+l.kind,title:`${l.port}: ${d}`}),s.push(`${l.port} — ${d}: ${l.detail.join("; ")}`)}this.legend=[["■ R","root port"],["● D","designated"],["◆✕","blocked / inconsistent"],["(no chip)","role not reported — unknown, not assumed healthy"]]}else if(e==="nbr"){const a=vc(t.cdp,t.protocols);i.push(...a.sources);for(const[o,l]of a.byPort){const c=l.names.join(", ");this.marks.set(o,{text:"▸ "+(c.length>14?c.slice(0,13)+"…":c),cls:"nbr",title:`${l.port}: ${l.items.join("; ")}`}),s.push(`${l.port} — ${l.items.join("; ")}`)}!a.byPort.size&&!a.sources.length&&i.push("no CDP or LLDP neighbours reported"),this.legend=[["▸ name","CDP/LLDP neighbour on this port"],["(no chip)","no neighbour learned (or the source was unreadable — see notes)"]]}else this.legend=[];const r=new Set(this.names.map(ut));for(const a of this.marks.keys())this.names.length&&!r.has(a)&&s.push(`(port ${a} is in the data but not on the faceplate)`);if(this.noteEl){this.noteEl.textContent="";for(const a of i.filter(Boolean))this.noteEl.appendChild(Fi("div","mut",a));if(this.legend&&this.legend.length){const a=Fi("div","ovleg");for(const[o,l]of this.legend){const c=Fi("span");c.append(Fi("b","",o)," "+l),a.appendChild(c)}this.noteEl.appendChild(a)}this.noteEl.hidden=e==="traffic"||e==="custom"}if(this.listEl){this.listEl.textContent="";for(const a of s)this.listEl.appendChild(Fi("li","",a));this.listEl.hidden=!s.length||e==="traffic"||e==="custom"}this.layer.hidden=e==="traffic",this.place()}place(){const e=this.getFace&&this.getFace();for(const t of this.chips.values())t.hidden=!0;if(!(!e||this.mode==="traffic"||!e.portScreen))for(const[t,i]of this.marks){const s=this.names.find(o=>ut(o)===t);if(!s)continue;const r=e.portScreen(s);if(!r||r.behind)continue;let a=this.chips.get(t);a||(a=Fi("span","fchip"),this.layer.appendChild(a),this.chips.set(t,a)),a.hidden=!1,a.className="fchip "+i.cls,a.textContent=i.text,a.title=i.title,a.style.left=r.x+"px",a.style.top=r.y+"px"}}}const Rt=n=>[1,3,5].map(e=>parseInt(n.slice(e,e+2),16)/255),ue={ok:Rt("#3fb950"),warn:Rt("#d28e05"),bad:Rt("#dc3c3d"),blue:Rt(_t.blue),orange:Rt(_t.orange),aqua:Rt(_t.aqua),magenta:Rt(_t.magenta),violet:Rt(_t.violet),grey:Rt("#4a525c"),dim:Rt("#262c34"),none:Rt("#1f3a3a")},ni={rgb:Rt("#39414b"),h:.06,chip:null,unknown:!0},ra=n=>`rgb(${n.map(e=>Math.round(e*255)).join(",")})`,aa=[ue.blue,ue.orange,ue.aqua,ue.magenta,ue.violet,ue.warn,Rt("#7bc1ff"),Rt("#b3d96a")],Go=n=>{const e=Math.min(1,Math.max(0,n));return[.82+.1*e,.62-.38*e,.12+.05*e]},$o=(n,e=2)=>n==null||!Number.isFinite(n)?"no data":n>=100?n.toFixed(0):n.toFixed(e),Ht=n=>n&&n.available!==!1&&!n.error,hn=(n,e)=>`${e}: ${n&&n.error||"not available yet"}`,on=(n,e)=>n.get(ut(e));function or(n){return new Map((n.sample&&n.sample.interfaces||[]).map(e=>[e.name,e]))}function vi(n){const e=n.ext&&n.ext.portfacts;return Ht(e)?new Map((e.ports||[]).map(t=>[ut(t.port),t])):null}function tn(n,e,{legend:t=[],notes:i=[],total:s}={}){const r=new Map;let a=0;for(const o of n.names){const l=e(o);l&&!l.unknown&&a++,r.set(o,l||{...ni,tip:["no data for this port"]})}return{ports:r,legend:t,notes:i,coverage:{have:a,total:s??n.names.length}}}const Ns=[[1e7,"10M",.2],[1e8,"100M",.3],[1e9,"1G",.45],[25e8,"2.5G",.55],[5e9,"5G",.65],[1e10,"10G",.78],[25e9,"25G",.9],[4e10,"40G+",1]],pb=n=>{const e=n&&/(\d+(?:\.\d+)?)\s*([gGmM])?/.exec(String(n.speed||"").replace(/^[as]-/i,""));if(!e)return null;const t=parseFloat(e[1]);return e[2]&&/g/i.test(e[2])?t*1e9:t*1e6},mb=n=>{for(let e=0;e<Ns.length;e++)if(n<=Ns[e][0]*1.01)return e;return Ns.length-1},mu=[Rt("#5b4fc7"),Rt("#6f63da"),ue.violet,Rt("#b3a9ff"),Rt("#8fd0ff"),ue.blue,ue.aqua,Rt("#9be8d6")];function gb(n){const e="▁▂▃▄▅▆▇█",t=n.filter(s=>s!=null),i=Math.max(1,...t);return n.map(s=>s==null?"·":e[Math.min(7,Math.floor(s/i*7.999))]).join("")}function _b(n,e,t=24){const i=n.hist;if(!i||!i.t.length)return null;const s=i.total(e),r=i.from(n.windowS||300),a=s.slice(r);if(!a.length||a.every(c=>c==null))return null;const o=Math.max(1,Math.ceil(a.length/t)),l=[];for(let c=0;c<a.length;c+=o){const d=a.slice(c,c+o).filter(f=>f!=null);l.push(d.length?Math.max(...d):null)}return{seg:a,spark:gb(l)}}const Hs=[{id:"traffic",group:"Traffic and health",label:"Traffic",needs:[],card:"physical",question:"How busy is each port right now?"},{id:"trend",group:"Traffic and health",label:"Busy over time",needs:["trends"],card:"trends",question:"Which ports were busiest over the chosen time window, and which are higher than usual?",compute(n){const e=or(n),t=n.ext.trends,i=new Map;if(Ht(t))for(const r of t.metrics||[]){const a=/^if:(.+):(in|out)_bps$/.exec(r.metric||"");a&&/higher/.test(r.flag||"")&&i.set(ut(a[1]),`${a[2]} ${r.flag}${r.usual!=null?` (usual about ${rn(r.usual)})`:""}`)}const s=tn(n,r=>{const a=e.get(r),o=_b(n,r);if(!a||!o)return null;const l=Math.max(0,...o.seg.filter(u=>u!=null)),c=a.speed_bps,d=c?l/c:null,f=i.get(ut(r));return{rgb:d==null?ue.grey:an(d),h:Math.max(.05,If(l)),chip:f?"▲":d!=null&&d>=.005?`${Math.round(d*100)}%`:null,tip:[`peak in+out ${rn(l)} over the window${d!=null?` (${(d*100).toFixed(1)} % of link speed)`:""}`,`shape: ${o.spark}`,...f?[`▲ ${f}`]:[]]}},{legend:[{rgb:an(.05),label:"quiet"},{rgb:an(.5),label:"busy"},{rgb:an(1),label:"peak at link speed"},{glyph:"▲",label:"higher than usual for this hour"}]});return Ht(t)||s.notes.push(hn(t,'"higher than usual" flags')),s.notes.push("height and colour = the highest in+out rate in the window (the window buttons above); the sparkline text is that window, newest on the right"),s}},{id:"errors",group:"Traffic and health",label:"Errors / discards",needs:["physical"],card:"physical",question:"Which ports have errors or discards, and are they still growing?",compute(n){const e=or(n),t=n.ext.physical,i=new Map(Ht(t)?(t.errors||[]).map(r=>[ut(r.port),r]):[]),s=tn(n,r=>{const a=e.get(r);if(!a)return null;const o=a.rates,l=[o.err_ps,o.disc_ps,o.crc_ps],c=on(i,r);if(l.every(u=>u==null)&&!c)return{...ni,tip:["no error rate yet (waiting for a second sample)"]};const d=Math.max(0,...l.filter(u=>u!=null)),f=[`now: errors ${$o(o.err_ps,3)}/s · discards ${$o(o.disc_ps,3)}/s · CRC ${$o(o.crc_ps,3)}/s`];return c?f.push(`since boot: CRC ${c.crc} · input errors ${c.input} · output discards ${c.out_discards}${c.growing?" · still increasing":""}`):Ht(t)&&f.push("since boot: no error counters"),d>0||c&&c.growing?{rgb:Go(Math.min(1,Math.log10(1+d*100)/2.5+.35)),h:Math.min(.85,.3+Math.log10(1+d*100)/4),chip:"!",tip:f,flag:!0}:c?{rgb:ue.warn,h:.3,chip:"·",tip:[...f,"old errors, not growing now"]}:{rgb:ue.none,h:.12,chip:null,tip:f}},{legend:[{rgb:ue.none,label:"no errors"},{rgb:ue.warn,label:"errors since boot, not growing"},{rgb:Go(.5),label:"errors/discards happening now"},{rgb:Go(1),label:"many per second"}]});return Ht(t)?s.notes.push("the since-boot list holds the 8 worst ports only; a port not in it simply has fewer errors than those"):s.notes.push(hn(t,"since-boot counters (Cables, optics and power card)")),s}},{id:"status",group:"Traffic and health",label:"Link status",needs:["portfacts"],card:"l2stability",question:"Which ports are up, down, administratively off or err-disabled?",compute(n){const e=or(n),t=vi(n),i=tn(n,s=>{const r=e.get(s);if(!r)return null;const a=t&&on(t,s),o=[`oper ${r.oper||"?"} · admin ${r.admin||"?"}`];return a&&o.push(`switch status: ${a.status}`),a&&a.status==="err-disabled"?{rgb:ue.bad,h:.7,chip:"✕",tip:[...o,"shut down by the switch to protect itself (err-disabled)"],flag:!0}:r.up?{rgb:ue.ok,h:.5,chip:null,tip:[...o,"link up"]}:/down|disabled/.test(String(r.admin||""))&&!/up/.test(String(r.admin||""))?{rgb:ue.dim,h:.1,chip:"⏻",tip:[...o,"administratively shut down"]}:{rgb:ue.grey,h:.2,chip:null,tip:[...o,"no link (nothing connected or the far end is down)"]}},{legend:[{rgb:ue.ok,label:"link up"},{rgb:ue.grey,label:"no link"},{rgb:ue.dim,glyph:"⏻",label:"admin down"},{rgb:ue.bad,glyph:"✕",label:"err-disabled"}]});return t||i.notes.push(hn(n.ext.portfacts,"err-disabled detection")),i}},{id:"speed",group:"Layer 2",label:"Speed / duplex",needs:["portfacts"],card:"portfacts",question:"What speed and duplex did each port negotiate, and is any port half duplex or slower than it should be?",compute(n){const e=or(n),t=vi(n),i=tn(n,s=>{const r=e.get(s),a=t&&on(t,s),o=r&&r.speed_bps||pb(a);if(!o)return null;const l={...r||{},speed_bps:o,up:r?r.up:!!(a&&/connected/i.test(a.status||""))},c=mb(o),d=a&&/half/.test(a.duplex||""),f=[`speed ${rn(l.speed_bps)}${a?` (${a.speed})`:""}`,a?`duplex ${a.duplex}${a.type?` · ${a.type}`:""}`:"duplex: no data"];return{rgb:l.up?mu[c]:ue.dim,h:l.up?Ns[c][2]:.08,chip:l.up?`${Ns[c][1]}${d?" ½":""}`:null,tip:l.up?f:[...f,"link down: the speed shown is the last known or the maximum"],flag:!!d}},{legend:[...Ns.map((s,r)=>({rgb:mu[r],label:s[1]})),{glyph:"½",label:"half duplex (a likely cable or setting mismatch)"}]});return i.notes.push("tile height = link speed; down ports are dim"),t||i.notes.push(hn(n.ext.portfacts,"duplex")),i}},{id:"vlan",group:"Layer 2",label:"VLAN",needs:["portfacts"],card:"portfacts",question:"Which VLAN is each port in, and which ports are trunks?",compute(n){const e=vi(n);if(!e)return{ports:new Map,legend:[],notes:[hn(n.ext.portfacts,"VLANs")],coverage:{have:0,total:n.names.length}};const t=[...new Set([...e.values()].filter(r=>r.mode==="access"&&r.vlan!=null).map(r=>r.vlan))].sort((r,a)=>r-a),i=r=>{const a=t.indexOf(r);return a<0?ue.grey:a<aa.length-1?aa[a]:Rt("#8b949e")},s=tn(n,r=>{const a=on(e,r);return a?a.mode==="trunk"?{rgb:ue.violet,h:.6,chip:`T${a.native!=null?" "+a.native:""}`,tip:["trunk",`native VLAN ${a.native==null?"no data":a.native}`,"allowed VLAN list is not read by this view"]}:a.mode==="routed"?{rgb:Rt("#7ea3b8"),h:.5,chip:"R",tip:["routed port (no VLAN)"]}:{rgb:i(a.vlan),h:.4,chip:a.vlan==null?"?":String(a.vlan),tip:[`access VLAN ${a.vlan==null?"no data":a.vlan}`,`status ${a.status}`]}:null},{legend:[...t.slice(0,aa.length-1).map(r=>({rgb:i(r),label:`VLAN ${r}`})),...t.length>aa.length-1?[{rgb:Rt("#8b949e"),label:"other VLANs"}]:[],{rgb:ue.violet,glyph:"T",label:"trunk (number = native VLAN)"}]});return s.notes.push("VLAN colours are assigned by VLAN number on this switch, so the same VLAN keeps its colour while the page is open"),s}},{id:"macs",group:"Layer 2",label:"Learned MACs",needs:["portfacts"],card:"portfacts",question:"How many hosts has the switch learned behind each port?",compute(n){const e=vi(n),t=e?Math.max(1,...[...e.values()].map(s=>s.macs||0)):1,i=tn(n,s=>{const r=e&&on(e,s);return!r||r.macs==null?null:{rgb:r.macs?an(Math.log10(1+r.macs)/Math.log10(1+t)):ue.none,h:r.macs?.2+.8*(Math.log10(1+r.macs)/Math.log10(1+t)):.08,chip:r.macs?String(r.macs):null,tip:[`${r.macs} dynamic MAC address(es) learned`,r.macs>50?"many hosts behind one port: a downstream switch, hub or access point":r.macs>1?"more than one host behind this port":r.macs?"one host":"none learned"]}},{legend:[{rgb:ue.none,label:"none"},{rgb:an(.3),label:"few"},{rgb:an(1),label:`most (${t})`}]});return e?e&&![...e.values()].some(s=>s.macs!=null)&&i.notes.push('the MAC table could not be read, so no value is shown (not "none")'):i.notes.push(hn(n.ext.portfacts,"MAC table")),i}},{id:"auth",group:"Layer 2",label:"802.1X / security",needs:["portfacts"],card:"l2stability",question:"Which ports have an authenticated session (802.1X or MAB) or port-security, and which are failing?",compute(n){const e=vi(n),t=e&&[...e.values()].some(s=>s.auth||s.psec),i=tn(n,s=>{const r=e&&on(e,s);if(!r||r.auth===null&&r.psec===null)return null;const a=[];let o={rgb:ue.dim,h:.1,chip:null,tip:a};if(r.psec&&(a.push(`port-security: ${r.psec.current}/${r.psec.max} addresses · ${r.psec.violations} violation(s) · action ${r.psec.action}`),o=r.psec.violations?{rgb:ue.bad,h:.8,chip:"🔒!",tip:a,flag:!0}:{rgb:ue.aqua,h:.4,chip:"🔒",tip:a}),r.auth){const l=/^auth/.test(r.auth.status)&&r.auth.status!=="unauth";a.push(`${r.auth.method} · ${r.auth.domain} · ${r.auth.status}${r.auth.sessions>1?` · ${r.auth.sessions} sessions`:""}`),o.flag||(o={rgb:l?ue.ok:r.auth.status==="unauth"?ue.bad:ue.warn,h:.5,chip:r.auth.method==="dot1x"?".1X":r.auth.method.toUpperCase().slice(0,4),tip:a,flag:!l})}return a.length||a.push("no 802.1X/MAB session and no port-security on this port"),o},{legend:[{rgb:ue.ok,glyph:".1X",label:"authenticated session"},{rgb:ue.warn,label:"session in progress"},{rgb:ue.bad,label:"unauthorized / port-security violation"},{rgb:ue.aqua,glyph:"🔒",label:"port-security on, no violations"},{rgb:ue.dim,label:"nothing configured or no session"}]});return e&&!t&&i.notes.push("no 802.1X/MAB session and no port-security were reported: either they are not configured or no host has authenticated"),e||i.notes.push(hn(n.ext.portfacts,"802.1X and port-security")),i}},{id:"stp",group:"Layer 2",label:"Spanning tree",needs:["stp"],card:"stp",question:"What role does each port play in spanning tree?",compute(n){const e=Lh(n.ext.stp),t={root:[ue.blue,"■ R","root port"],designated:[ue.aqua,"● D","designated"],blocked:[ue.bad,"◆✕","blocked / inconsistent"],other:[ue.grey,"?","role not classified"]};return tn(n,s=>{const r=on(e.byPort,s);if(!r)return null;const[a,o,l]=t[r.kind]||t.other;return{rgb:a,h:r.kind==="blocked"?.8:.45,chip:o,tip:[l,...r.detail],flag:r.kind==="blocked"}},{legend:[{rgb:ue.blue,glyph:"■ R",label:"root port"},{rgb:ue.aqua,glyph:"● D",label:"designated"},{rgb:ue.bad,glyph:"◆✕",label:"blocked / inconsistent"},{rgb:ni.rgb,label:"role not reported: unknown, not assumed healthy"}],notes:[e.note].filter(Boolean)})}},{id:"nbr",group:"Neighbours and paths",label:"CDP / LLDP",needs:["cdp","protocols"],card:"cdp",question:"Which device is plugged into each port?",compute(n){const e=vc(n.ext.cdp,n.ext.protocols);return tn(n,t=>{const i=on(e.byPort,t);return i?{rgb:ue.aqua,h:.55,chip:"▸ "+(i.names.join(", ").length>14?i.names.join(", ").slice(0,13)+"…":i.names.join(", ")),tip:i.items}:null},{legend:[{rgb:ue.aqua,glyph:"▸ name",label:"CDP/LLDP neighbour"},{rgb:ni.rgb,label:"none learned (or the source was unreadable, see notes)"}],notes:e.sources})}},{id:"uplink",group:"Neighbours and paths",label:"Path to the Border",needs:["protocols","portfacts"],card:"protocols",question:"Which ports carry the path to the Border and to the other routers?",compute(n){const e=n.ext.protocols,t=new Map,i=vi(n);if(Ht(e))for(const[r,a]of Object.entries(e.protocols||{}))for(const o of a.neighbours||[]){const l=o.interface&&ut(o.interface);if(!l)continue;const c=Xl[o.address]||Xl[o.id],d=t.get(l)||{items:[],border:!1,frr:!1,up:!1};d.items.push(`${a.name||r} neighbour ${c?c.label+" ":""}${o.address||o.id}: ${o.state}${o.uptime_s?" for "+ti(o.uptime_s):""}`),d.border=d.border||c&&c.key==="border",d.frr=d.frr||c&&c.key==="frr",d.up=d.up||!!o.up,t.set(l,d)}const s=tn(n,r=>{const a=ut(r),o=t.get(a),l=i&&on(i,r),c=nc(r),d=/^AppGig/i.test(r),f=!!(i&&l&&l.mode==="trunk")||c&&c.slot>0;return d?{rgb:ue.orange,h:.9,chip:"→ B",tip:["the Border container’s own port (AppGigabitEthernet 1/0/1): the path between the switch and the NetClaw Border",...o?o.items:["no routing neighbour reported on it"]],flag:!!(o&&!o.up)}:o?{rgb:o.up?ue.aqua:ue.bad,h:.75,chip:o.border?"→ B":o.frr?"→ FRR":"↗ rtr",tip:o.items,flag:!o.up}:f?{rgb:ue.violet,h:.35,chip:"↑",tip:[c&&c.slot>0?"uplink module port":"trunk port","no routing neighbour reported on it"]}:{rgb:ue.dim,h:.1,chip:null,tip:["an access port: not on a path to the Border"]}},{legend:[{rgb:ue.orange,glyph:"→ B",label:"the Border container’s port / path to the Border"},{rgb:ue.aqua,glyph:"↗ rtr",label:"routing neighbour up"},{rgb:ue.bad,label:"routing neighbour down"},{rgb:ue.violet,glyph:"↑",label:"uplink or trunk without a routing neighbour"}]});return Ht(e)||s.notes.push(hn(e,"routing neighbours")),s}},{id:"qos",group:"Hardware and flows",label:"QoS queue drops",needs:["qosq"],card:"qosq",question:"Which ports are dropping traffic in their hardware queues?",compute(n){const e=n.ext.qosq,t=new Map(Ht(e)?(e.ports||[]).map(s=>[ut(s.port),s]):[]),i=tn(n,s=>{const r=on(t,s);if(!r)return null;const a=(r.queues||[]).reduce((c,d)=>d.drop_pct>(c?c.drop_pct:-1)?d:c,null),o=a?a.drop_pct:0,l=[`${r.total_dropped} bytes dropped of ${r.total_enqueued} enqueued since boot${r.drops_growing?" · still growing":""}`,...(r.queues||[]).filter(c=>c.dropped).map(c=>`queue ${c.queue}: ${c.dropped} dropped (${c.drop_pct} %)`)];return{rgb:o>=5?ue.bad:o>=1?ue.warn:o>0?Rt("#b09a3a"):ue.none,h:Math.min(1,.15+o/10),chip:o>0?`Q${a.queue} ${o}%`:null,tip:l.length>1?l:[...l,"no queue drops"],flag:o>=1}},{legend:[{rgb:ue.none,label:"no drops"},{rgb:Rt("#b09a3a"),label:"under 1 %"},{rgb:ue.warn,label:"1-5 %"},{rgb:ue.bad,label:"over 5 %"},{rgb:ni.rgb,label:"queue statistics not read for this port"}]});return i.notes.push(Ht(e)?`the switch's queue counters are read for up to 4 connected ports (${t.size} here); the other ports are unknown, not clean`:hn(e,"queue statistics")),i}},{id:"flows",group:"Hardware and flows",label:"NetFlow by port",needs:["netflow","portfacts"],card:"netflow",question:"Which ports carry the most NetFlow-measured traffic?",compute(n){const e=n.ext.netflow,t=vi(n),i=Ht(e)&&e.summary,s=new Map;let r=null;if(!i||!(Number(i.flows)>0))r=Ht(e)?"no flows in the current window (no exporter has sent records yet)":hn(e,"NetFlow");else if(!t)r=hn(n.ext.portfacts,"ifIndex-to-port mapping");else{const l=new Map([...t.values()].filter(c=>c.ifindex!=null).map(c=>[String(c.ifindex),ut(c.port)]));l.size||(r="the switch did not report ifIndex numbers, so NetFlow interface numbers cannot be put on a port");for(const[c,d]of[["in",i.in_if||[]],["out",i.out_if||[]]])for(const f of d){const u=l.get(String(f.key));if(!u)continue;const g=s.get(u)||{in:0,out:0};g[c]+=Number(f.bytes)||0,s.set(u,g)}}const a=Math.max(1,...[...s.values()].map(l=>l.in+l.out)),o=tn(n,l=>{const c=on(s,l);if(!r&&!c)return{rgb:ue.dim,h:.08,chip:null,tip:["not among the busiest interfaces in the NetFlow window"]};if(!c)return null;const d=c.in+c.out;return{rgb:an(Math.log10(1+d)/Math.log10(1+a)),h:.2+.8*(Math.log10(1+d)/Math.log10(1+a)),chip:Ls(d),tip:[`in ${Ls(c.in)} · out ${Ls(c.out)} in the last ${i.window_min||15} min (flow records, sampled by the exporter)`]}},{legend:[{rgb:ue.dim,label:"not in the top interfaces"},{rgb:an(.3),label:"some"},{rgb:an(1),label:"most"}]});return r?o.notes.push(r):o.notes.push('only the 8 busiest interfaces (each direction) are kept by the collector; the rest are shown as "not in the top"'),o}},{id:"poe",group:"Hardware and flows",label:"PoE draw",needs:["physical"],card:"physical",question:"How much power is each port delivering, and is any PoE port faulty?",compute(n){const e=n.ext.physical,t=Ht(e)?e.poe:null,i=new Map(t&&t.supported?(t.ports||[]).map(a=>[ut(a.port),a]):[]),s=Ht(e)?t?t.supported?[`budget: ${t.used_w} W used of ${t.available_w} W`]:["this switch reports no PoE (a data-only model or PoE not present), so there is nothing to colour"]:["PoE could not be read"]:[hn(e,"PoE")],r=tn(n,a=>{if(!t||!t.supported)return null;const o=on(i,a);if(!o)return{rgb:ue.dim,h:.06,chip:null,tip:["not a PoE port"]};const l=["faulty","power-deny","fault"].includes(o.oper),c=o.watts||0,d=o.max_w||30;return{rgb:l?ue.bad:c>0?an(Math.min(1,c/d)):ue.none,h:l?.8:Math.max(.1,Math.min(1,c/d)),chip:l?"⚡!":c>0?`${c}W`:null,tip:[`${o.oper} · admin ${o.admin} · ${c} W of ${d} W · class ${o.cls}`],flag:l}},{legend:[{rgb:ue.none,label:"PoE port, no draw"},{rgb:an(.3),label:"light draw"},{rgb:an(1),label:"at the port limit"},{rgb:ue.bad,glyph:"⚡!",label:"faulty / denied"},{rgb:ue.dim,label:"not a PoE port"}]});return r.notes.push(...s),r}},{id:"optics",group:"Hardware and flows",label:"Optics (light)",needs:["physical"],card:"physical",question:"Are the optics receiving and sending good light, and are they within temperature limits?",compute(n){const e=n.ext.physical,t=Ht(e)?e.optics:null,i=new Map;if(t)for(const a of t.readings||[]){const o=ut(a.port),l=i.get(o)||{rows:[],level:"ok"};l.rows.push(a),(a.level==="critical"||a.level==="warning"&&l.level!=="critical")&&(l.level=a.level),i.set(o,l)}const s=Ht(e)?t?t.present?[]:["no optics (transceivers) are installed on this switch, so there is no light level to show"]:["optics could not be read"]:[hn(e,"optics")],r=tn(n,a=>{if(!t||!t.present)return null;const o=on(i,a);if(!o)return{rgb:ue.dim,h:.06,chip:null,tip:["no optic with readings in this port"]};const l=o.rows.find(c=>/receive/i.test(c.metric));return{rgb:o.level==="critical"?ue.bad:o.level==="warning"?ue.warn:ue.ok,h:o.level==="ok"?.4:.85,chip:l&&l.value!=null?`${l.value}${l.unit==="dBm"?"":" "+l.unit}`:null,tip:o.rows.map(c=>`${c.metric}: ${c.value==null?"no data":c.value+" "+c.unit} (alarm ${c.lo_alarm==null?"?":c.lo_alarm} to ${c.hi_alarm==null?"?":c.hi_alarm}) ${c.level||""}`),flag:o.level!=="ok"}},{legend:[{rgb:ue.ok,label:"light and temperature in range"},{rgb:ue.warn,label:"near a limit"},{rgb:ue.bad,label:"out of range"},{rgb:ue.dim,label:"no optic here"}]});return r.notes.push(...s),r}},{id:"changed",group:"Hardware and flows",label:"What changed",needs:[],card:"l2stability",question:"Which ports had something happen recently (link flap, events, state flips)?",compute(n){const e=new Map,t=n.now||Date.now()/1e3,i=(r,a,o)=>{if(!r)return;const l=e.get(r)||[];l.push({t:a,text:o}),e.set(r,l)};for(const r of n.timeline||[]){const a=r.t||r.item&&r.item.t,o=r.type==="episode"?r.summary:r.item?`${r.item.title}${r.item.detail?" ("+r.item.detail+")":""}`:"";if(!(!a||t-a>3600||!o))for(const l of String(o).matchAll(/\b([A-Za-z][A-Za-z-]*\d+(?:\/\d+){1,3})\b/g))i(ut(l[1]),a,o)}for(const[r,a]of n.flips||[])for(const o of a)t-o.t<=3600&&i(r,o.t,`link went ${o.up?"up":"down"} (seen live on this page)`);const s=tn(n,r=>{const a=e.get(ut(r));if(!a)return{rgb:ue.dim,h:.08,chip:null,tip:["nothing recorded in the last hour"]};a.sort((l,c)=>c.t-l.t);const o=t-a[0].t;return{rgb:o<=900?ue.orange:ue.blue,h:o<=900?.9:.5,chip:a.length>1?`↻${a.length}`:"↻",tip:a.slice(0,5).map(l=>`${ti(Math.max(0,t-l.t))} ago: ${l.text}`),flag:o<=900}},{legend:[{rgb:ue.orange,glyph:"↻",label:"changed in the last 15 minutes"},{rgb:ue.blue,label:"changed 15-60 minutes ago"},{rgb:ue.dim,label:"quiet for an hour"}]});return s.notes.push("events come from the Timeline (syslog, findings, changes) that name the port, plus link flips this page saw live; a port that is quiet may simply not have been named"),n.timeline||s.notes.push("the timeline could not be read, so only live flips are shown"),s}}],xi=new Map(Hs.map(n=>[n.id,n])),vb=[...new Set(Hs.map(n=>n.group))];function Mc(n,e){const t=or(n).get(e),i=vi(n),s=i&&on(i,e),r=vc(n.ext.cdp,n.ext.protocols).byPort.get(ut(e)),a=t&&t.rates||{},o=n.ext.physical,l=Ht(o)&&o.poe&&o.poe.supported?(o.poe.ports||[]).find(d=>ut(d.port)===ut(e)):null,c=nc(e);return{name:e,short:Vi(e),up:t?!!t.up:null,speed_bps:t?t.speed_bps:null,mode:s?s.mode:null,vlan:s?s.vlan:null,native:s?s.native:null,errors:[a.err_ps,a.disc_ps,a.crc_ps].some(d=>d!=null&&d>0),poe:!!l,neighbour:r?r.names.join(", "):null,uplink:/^AppGig/i.test(e)||!!(c&&c.slot>0)||(s?s.mode==="trunk":!1),errdisabled:!!(s&&s.status==="err-disabled")}}const Gh=[["up","Up",n=>n.up===!0],["down","Down",n=>n.up===!1],["trunk","Trunk",n=>n.mode==="trunk"],["access","Access",n=>n.mode==="access"],["errors","Errors",n=>n.errors||n.errdisabled],["poe","PoE",n=>n.poe],["nbr","Has neighbour",n=>!!n.neighbour],["uplink","Uplinks",n=>n.uplink]];function xb(n,e,t){for(const[a,,o]of Gh)if(e.has(a)&&!o(n))return!1;const i=String(t||"").trim().toLowerCase();if(!i)return!0;const s=[n.name,n.short,n.neighbour,n.mode,n.vlan!=null?`v${n.vlan} vlan${n.vlan} ${n.vlan}`:""].filter(Boolean).join(" ").toLowerCase(),r=ut(i);return s.includes(i)||!!r&&ut(n.name)===r}function bb(n,e,t){return new Set(n.names.filter(i=>xb(Mc(n,i),e,t)))}function yb(n,e=[],t=Hs.map(i=>i.id)){const i={port:null,layer:null},s=String(n||"").replace(/^#/,"");if(!s.includes("="))return i;let r;try{r=new URLSearchParams(s)}catch{return i}const a=r.get("layer");a&&t.includes(a)&&(i.layer=a);const o=r.get("port");if(o&&o.length<=48){const l=ut(o);i.port=l&&e.find(c=>ut(c)===l)||null,i.wanted=l?o:null}return i}function Vo(n,e,t){const i=new URLSearchParams;e&&i.set("port",Vi(e)),t&&t!=="traffic"&&i.set("layer",t);const s=i.toString().replace(/%2F/gi,"/");return`${n}${s?"#"+s:""}`}function Mb(n,e,t=Hs.map(i=>i.id)){const i=Mc(n,e),s=[`${e}${i.up==null?"":i.up?" (up)":" (down)"}`];for(const r of t){const a=xi.get(r);if(!a||!a.compute)continue;const o=a.compute(n).ports.get(e);!o||o.unknown||s.push(`${a.label}: ${(o.tip||[]).join("; ")}`)}return s.join(`
`)}const oa="http://www.w3.org/2000/svg",$e=(n,e,t)=>{const i=document.createElement(n);return e&&(i.className=e),t!=null&&(i.textContent=t),i},gu="netclaw.edge.viz.face.v1";function Sb({$:n,getFace:e,overlay:t,getCtx:i,onSelect:s,getSelected:r,reduced:a}){const o={layer:"traffic",filters:new Set,q:"",side:"front",res:null,vis:null,busy:!1,wantPort:null};try{const H=JSON.parse(localStorage.getItem(gu)||"null");H&&xi.has(H.layer)&&(o.layer=H.layer)}catch{}const l=()=>{try{localStorage.setItem(gu,JSON.stringify({v:1,layer:o.layer}))}catch{}},c=()=>i(),d=n("facelive"),f=n("layersw");f.textContent="";for(const H of vb){const ie=$e("fieldset","lgrp");ie.appendChild($e("legend","",H));for(const te of Hs.filter(F=>F.group===H)){const F=$e("label","lopt"),ee=$e("input");ee.type="radio",ee.name="layer",ee.value=te.id,ee.checked=te.id===o.layer,ee.addEventListener("change",()=>{ee.checked&&_(te.id)}),F.append(ee,$e("span","",te.label)),ie.appendChild(F)}f.appendChild(ie)}const u=n("facefilters");u.textContent="";for(const[H,ie]of Gh){const te=$e("button","fchipbtn",ie);te.type="button",te.setAttribute("aria-pressed","false"),te.dataset.f=H,te.addEventListener("click",()=>{const F=!o.filters.has(H);F?o.filters.add(H):o.filters.delete(H),te.setAttribute("aria-pressed",String(F)),m()}),u.appendChild(te)}const g=n("facesearch");g.addEventListener("input",()=>{o.q=g.value.slice(0,40),m()});const p=n("faceclear");p.addEventListener("click",()=>{o.filters.clear(),o.q="",g.value="",u.querySelectorAll("button").forEach(H=>H.setAttribute("aria-pressed","false")),m()});function _(H){xi.has(H)&&(o.layer=H,l(),f.querySelectorAll("input").forEach(ie=>{ie.checked=ie.value===H}),m(),R())}function m(){const H=e(),ie=c();if(!ie||!ie.names.length){h(null);return}const te=xi.get(o.layer);if(o.res=te.compute?te.compute(ie):null,o.vis=o.filters.size||o.q?bb(ie,o.filters,o.q):null,H){const ee=o.res?new Map(ie.names.map($=>{const fe=o.res.ports.get($)||ni;return[$,{rgb:fe.rgb,h:fe.h,flag:fe.flag}]})):null;H.setLayer(ee),H.setDim(o.vis?new Set(ie.names.filter($=>!o.vis.has($))):null)}if(t){const ee=new Map;if(o.res)for(const $ of ie.names){const fe=o.res.ports.get($);fe&&fe.chip&&(!o.vis||o.vis.has($))&&ee.set(ut($),{text:fe.chip,cls:"lay"+(fe.flag?" flag":""),title:`${$}: ${(fe.tip||[]).join("; ")}`})}t.setNames(ie.names),t.setCustom(o.res?ee:null)}h(te);const F=r();F&&b(F),n("facecount").textContent=o.vis?`${o.vis.size} of ${ie.names.length} ports match`:"",p.hidden=!o.vis}function h(H){const ie=n("laylegend");if(ie.textContent="",!H)return;const te=$e("p","lq");if(te.appendChild($e("b","",H.label+": ")),te.append(H.question),ie.appendChild(te),!H.compute){ie.appendChild($e("p","mut","tower height = measured rate (log scale, shared by all ports) · colour = utilisation · red ring = errors/discards/CRC · grey stub = link down · left bar = in, right bar = out"));return}const F=o.res;if(!F)return;const ee=$e("div","laykeys");ee.setAttribute("role","list");for(const Te of F.legend){const le=$e("span","lk");le.setAttribute("role","listitem");const ae=$e("i","sq");ae.style.background=ra(Te.rgb||ni.rgb),le.append(ae),Te.glyph&&le.appendChild($e("b","",Te.glyph)),le.append(" "+Te.label),ee.appendChild(le)}const $=$e("span","lk");$.setAttribute("role","listitem");const fe=$e("i","sq unk");fe.style.background=ra(ni.rgb),$.append(fe," no data for this port"),ee.appendChild($),ie.appendChild(ee),ie.appendChild($e("p","mut",`${F.coverage.have} of ${F.coverage.total} ports described by this source${F.coverage.have===0?" — nothing to colour yet":""}`));for(const Te of F.notes)Te&&ie.appendChild($e("p","mut note",Te))}function S(H){const ie=o.res&&o.res.ports.get(H);return ie&&!ie.unknown?ie.tip||[]:o.res?["no data for this port in this layer"]:[]}const M=()=>(xi.get(o.layer)||{}).label;function b(H){const ie=n("detail"),te=c();if(!te)return;let F=ie.querySelector(".layfacts");if(F&&F.dataset.port!==H&&(F.remove(),F=null),!F){F=$e("div","layfacts"),F.dataset.port=H,F.appendChild($e("div","lf-dyn"));const le=$e("div","faceact"),ae=$e("div","askstat mut"),Ne=$e("div","faceout");ae.setAttribute("role","status"),ae.setAttribute("aria-live","polite");const ze=(Pe,We,Je)=>{const ft=$e("button","fbtn",Pe);return ft.type="button",Je&&(ft.title=Je),ft.addEventListener("click",()=>We(ft)),le.appendChild(ft),ft};ze("Why?",()=>C(H,Ne,ae),"Explains the card behind this layer in plain words, from the switch’s real values (read-only)"),ze("Ask NetClaw about this port",Pe=>x(H,Ne,ae,Pe),"Read-only: NetClaw explains the evidence, it cannot change anything"),ze("Copy port facts",async Pe=>{await E(Mb(c(),H)),Pe.textContent="Copied",setTimeout(()=>{Pe.textContent="Copy port facts"},1800)}),ze("Copy link",async Pe=>{await E(location.origin+Vo(location.pathname,H,o.layer)),Pe.textContent="Copied",setTimeout(()=>{Pe.textContent="Copy link"},1800)},"A link that opens this port in this layer"),ze("Clear",()=>s(null)),F.append(le,ae,Ne),ie.appendChild(F)}const ee=F.querySelector(".lf-dyn");ee.textContent="";const $=xi.get(o.layer);if($.compute){ee.appendChild($e("h4","",`In the “${$.label}” layer`));const le=o.res&&o.res.ports.get(H),ae=$e("ul");for(const Ne of le&&!le.unknown?le.tip:["no data for this port in this layer"])ae.appendChild($e("li","",Ne));ee.appendChild(ae)}const fe=$e("details","allay");fe.open=!!F.dataset.open,fe.addEventListener("toggle",()=>{F.dataset.open=fe.open?"1":""}),fe.appendChild($e("summary","","All layers for this port"));const Te=$e("ul");for(const le of Hs){if(!le.compute)continue;let ae;try{ae=(le.id===o.layer&&o.res?o.res:le.compute(te)).ports.get(H)}catch{ae=null}if(!ae||ae.unknown)continue;const Ne=$e("li");Ne.appendChild($e("b","",le.label+": ")),Ne.append((ae.tip||[]).join("; ")),Te.appendChild(Ne)}Te.children.length||Te.appendChild($e("li","mut","no layer has data for this port yet")),fe.appendChild(Te),ee.appendChild(fe)}async function E(H){try{await navigator.clipboard.writeText(H)}catch{const ie=$e("textarea");ie.value=H,ie.setAttribute("readonly",""),document.body.appendChild(ie),ie.select();try{document.execCommand("copy")}catch{}ie.remove()}}async function y(H,ie){const te=await fetch(H,{credentials:"same-origin",headers:{Accept:"application/json"},...ie});if(te.status===401)throw location.href="/",new Error("signed out");return te.json()}async function C(H,ie,te){const F=xi.get(o.layer),ee=F.card;te.textContent="Reading the evidence…",ie.textContent="";try{const $=await y("/edge/api/explain?card="+encodeURIComponent(ee));if(te.textContent="",!$||$.ok===!1){ie.appendChild($e("p","mut",$&&$.message||"No explanation is available for this layer."));return}const fe=ut(H),Te=ze=>{var Pe;return(Pe=String(ze).match(/[A-Za-z][A-Za-z-]*\d+(?:\/\d+){1,3}/g))==null?void 0:Pe.some(We=>ut(We)===fe)},le=$e("div","faceans");le.appendChild($e("b","",`${$.title||ee}: ${$.verdict||""}`)),$.reason&&le.appendChild($e("p","",String($.reason)));const ae=($.findings||[]).filter(ze=>Te(ze.text)||Te(ze.evidence||"")),Ne=($.values||[]).filter(ze=>Te(ze.label)||Te(ze.value));if(ae.length||Ne.length){le.appendChild($e("p","mut",`Parts of this card that name ${Vi(H)}:`));const ze=$e("ul");for(const Pe of ae)ze.appendChild($e("li","",`${Pe.severity}: ${Pe.text}${Pe.evidence?" ("+Pe.evidence+")":""}`));for(const Pe of Ne)ze.appendChild($e("li","",`${Pe.label}: ${Pe.value}`));le.appendChild(ze)}else le.appendChild($e("p","mut",`Nothing in this card singles out ${Vi(H)}; the explanation above is for the whole card.`));ie.appendChild(le)}catch($){te.textContent="Could not load the explanation: "+$.message}}async function x(H,ie,te,F){if(o.busy)return;o.busy=!0,F.disabled=!0;const ee=xi.get(o.layer);te.textContent="NetClaw is reading the evidence…",ie.textContent="";try{let $="";try{$=(await(await fetch("/api/runtime",{credentials:"omit"})).json()).installationId||""}catch{}const fe=`About port ${Vi(H)} only: ${ee.question} Use only the evidence you were given and say plainly when it says nothing about this port.`.slice(0,500),Te=await fetch("/edge/api/explain/ask",{method:"POST",credentials:"same-origin",headers:{"content-type":"application/json","x-edge-action":"explain","x-netclaw-installation":$},body:JSON.stringify({card:ee.card,question:fe})});if(Te.status===401){location.href="/";return}const le=await Te.json().catch(()=>null);if(le&&le.ok){te.textContent="";const ae=$e("div","faceans");String(le.answer).split(/\n{2,}/).forEach(Ne=>{Ne.trim()&&ae.appendChild($e("p","",Ne.trim()))}),ae.appendChild($e("p","mut",`Answered by NetClaw (model: ${le.model||"unknown"}), read-only.`)),ie.appendChild(ae)}else te.textContent=le&&le.message||"NetClaw could not be reached right now. The facts above are still current."}catch($){te.textContent="NetClaw could not be reached: "+$.message}finally{o.busy=!1,F.disabled=!1}}function T(H){const ie=e();if(ie&&ie.setSelected(H),H){b(H);const te=c(),F=te&&Mc(te,H);d.textContent=`${H} selected. ${S(H).join(". ")}${F&&F.neighbour?". Neighbour "+F.neighbour:""}`}else d.textContent="Selection cleared";R()}function R(){const H=r(),ie=Vo(location.pathname+location.search,H,o.layer),te=location.pathname+location.search+location.hash;ie!==te&&(H||o.layer!=="traffic"||/port=|layer=/.test(location.hash))&&history.replaceState(null,"",ie)}const P=(H,ie)=>{const te=document.createElement("a");te.href=URL.createObjectURL(H),te.download=ie,document.body.appendChild(te),te.click(),te.remove(),setTimeout(()=>URL.revokeObjectURL(te.href),4e3)},L=()=>new Date().toISOString().slice(0,19).replace(/[:T]/g,"-");n("face-reset").addEventListener("click",()=>{const H=e();H&&H.resetView(),o.filters.clear(),o.q="",g.value="",u.querySelectorAll("button").forEach(ie=>ie.setAttribute("aria-pressed","false")),_("traffic"),s(null)}),n("face-png").addEventListener("click",()=>{const H=e();H&&H.toPNG(ie=>ie&&P(ie,`faceplate-${o.layer}-${L()}.png`))}),n("face-svg").addEventListener("click",()=>{const H=O();H&&P(new Blob([H],{type:"image/svg+xml"}),`faceplate-${o.layer}-${L()}.svg`)});const B=n("face-fs"),q=n("face").closest(".face-wrap")||n("face");document.fullscreenEnabled||(B.hidden=!0),B.addEventListener("click",()=>{document.fullscreenElement?document.exitFullscreen():q.requestFullscreen().catch(()=>{})}),document.addEventListener("fullscreenchange",()=>{const H=e();B.setAttribute("aria-pressed",String(!!document.fullscreenElement)),H&&setTimeout(()=>{H.v.resize(),H.v.dirty=!0},60)}),n("face-link").addEventListener("click",async H=>{await E(location.origin+Vo(location.pathname,r(),o.layer));const ie=H.currentTarget,te=ie.textContent;ie.textContent="Link copied",setTimeout(()=>{ie.textContent=te},1800)});function O(){const H=e(),ie=c();if(!H||!ie||!H.pos)return null;const te=34,F=[...H.pos.entries()],ee=F.map(([,Je])=>Je.x),$=F.map(([,Je])=>Je.z),fe=Math.min(...ee),Te=Math.min(...$),le=(Math.max(...ee)-fe)*te+2*te+20,ae=o.res?o.res.legend:[],Ne=(Math.max(...$)-Te)*te+2*te+50+ae.length*18+22,ze=document.createElementNS(oa,"svg");ze.setAttribute("xmlns",oa),ze.setAttribute("width",String(Math.round(le))),ze.setAttribute("height",String(Math.round(Ne))),ze.setAttribute("viewBox",`0 0 ${Math.round(le)} ${Math.round(Ne)}`);const Pe=(Je,ft,ot)=>{const St=document.createElementNS(oa,Je);for(const[xt,wt]of Object.entries(ft))St.setAttribute(xt,String(wt));return ot!=null&&(St.textContent=ot),ze.appendChild(St),St};Pe("rect",{width:le,height:Ne,fill:"#0d1117"}),Pe("text",{x:12,y:20,fill:"#e6edf3","font-family":"sans-serif","font-size":14,"font-weight":700},`NetClaw Edge faceplate — ${M()} — ${new Date().toISOString().slice(0,19)}Z`);for(const[Je,ft]of F){const ot=o.res&&o.res.ports.get(Je)||null,St=o.vis&&!o.vis.has(Je),xt=12+(ft.x-fe)*te,wt=36+(ft.z-Te)*te,I=St?[.1,.12,.15]:ot?ot.rgb:[.23,.25,.28],Xt=Pe("rect",{x:xt,y:wt,width:te-4,height:te-4,rx:3,fill:ra(I),stroke:ot&&ot.flag&&!St?"#ff7b7b":"#30363d","stroke-width":ot&&ot.flag?2:1}),dt=document.createElementNS(oa,"title");dt.textContent=`${Je}: ${ot&&!ot.unknown?(ot.tip||[]).join("; "):"no data"}`,Xt.appendChild(dt),Pe("text",{x:xt+(te-4)/2,y:wt+te-8,fill:"#c9d1d9","font-family":"sans-serif","font-size":7,"text-anchor":"middle"},Vi(Je).replace(/^[A-Za-z]+/,"")),ot&&ot.chip&&!St&&Pe("text",{x:xt+(te-4)/2,y:wt+13,fill:"#ffffff","font-family":"sans-serif","font-size":9,"font-weight":700,"text-anchor":"middle",stroke:"#010409","stroke-width":2,"paint-order":"stroke"},String(ot.chip).slice(0,7))}let We=36+(Math.max(...$)-Te)*te+te+14;for(const Je of ae)Pe("rect",{x:12,y:We-10,width:12,height:12,fill:ra(Je.rgb||ni.rgb)}),Pe("text",{x:30,y:We,fill:"#c9d1d9","font-family":"sans-serif","font-size":11},`${Je.glyph?Je.glyph+" ":""}${Je.label}`),We+=18;return`<?xml version="1.0" encoding="UTF-8"?>
`+new XMLSerializer().serializeToString(ze)}const Y=n("rearview"),K=n("face");document.querySelectorAll("input[name=faceside]").forEach(H=>H.addEventListener("change",()=>{H.checked&&ne(H.value)}));function ne(H){if(o.side=H,Y.hidden=H!=="rear",K.hidden=H==="rear",n("laylegend").hidden=H==="rear",n("layersw").hidden=H==="rear",n("facetools2").hidden=H==="rear",n("detail").hidden=H==="rear",H==="rear")re();else{const ie=e();ie&&(ie.v.resize(),ie.v.dirty=!0)}}function re(){Y.textContent="";const H=c(),ie=H&&H.ext||{},te=ie.hardware,F=ie.physical;Y.appendChild($e("p","mut","The back of the switch as far as the switch reports it. Items the switch does not report are labelled, never drawn as healthy."));const ee=$e("div","rear"),$=(ae,Ne,ze,Pe)=>{const We=$e("div","rtile "+(Pe||""));We.setAttribute("role","group"),We.setAttribute("aria-label",`${ae}: ${Ne}`),We.appendChild($e("b","",ae)),We.appendChild($e("span","rs",Ne)),ze.forEach(Je=>We.appendChild($e("span","mut",Je))),ee.appendChild(We)},fe=ae=>/ok|good|ready|present|normal|on\b/i.test(ae)&&!/not|fail|bad/i.test(ae)?"ok":/not present/i.test(ae)?"dim":"bad";if(te&&te.available!==!1){for(const ae of te.psus||[])$(`Power supply ${ae.slot}`,ae.status,[ae.model,ae.watts!=null?`${ae.watts} W`:""].filter(Boolean),fe(ae.status));te.psu_redundancy&&$("PSU redundancy",String(te.psu_redundancy).slice(0,80),[],/^redundant/i.test(String(te.psu_redundancy))?"ok":/unknown/i.test(String(te.psu_redundancy))?"dim":"bad");for(const ae of te.fans||[])$(ae.name,ae.status,[],fe(ae.status));for(const ae of te.temps||[])$(`Temperature: ${ae.sensor||"sensor"}`,ae.value!=null?`${ae.value} °C`:ae.state||"no data",[ae.state&&ae.value!=null?ae.state:"",ae.yellow!=null?`warn at ${ae.yellow} °C`:""].filter(Boolean),/red|crit|fail/i.test(ae.state||"")||/yellow|warn/i.test(ae.state||"")?"bad":"ok");!(te.psus||[]).length&&!(te.fans||[]).length&&$("Power and fans","not reported",["the switch printed no power/fan rows"])}else $("Power and fans","no data",[te&&te.error||"hardware card not available yet"],"dim");const Te=F&&F.available!==!1?F.stack:null;if(Te&&Te.length)for(const ae of Te)$(`Stack member ${ae.num}${ae.local?" (this)":""}`,`${ae.role} · ${ae.state}`,[`priority ${ae.priority}`],ae.state==="Ready"?"ok":"bad");else $("Stack members","no data",[F&&F.error||"stack could not be read"],"dim");for(const ae of F&&F.stack_power||[])$(`Stack power ${ae.name}`,`${ae.avail_w} W free`,[`${ae.alloc_w} of ${ae.total_w} W allocated`],ae.avail_w>0?"ok":"bad");const le=H&&H.sample&&H.sample.interfaces.find(ae=>/^GigabitEthernet0\/0$/.test(ae.name));$("Management port (Gi0/0)",le?le.up?"link up":"no link":"not on the interface list",[],le&&le.up?"ok":"dim"),$("Console, USB, stack ports","not monitored",["this switch gives no counters or state for them to this view"],"dim"),Y.appendChild(ee)}const xe=H=>{const ie=e(),te=c();if(!ie||!te||!te.names.length)return;const F={ArrowRight:[1,0],ArrowLeft:[-1,0],ArrowDown:[0,1],ArrowUp:[0,-1]};if(H.key==="Escape"){s(null);return}if(!F[H.key]&&H.key!=="Home")return;H.preventDefault();const ee=r();let $;if(!ee||H.key==="Home")$=te.names.find(fe=>!o.vis||o.vis.has(fe));else{$=ie.neighbourOf(ee,...F[H.key]);let fe=0;for(;$&&o.vis&&!o.vis.has($)&&fe++<60;)$=ie.neighbourOf($,...F[H.key])}$&&s($)};function Se(){const H=e()&&e().v.canvas;H&&!H.dataset.fk&&(H.dataset.fk="1",H.tabIndex=0,H.addEventListener("keydown",xe),H.setAttribute("aria-describedby","facekeys"))}function Ce(){const H=c(),ie=yb(location.hash,H?H.names:[]);ie.layer&&_(ie.layer),ie.port?(s(ie.port),n("c-face").scrollIntoView({block:"start"}),o.wantPort=null):ie.wanted&&!H&&(o.wantPort=ie.wanted)}return window.addEventListener("hashchange",()=>{/port=|layer=/.test(location.hash)&&Ce()}),/port=|layer=/.test(location.hash)&&n("c-face").scrollIntoView({block:"start"}),{refresh:m,tipLines:S,selected:T,applyHash:Ce,attachCanvas:Se,getLayer:()=>o.layer,setLayer:_,renderRear:()=>{o.side==="rear"&&re()}}}const wb={20:"FTP data",21:"FTP",22:"SSH",23:"Telnet",25:"SMTP",53:"DNS",67:"DHCP",68:"DHCP",69:"TFTP",80:"HTTP",110:"POP3",123:"NTP",143:"IMAP",161:"SNMP",162:"SNMP trap",179:"BGP",389:"LDAP",443:"HTTPS",445:"SMB",514:"Syslog",830:"NETCONF",2055:"NetFlow",3389:"RDP",5222:"XMPP",5514:"Syslog",6514:"Syslog TLS",8080:"HTTP alt",8443:"HTTPS alt",9339:"gNMI",9995:"NetFlow",57400:"gNMI"},Ba=n=>n!=null&&wb[n]||null,$h=[{id:"web",label:"Web (HTTP, HTTPS)",color:"#0072B2"},{id:"dns",label:"DNS",color:"#E69F00"},{id:"mgmt",label:"Management (SSH, NETCONF, gNMI, SNMP)",color:"#009E73"},{id:"telemetry",label:"Telemetry (NetFlow, syslog, traps)",color:"#CC79A7"},{id:"time",label:"Time (NTP)",color:"#F0E442"},{id:"routing",label:"Routing (BGP, OSPF, EIGRP)",color:"#56B4E9"},{id:"icmp",label:"ICMP",color:"#D55E00"},{id:"other",label:"Other",color:"#999999"}],_u=Object.fromEntries($h.map(n=>[n.id,n])),Yl=n=>_u[n]||_u.other,vu={80:"web",443:"web",8080:"web",8443:"web",53:"dns",22:"mgmt",23:"mgmt",830:"mgmt",161:"mgmt",9339:"mgmt",57400:"mgmt",162:"telemetry",514:"telemetry",5514:"telemetry",6514:"telemetry",2055:"telemetry",9995:"telemetry",123:"time",179:"routing"};function Vh(n,e){const t=String(n||"").toUpperCase();return t==="ICMP"||t==="ICMPV6"?"icmp":t==="OSPF"||t==="EIGRP"||t==="GRE"?t==="GRE"?"other":"routing":e!=null&&vu[e]?vu[e]:"other"}const Eb={10:"AF11",12:"AF12",14:"AF13",18:"AF21",20:"AF22",22:"AF23",26:"AF31",28:"AF32",30:"AF33",34:"AF41",36:"AF42",38:"AF43"},Tb={0:"CS0",8:"CS1",16:"CS2",24:"CS3",32:"CS4",40:"CS5",48:"CS6",56:"CS7"};function Ab(n){const e=Number(n);return Number.isFinite(e)?e===46?"EF (46)":e===0?"CS0 default (0)":`${Eb[e]||Tb[e]||"DSCP"} (${e})`:String(n)}const za=["#999999","#56B4E9","#0072B2","#009E73","#E69F00","#D55E00","#CC79A7","#F0E442","#7B6FD0","#44AA99"];function Cb(n){const e=String(n??"");if(e==="~other")return{src:null,dst:null,proto:null,port:null,other:!0,label:"(other)"};const t=e.match(/^(.+?)>(.+?)(?:\s+(\S+))?$/);if(!t)return{src:null,dst:null,proto:null,port:null,label:e};const i=(t[3]||"").split("/"),s=i[0]||"?",r=i[1]!==void 0&&/^\d+$/.test(i[1])?Number(i[1]):null,a=Ba(r);return{src:t[1],dst:t[2],proto:s,port:r,label:t[3]?`${a?a+" ":""}${t[3]}`:""}}const ki=n=>Number.isFinite(Number(n))?Number(n):0,yi="(other)";function Rb(n,{topN:e=6,maxLinks:t=14}={}){const i=n||{},s=(Array.isArray(i.conversations)?i.conversations:[]).map(h=>({...Cb(h.key),bytes:ki(h.bytes),packets:ki(h.packets),flows:ki(h.flows)})).filter(h=>h.bytes>0||h.packets>0),r=Math.max(1,ki(i.window_min)*60);if(!s.length)return{state:"empty",links:[],left:[],right:[],total:0,windowS:r};const a=h=>{const S=new Map;for(const M of s){const b=M[h];b&&S.set(b,(S.get(b)||0)+M.bytes)}return[...S.entries()].sort((M,b)=>b[1]-M[1]||String(M[0]).localeCompare(String(b[0]))).slice(0,e).map(M=>M[0])},o=new Set(a("src")),l=new Set(a("dst")),c=new Map;for(const h of s){const S=h.src&&o.has(h.src)?h.src:yi,M=h.dst&&l.has(h.dst)?h.dst:yi,b=h.other?"other":Vh(h.proto,h.port),E=`${S}→${M}→${h.other?"~":(h.proto||"?")+"/"+(h.port==null?"":h.port)}`,y=c.get(E)||{id:E,src:S,dst:M,proto:h.proto,port:h.port,group:b,label:h.label,bytes:0,packets:0,flows:0,ports:new Set,folded:0};y.bytes+=h.bytes,y.packets+=h.packets,y.flows+=h.flows,h.port!=null&&y.ports.add(h.port),c.set(E,y)}let d=[...c.values()].sort((h,S)=>S.bytes-h.bytes||h.id.localeCompare(S.id));if(d.length>t){const h=d.slice(0,t-1),S=d.slice(t-1),M=new Map;for(const b of S){const E=`${b.src}→${b.dst}→rest`,y=M.get(E)||{id:E,src:b.src,dst:b.dst,proto:null,port:null,group:"other",label:"smaller conversations",bytes:0,packets:0,flows:0,ports:new Set,folded:0};y.bytes+=b.bytes,y.packets+=b.packets,y.flows+=b.flows,y.folded+=1,b.ports.forEach(C=>y.ports.add(C)),M.set(E,y)}d=[...h,...M.values()].sort((b,E)=>E.bytes-b.bytes||b.id.localeCompare(E.id))}const f=d.reduce((h,S)=>h+S.bytes,0),u=ki(i.bytes);if(u>f*1.02&&u-f>0){const h=Math.max(0,ki(i.packets)-d.reduce((M,b)=>M+b.packets,0)),S=Math.max(0,ki(i.flows)-d.reduce((M,b)=>M+b.flows,0));d.push({id:"rest",src:yi,dst:yi,proto:null,port:null,group:"other",label:"not in the top lists",bytes:u-f,packets:h,flows:S,ports:new Set,folded:0,rest:!0})}const g=h=>{const S=new Map;for(const M of d)S.set(M[h],(S.get(M[h])||0)+M.bytes);return S},p=h=>[...h.entries()].sort((S,M)=>(S[0]===yi)-(M[0]===yi)||M[1]-S[1]||String(S[0]).localeCompare(String(M[0]))).map(([S,M])=>({key:S,bytes:M})),_=p(g("src")),m=p(g("dst"));for(const h of d)h.pps=h.packets/r,h.bps=h.bytes*8/r,h.ports=[...h.ports].sort((S,M)=>S-M);return{state:"live",links:d,left:_,right:m,total:d.reduce((h,S)=>h+S.bytes,0),windowS:r}}function Pb(n,e,t,{gap:i=8,nodeW:s=10}={}){if(!n||n.state!=="live"||e<=0||t<=0)return{nodes:[],links:[]};const r=n.left.length,a=n.right.length,o=n.total||1,l=Math.max(0,Math.min((t-i*(Math.max(r,a)-1))/o,t)),c=(h,S)=>{let M=0;return h.map(b=>{const E={side:S,key:b.key,bytes:b.bytes,y:M,h:b.bytes*l,x:S==="L"?0:e-s,w:s};return M+=E.h+i,E})},d=[...c(n.left,"L"),...c(n.right,"R")],f=(h,S)=>d.find(M=>M.side===h&&M.key===S),u=new Map(n.left.map((h,S)=>[h.key,S])),g=new Map(n.right.map((h,S)=>[h.key,S])),p=n.links.map(h=>({...h,th:h.bytes*l,x0:s,x1:e-s})),_=new Map,m=new Map;for(const h of p)(_.get(h.src)||_.set(h.src,[]).get(h.src)).push(h),(m.get(h.dst)||m.set(h.dst,[]).get(h.dst)).push(h);for(const[h,S]of _){S.sort((b,E)=>g.get(b.dst)-g.get(E.dst)||E.bytes-b.bytes);let M=f("L",h).y;for(const b of S)b.sy=M,M+=b.th}for(const[h,S]of m){S.sort((b,E)=>u.get(b.src)-u.get(E.src)||E.bytes-b.bytes);let M=f("R",h).y;for(const b of S)b.ty=M,M+=b.th}return{nodes:d,links:p}}const Lb=n=>n*n*(3-2*n),Ma=(n,e)=>n.sy+(n.ty-n.sy)*Lb(e);function Db(n,e,t){for(let i=n.length-1;i>=0;i--){const s=n[i];if(e<s.x0||e>s.x1)continue;const r=(e-s.x0)/(s.x1-s.x0),a=Ma(s,r),o=Math.max(s.th,2);if(t>=a-1&&t<=a+o+1)return s}return null}const xu=(n,e,t,i=.35)=>n==null?e:n+(e-n)*(1-Math.exp(-Math.max(0,t)/i));function Hh(n,e,t=1){const i=new Array(n.length).fill(0),s=n.map((l,c)=>[l,c]).filter(l=>l[0]>0).sort((l,c)=>c[0]-l[0]);if(!s.length||e<=0)return i;if(e<=s.length*t){for(const[,l]of s.slice(0,Math.floor(e/t)))i[l]=t;return i}const r=s.reduce((l,c)=>l+c[0],0),a=e-s.length*t;let o=0;for(const[l,c]of s){const d=Math.floor(a*l/r);i[c]=t+d,o+=d}return i[s[0][1]]+=a-o,i}class Ib{constructor(e=300){this.windowS=e,this.last=new Map,this.pts=new Map,this.resets=new Map}push(e,t,i){if(i==null||!Number.isFinite(Number(i)))return null;i=Number(i);const s=this.last.get(e);this.last.set(e,{t,c:i});let r=null;s&&t>s.t&&(i<s.c?this.resets.set(e,(this.resets.get(e)||0)+1):r=(i-s.c)/(t-s.t));const a=this.pts.get(e)||[];for(a.push({t,rate:r,counter:i}),this.pts.set(e,a);a.length&&a[0].t<t-this.windowS;)a.shift();return r}series(e){return this.pts.get(e)||[]}keys(){return[...this.pts.keys()]}resetCount(e){return this.resets.get(e)||0}clear(e){for(const t of[...this.pts.keys()])(!e||t.startsWith(e))&&(this.pts.delete(t),this.last.delete(t))}}function Nb(n,e){return e.map(t=>{const i=n.map(a=>t.v[a]==null?null:Math.max(0,t.v[a]));if(i.every(a=>a==null))return{t:t.t,parts:null};const s=i.reduce((a,o)=>a+(o||0),0);if(!(s>0))return{t:t.t,parts:null};let r=0;return{t:t.t,parts:n.map((a,o)=>{const l=(i[o]||0)/s,c={key:a,from:r,to:r+l};return r+=l,c})}})}const It=n=>Math.round(n*100)/100;function Wh(n){let e="",t=!1;for(const i of n){if(i.y==null||!Number.isFinite(i.y)){t=!1;continue}e+=`${t?"L":"M"}${It(i.x)} ${It(i.y)}`,t=!0}return e}function Xh(n,e){const t=[];let i=[];const s=()=>{if(i.length>1)t.push(`M${It(i[0].x)} ${It(e)}`+i.map(r=>`L${It(r.x)} ${It(r.y)}`).join("")+`L${It(i[i.length-1].x)} ${It(e)}Z`);else if(i.length===1){const r=i[0];t.push(`M${It(r.x-1)} ${It(e)}L${It(r.x-1)} ${It(r.y)}L${It(r.x+1)} ${It(r.y)}L${It(r.x+1)} ${It(e)}Z`)}i=[]};for(const r of n)r.y==null||!Number.isFinite(r.y)?s():i.push(r);return s(),t}function Ub(n,e,t){const i=[];let s=[];const r=()=>{if(s.length>1){const a=s.map(l=>`${It(l.x)} ${It(t-l.to*(t-e))}`),o=s.slice().reverse().map(l=>`${It(l.x)} ${It(t-l.from*(t-e))}`);i.push(`M${a.join("L")}L${o.join("L")}Z`)}s=[]};for(const a of n)a?s.push(a):r();return r(),i}function Fb(n,e,t,i,s){const r=n.filter(c=>c.value>0),a=r.reduce((c,d)=>c+d.value,0);if(!a)return[];let o=-Math.PI/2;const l=(c,d)=>`${It(e+c*Math.cos(d))} ${It(t+c*Math.sin(d))}`;return r.map(c=>{const d=c.value/a,f=Math.min(d,.99999)*Math.PI*2,u=o+f,g=f>Math.PI?1:0,p=`M${l(s,o)}A${s} ${s} 0 ${g} 1 ${l(s,u)}L${l(i,u)}A${i} ${i} 0 ${g} 0 ${l(i,o)}Z`;return o+=d*Math.PI*2,{...c,frac:d,d:p}})}function kb(n,e){const t=e.reduce((r,a)=>r+(n[a]||0),0);if(!t)return[];let i=0;const s=[];for(const r of e){const a=n[r]||0;a&&(s.push({key:r,count:a,start:i/t,end:(i+a)/t}),i+=a)}return s}function Ob(n){const e={critical:0,warning:0,info:0,ok:0};for(const t of Array.isArray(n)?n:[]){const i=String(t&&t.severity||"").toLowerCase();i in e?e[i]++:e.info++}return e}const Bb=n=>n.critical?"critical":n.warning?"warning":n.info?"info":n.ok?"ok":"unknown";function zb(n){if(!n||n.available===!1)return`no data: ${n&&n.error||"unavailable"}`;const e=Array.isArray(n.findings)?n.findings:[];for(const t of["critical","warning","info","ok"]){const i=e.find(s=>String(s.severity).toLowerCase()===t);if(i&&i.text)return String(i.text)}return n.explain?String(n.explain).slice(0,160):"nothing reported"}function bu(n){const e=new Date(n),t=e.getUTCSeconds()+e.getUTCMilliseconds()/1e3,i=e.getUTCMinutes()+t/60;return{hour:(e.getUTCHours()%12+i/60)/12*Math.PI*2,minute:i/60*Math.PI*2,second:t/60*Math.PI*2}}function yu(n){const e=String(n||"").match(/^(\d{4})-(\d{2})-(\d{2}) (\d{2}):(\d{2}):(\d{2})/);return e?Date.UTC(+e[1],+e[2]-1,+e[3],+e[4],+e[5],+e[6]):null}function Mu(n){if(n==null||!Number.isFinite(n))return"skew unknown";const e=Math.abs(n);return e<.5?"clocks agree":`Border is ${e.toFixed(1)} s ${n>0?"ahead of":"behind"} the switch`}const Gb=n=>n==null?"unknown":Math.abs(n)>60?"critical":Math.abs(n)>5?"warning":"ok";function qh(n,e,t){const i=n&&n.queues||[],s=e&&t>e.t?t-e.t:null,r=i.map(l=>{const c=e&&e.q&&e.q[l.queue];let d=null,f=null;return s&&c&&l.enqueued>=c.enq&&(d=(l.enqueued-c.enq)/s),s&&c&&l.dropped>=c.drop&&(f=(l.dropped-c.drop)/s),{queue:l.queue,enqueued:l.enqueued,dropped:l.dropped,dropPct:l.drop_pct,share:l.share_pct,rate:d,dropRate:f}}),a=r.some(l=>l.rate!=null),o=Math.max(1e-9,...r.map(l=>a?l.rate||0:l.enqueued));for(const l of r)l.fill=Math.min(1,(a?l.rate||0:l.enqueued)/o);return{rows:r,live:a,snapshot:{t,q:Object.fromEntries(i.map(l=>[l.queue,{enq:l.enqueued,drop:l.dropped}]))}}}function $b(n){if(n==null||!Number.isFinite(n))return{color:"#2a3139",level:"unknown",text:"unknown"};const e=Math.max(0,Math.min(1,n/5)),t=(c,d,f)=>Math.round(c+(d-c)*f),i=[42,157,110],s=[214,160,20],r=[213,70,40],[a,o,l]=e<.5?[i,s,e*2]:[s,r,(e-.5)*2];return{color:`rgb(${t(a[0],o[0],l)},${t(a[1],o[1],l)},${t(a[2],o[2],l)})`,level:n>=5?"critical":n>=1?"warning":"ok",text:`${n}% dropped`}}function Vb(n,e,t,i,s=8){const r=Math.max(1,t-e);return n.filter(a=>a.t>=e&&a.t<=t+60).map(a=>({...a,x:Math.max(s,Math.min(i-s,s+(a.t-e)/r*(i-2*s)))})).sort((a,o)=>a.x-o.x)}function Hb(n){const e=[];for(const t of n&&n.entries||[])t.type==="episode"?e.push({t:t.t,severity:t.severity,title:t.summary||"episode",detail:`${(t.items||[]).length} related changes`,episode:!0}):t.item&&e.push({t:t.item.t,severity:t.item.severity,title:t.item.title,detail:t.item.detail||"",kind:t.item.kind});return e.filter(t=>Number.isFinite(t.t))}function Wb(n,e){if(!n||n.state!=="live"||!e||!e.size)return n;const t=n.links.filter(r=>!e.has(r.group));if(!t.length)return{...n,state:"live",links:[],left:[],right:[],total:0,filteredAll:!0};const i=r=>{const a=new Map;for(const o of t)a.set(o[r],(a.get(o[r])||0)+o.bytes);return a},s=r=>[...r.entries()].sort((a,o)=>(a[0]===yi)-(o[0]===yi)||o[1]-a[1]||String(a[0]).localeCompare(String(o[0]))).map(([a,o])=>({key:a,bytes:o}));return{...n,links:t,left:s(i("src")),right:s(i("dst")),total:t.reduce((r,a)=>r+a.bytes,0)}}function Xb(n,e,t,i){const s=n.length,r=n.slice();if(!s)return r;for(let a=0;a<s;a++)r[a]=Math.max(a?r[a-1]+e:t,r[a]);for(let a=s-1;a>=0;a--)r[a]=Math.min(a<s-1?r[a+1]-e:i,r[a]);for(let a=0;a<s;a++)r[a]=Math.max(a?r[a-1]+e:t,r[a]);return r}function Us(n,e,t){const i=String(n??"");if(t(i)<=e)return i;let s=0,r=i.length;for(;s<r;){const a=s+r+1>>1;t(i.slice(0,a)+"…")<=e?s=a:r=a-1}return s?i.slice(0,s)+"…":"…"}const qb=7,la=28;class Su{constructor(e,{compact:t=!1,legend:i=null,table:s=null,onModel:r=null}={}){this.host=e,this.compact=t,this.legendBox=i,this.table=s,this.onModel=r,this.canvas=X("canvas"),this.canvas.tabIndex=0,this.canvas.setAttribute("role","img"),this.canvas.setAttribute("aria-label","NetFlow river: no data yet"),e.appendChild(this.canvas),this.ctx=this.canvas.getContext("2d"),this.size=Oh(this.canvas,e,()=>{this.relayout(),this.invalidate()}),this.model={state:"empty",links:[],left:[],right:[],total:0},this.shown=this.model,this.emptyTitle="waiting for the first read",this.emptyWhy="",this.hidden=new Set,this.cur=new Map,this.curNodes=new Map,this.parts=new Map,this.hover=null,this.focusIdx=-1,this.wantsParticles=!0,this.m=this.margins(),this.canvas.addEventListener("pointermove",a=>this.onMove(a)),this.canvas.addEventListener("pointerleave",()=>{this.hover=null,Ei(),this.invalidate()}),this.canvas.addEventListener("keydown",a=>this.onKey(a)),this.canvas.addEventListener("blur",()=>{this.focusIdx=-1,this.hover=null,Ei(),this.invalidate()}),Fh(this)}narrow(){return this.compact||this.size.w<560}margins(){return this.compact?{l:74,r:92,t:18,b:6}:this.size.w<560?{l:70,r:92,t:18,b:6}:{l:Math.min(190,Math.max(96,this.size.w*.16)),r:Math.min(220,Math.max(112,this.size.w*.19)),t:24,b:8}}active(){return this.shown.state==="live"&&this.shown.links.length>0}setSummary(e,{title:t,why:i}={}){this.emptyTitle=t||"no flows yet",this.emptyWhy=i||"",this.model=Rb(e,this.compact?{topN:4,maxLinks:8}:{topN:7,maxLinks:16}),this.apply()}setEmpty(e,t){this.emptyTitle=e,this.emptyWhy=t||"",this.model={state:"empty",links:[],left:[],right:[],total:0},this.apply()}setHidden(e){this.hidden=e,this.apply()}apply(){this.shown=Wb(this.model,this.hidden),this.shown.filteredAll&&(this.emptyTitle="every colour class is hidden",this.emptyWhy="use the legend buttons to show one again"),this.relayout(),this.refreshLegend(),this.refreshTable(),this.refreshAria(),this.onModel&&this.onModel(this.model),this.invalidate()}relayout(){this.m=this.margins();const e=this.size.w-this.m.l-this.m.r,t=this.size.h-this.m.t-this.m.b;this.target=Pb(this.shown,e,t,{gap:this.compact?6:9,nodeW:10});const i=new Set;for(const r of this.target.links){i.add(r.id);let a=this.cur.get(r.id);a||(a={id:r.id,sy:r.sy,ty:r.ty,th:r.th,a:0},this.cur.set(r.id,a)),Object.assign(a,{tsy:r.sy,tty:r.ty,tth:r.th,x0:r.x0,x1:r.x1,aT:1,meta:r})}for(const[r,a]of this.cur)i.has(r)||(a.aT=0);const s=new Set;for(const r of this.target.nodes){const a=r.side+r.key;s.add(a);const o=this.curNodes.get(a)||{...r,a:0,ty:r.y,th:r.h,y:r.y,h:r.h};o.ty=r.y,o.th=r.h,o.bytes=r.bytes,o.side=r.side,o.key=r.key,o.x=r.x,o.w=r.w,o.aT=1,this.curNodes.set(a,o)}for(const[r,a]of this.curNodes)s.has(r)||(a.aT=0)}refreshLegend(){const e=this.legendBox;if(!e)return;const t=new Set(this.model.links.map(s=>s.group)),i=[...t].sort().join();if(i!==this.legSig){this.legSig=i,e.textContent="";for(const s of $h){if(!t.has(s.id))continue;const r=X("button","lgbtn");r.type="button",r.dataset.group=s.id;const a=X("i");a.style.background=s.color,r.append(a,s.label),r.title=`Show or hide ${s.label}`,r.addEventListener("click",()=>{const o=new Set(this.hidden);o.has(s.id)?o.delete(s.id):o.add(s.id),this.setHidden(o)}),e.appendChild(r)}}for(const s of e.querySelectorAll("button"))s.setAttribute("aria-pressed",String(!this.hidden.has(s.dataset.group)));e.childNodes.length||e.appendChild(X("span","mut","colour classes appear when flows arrive"))}refreshTable(){if(!this.table)return;const e=this.model;Bh(this.table,["Source","Destination","Service","Bytes","Share","Packets/s","Flows"],e.links.map(t=>[t.src,t.dst,t.label||(t.proto?`${t.proto}`:"mixed"),Gt(t.bytes),`${e.total?(100*t.bytes/e.total).toFixed(1):0}%`,hu(t.pps),String(t.flows)]),this.emptyTitle+(this.emptyWhy?` (${this.emptyWhy})`:""))}refreshAria(){const e=this.shown;this.canvas.setAttribute("aria-label",e.state==="live"&&e.links.length?`NetFlow river: ${e.links.length} ribbons from ${e.left.length} sources to ${e.right.length} destinations, ${Gt(e.total)} in the window. Press the arrow keys to step through the ribbons; the table below lists them all.`:`NetFlow river: ${this.emptyTitle}${this.emptyWhy?". "+this.emptyWhy:""}`)}pos(e){const t=this.canvas.getBoundingClientRect();return[e.clientX-t.left-this.m.l,e.clientY-t.top-this.m.t,e.clientX,e.clientY]}linksNow(){return[...this.cur.values()].filter(e=>e.a>.15&&e.aT>0).map(e=>({...e.meta,sy:e.sy,ty:e.ty,th:e.th,x0:e.x0,x1:e.x1}))}onMove(e){const[t,i,s,r]=this.pos(e),a=this.linksNow();let o=Db(a,t,i),l=null;o||(l=[...this.curNodes.values()].find(d=>d.aT>0&&t>=d.x-4&&t<=d.x+d.w+4&&i>=d.y&&i<=d.y+d.h)||null);const c=o?o.id:l?"n:"+l.side+l.key:null;c!==this.hover&&(this.hover=c,this.invalidate()),o?Xi(this.tipLines(o),s,r):l?Xi(this.nodeLines(l),s,r):Ei()}tipLines(e){const t=this.model,i=e.ports&&e.ports.length?e.ports.map(r=>`${r}${Ba(r)?" "+Ba(r):""}`).join(", "):"n/a",s=[`${e.src} → ${e.dst}`,`${e.label||e.proto||"mixed"} · ${Yl(e.group).label}`,`${Gt(e.bytes)} · ${t.total?(100*e.bytes/t.total).toFixed(1):0}% of the window`,`${hu(e.pps)} · ${Rn(e.bps)} average`,`${e.packets} packets · ${e.flows} flows`,`ports: ${i}`];return e.folded&&s.push(`${e.folded} smaller conversations folded in`),e.rest&&s.push("flows the collector does not list individually (top-N cut)"),s}nodeLines(e){const t=this.model.links.filter(i=>(e.side==="L"?i.src:i.dst)===e.key);return[`${e.key} (${e.side==="L"?"source":"destination"})`,`${Gt(e.bytes)} · ${t.length} ribbon${t.length===1?"":"s"}`,...t.slice(0,4).map(i=>`${e.side==="L"?i.dst:i.src}: ${i.label||i.proto||"mixed"} ${Gt(i.bytes)}`)]}onKey(e){const t=this.model.links;if(!t.length||!["ArrowDown","ArrowUp","ArrowRight","ArrowLeft","Escape"].includes(e.key))return;if(e.preventDefault(),e.key==="Escape"){this.focusIdx=-1,this.hover=null,Ei(),this.invalidate();return}const i=e.key==="ArrowDown"||e.key==="ArrowRight"?1:-1;this.focusIdx=(this.focusIdx+i+t.length)%t.length;const s=t[this.focusIdx];this.hover=s.id,this.invalidate();const r=this.canvas.getBoundingClientRect();Xi(this.tipLines(s),r.left+r.width/2,r.top+r.height/3)}frame(e,t,i){let s=!1;const r=t||e===0;for(const[c,d]of this.cur){const f=(u,g)=>r?g:xu(u,g,e,.4);d.sy=f(d.sy,d.tsy),d.ty=f(d.ty,d.tty),d.th=f(d.th,d.tth),d.a=f(d.a,d.aT),(Math.abs(d.sy-d.tsy)>.3||Math.abs(d.ty-d.tty)>.3||Math.abs(d.th-d.tth)>.3||Math.abs(d.a-d.aT)>.02)&&(s=!0),d.aT===0&&d.a<.02&&(this.cur.delete(c),this.parts.delete(c),this.invalidate())}for(const[c,d]of this.curNodes){const f=(u,g)=>r?g:xu(u,g,e,.4);d.y=f(d.y,d.ty),d.h=f(d.h,d.th),d.a=f(d.a,d.aT),(Math.abs(d.y-d.ty)>.3||Math.abs(d.h-d.th)>.3||Math.abs(d.a-d.aT)>.02)&&(s=!0),d.aT===0&&d.a<.02&&this.curNodes.delete(c)}const a=[...this.cur.values()].filter(c=>c.meta),o=t?a.map(()=>0):Hh(a.map(c=>c.aT?c.meta.pps:0),i),l=o.some(c=>c>0);return this.dirty||s||l?(this.dirty=!1,a.forEach((c,d)=>{let f=this.parts.get(c.id);for(f||(f=[],this.parts.set(c.id,f));f.length<o[d];)f.push({t:Math.random(),v:Math.random()});f.length>o[d]&&(f.length=o[d]);for(const u of f)u.t=(u.t+e/qb)%1}),this.paint(a),s||l||this.dirty):!1}paint(e){const{ctx:t,size:i}=this,s=i.w,r=i.h,a=this.m;t.setTransform(i.dpr,0,0,i.dpr,0,0),t.clearRect(0,0,s,r);const o=this.narrow()?10:12;if(t.font=`${o}px system-ui, sans-serif`,t.textBaseline="middle",this.shown.state!=="live"||!this.shown.links.length){t.fillStyle=at.mut,t.textAlign="center",t.font=`600 ${o+3}px system-ui, sans-serif`,t.fillText(this.emptyTitle,s/2,r/2-10),t.font=`${o}px system-ui, sans-serif`,t.fillText(Us(this.emptyWhy,s-30,u=>t.measureText(u).width),s/2,r/2+12);return}t.save(),t.translate(a.l,a.t);const l=this.hover,c=l&&l.startsWith("n:")?l:null,d=u=>!l||l===u.id||c&&(c==="n:L"+u.src||c==="n:R"+u.dst);for(const u of e){const g={sy:u.sy,ty:u.ty,th:Math.max(u.th,1.5)},p=Yl(u.meta.group).color,_=d(u.meta);t.globalAlpha=u.a*(l?_?.9:.12:.68),t.fillStyle=p,t.beginPath();for(let m=0;m<=la;m++){const h=m/la,S=u.x0+(u.x1-u.x0)*h,M=Ma(g,h);m?t.lineTo(S,M):t.moveTo(S,M)}for(let m=la;m>=0;m--){const h=m/la,S=u.x0+(u.x1-u.x0)*h,M=Ma(g,h)+g.th;t.lineTo(S,M)}t.closePath(),t.fill(),l===u.id&&(t.globalAlpha=1,t.strokeStyle="#fff",t.lineWidth=1.5,t.stroke())}for(const u of e){const g=this.parts.get(u.id);if(!g||!g.length)continue;const p={sy:u.sy,ty:u.ty},_=Math.max(u.th,1.5);t.globalAlpha=u.a*(l&&!d(u.meta)?.15:.95),t.fillStyle="#ffffff";for(const m of g){const h=u.x0+(u.x1-u.x0)*m.t,S=Ma(p,m.t)+_*(.12+.76*m.v);t.fillRect(h-1,S-1,2.2,2.2)}}t.globalAlpha=1;const f=[...this.curNodes.values()].filter(u=>u.a>.05);for(const u of["L","R"]){const g=f.filter(_=>_.side===u).sort((_,m)=>_.y-m.y),p=Xb(g.map(_=>_.y+_.h/2),this.narrow()?12:30,8,r-a.t-a.b-8);t.textAlign=u==="L"?"right":"left",g.forEach((_,m)=>{t.globalAlpha=_.a,t.fillStyle=c==="n:"+_.side+_.key?"#fff":"#9aa7b4",t.fillRect(_.x,_.y,_.w,Math.max(_.h,2));const h=u==="L"?-6:this.size.w-a.l-a.r+6,S=(u==="L"?a.l:a.r)-10;if(t.fillStyle=at.tx,t.font=`600 ${o}px system-ui, sans-serif`,t.fillText(Us(_.key,S,M=>t.measureText(M).width),h,p[m]-(this.narrow()?0:7)),!this.narrow()){t.fillStyle=at.mut,t.font=`${o-1}px system-ui, sans-serif`;const M=u==="L"?Gt(_.bytes):`${Gt(_.bytes)} · ${this.servicesOf(_.key)}`;t.fillText(Us(M,S,b=>t.measureText(b).width),h,p[m]+8)}})}t.globalAlpha=1,t.restore(),t.fillStyle=at.mut,t.font=`${o-1}px system-ui, sans-serif`,t.textAlign="left",t.fillText("sources",6,10),t.textAlign="right",t.fillText(this.narrow()?"destinations":`destinations · ribbon width = bytes · ${Gt(this.shown.total)} in the last ${Math.round(this.shown.windowS/60)} min`,s-6,10)}servicesOf(e){return[...new Set(this.model.links.filter(i=>i.dst===e&&i.label).map(i=>i.label.replace(/ (TCP|UDP)\/\d+$/,"")))].slice(0,2).join(", ")||"mixed"}}function Yb(n){return n==null||!Number.isFinite(n)?2:2+7*Math.min(1,Math.log10(1+Math.max(0,n))/10)}function Kb(n,e){if(!n||!e)return null;const t=ut(e);if(!t)return null;const i=(n.interfaces||[]).find(a=>ut(a.name)===t);if(!i||!i.rates)return null;const s=i.rates.rx_bps,r=i.rates.tx_bps;return s==null&&r==null?null:(s||0)+(r||0)}function Zb(n,e){const t=Rh({protocols:n.protocols,vrf:n.vrf,cdp:n.cdp}),i=t.nodes.map(c=>({...c})),s=t.edges.map(c=>({...c})),r=t.status.slice();let a=t.present;const o=n.ioxapp;if(o&&o.available!==!1&&o.app_id){a=!0;let c=i.find(g=>g.kind==="border");c||(c={key:"border-app",label:"Border",kind:"border",note:`IOx app ${o.app_id}`},i.push(c));const d=o.own||{},f=e&&(e.interfaces||[]).find(g=>/^appgig/i.test(g.name))||null,u=o.status==="red"?"down":o.status==="green"||o.status==="yellow"?"up":"unknown";s.push({id:`${c.key}|app|${s.length}`,a:"switch",b:c.key,proto:"app",state:u,detail:`Border container ${o.app_id}: ${o.line||d.state||"state not reported"}`,timing:d.state||"",iface:f?f.name:"AppGigabitEthernet1/0/1",lane:0,lanes:1}),r.push({proto:"app",label:"IOx app",state:u,text:o.line||"state not reported"})}else o&&o.available===!1&&r.push({proto:"app",label:"IOx app",state:"unknown",text:`not readable: ${o.error||"no data"}`});const l=new Map;for(const c of s)c.lane=l.get(c.b)||0,l.set(c.b,c.lane+1);for(const c of s)c.lanes=l.get(c.b),c.bps=Kb(e,c.iface),c.width=Yb(c.bps);return{nodes:i,edges:s,status:r,present:a}}const ca={bgp:"BGP",ospf:"OSPF",eigrp:"EIGRP",isis:"IS-IS",lldp:"LLDP",cdp:"CDP",app:"app port"},Jb={up:"#3fb950",down:"#dc3c3d",unknown:"#8b949e"},wu={up:"●",down:"✕",unknown:"?"},Ho={switch:"this switch",frr:"FRR router",border:"Border container",peer:"neighbour",vrfpeer:"neighbour (VRF)"};class Eu{constructor(e,{compact:t=!1,detail:i=null,table:s=null,nodeList:r=null,getData:a,getSample:o,onPick:l=null}={}){this.host=e,this.compact=t,this.detail=i,this.table=s,this.nodeList=r,this.getData=a,this.getSample=o,this.onPick=l,this.canvas=X("canvas"),this.canvas.tabIndex=0,this.canvas.setAttribute("role","img"),this.canvas.setAttribute("aria-label","Topology map: no data yet"),e.appendChild(this.canvas),this.ctx=this.canvas.getContext("2d"),this.size=Oh(this.canvas,e,()=>{this.relayout(),this.invalidate()}),this.topo={nodes:[],edges:[],status:[],present:!1},this.pos=new Map,this.sel=null,this.hover=null,this.parts=new Map,this.phase=0,this.wantsParticles=!0,this.canvas.addEventListener("pointermove",c=>this.onMove(c)),this.canvas.addEventListener("pointerleave",()=>{this.hover=null,Ei(),this.invalidate()}),this.canvas.addEventListener("click",c=>{const d=this.nodeAt(c);d&&this.pick(d.key)}),Fh(this)}active(){return this.topo.edges.some(e=>e.state==="up"&&e.bps>0)}update(){const e=Zb(this.getData(),this.getSample()),t=JSON.stringify([e.present,e.nodes.map(i=>i.key),e.edges.map(i=>[i.id,i.state,i.detail]),e.status]);this.topo=e,this.sel&&!e.nodes.some(i=>i.key===this.sel)&&(this.sel=null),t!==this.sig?(this.sig=t,this.relayout(),this.refreshText()):this.table&&this.refreshTable(),this.invalidate()}relayout(){const{w:e,h:t}=this.size;this.pos=Ph(this.topo.nodes,e,t);const i=this.compact?46:70;for(const s of this.pos.values())s.x=Math.max(i,Math.min(e-i,s.x)),s.y=Math.max(i*.55,Math.min(t-i*.55,s.y))}refreshText(){const e=this.topo,t=e.edges.filter(i=>i.state==="up").length;if(this.canvas.setAttribute("aria-label",e.present?`Topology map: the switch with ${e.nodes.length-1} neighbours and ${e.edges.length} links, ${t} up. The list below describes each one.`:"Topology map: no neighbour data is available yet"),this.nodeList){this.nodeList.textContent="";for(const i of e.nodes){const s=X("button","tnode"+(i.key===this.sel?" sel":""),`${i.label}`);s.type="button",s.setAttribute("aria-pressed",String(i.key===this.sel)),s.title=`${Ho[i.kind]||i.kind}${i.note?" · "+i.note:""}`,s.addEventListener("click",()=>this.pick(i.key)),this.nodeList.appendChild(s)}}this.refreshTable(),this.renderDetail()}refreshTable(){if(!this.table)return;const e=this.topo,t=new Map(e.nodes.map(i=>[i.key,i.label]));Bh(this.table,["Neighbour","Via","State","Port","Traffic","Detail"],e.edges.map(i=>[t.get(i.b)||i.b,ca[i.proto]||i.proto,i.state,i.iface||"unknown",i.bps==null?"no data":Rn(i.bps),i.detail]),e.present?"no links":"no neighbour data yet")}renderDetail(){const e=this.detail;if(!e)return;e.textContent="";const t=this.topo.nodes.find(a=>a.key===this.sel);if(!t){e.appendChild(X("p","mut",this.topo.present?"Click a node (or choose it in the list) to see its card data.":"No neighbour data yet. Status of each source:"));for(const a of this.topo.status)e.appendChild(X("div","mut sm",`${a.label}: ${a.text}`));return}e.appendChild(X("h3","",t.label));const i=X("dl"),s=(a,o)=>{i.append(X("dt","",a),X("dd","",o))};s("kind",Ho[t.kind]||t.kind),t.note&&s("address / note",t.note),t.vrf&&s("VRF",t.vrf),e.appendChild(i);const r=this.topo.edges.filter(a=>a.b===t.key);if(t.key==="switch"){e.appendChild(X("p","mut",`${this.topo.edges.length} links in total.`));return}for(const a of r){const o=X("div","tlink");o.append(X("b","",`${ca[a.proto]||a.proto} ${wu[a.state]} ${a.state}`),X("span","",a.detail),X("span","mut",`${a.timing||""}${a.iface?` · port ${a.iface}`:""}${a.bps!=null?` · ${Rn(a.bps)}`:""}`)),e.appendChild(o)}}pick(e){this.sel=e===this.sel?null:e,this.refreshText(),this.invalidate(),this.onPick&&this.onPick(this.sel)}nodeAt(e){const t=this.canvas.getBoundingClientRect(),i=e.clientX-t.left,s=e.clientY-t.top;let r=null,a=1e9;for(const o of this.topo.nodes){const l=this.pos.get(o.key);if(!l)continue;const c=Math.hypot(l.x-i,l.y-s),d=this.radius(o)+6;c<d&&c<a&&(r=o,a=c)}return r}radius(e){return(e.kind==="switch"?26:17)*(this.compact?.8:1)}edgeAt(e){const t=this.canvas.getBoundingClientRect(),i=e.clientX-t.left,s=e.clientY-t.top;let r=null,a=8;for(const o of this.topo.edges){const[l,c]=this.ends(o);if(!l||!c)continue;const d=ey(i,s,l,c);d<a&&(r=o,a=d)}return r}onMove(e){const t=this.nodeAt(e),i=t?null:this.edgeAt(e),s=t?"n:"+t.key:i?"e:"+i.id:null;s!==this.hover&&(this.hover=s,this.invalidate()),this.canvas.style.cursor=t?"pointer":"",t?Xi([t.label,Ho[t.kind]||t.kind,t.note||"",`${this.topo.edges.filter(r=>r.a===t.key||r.b===t.key).length} link(s)`].filter(Boolean),e.clientX,e.clientY):i?Xi([`${ca[i.proto]||i.proto} · ${i.state}`,i.detail,i.timing||"",i.iface?`port ${i.iface}: ${i.bps==null?"no traffic data":Rn(i.bps)}`:"port unknown, drawn thin"].filter(Boolean),e.clientX,e.clientY):Ei()}ends(e){const t=this.pos.get(e.a),i=this.pos.get(e.b);if(!t||!i)return[null,null];if(e.lanes<2)return[t,i];const s=i.x-t.x,r=i.y-t.y,a=Math.hypot(s,r)||1,o=(e.lane-(e.lanes-1)/2)*10,l=-r/a*o,c=s/a*o;return[{x:t.x+l,y:t.y+c},{x:i.x+l,y:i.y+c}]}frame(e,t,i){const s=this.topo.edges.filter(o=>o.state==="up"&&o.bps>0),r=t?s.map(()=>0):Hh(s.map(o=>o.bps),Math.min(i,this.compact?40:90)),a=r.some(o=>o>0);if(!(this.dirty||a))return!1;this.dirty=!1,s.forEach((o,l)=>{let c=this.parts.get(o.id);for(c||(c=[],this.parts.set(o.id,c));c.length<r[l];)c.push({t:Math.random(),v:Math.random()>.5?1:-1});c.length>r[l]&&(c.length=r[l]);const d=.12+.2*Math.min(1,Math.log10(1+o.bps)/10);for(const f of c)f.t=(f.t+(f.v>0?1:-1)*e*d+1)%1});for(const o of[...this.parts.keys()])s.some(l=>l.id===o)||this.parts.delete(o);return this.paint(),a}paint(){const{ctx:e,size:t}=this,i=t.w,s=t.h,r=this.topo,a=this.compact?10:12;if(e.setTransform(t.dpr,0,0,t.dpr,0,0),e.clearRect(0,0,i,s),e.font=`${a}px system-ui, sans-serif`,e.textBaseline="middle",e.textAlign="center",!r.present){e.fillStyle=at.mut,e.font=`600 ${a+3}px system-ui, sans-serif`,e.fillText("no neighbour data yet",i/2,s/2-10),e.font=`${a}px system-ui, sans-serif`,e.fillText(Us(r.status.map(d=>`${d.label}: ${d.text}`).join(" · ")||"waiting for the protocol, CDP and IOx reads",i-30,d=>e.measureText(d).width),i/2,s/2+12);return}r.edges.length||(e.fillStyle=at.mut,e.font=`${a}px system-ui, sans-serif`,e.fillText(Us("no neighbours learned: "+(r.status.map(d=>`${d.label} ${d.text}`).join(" · ")||"every source answered with an empty list"),i-24,d=>e.measureText(d).width),i/2,s-16));const o=this.hover,l=o&&o.startsWith("n:")?o.slice(2):null,c=l||this.sel;for(const d of r.edges){const[f,u]=this.ends(d);if(!f||!u)continue;const g=Jb[d.state],p=c&&d.b!==c&&d.a!==c;e.globalAlpha=p?.18:.95,e.strokeStyle=g,e.lineWidth=d.width+(o==="e:"+d.id?2:0),e.lineCap="round",e.setLineDash(d.state==="down"?[8,6]:d.state==="unknown"?[2,6]:[]),e.beginPath(),e.moveTo(f.x,f.y),e.lineTo(u.x,u.y),e.stroke(),e.setLineDash([]);const _=.5+(d.lane-(d.lanes-1)/2)*.17,m=f.x+(u.x-f.x)*_,h=f.y+(u.y-f.y)*_;if(e.fillStyle="#010409",e.beginPath(),e.arc(m,h,this.compact?7:9,0,7),e.fill(),e.strokeStyle=g,e.lineWidth=1.5,e.stroke(),e.fillStyle=g,e.font=`700 ${a-1}px system-ui, sans-serif`,e.fillText(wu[d.state],m,h+.5),!this.compact){e.font=`${a-2}px system-ui, sans-serif`;const S=ca[d.proto]||d.proto,M=e.measureText(S).width;e.fillStyle="#0d1117",e.fillRect(m-M/2-2,h+11,M+4,12),e.fillStyle=p?"#586069":at.mut,e.fillText(S,m,h+17)}}e.globalAlpha=1,e.fillStyle="#fff";for(const d of r.edges){const f=this.parts.get(d.id);if(!f)continue;const[u,g]=this.ends(d);if(!(!u||!g))for(const p of f)e.fillRect(u.x+(g.x-u.x)*p.t-1.2,u.y+(g.y-u.y)*p.t-1.2,2.6,2.6)}e.font=`600 ${a}px system-ui, sans-serif`;for(const d of r.nodes){const f=this.pos.get(d.key);if(!f)continue;const u=this.radius(d),g=c&&d.key!==c&&!r.edges.some(p=>p.b===d.key&&p.a===c||p.a===d.key&&p.b===c);e.globalAlpha=g?.3:1,e.fillStyle=d.kind==="switch"?"#1f6feb":d.kind==="border"?"#0f3d2e":d.kind==="frr"?"#3b2a63":"#1b222b",e.strokeStyle=d.key===this.sel||l===d.key?"#fff":"#8b949e",e.lineWidth=d.key===this.sel?3:1.5,e.beginPath(),Qb(e,d.kind,f.x,f.y,u),e.fill(),e.stroke(),e.fillStyle=at.tx,e.font=`700 ${a}px system-ui, sans-serif`,e.fillText(d.kind==="switch"?"SW":d.kind==="border"?"B":d.kind==="frr"?"FRR":"○",f.x,f.y+.5),e.font=`600 ${a}px system-ui, sans-serif`,e.fillStyle=at.tx,e.fillText(Us(d.label,this.compact?86:130,p=>e.measureText(p).width),f.x,f.y+u+11)}e.globalAlpha=1}}function Qb(n,e,t,i,s){if(e==="switch"){const r=s*1.5,a=s;jb(n,t-r,i-a,r*2,a*2,7)}else if(e==="border")n.moveTo(t,i-s),n.lineTo(t+s,i),n.lineTo(t,i+s),n.lineTo(t-s,i),n.closePath();else if(e==="frr"){for(let r=0;r<6;r++){const a=Math.PI/3*r+Math.PI/6;r?n.lineTo(t+s*Math.cos(a),i+s*Math.sin(a)):n.moveTo(t+s*Math.cos(a),i+s*Math.sin(a))}n.closePath()}else n.arc(t,i,s,0,Math.PI*2)}function jb(n,e,t,i,s,r){n.moveTo(e+r,t),n.arcTo(e+i,t,e+i,t+s,r),n.arcTo(e+i,t+s,e,t+s,r),n.arcTo(e,t+s,e,t,r),n.arcTo(e,t,e+i,t,r),n.closePath()}function ey(n,e,t,i){const s=i.x-t.x,r=i.y-t.y,a=s*s+r*r||1,o=Math.max(0,Math.min(1,((n-t.x)*s+(e-t.y)*r)/a));return Math.hypot(n-(t.x+o*s),e-(t.y+o*r))}const Tu=n=>n==="~other"?"(other)":String(n??"?"),Au=(n,e)=>e>0?`${(100*n/e).toFixed(1)}%`:"0%";function ty(n,e,t){n.textContent="";const i=e&&e.summary,s=i&&Array.isArray(i.talkers)?i.talkers.slice(0,10):[];if(!s.length){Qt(n,t||"no talkers in the window");return}const r=Math.max(...s.map(l=>l.bytes),1),a=i.bytes||s.reduce((l,c)=>l+c.bytes,0),o=X("ol","talk");o.setAttribute("aria-label","Top talkers by bytes"),s.forEach((l,c)=>{const d=X("li"),f=a>0?l.bytes/a:0,u=X("span","tk-name mono",Tu(l.key)),g=X("span","tk-bar"),p=X("i");p.style.width=Math.max(2,l.bytes/r*100)+"%",p.style.opacity=String(.35+.65*Math.min(1,f*2.2)),g.appendChild(p),d.append(X("span","tk-rank",String(c+1)),u,g,X("span","tk-val",`${Gt(l.bytes)} · ${Au(l.bytes,a)}`)),Nn(d,[Tu(l.key),`${Gt(l.bytes)} (${Au(l.bytes,a)} of the window)`,`${l.packets} packets · ${l.flows} flows`],"listitem"),o.appendChild(d)}),n.appendChild(o)}function Ga(n,e,{title:t,centre:i,unit:s=Gt,empty:r="no data"}={}){n.textContent="";const a=Fb(e.map(f=>({...f})),60,60,34,56);if(!a.length){Qt(n,r);return}const o=a.reduce((f,u)=>f+u.value,0),l=Ue("svg",{viewBox:"0 0 120 120",class:"donut",role:"img","aria-label":`${t}: ${a.slice(0,4).map(f=>`${f.label} ${(f.frac*100).toFixed(0)}%`).join(", ")}`});for(const f of a){const u=Ue("path",{d:f.d,fill:f.color,stroke:at.card,"stroke-width":1});Nn(u,[f.label,`${s(f.value)} · ${(f.frac*100).toFixed(1)}%`,...f.detail||[]]),l.appendChild(u)}l.appendChild(Ue("text",{x:60,y:57,"text-anchor":"middle",fill:at.tx,"font-size":11,"font-weight":600},i||s(o))),l.appendChild(Ue("text",{x:60,y:70,"text-anchor":"middle",fill:at.mut,"font-size":7},t));const c=X("ul","dleg");for(const f of a.slice(0,8)){const u=X("li"),g=X("i");g.style.background=f.color,u.append(g,X("span","dl-n",f.label),X("span","dl-v",`${(f.frac*100).toFixed(1)}%`)),Nn(u,[f.label,`${s(f.value)} · ${(f.frac*100).toFixed(1)}%`,...f.detail||[]],"listitem"),c.appendChild(u)}const d=X("div","donutwrap");d.append(l,c),n.appendChild(d)}function ny(n){return(n&&n.summary&&n.summary.ports||[]).slice(0,10).map(t=>{const i=String(t.key).match(/^([A-Za-z0-9]+)\/(\d+)$/),s=i?i[1]:String(t.key),r=i?Number(i[2]):null,a=Ba(r);return{key:t.key,label:t.key==="~other"?"(other)":`${a?a+" ":""}${t.key}`,value:Number(t.bytes)||0,color:t.key==="~other"?"#5b6672":Yl(Vh(s,r)).color,detail:[`${t.packets} packets · ${t.flows} flows`]}})}function Yh(n){return(n&&n.summary&&n.summary.dscp||[]).slice(0,10).map((t,i)=>({key:t.dscp,label:Ab(t.dscp),value:Number(t.bytes)||0,color:za[i%za.length],detail:[`${t.packets} packets · ${t.flows} flows`]}))}function Cu(n,e,{title:t,fmt:i,color:s}){const g=e.filter(b=>b.v!=null),p=Ue("svg",{viewBox:"0 0 560 120",class:"achart",role:"img"}),_=X("div","achartbox");if(_.appendChild(X("h3","",t)),n.appendChild(_),!g.length){_.appendChild(X("div","nodata","no history yet: the collector has not received any record in the last hour"));return}const m=Math.max(...g.map(b=>b.v),1),h=e.length,S=e.map((b,E)=>({x:62+(h>1?E/(h-1)*490:0),y:b.v==null?null:100-b.v/m*92}));p.setAttribute("aria-label",`${t} for the last hour: peak ${i(m)}, latest ${e[h-1].v==null?"no data":i(e[h-1].v)}`);for(const b of[0,.5,1]){const E=100-b*92;p.appendChild(Ue("line",{x1:62,x2:552,y1:E,y2:E,stroke:at.line,"stroke-width":1})),p.appendChild(Ue("text",{x:58,y:E+3,"text-anchor":"end",fill:at.mut,"font-size":11},i(m*b)))}for(const b of Xh(S,100))p.appendChild(Ue("path",{d:b,fill:s,"fill-opacity":.28}));p.appendChild(Ue("path",{d:Wh(S),fill:"none",stroke:s,"stroke-width":1.6,"stroke-linejoin":"round"})),p.appendChild(Ue("text",{x:62,y:115,fill:at.mut,"font-size":11},"60 min ago")),p.appendChild(Ue("text",{x:552,y:115,"text-anchor":"end",fill:at.mut,"font-size":11},"now"));const M=490/Math.max(1,h-1);e.forEach((b,E)=>{const y=Ue("rect",{x:S[E].x-M/2,y:8,width:M,height:92,fill:"transparent"});Nn(y,[Jx(b.t*1e3),b.v==null?"no data (before the first record)":i(b.v)]),p.appendChild(y)}),_.appendChild(p)}function iy(n,e,t){n.textContent="";const i=e&&Array.isArray(e.series)?e.series:null;if(!i||!i.length){Qt(n,t||"this build of the collector reports no per-minute history");return}Cu(n,i.map(s=>({t:s.t,v:s.flows})),{title:"Flows per minute",fmt:s=>String(Math.round(s)),color:"#56B4E9"}),Cu(n,i.map(s=>({t:s.t,v:s.bytes})),{title:"Bytes per minute",fmt:Gt,color:"#E69F00"})}const Es=["#0072B2","#E69F00","#009E73","#CC79A7","#56B4E9","#D55E00","#F0E442","#999999","#7B6FD0","#44AA99"],Fs=new Ib(300),Ru=new Map,At={qos:null,qosq:null,netflow:null,polKey:null,port:null,qgauge:new Map},pr=n=>`${n.interface} ${n.direction} ${n.policy}`;function sy(n,e=Date.now()/1e3){if(At.qos=n,!(!n||n.available!==!0))for(const t of n.policies||[])for(const i of t.classes||[])Fs.push(`${pr(t)}|${i.name}|bytes`,e,i.bytes),Fs.push(`${pr(t)}|${i.name}|packets`,e,i.packets)}function ry(n,e=Date.now()/1e3){if(At.qosq=n,!(!n||n.available!==!0))for(const t of n.ports||[]){const i=qh(t,Ru.get(t.port)||null,e);Ru.set(t.port,i.snapshot),At.qgauge.set(t.port,i)}}const Kh=()=>At.qos&&At.qos.available===!0&&At.qos.policies||[];function vr(){const n=Kh();return n.length?n.find(e=>pr(e)===At.polKey)||n.find(e=>e.direction==="output")||n[0]:null}function ay(){const n=At.qosq&&At.qosq.available===!0&&At.qosq.ports||[];return n.length?n.find(e=>e.port===At.port)||n[0]:null}function oy(n){const e=At.qosq&&At.qosq.available===!0&&At.qosq.ports||[],t=ut(n),i=t&&e.find(s=>ut(s.port)===t);return i&&i.port!==At.port?(At.port=i.port,!0):!1}function Pu(n,{compact:e=!1}={}){n.textContent="";const t=At.qos;if(!t){Qt(n,"waiting for the first QoS read");return}if(t.available!==!0){Qt(n,t.error||"unavailable");return}const i=vr();if(!i){n.appendChild(X("div","nodata","no policy attached: no service-policy is applied to any interface, so there are no classes to measure"));return}n.appendChild(X("div","qh",`${i.interface} ${i.direction} · ${i.policy}`));const s=(i.classes||[]).slice(0,e?6:12),r=pr(i),a=s.every(d=>!(Number(d.bytes)>0))&&s.some(d=>Number(d.packets)>0),o=d=>{const f=Fs.series(`${r}|${d.name}|packets`);return f.length&&Number(f[f.length-1].rate)||0},l=d=>a?o(d):Number(d.offered_bps)||0,c=Math.max(1,...s.map(l));if(a&&n.appendChild(X("div","mut sm","This switch reports packets per class, not bytes: bars show packets per second from the counter change between polls.")),!s.length){n.appendChild(X("div","mut","no classes reported"));return}s.forEach((d,f)=>{const u=l(d),g=a?0:Number(d.drop_bps)||0,p=X("div","cbar"),_=X("span","cb-n mono",d.name+(d.priority?" ★":"")),m=X("span","cb-b"),h=X("i"),S=X("u");h.style.width=(u>0?Math.max(2,u/c*100):0)+"%",h.style.background=Es[f%Es.length],S.style.width=(u>0?Math.min(100,g/c*100):0)+"%",m.append(h,S),m.setAttribute("role","meter"),m.setAttribute("aria-valuemin","0"),m.setAttribute("aria-valuemax",String(c)),m.setAttribute("aria-valuenow",String(u)),m.setAttribute("aria-label",`${d.name}: ${Rn(u)} offered, ${Rn(g)} dropped`);const M=X("span","cb-v",u>0?a?`${u<10?u.toFixed(1):Math.round(u)} pkt/s`:`${Rn(u)} offered${g>0?` · ${Rn(g)} dropped`:""}`:a?"no packets in the last interval":"idle");p.append(_,m,M),Nn(p,[d.name+(d.priority?" (priority class)":""),`offered ${Rn(u)} · dropped ${Rn(g)}`,`${d.packets} packets · ${a?"bytes not reported by this switch":Gt(d.bytes)} · ${d.drops} drops since the policy was applied`,d.matches&&d.matches.length?`match ${d.matches.join(", ")}`:"no match listed"],"group"),n.appendChild(p)}),i.classes.length>s.length&&n.appendChild(X("div","mut",`${i.classes.length-s.length} more classes in the table on the QoS panel`))}function ly(n){n.textContent="";const e=At.qos,t=vr();if(!e||e.available!==!0){Qt(n,e&&e.error||"waiting for the first QoS read");return}if(!t){n.appendChild(X("div","nodata","no policy attached, so there is no class share to chart"));return}const i=t.classes.map(R=>R.name),s=pr(t),r=t.classes.some(R=>R.bytes>0),a=r?"bytes":"packets",o=new Set;for(const R of i)for(const P of Fs.series(`${s}|${R}|${a}`))o.add(P.t);const l=[...o].sort((R,P)=>R-P),c=l.map(R=>({t:R,v:Object.fromEntries(i.map(P=>{const L=Fs.series(`${s}|${P}|${a}`).find(B=>B.t===R);return[P,L?L.rate:null]}))})),d=Nb(i,c),f=d.filter(R=>R.parts).length;if(n.appendChild(X("div","qh",`Share of ${a} by class, last 5 minutes (from counter deltas between polls)`)),l.length<2){n.appendChild(X("div","nodata","collecting: two polls (about 20 s apart) are needed before a rate exists"));return}const u=560,g=150,p=34,_=8,m=8,h=20,S=u-p-_,M=l[l.length-1],b=M-300,E=Ue("svg",{viewBox:`0 0 ${u} ${g}`,class:"achart",role:"img","aria-label":`Stacked share of ${a} by QoS class over the last 5 minutes, ${f} usable samples`});for(const R of[0,.5,1]){const P=m+(g-m-h)*(1-R);E.appendChild(Ue("line",{x1:p,x2:u-_,y1:P,y2:P,stroke:at.line})),E.appendChild(Ue("text",{x:p-4,y:P+3,"text-anchor":"end",fill:at.mut,"font-size":11},`${Math.round(R*100)}%`))}const y=d.map(R=>p+(R.t-b)/300*S);i.forEach((R,P)=>{const L=d.map((B,q)=>B.parts?{x:y[q],from:B.parts[P].from,to:B.parts[P].to}:null);for(const B of Ub(L,m,g-h))E.appendChild(Ue("path",{d:B,fill:Es[P%Es.length],"fill-opacity":.82,stroke:at.card,"stroke-width":.5}))}),f===0&&E.appendChild(Ue("text",{x:u/2,y:g/2,"text-anchor":"middle",fill:at.mut,"font-size":12},"idle: no class carried traffic in these intervals")),E.appendChild(Ue("text",{x:p,y:g-5,fill:at.mut,"font-size":11},"5 min ago")),E.appendChild(Ue("text",{x:u-_,y:g-5,"text-anchor":"end",fill:at.mut,"font-size":11},"now")),n.appendChild(E);const C=i.reduce((R,P)=>R+Fs.resetCount(`${s}|${P}|${a}`),0),x=X("ul","dleg inline"),T=d[d.length-1];i.forEach((R,P)=>{const L=X("li"),B=X("i");B.style.background=Es[P%Es.length];const q=T&&T.parts?`${((T.parts[P].to-T.parts[P].from)*100).toFixed(0)}%`:"idle";L.append(B,X("span","dl-n",R),X("span","dl-v",q)),Nn(L,[R,`latest share ${q}`],"listitem"),x.appendChild(L)}),n.appendChild(x),C&&n.appendChild(X("div","mut",`${C} counter reset${C===1?"":"s"} seen (policy re-applied or switch restarted); those intervals are left blank.`))}function cy(n){n.textContent="";const e=At.qos,t=vr();if(!e||e.available!==!0){Qt(n,e&&e.error||"waiting for the first QoS read");return}if(!t){n.appendChild(X("div","nodata","no policy attached: nothing to score for drops"));return}const i=X("div","heats");for(const s of t.classes){const r=$b(s.drop_pct==null?null:Number(s.drop_pct)),a=X("div","heat "+r.level);a.style.background=r.color,a.append(X("b","",s.name),X("span","",r.level==="unknown"?"drop rate unknown":`${r.text} ${r.level==="critical"?"✕":r.level==="warning"?"!":"✓"}`),X("span","sm",`${s.drops} of ${s.packets} pkts`)),Nn(a,[s.name,r.level==="unknown"?"drop rate unknown":`${r.text} (${r.level})`,`${s.drops} drops of ${s.packets} packets since the policy was applied`],"group"),i.appendChild(a)}n.appendChild(i)}function Zh(n){const e=At.netflow,t=Yh(e);if(t.length){Ga(n,t,{title:"by DSCP",empty:"no DSCP data"});return}const i=vr(),s=[];i&&i.classes.forEach((r,a)=>{const o=(r.matches||[]).join(" ").match(/dscp\s+([\w ]+)/i);o&&r.packets>0&&s.push({key:r.name,label:`${r.name}: DSCP ${o[1].trim()}`,value:r.packets,color:za[a%za.length]})}),s.length?Ga(n,s,{title:"classes matching DSCP (packets)",unit:r=>`${r} pkts`,centre:""}):Qt(n,e&&e.available===!0?"no DSCP in the flow window, and no class matches on DSCP":"no NetFlow DSCP data, and no class matches on DSCP")}function Lu(n,{compact:e=!1,select:t=null}={}){n.textContent="";const i=At.qosq;if(!i){Qt(n,"waiting for the first queue read"),t&&(t.hidden=!0,t.parentElement&&(t.parentElement.hidden=!0));return}if(i.available!==!0){Qt(n,i.error||"unavailable"),t&&(t.hidden=!0,t.parentElement.hidden=!0);return}const s=i.ports||[],r=ay();if(!r){n.appendChild(X("div","nodata",i.skipped||"no connected port to read hardware queues from")),t&&(t.hidden=!0,t.parentElement&&(t.parentElement.hidden=!0));return}if(t){t.hidden=s.length<2,t.parentElement&&(t.parentElement.hidden=s.length<2),t.textContent="";for(const M of s){const b=X("option","",M.port);b.value=M.port,M.port===r.port&&(b.selected=!0),t.appendChild(b)}}const a=At.qgauge.get(r.port)||qh(r,null,Date.now()/1e3),o=372,l=200,c=18,d=30,f=14,u=26,g=112,p=Ue("svg",{viewBox:`0 0 ${o} ${l}`,class:"qsvg"+(e?" compact":""),role:"group","aria-label":`Hardware queue meters for ${r.port}: ${a.rows.map(M=>`queue ${M.queue} ${a.live?Gt(M.rate||0)+"/s":"share "+M.share+"%"}${M.dropped?`, ${M.dropped} bytes dropped`:""}`).join("; ")}`});p.appendChild(Ue("rect",{x:2,y:2,width:o-4,height:l-4,rx:8,fill:"#0f141a",stroke:at.line})),a.rows.forEach((M,b)=>{const E=c+b*(d+f),y=u+g,C=Ue("g");C.appendChild(Ue("rect",{x:E,y:u,width:d,height:g,rx:4,fill:"#0d1117",stroke:"#3a434d"}));const x=Math.max(M.fill>0?2:0,M.fill*g);C.appendChild(Ue("rect",{x:E+2,y:y-x-1,width:d-4,height:x,rx:2,fill:a.live?"#56B4E9":"#7a8a99","fill-opacity":a.live?.95:.7})),!a.live&&M.enqueued>0&&C.appendChild(Ue("rect",{x:E+2,y:y-x-1,width:d-4,height:x,rx:2,fill:"url(#hatch)"}));const T=Number(M.dropPct)||0;if(M.dropped>0){const R=Math.max(5,Math.min(g,T/5*g*.5));C.appendChild(Ue("rect",{x:E+1,y:u+1,width:d-2,height:R,rx:2,fill:T>=5?"#dc3c3d":"#d29922"})),C.appendChild(Ue("text",{x:E+d/2,y:u+12,"text-anchor":"middle",fill:"#0d1117","font-size":10,"font-weight":700},"✕"))}C.appendChild(Ue("text",{x:E+d/2,y:y+14,"text-anchor":"middle",fill:at.tx,"font-size":10},`Q${M.queue}`)),C.appendChild(Ue("text",{x:E+d/2,y:u-6,"text-anchor":"middle",fill:at.mut,"font-size":8.5},a.live?M.rate==null?"—":dy(M.rate):`${M.share}%`)),Nn(C,[`${r.port} queue ${M.queue}`,a.live?`${Gt(M.rate||0)}/s sent in the last interval`:`${M.share}% of all bytes since boot (first read, no rate yet)`,`${Gt(M.enqueued)} sent · ${Gt(M.dropped)} dropped since boot (${T}% )`,M.dropRate?`dropping ${Gt(M.dropRate)}/s now`:"no drop in the last interval"]),p.appendChild(C)});const _=Ue("defs"),m=Ue("pattern",{id:"hatch",width:5,height:5,patternUnits:"userSpaceOnUse",patternTransform:"rotate(45)"});m.appendChild(Ue("rect",{width:2,height:5,fill:"#0d1117","fill-opacity":.5})),_.appendChild(m),p.prepend(_);const h=o/2-14,S=l-30;p.appendChild(Ue("rect",{x:h,y:S,width:28,height:18,rx:3,fill:"#1b222b",stroke:"#8b949e"})),p.appendChild(Ue("rect",{x:h+6,y:S+4,width:16,height:10,fill:"#0d1117"})),p.appendChild(Ue("text",{x:o/2,y:l-36+0,"text-anchor":"middle",fill:at.mut,"font-size":8},"")),p.appendChild(Ue("text",{x:o-10,y:S+13,"text-anchor":"end",fill:at.tx,"font-size":10},r.port.length>26?r.port.slice(0,25)+"…":r.port)),n.appendChild(p),n.appendChild(X("div","mut sm",a.live?"Bar height = bytes/s sent in the last poll interval, relative to the busiest queue. Red cap = bytes dropped (since boot).":"First read: bars show each queue’s share of all bytes since boot (hatched). Live rates appear after the second poll."))}const dy=n=>n>=1e9?`${(n/1e9).toFixed(1)}G`:n>=1e6?`${(n/1e6).toFixed(1)}M`:n>=1e3?`${(n/1e3).toFixed(0)}k`:`${Math.round(n)}`;function Du(n){n.textContent="";const e=At.qos;if(!e||e.available!==!0){n.className="upstrip unknown",n.appendChild(X("span","",`uplink policy check: no data${e&&e.error?` (${e.error})`:""}`));return}const t=e.uplinks_without_policy||[];n.className="upstrip "+(t.length?"warn":"ok"),n.setAttribute("role","status"),t.length?(n.appendChild(X("b","","! Uplinks without a QoS policy: ")),n.appendChild(X("span","mono",t.join(", "))),n.appendChild(X("span","mut"," — traffic on them is best effort"))):n.appendChild(X("span","","✓ Every identified uplink has a QoS policy (or none could be identified)"))}const Wo={"higher than usual":{glyph:"!",cls:"warn",text:"higher than usual"},"lower than usual":{glyph:"!",cls:"warn",text:"lower than usual"},normal:{glyph:"✓",cls:"ok",text:"normal"},learning:{glyph:"…",cls:"unknown",text:"still learning what is normal"}},uy=n=>e=>e==null?"no data":n==="bps"?Rn(e):n==="%"?`${Math.round(e*10)/10}%`:`${Math.round(e*10)/10} ${n}`;function hy(n,{title:e,unit:t,series:i,ymax:s=null}){const o=t==="bps"?66:46,l=8,c=8,d=18,f=360-o-l,u=130-c-d,g=uy(t),p=X("figure","tchart"),_=X("figcaption");_.appendChild(X("b","",e));for(const y of i){const C=Wo[y.flag]||{glyph:"?",cls:"unknown",text:"unknown"},x=X("span","sc "+(C.cls==="ok"?"up":C.cls==="warn"?"down":"unknown"),`${C.glyph} ${i.length>1?y.label+": ":""}${g(y.current)} · ${C.text}`);_.appendChild(x)}p.appendChild(_);const m=i.flatMap(y=>[...y.points||[],y.current,y.usual]).filter(y=>y!=null&&Number.isFinite(y));if(!i.some(y=>(y.points||[]).length>1)){p.appendChild(X("div","nodata","no history yet: samples are taken once a minute")),n.appendChild(p);return}const S=s||Math.max(...m,1)*1.12,M=Ue("svg",{viewBox:"0 0 360 130",class:"achart",role:"img","aria-label":`${e}, last hour. ${i.map(y=>`${y.label}: now ${g(y.current)}, usually ${y.usual==null?"unknown":g(y.usual)}, ${(Wo[y.flag]||{}).text||"unknown"}`).join("; ")}`}),b=y=>c+u-Math.max(0,y)/S*u;for(const y of[0,.5,1]){const C=c+u-y*u;M.appendChild(Ue("line",{x1:o,x2:360-l,y1:C,y2:C,stroke:at.line})),M.appendChild(Ue("text",{x:o-4,y:C+3,"text-anchor":"end",fill:at.mut,"font-size":11},g(S*y)))}i.forEach(y=>{const C=y.points.length,x=y.points.map((T,R)=>({x:o+(C>1?R/(C-1)*f:0),y:T==null?null:b(T)}));if(y.usual!=null&&(y.flag==="higher than usual"||y.flag==="lower than usual")){const T=b(y.usual),R=y.flag==="higher than usual";M.appendChild(Ue("rect",{x:o,y:R?c:T,width:f,height:R?Math.max(0,T-c):Math.max(0,c+u-T),fill:"#d29922","fill-opacity":.13}))}for(const T of Xh(x,c+u))M.appendChild(Ue("path",{d:T,fill:y.color,"fill-opacity":.2}));if(M.appendChild(Ue("path",{d:Wh(x),fill:"none",stroke:y.color,"stroke-width":1.7,"stroke-linejoin":"round"})),y.usual!=null){const T=b(y.usual);M.appendChild(Ue("line",{x1:o,x2:360-l,y1:T,y2:T,stroke:y.color,"stroke-dasharray":"5 4","stroke-width":1.2,"stroke-opacity":.9}))}}),M.appendChild(Ue("text",{x:o,y:126,fill:at.mut,"font-size":11},"60 min ago")),M.appendChild(Ue("text",{x:360-l,y:126,"text-anchor":"end",fill:at.mut,"font-size":11},"now"));const E=Ue("rect",{x:o,y:c,width:f,height:u,fill:"transparent"});Nn(E,[e,...i.map(y=>`${y.label}: now ${g(y.current)}; usually ${y.usual==null?"not learned yet":g(y.usual)} (dashed); ${(Wo[y.flag]||{}).text||"unknown"}`),i.some(y=>y.why)?i.map(y=>y.why).filter(Boolean)[0]:""]),M.appendChild(E),p.appendChild(M),n.appendChild(p)}function fy(n){const e=Array.isArray(n&&n.metrics)?n.metrics:[],t=[],i=new Map,s=(r,a)=>({label:r.label,color:a,points:Array.isArray(r.points)?r.points:[],current:r.current,usual:r.usual,flag:r.flag,why:r.why});for(const r of e)if(r.metric==="cpu")t.push({title:"CPU (1 min)",unit:"%",ymax:100,series:[s(r,"#56B4E9")]});else if(r.metric==="memory")t.push({title:"Memory",unit:"%",ymax:100,series:[s(r,"#E69F00")]});else if(r.metric==="temperature")t.push({title:"Inlet temperature",unit:"°C",series:[s(r,"#CC79A7")]});else{const a=String(r.metric).match(/^if:(.+):(in|out)_bps$/);if(a){const o=i.get(a[1])||{in:null,out:null,peak:0};o[a[2]]=r,o.peak=Math.max(o.peak,r.current||0),i.set(a[1],o)}}return[...i.entries()].sort((r,a)=>a[1].peak-r[1].peak).slice(0,4).forEach(([r,a])=>{const o=[];a.in&&o.push({...s(a.in,"#56B4E9"),label:"in"}),a.out&&o.push({...s(a.out,"#E69F00"),label:"out"}),t.push({title:`${r} traffic`,unit:"bps",series:o})}),t}function py(n,e){if(n.textContent="",!e){Qt(n,"waiting for the first read");return}if(e.available!==!0){Qt(n,e.error||"unavailable");return}const t=fy(e);if(!t.length){n.appendChild(X("div","nodata","no history has been collected yet (one sample per minute)"));return}const i=X("div","tgrid");for(const s of t)hy(i,s);n.appendChild(i),e.history_note&&n.appendChild(X("div","mut sm",e.history_note))}const my=3600;function Iu(n,e,t,i,s=Date.now()/1e3){if(n.textContent="",e.textContent="",i||!t||t.ok===!1){e.textContent=`timeline unavailable: ${i||t&&(t.message||t.code)||"no data"}`,n.classList.add("empty");return}n.classList.remove("empty");const r=Vb(Hb(t),s-my,s,1e3,8);e.textContent=r.length?`${r.length} change${r.length===1?"":"s"} in the last hour`:"nothing changed in the last hour";for(const[l,c]of[[0,"-60m"],[250,"-45m"],[500,"-30m"],[750,"-15m"],[1e3,"now"]]){const d=X("span","tl-tick",c);d.style.left=`${Math.min(97,Math.max(1,l/10))}%`,n.appendChild(d)}let a=-99,o=0;for(const l of r){o=l.x-a<12?(o+1)%3:0,a=l.x;const c=X("a",`bead ${l.severity}${l.episode?" ep":""}`);c.href="/edge#timeline",c.style.left=`${l.x/10}%`,c.style.top=`${4+o*10}px`;const d=Math.max(0,Math.round((s-l.t)/60));c.appendChild(X("span","sr",`${l.severity}: ${l.title}`)),Nn(c,[l.title,`${l.severity} · ${d<1?"just now":d+" min ago"}${l.kind?" · "+l.kind:""}`,l.detail||"","click to open the timeline"].filter(Boolean),"link"),c.setAttribute("aria-label",`${l.severity}, ${d} minutes ago: ${l.title}. Opens the timeline.`),n.appendChild(c)}}const ys={switch:"#56B4E9",border:"#E69F00",bridge:"#CC79A7"};class gy{constructor(e,t){this.host=e,this.text=t,this.state=null,this.hands={},this.svg=Ue("svg",{viewBox:"0 0 200 200",class:"dial",role:"img","aria-label":"Clock dial: no data yet"}),this.svg.appendChild(Ue("circle",{cx:100,cy:100,r:92,fill:"#0f141a",stroke:"#3a434d","stroke-width":2}));for(let s=0;s<60;s++){const r=s/60*Math.PI*2,a=s%5?86:80;this.svg.appendChild(Ue("line",{x1:100+90*Math.sin(r),y1:100-90*Math.cos(r),x2:100+a*Math.sin(r),y2:100-a*Math.cos(r),stroke:s%5?"#3a434d":at.mut,"stroke-width":s%5?1:2}))}for(const[s,r]of[["12",0],["3",90],["6",180],["9",270]]){const a=r/180*Math.PI;this.svg.appendChild(Ue("text",{x:100+68*Math.sin(a),y:100-68*Math.cos(a)+4,"text-anchor":"middle",fill:at.mut,"font-size":12},s))}this.svg.appendChild(Ue("text",{x:100,y:128,"text-anchor":"middle",fill:at.mut,"font-size":9},"UTC"));const i=(s,r,a,o,l)=>{const c=Ue("g");c.appendChild(Ue("line",{x1:100,y1:100+l,x2:100,y2:100-r,stroke:o,"stroke-width":a,"stroke-linecap":"round"})),c.setAttribute("visibility","hidden"),this.svg.appendChild(c),this.hands[s]=c};i("hour",44,5,"#8b949e",8),i("minute",64,3.5,"#8b949e",8),i("bridge",74,1.5,ys.bridge,14),i("border",82,2,ys.border,14),i("switch",88,2,ys.switch,14),this.svg.appendChild(Ue("circle",{cx:100,cy:100,r:4,fill:"#e6edf3"})),e.appendChild(this.svg),this.timer=setInterval(()=>{document.hidden||this.tick()},1e3)}set(e,t=Date.now()){if(this.text.textContent="",!e){Qt(this.text,"waiting for the first read"),this.state=null,this.tick();return}if(e.available!==!0){Qt(this.text,e.error||"unavailable"),this.state=null,this.tick();return}const i=yu(e.switch_clock),s=yu(e.border_clock),r=e.bridge&&Number.isFinite(Number(e.bridge.offset_s))?Number(e.bridge.offset_s):null;this.state={sw:i,bo:s,br:s!=null&&r!=null?s+r*1e3:null,at:t};const a=Gb(e.skew_s),o=[["switch",ys.switch,`Switch ${e.switch_clock||"clock unreadable"}`],["border",ys.border,`Border ${e.border_clock||"unknown"}`],["bridge",ys.bridge,e.bridge?`Bridge: ${e.bridge.synced?"synced":"not synced"}${r!=null?`, ${r} s from true time (hand drawn at Border + that offset)`:", offset unknown"}`:"Bridge: not running (no hand)"]],l=X("ul","clk");for(const[d,f,u]of o){const g=X("li"),p=X("i");p.style.background=f,g.append(p,u),l.appendChild(g)}const c=X("div","skew "+a,`${a==="ok"?"✓":a==="unknown"?"?":"!"} ${e.skew_s==null?"skew unknown":`skew ${e.skew_s} s`} — ${Mu(e.skew_s)}`);this.text.append(c,l,X("div","mut sm",`NTP: ${e.ntp?e.ntp.text:"unknown"}. Hands tick locally from the last read; they are not a live feed.`)),this.svg.setAttribute("aria-label",`Clock dial in UTC. ${Mu(e.skew_s)}${e.skew_s==null?"":` (${e.skew_s} seconds)`}. ${e.ntp?"NTP "+e.ntp.text:""}`),this.tick()}tick(){const e=this.state,t=e?Date.now()-e.at:0,i=(r,a)=>r.setAttribute("transform",`rotate(${a*180/Math.PI} 100 100)`),s=(r,a)=>{const o=this.hands[r];if(a==null){o.setAttribute("visibility","hidden");return}o.setAttribute("visibility","visible"),i(o,bu(a+t).second)};if(s("switch",e&&e.sw),s("border",e&&e.bo),s("bridge",e&&e.br),e&&e.bo!=null){const r=bu(e.bo+t);this.hands.hour.setAttribute("visibility","visible"),this.hands.minute.setAttribute("visibility","visible"),i(this.hands.hour,r.hour),i(this.hands.minute,r.minute)}else this.hands.hour.setAttribute("visibility","hidden"),this.hands.minute.setAttribute("visibility","hidden")}}const Sc=[["l2stability","Layer 2 stability"],["controlplane","Control plane"],["physical","Physical layer"],["identity","Identity"],["ioxapp","Border container"]],Xo=["critical","warning","info","ok"],qo=2*Math.PI*30;function _y(n,e){const t=X("figure","ring"),i=X("figcaption"),s=Ue("svg",{viewBox:"0 0 80 80",class:"rsvg",role:"img"});s.appendChild(Ue("circle",{cx:40,cy:40,r:30,fill:"none",stroke:"#2a3139","stroke-width":9}));let r="unknown",a=null;if(e&&e.available!==!1){a=Ob(e.findings),r=Bb(a);for(const l of kb(a,Xo)){const c=(l.end-l.start)*qo,d=Ue("circle",{cx:40,cy:40,r:30,fill:"none",stroke:uu[l.key],"stroke-width":9,"stroke-dasharray":`${Math.max(0,c-1.2)} ${qo-Math.max(0,c-1.2)}`,"stroke-dashoffset":-l.start*qo,transform:"rotate(-90 40 40)"});Nn(d,[`${n}: ${l.count} ${l.key} finding${l.count===1?"":"s"}`]),s.appendChild(d)}}s.appendChild(Ue("text",{x:40,y:38,"text-anchor":"middle",fill:uu[r],"font-size":18,"font-weight":700},Zx[r])),s.appendChild(Ue("text",{x:40,y:52,"text-anchor":"middle",fill:at.mut,"font-size":8},a?(()=>{const l=a.critical+a.warning+a.info+a.ok;return`${l} check${l===1?"":"s"}`})():"no data"));const o=zb(e);return s.setAttribute("aria-label",`${n}: ${r}. ${a?Xo.map(l=>`${a[l]} ${l}`).join(", "):"no data"}. ${o}`),t.appendChild(s),i.appendChild(X("b","",n)),i.appendChild(X("span","rs "+r,a?Xo.filter(l=>a[l]).map(l=>`${a[l]} ${l}`).join(" · ")||"nothing reported":"no data")),i.appendChild(X("span","mut sm",o)),t.appendChild(i),t}function vy(n,e){n.textContent="";for(const[t,i]of Sc)n.appendChild(_y(i,e[t]||null))}const $a=(n,e)=>!n||n.__sig===e?!1:(n.__sig=e,!0),Gi=JSON.stringify,mn={};function xy({getSample:n,onTimeline:e}){const t=()=>qe.data;mn.river=he("riverstage")&&new Su(he("riverstage"),{legend:he("riverlegend"),table:he("rivertab")}),mn.heroRiver=he("hero-river")&&new Su(he("hero-river"),{compact:!0}),mn.topo=he("topostage")&&new Eu(he("topostage"),{detail:he("topodetail"),table:he("topotab"),nodeList:he("topolist"),getData:t,getSample:n}),mn.heroTopo=he("hero-topo")&&new Eu(he("hero-topo"),{compact:!0,getData:t,getSample:n,onPick:a=>{if(a){const o=he("c-topo");o&&o.scrollIntoView({behavior:"smooth",block:"start"})}}}),mn.clock=he("clockstage")&&new gy(he("clockstage"),he("clocktext"));const i=he("qv-pol"),s=he("qv-port");i&&i.addEventListener("change",()=>{At.polKey=i.value,Kl()}),s&&s.addEventListener("change",()=>{At.port=s.value,Sa()});const r=he("detail");r&&typeof MutationObserver<"u"&&new MutationObserver(()=>{const a=r.querySelector("h3");a&&oy(a.textContent)&&Sa()}).observe(r,{childList:!0,subtree:!0,characterData:!0}),Qh(),Kl(),Sa(),jh(),ef(),Zl(),Jh(),qe.listeners.push(a=>{try{yy(a)}catch(o){console.error(o)}}),Sy(e)}function by(){for(const n of[mn.topo,mn.heroTopo])n&&n.update()}function yy(n){n==="netflow"?(At.netflow=qe.data.netflow,Qh(),My()):n==="qos"?(sy(qe.data.qos),Kl()):n==="qosq"?(ry(qe.data.qosq),Sa()):["protocols","vrf","cdp","ioxapp"].includes(n)?(Jh(),n==="ioxapp"&&Zl()):n==="trends"?jh():n==="time"?ef():Sc.some(e=>e[0]===n)&&Zl()}function Jh(){for(const n of[mn.topo,mn.heroTopo])n&&n.update()}function Qh(){const n=qe.data.netflow,e=n?Ih(n):null;let t="no flows yet",i="";n?e.state==="unreadable"?(t="no NetFlow data",i=e.note):e.state==="off"?(t="NetFlow collector is off",i=e.note):e.state==="empty"&&(t="no flows yet",i=e.note):t="waiting for the first NetFlow read";const s=e&&e.state==="live"?n.summary:null;for(const c of[mn.river,mn.heroRiver]){if(!c)continue;const d=Gi([s,t,i]);$a(c.host,d)&&(s?c.setSummary(s,{title:t,why:i}):c.setEmpty(t,i))}const r=n?e.state==="live"?"":i||t:"waiting for the first read",a=e&&e.state==="live",o=(c,d,f)=>{$a(c,d)&&f()};o(he("nf-talk"),Gi([a&&n.summary.talkers,r]),()=>ty(he("nf-talk"),a?n:null,r)),o(he("nf-ports"),Gi([a&&n.summary.ports,r]),()=>a?Ga(he("nf-ports"),ny(n),{title:"bytes by port",empty:"no ports in the window"}):Qt(he("nf-ports"),r)),o(he("nf-dscp"),Gi([a&&n.summary.dscp,r]),()=>a?Ga(he("nf-dscp"),Yh(n),{title:"bytes by DSCP",empty:"no DSCP data in the window"}):Qt(he("nf-dscp"),r)),o(he("nf-series"),Gi([n&&n.series,r]),()=>iy(he("nf-series"),n&&n.available===!0?n:null,r));const l=he("rivernote");l&&(l.textContent=a?`${e.exporters.length} exporter${e.exporters.length===1?"":"s"} · ${n.summary.flows} flows · ${n.summary.window_min} min window · ribbon colour = service class (flow records carry DSCP per class, not per conversation: see the DSCP donut)`:i||t)}function My(){he("qv-dscp")&&Zh(he("qv-dscp"))}function Kl(){const n=he("qv-pol"),e=Kh();if(n){n.hidden=e.length<2,n.parentElement&&(n.parentElement.hidden=e.length<2);const t=vr(),i=e.map(s=>`${s.interface} ${s.direction} ${s.policy}`);if(n.__want!==i.join("|")){n.__want=i.join("|"),n.textContent="";for(const s of i){const r=document.createElement("option");r.value=s,r.textContent=s,n.appendChild(r)}}t&&(n.value=`${t.interface} ${t.direction} ${t.policy}`)}he("qv-bars")&&Pu(he("qv-bars")),he("qv-stack")&&ly(he("qv-stack")),he("qv-heat")&&cy(he("qv-heat")),he("qv-dscp")&&Zh(he("qv-dscp")),he("qv-uplinks")&&Du(he("qv-uplinks")),he("hero-qbars")&&Pu(he("hero-qbars"),{compact:!0}),he("hero-up")&&Du(he("hero-up"))}function Sa(){he("qv-queues")&&Lu(he("qv-queues"),{select:he("qv-port")}),he("hero-queues")&&Lu(he("hero-queues"),{compact:!0})}function jh(){$a(he("trendbody"),Gi(qe.data.trends||null))&&py(he("trendbody"),qe.data.trends)}function ef(){mn.clock&&mn.clock.set(qe.data.time||null,qe.at.time||Date.now())}function Zl(){const n=he("healthbody");n&&$a(n,Gi(Sc.map(([e])=>qe.data[e]||null)))&&vy(n,qe.data)}function Sy(n){let e=!1;const t=he("tlrail"),i=he("tlinfo");if(!t||!i)return;const s=async()=>{if(!(document.hidden||e)){e=!0;try{const r=await fetch("/edge/api/timeline?window=1h",{credentials:"same-origin",headers:{Accept:"application/json"},signal:AbortSignal.timeout(3e4)});if(!r.ok)throw new Error(`HTTP ${r.status}`);const a=await r.json();n(a),Iu(t,i,a,null)}catch(r){n(null),Iu(t,i,null,r.message)}finally{e=!1}}};i.textContent="loading the last hour…",setTimeout(s,1500),setInterval(s,6e4),document.addEventListener("visibilitychange",()=>{document.hidden||s()})}const Ie=n=>document.getElementById(n),tt=(n,e,t)=>{const i=document.createElement(n);return e&&(i.className=e),t!=null&&(i.textContent=t),i},ce={sample:null,hist:new Nf,windowS:300,paused:!1,units:"bps",selected:null,hover:null,onlyUp:!1,config:null,reduced:window.matchMedia&&window.matchMedia("(prefers-reduced-motion: reduce)").matches,streamState:"connecting",lastSampleAt:0,noGL:!1,fed:null},ct={};let sn=null;const Ki={timeline:null,flips:new Map},tf=()=>ce.reduced;async function ks(n){const e=await fetch(n,{credentials:"same-origin",headers:{Accept:"application/json"}});if(e.status===401)throw location.href="/",new Error("signed out");if(!e.ok)throw new Error(`${n}: HTTP ${e.status}`);return e.json()}async function nf(){const[e,t,...i]=await Promise.all([ks("/edge/viz/api/history?metric=rx_bps&iface=*&since=3600"),ks("/edge/viz/api/history?metric=tx_bps&iface=*&since=3600"),...Jo.map(r=>ks(`/edge/viz/api/history?metric=${r}&since=3600`))]),s={};Jo.forEach((r,a)=>{s[r]=i[a].v}),ce.hist.load(e.t,e.series,t.series,s)}let mr=null,$i=null,Cn=null,da=0,Jl=0;function Va(){wa(),!document.hidden&&(Cn=new EventSource("/edge/viz/api/stream"),Cn.addEventListener("open",()=>{da=0,Nu("live")}),Cn.addEventListener("sample",n=>{try{wy(JSON.parse(n.data))}catch(e){console.error(e)}}),Cn.addEventListener("auth",()=>{location.href="/"}),Cn.addEventListener("end",()=>{wa(),Jl=setTimeout(Va,500)}),Cn.onerror=()=>{Nu("reconnecting"),Cn&&Cn.readyState===2&&(wa(),da=Math.min(da+1,6),Jl=setTimeout(Va,2e3*da))})}function wa(){clearTimeout(Jl),Cn&&(Cn.close(),Cn=null)}function Nu(n){ce.streamState=n,gr()}function wy(n){if(ce.hist.push(n),ce.lastSampleAt=Date.now(),ce.sample=n,ce.paused){gr();return}Si()}function Ql(){return ce.windowS}function gr(){const n=ce.sample,e=Ie("srcchip"),t=Ie("statchip");let i="waiting for the first sample",s="chip";if(n){const a=n.source.interfaces;i=a==="gnmi"?"source: gNMI telemetry (live)":a==="restconf"?"source: RESTCONF poll every "+n.interval_s+" s":"no interface data",s="chip "+(a?"ok":"bad")}e.textContent=i,e.className=s;const r=ce.lastSampleAt?Math.round((Date.now()-ce.lastSampleAt)/1e3):null;t.textContent=ce.paused?"paused (data still collected)":ce.streamState==="live"?r==null?"stream open":`live · last sample ${r}s ago`:ce.streamState,t.className="chip "+(ce.paused?"warn":ce.streamState==="live"?"ok":"warn")}function Si(){const n=ce.sample;if(!n)return;gr();const e=n.status&&!n.status.ok,t=Ie("notice"),i=[];ce.noGL&&i.push("3D views unavailable. The port table and charts remain available."),e&&i.push("No interface data: "+n.status.error),n.source.note&&!e&&i.push(n.source.note),t.hidden=!i.length,t.textContent=i.join(" · "),Ie("meta").textContent=`sample #${n.seq} · ${new Date(n.t*1e3).toLocaleTimeString()} · every ${n.interval_s}s`,rf(n),Ay(n),Cy(n),Ry(n),Py(n),Ly(n),ct.face&&ct.face.update(n,ce.units),ct.rib&&ct.rib.update(ce.hist,Ql()),ct.ev&&ct.ev.update(ce.hist,Ql()),Dy(n),ce.selected&&af(ce.selected),$i&&$i.setNames(n.interfaces.map(s=>s.name)),sn&&(sn.refresh(),sn.renderRear(),Ki.hashDone||(Ki.hashDone=!0,sn.applyHash())),by(),wc(n)}function wc(n){if(!mr)return;const e=n.interfaces.reduce((i,s)=>i+Math.round(((s.rates.rx_bps||0)+(s.rates.tx_bps||0))/1e3),0),t=n.vitals||{};mr.note({ev:JSON.stringify((n.events||{}).rate||null),rib:JSON.stringify([t.cpu,t.memory,t.temperature&&t.temperature.max]),mem:JSON.stringify([n.box,n.members]),face:String(e),ports:String(e),flow:String(e),fed:JSON.stringify(ce.fed),proto:JSON.stringify([qe.data.protocols,qe.data.vrf,qe.data.cdp]),hw:JSON.stringify(qe.data.hardware),tok:JSON.stringify((qe.data.tokens||{}).today),nf:JSON.stringify(((qe.data.netflow||{}).summary||{}).flows),qos:JSON.stringify((qe.data.qos||{}).policies),mon:JSON.stringify(((qe.data.monitors||{}).traps||[]).length)})}async function Uu(){try{ce.fed=await ks("/edge/viz/api/federation")}catch(n){ce.fed={available:!1,peers:[],error:"could not load: "+n.message}}Ey(),ct.fed&&ct.fed.update(ce.fed),mr&&ce.sample&&wc(ce.sample)}function Ey(){const n=ce.fed,e=Ie("fedhead"),t=Ie("fedtab").tBodies[0];if(e.textContent="",t.textContent="",!n){Ie("fedsrc").textContent="loading";return}if(!n.available){Ie("fedsrc").textContent=`no data: ${n.error||n.reason||"federation unavailable"}`,e.appendChild(tt("span","mut","No federation data."));return}Ie("fedsrc").textContent=`${n.peers.length} peer${n.peers.length===1?"":"s"}`;for(const[i,s]of[["Border",n.identity||"unknown"],["Certificates",n.cert_mode||"unknown"]]){const r=tt("span");r.append(tt("b","",i+" "),s),e.appendChild(r)}if(!n.peers.length){const i=tt("tr"),s=tt("td","mut","no peers enrolled");s.colSpan=8,i.appendChild(s),t.appendChild(i)}for(const i of n.peers){const s=tt("tr"),r=kf(i),a=(c,d)=>{const f=tt("td",d,c==null||c===""?"—":String(c));return s.appendChild(f),f};a(i.display_name||i.identity),a(i.state);const o=tt("td");o.appendChild(tt("span","pill "+r,r==="up"?"up":r==="down"?"down":"unknown")),i.channel_state&&r!=="up"&&o.append(" ",i.channel_state),s.appendChild(o),a(i.trust_model),a(i.verify_state);const l=a((i.granted||[]).length,"r");l.title=(i.granted||[]).join(", "),a(i.in_flight_tasks,"r"),a(r==="up"?"":i.last_cause),t.appendChild(s)}}function sf(n){return ce.sample&&ce.sample.interfaces.find(e=>e.name===n)}function Ty(n,e,t){const i="http://www.w3.org/2000/svg",s=document.createElementNS(i,"svg");s.setAttribute("class","spark"),s.setAttribute("viewBox","0 0 110 22"),s.setAttribute("role","img");const r=ce.hist.total(n),a=Uf(ce.hist.t,r,e,110,22,t),o=r.length?r[r.length-1]:null;s.setAttribute("aria-label",`${n} total traffic over the last ${ce.windowS===300?"5 minutes":"hour"}, now ${rn(o,ce.units)}`);for(const l of a){const c=document.createElementNS(i,"path");c.setAttribute("d",l),c.setAttribute("stroke",_t.blue),s.appendChild(c)}if(!a.length){const l=document.createElementNS(i,"text");l.setAttribute("x","2"),l.setAttribute("y","15"),l.setAttribute("fill",_t.muted),l.setAttribute("font-size","10"),l.textContent="no data",s.appendChild(l)}return s}function rf(n){let e=n.interfaces.map(a=>({i:a,total:(a.rates.rx_bps||0)+(a.rates.tx_bps||0)}));ce.onlyUp&&(e=e.filter(a=>a.i.up)),e.sort((a,o)=>o.total-a.total||a.i.name.localeCompare(o.i.name)),Ie("tabn").textContent=`${e.length} of ${n.interfaces.length} · busiest first`;const t=Ie("ptab").tBodies[0],i=Ie("tabscroll").scrollTop;t.textContent="";const s=ce.hist.from(Ql());let r=0;for(const{i:a}of e)for(const o of ce.hist.total(a.name).slice(s))o!=null&&o>r&&(r=o);for(const{i:a}of e){const o=a.rates,l=tt("tr",a.name===ce.selected?"sel":""),c=(u,g)=>{const p=tt("td",g,u);return l.appendChild(p),p};l.tabIndex=0,l.dataset.name=a.name,l.setAttribute("aria-label",`${a.name}, ${a.up?"up":"down"}`),c(a.name),c(a.up?"up":"down",a.up?"":"down"),c(a.speed_bps?rn(a.speed_bps,"bps"):"unknown"),c(rn(o.rx_bps,ce.units),"r"),c(rn(o.tx_bps,ce.units),"r");const d=c(o.util_pct==null?"no data":Ts(o.util_pct),"r");if(o.util_pct!=null){const u=tt("span","utilbar"),g=tt("i");g.style.width=Math.min(100,o.util_pct)+"%",g.style.background=Df(o.util_pct/100),u.appendChild(g),d.appendChild(u)}c("").appendChild(Ty(a.name,s,r));for(const u of["err_ps","disc_ps","crc_ps"]){const g=o[u],p=c(g==null?"no data":(g>0?"⚠ ":"")+g.toFixed(g>=10?0:2),"r");g>0&&(p.className="r flag")}c(Ko(o.bcast_pps,"pkt").replace("/s",""),"r"),c(Ko(o.mcast_pps,"pkt").replace("/s",""),"r"),c(a.note==="ok"?"":a.note),l.addEventListener("click",()=>Ha(a.name)),l.addEventListener("keydown",u=>{(u.key==="Enter"||u.key===" ")&&(u.preventDefault(),Ha(a.name))}),t.appendChild(l)}Ie("tabscroll").scrollTop=i,of("tabscroll","tabmore")}function Ay(n){const e=Ff(n,6),t=Ie("flowlabels");t.textContent="";for(const i of e){const s=tt("div");s.appendChild(tt("b","",Vi(i.name))),s.appendChild(tt("span","",`in ${rn(i.rates.rx_bps,ce.units)}`)),s.appendChild(tt("span","",`out ${rn(i.rates.tx_bps,ce.units)}`)),t.appendChild(s)}e.length||t.appendChild(tt("div","mut","no rates yet (the first sample only sets the baseline)")),Ie("flow").style.height=Math.max(1,e.length)*60+"px",ct.flow&&(ct.flow.v.resize(),ct.flow.update(e))}function Cy(n){const e=n.vitals||{},t=Ie("ribchips");t.textContent="";const i=[["CPU 5 s",_t.blue,Ts((e.cpu||{})["five-seconds"])],["CPU 5 min",_t.aqua,Ts((e.cpu||{})["five-minutes"])],["Memory",_t.orange,Ts((e.memory||{}).used_pct)],["Hottest sensor",_t.magenta,(e.temperature||{}).max==null?"no data":`${Number(e.temperature.max).toFixed(1)} °C`]];for(const[s,r,a]of i){const o=tt("span"),l=tt("i");l.style.background=r,o.append(l,`${s}: ${a}`),t.appendChild(o)}Ie("ribsrc").textContent=e.reason?`no data: ${e.reason}`:`${e.source}${e.age_s!=null?`, ${e.age_s}s old`:""}`}function Ry(n){const e=Ie("evlabels");e.textContent="";const t=n.events||{},i=t.rate;for(const s of["crit","err","warn","notice","info"]){const r=tt("div"),a=tt("i");a.style.background=Pf[s],r.append(a,`${Lf[s]}: ${i?Ko(i[s],"ev"):"no data"}`),e.appendChild(r)}i||(e.title=t.reason||"")}function Py(n){var l,c;const e=n.box||{},t=((l=ce.config)==null?void 0:l.budget_mb)||e.budget_mb||1792,i=(c=e.source)==null?void 0:c.startsWith("/proc/meminfo"),s=!i&&e.limit_mb>0?Math.min(t,e.limit_mb):t,r=[{name:"Container",used:i?null:e.used_mb,of:s,color:_t.blue,sub:i?"Only host memory is visible":e.source||e.reason||"no data"},{name:"Edge app",used:e.proc_rss_mb,of:s,color:_t.aqua,sub:"RSS"}];for(const d of n.members||[])r.push({name:d.name,used:d.rss_mb,of:s,color:_t.orange,sub:`${d.mode||"?"} · ${d.state}`});const a=r[0].used==null?null:s-r[0].used;Ie("memsrc").textContent=`budget ${yr(s)}`+(a==null?" · usage unknown":a<0?` · ${yr(-a)} over budget`:` · ${yr(a)} remaining`);const o=Ie("tanklabels");o.textContent="",o.style.gridTemplateColumns=`repeat(${r.length},minmax(0,1fr))`;for(const d of r){const f=d.used==null?null:d.used/d.of,u=tt("div");u.appendChild(tt("b","",d.name)),u.appendChild(tt("span","",d.used==null?"no data":`${yr(d.used)} (${(f*100).toFixed(0)}%)`)),u.appendChild(tt("div","mut",d.sub)),f!=null&&f>.85&&(u.appendChild(tt("span","flag","⚠ near budget")),d.color=_t.critical),o.appendChild(u),d.frac=f}ct.tanks&&ct.tanks.setItems(r)}function Ly(n){const e=Ie("srcinfo");e.textContent="";const t=(s,r)=>{const a=tt("div");a.append(tt("b","",s),r),e.appendChild(a)},i=ce.config&&ce.config.interval_s||n.interval_s;t("Interface counters",n.source.interfaces==="gnmi"?"gNMI dial-out feed (live), no RESTCONF request":n.source.interfaces==="restconf"?`RESTCONF, one bulk read of the interface operational model every ${i} s`:"none right now"),t("gNMI feed",n.source.telemetry||""),t("CPU / memory / temperature",`${(n.vitals||{}).source||""}${(n.vitals||{}).reason?" · no data: "+n.vitals.reason:""}`),t("Events","the Edge event store: syslog and SNMP traps (the poller’s own derived events are excluded)"),t("Box",`${(n.box||{}).source||"unreadable"}`),t("Switch load",`${n.status.restconf_requests} RESTCONF reads since the sampler started · sampling stops ${Math.round((ce.config&&ce.config.idle_after_s||120)/60)} min after the last viewer leaves`),t("History kept","in memory on the box only: 1 h, lost on restart. Gaps are shown as gaps."),n.status.error&&t("Last error",n.status.error)}function af(n,e){const t=sf(n),i=Ie("detail");if(!t)return;const s=i.querySelector(".layfacts");i.textContent="",i.appendChild(tt("h3","",t.name));const r=tt("dl"),a=(l,c)=>{r.append(tt("dt","",l),tt("dd","",c))};a("state",t.up?"up":"down"),a("oper / admin",`${t.oper||"?"} / ${t.admin||"?"}`),a("speed",t.speed_bps?rn(t.speed_bps,"bps"):"unknown");const o=t.rates;a("in",rn(o.rx_bps,ce.units)),a("out",rn(o.tx_bps,ce.units)),a("utilisation",Ts(o.util_pct)),a("errors/s",o.err_ps==null?"no data":o.err_ps.toFixed(3)),a("discards/s",o.disc_ps==null?"no data":o.disc_ps.toFixed(3)),a("CRC/s",o.crc_ps==null?"no data":o.crc_ps.toFixed(3)),t.note&&t.note!=="ok"&&a("note",t.note);for(const[l,c]of Object.entries(t.counters))a(l,c==null?"not reported":Zo(c));i.appendChild(r),s&&i.appendChild(s)}function Ha(n){if(ce.selected=n||null,n)af(n);else{Ie("detail").textContent="";const e=tt("h3","","Port details");Ie("detail").append(e,tt("p","mut","Hover a tower for its counters; click to pin it here (or click a table row). Keyboard: Tab to the 3D view, arrow keys move between ports, Esc clears."))}document.querySelectorAll("#ptab tbody tr").forEach(e=>e.classList.toggle("sel",e.dataset.name===n)),sn&&sn.selected(n||null)}let Yo=null;function Dy(n){const e=n.t||Date.now()/1e3;if(Yo)for(const t of n.interfaces){const i=Yo.get(t.name);if(i!=null&&i!==t.up){const s=ut(t.name),r=Ki.flips.get(s)||[];r.push({t:e,up:t.up}),Ki.flips.set(s,r.slice(-10))}}Yo=new Map(n.interfaces.map(t=>[t.name,t.up]))}function Iy(n){Ki.timeline=Array.isArray(n==null?void 0:n.entries)?n.entries:null,sn&&sn.refresh()}function Ny(){const n=ce.sample;return n?{names:n.interfaces.map(e=>e.name),sample:n,ext:qe.data,hist:ce.hist,windowS:ce.windowS,timeline:Ki.timeline,flips:Ki.flips,now:Date.now()/1e3}:null}function of(n,e){const t=Ie(n),i=Ie(e);i.hidden=!(t.scrollHeight>t.clientHeight+t.scrollTop+6)}function Uy(n,e){const t=Ie("tip");if(!n){t.hidden=!0;return}const i=sf(n);if(!i)return;t.textContent="",t.appendChild(tt("b","",i.name));const s=i.rates;for(const l of[`${i.up?"up":"down"}${i.speed_bps?" · "+rn(i.speed_bps,"bps"):""}`,`in ${rn(s.rx_bps,ce.units)}`,`out ${rn(s.tx_bps,ce.units)}`,`util ${Ts(s.util_pct)}`,`errors ${s.err_ps==null?"no data":s.err_ps.toFixed(2)}/s · discards ${s.disc_ps==null?"no data":s.disc_ps.toFixed(2)}/s · CRC ${s.crc_ps==null?"no data":s.crc_ps.toFixed(2)}/s`,`in octets ${Zo(i.counters["in-octets"])}`,`out octets ${Zo(i.counters["out-octets"])}`])t.appendChild(tt("span","",l));const r=sn?sn.tipLines(n):[];if(r.length){t.appendChild(tt("b","laytip","This layer"));for(const l of r.slice(0,6))t.appendChild(tt("span","",l))}t.hidden=!1;const a=t.offsetWidth,o=t.offsetHeight;t.style.left=Math.min(e[0]+14,window.innerWidth-a-8)+"px",t.style.top=Math.min(e[1]+14,window.innerHeight-o-8)+"px"}async function Fy(){if(!Ah()){ce.noGL=!0;for(const n of["face-fallback","rib-fallback"])Ie(n).hidden=!1;Ie("fed").hidden=!0,Ie("notice").hidden=!1,Ie("notice").textContent="WebGL is not available here: the 3D views are off. The table, sparklines and numbers below are complete.",["flow","ev","tanks"].forEach(n=>{Ie(n).hidden=!0});return}try{const[{Faceplate:n},{Ribbons:e},{Flow:t},{Pulses:i,Tanks:s},{Fed:r}]=await Promise.all([Ms(()=>import("./faceplate-B03KAfJn.js"),__vite__mapDeps([2,1])),Ms(()=>import("./ribbons-B-tF80tx.js"),__vite__mapDeps([3,1])),Ms(()=>import("./flow-D9-ipIbY.js"),[]),Ms(()=>import("./pulses-DF-JXjK_.js"),[]),Ms(()=>import("./federation-D2T2ULhC.js"),[])]),a={reduced:tf};ct.face=new n(Ie("face"),{...a,onHover:Uy,onPick:Ha}),ct.rib=new e(Ie("rib"),a),ct.flow=new t(Ie("flow"),a),ct.ev=new i(Ie("ev"),a),ct.tanks=new s(Ie("tanks"),a),ct.fed=new r(Ie("fed"),a);for(const o of Object.values(ct))o.v.onLost=()=>{Ie("notice").hidden=!1,Ie("notice").textContent="The graphics context was lost; reload to restore the 3D views. The table is unaffected."}}catch(n){console.error(n),ce.noGL=!0,Ie("notice").hidden=!1,Ie("notice").textContent="The 3D views could not start on this device; the table has everything.";for(const e of Object.keys(ct)){try{ct[e].dispose()}catch{}delete ct[e]}}}let Wa=0,Ea=0;function lf(n){if(Wa=0,!document.hidden){if(n-Ea>=33){const e=Math.min(.1,(n-Ea)/1e3);Ea=n;for(const t of Object.values(ct))t.v.visible&&t.tick(t===ct.face?n/1e3:e)}Wa=requestAnimationFrame(lf)}}function cf(){!ce.noGL&&!document.hidden&&!Wa&&(Ea=performance.now(),Wa=requestAnimationFrame(lf))}function ky(){if(zx(),$i=new fb(Ie("face"),{getFace:()=>ct.face,list:Ie("ovlist"),note:Ie("ovnote")}),ct.face&&(ct.face.onRendered=()=>$i.place()),ce.sample&&$i.setNames(ce.sample.interfaces.map(n=>n.name)),ce.noGL||!ct.face)for(const n of["facebar","facetools2"]){const e=Ie(n);e&&(e.hidden=!0)}else sn=Sb({$:Ie,getFace:()=>ct.face,overlay:$i,getCtx:Ny,onSelect:Ha,getSelected:()=>ce.selected,reduced:tf}),sn.attachCanvas();qe.listeners.push(n=>{du(n),$i.setData(qe.data),sn&&(sn.refresh(),(n==="hardware"||n==="physical")&&sn.renderRear()),mr&&ce.sample&&wc(ce.sample)});for(const n of["protocols","hardware","tokens","monitors","netflow","qos"])du(n);xy({getSample:()=>ce.sample,onTimeline:Iy}),hb(),Fx()}function Oy(){document.querySelectorAll("input[name=win]").forEach(t=>t.addEventListener("change",()=>{ce.windowS=+t.value,ce.sample&&Si()})),Ie("pause").addEventListener("click",()=>{ce.paused=!ce.paused,Ie("pause").textContent=ce.paused?"Resume":"Pause",Ie("pause").setAttribute("aria-pressed",String(ce.paused)),ce.paused||Si(),gr()}),Ie("units").addEventListener("change",t=>{ce.units=t.target.value,ce.sample&&Si()}),Ie("reduced").checked=ce.reduced,Ie("reduced").addEventListener("change",t=>{ce.reduced=t.target.checked,ce.sample&&Si()}),Ie("onlyup").addEventListener("change",t=>{ce.onlyUp=t.target.checked,ce.sample&&rf(ce.sample)}),Ie("tabscroll").addEventListener("scroll",()=>of("tabscroll","tabmore")),document.addEventListener("visibilitychange",async()=>{if(document.hidden){wa();return}try{await nf()}catch(t){console.error(t)}Va(),cf(),ce.sample&&!ce.paused&&Si()});let n=0;const e=()=>{const t=Date.now();t-n>6e4&&(n=t,ks("/edge/viz/api/snapshot?ping=1").catch(()=>{}))};["pointerdown","keydown","wheel"].forEach(t=>window.addEventListener(t,e,{passive:!0})),setInterval(gr,1e3),window.addEventListener("resize",()=>{ct.flow&&ct.flow.v.resize()})}async function By(){Oy(),mr=new yx(Ie("grid"),[{id:"hero",card:"c-hero",title:"Visual overview",size:"l"},{id:"river",card:"c-river",title:"NetFlow flow river",size:"l"},{id:"nfv",card:"c-nfv",title:"NetFlow talkers, mix and history",size:"l"},{id:"qosv",card:"c-qosv",title:"QoS visuals",size:"l"},{id:"topo",card:"c-topo",title:"Topology map",size:"l"},{id:"stp",card:"c-stp",title:"Spanning-tree tree",size:"l"},{id:"trend",card:"c-trend",title:"Trends",size:"l"},{id:"clock",card:"c-clock",title:"Clocks",size:"m"},{id:"health",card:"c-health",title:"Health rings",size:"m"},{id:"face",card:"c-face",title:"Switch faceplate",size:"l"},{id:"ports",card:"c-ports",title:"Ports",size:"l"},{id:"rib",card:"c-rib",title:"CPU, memory, temperature",size:"m"},{id:"flow",card:"c-flow",title:"Busiest ports",size:"m"},{id:"ev",card:"c-ev",title:"Event rate",size:"m"},{id:"mem",card:"c-mem",title:"Box memory",size:"m"},{id:"fed",card:"c-fed",title:"Federation",size:"m"},{id:"proto",card:"c-proto",title:"Protocol neighbours",size:"l"},{id:"nf",card:"c-nf",title:"NetFlow",size:"m"},{id:"qos",card:"c-qos",title:"QoS",size:"m"},{id:"hw",card:"c-hw",title:"Hardware",size:"m"},{id:"tok",card:"c-tok",title:"Tokenomics",size:"m"},{id:"mon",card:"c-mon",title:"Traps and monitors",size:"l"},{id:"src",card:"c-src",title:"Data sources",size:"l"}],{onResize:()=>{for(const n of Object.values(ct))try{n.v.resize()}catch{}}}),await Fy(),ky(),Uu(),setInterval(()=>{document.hidden||Uu()},1e4),Va(),cf();try{const n=await ks("/edge/viz/api/snapshot");ce.config=n.config,n.sample&&!ce.sample?(ce.sample=n.sample,Si()):ce.sample||(Ie("notice").hidden=!1,Ie("notice").textContent=n.reason||"waiting for the first sample")}catch(n){console.error(n),ce.sample||(Ie("notice").hidden=!1,Ie("notice").textContent="Could not load telemetry: "+n.message)}try{await nf(),ce.sample&&!ce.paused&&Si()}catch(n){console.error(n)}}By();export{$y as $,Qy as A,_r as B,it as C,Jy as D,Ky as E,zn as F,tM as G,Ti as H,Xy as I,aM as J,oM as K,lm as L,In as M,Hy as N,sM as O,_t as P,Ws as Q,jy as R,Pf as S,mh as T,Wy as U,iM as V,tm as W,Yy as X,bn as Y,nM as Z,Gy as _,Ye as a,eM as a0,Ka as a1,Oi as a2,fh as b,oh as c,jn as d,vt as e,Zy as f,Vy as g,U as h,Vt as i,Sn as j,ch as k,zy as l,qy as m,cm as n,hh as o,Er as p,ph as q,an as r,kf as s,If as t,om as u,Ei as v,Xi as w,Qx as x,Fh as y,rM as z};
