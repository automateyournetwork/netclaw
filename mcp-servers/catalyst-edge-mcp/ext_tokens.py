"""Tokenomics card (spec 9000, T097): LLM usage from the Border gateway and OpenClaw sessions. Read-only; costs are ESTIMATES."""
from __future__ import annotations
import usage

ID, TITLE, WIDTH, EVERY = "tokens", "LLM usage (tokens, estimated cost)", 12, 30

HTML = '<div id="tokens_body" class="mut">loading...</div>'

JS = r"""d=>{const el=document.getElementById('tokens_body');if(d.available===false){el.innerHTML='<span class=mut>'+esc(d.error||'unavailable')+'</span>';return}
const n=x=>x==null?'unknown':(x>=1e6?(x/1e6).toFixed(2)+'M':x>=1e3?(x/1e3).toFixed(1)+'k':String(x));
const usd=(x,part)=>x==null?'unknown':'~$'+x.toFixed(x<1?3:2)+(part?' (partial)':'');
const ms=x=>x==null?'n/a':(x>=1000?(x/1000).toFixed(1)+' s':x+' ms');
const pc=x=>x==null?'n/a':(x*100).toFixed(1)+'%';
if(d.empty){el.innerHTML='<span class=mut>No LLM usage recorded yet. Usage appears after the first chat or agent turn. Cost is an estimate from config/model-prices.json (owner to confirm).</span>';return}
const t=d.today,w=d.week;const r3=(d.hours||[]).slice(-3).reduce((a,x)=>({n:a.n+(x.n||0),err:a.err+(x.err||0)}),{n:0,err:0});
const tile=(h,v,s)=>'<div style="min-width:130px"><div class=mut style="font-size:.75rem">'+esc(h)+'</div><div class=big style="font-size:1.4rem">'+esc(v)+'</div><div class=mut style="font-size:.75rem">'+esc(s||'')+'</div></div>';
let h='<div class=row style="gap:1.4rem">'+tile('Tokens today',n(t.in+t.out),'new input '+n(t.in)+' / out '+n(t.out))+tile('Tokens 7 d',n(w.in+w.out),'new input '+n(w.in)+' / out '+n(w.out))
+tile('Est. cost today',usd(t.cost,t.cost_partial),'7 d '+usd(w.cost,w.cost_partial))+tile('Latency p50 / p95',ms(t.p50_ms)+' / '+ms(t.p95_ms),'last 24 h, '+t.turns+' turns')
+tile('Error rate',pc(t.error_rate),t.err+' of '+t.turns+' model turns failed in 24 h')+tile('Error rate, last 3 h',pc(r3.n?r3.err/r3.n:null),r3.err+' of '+r3.n+' turns')+tile('Cached tokens',n(t.cached),'read from cache, not in "new input"')+'</div><div class=mut style="font-size:.78rem">"New input" is the part of each prompt that was not served from the provider cache; the cached part is counted separately, so input looks small next to output. Each turn is one model call (retries and runs a member agent started and lost count as turns). The 24 h error rate includes earlier hours before known faults were fixed: use the last-3-h tile and the by-role table for the current picture.</div>';
const mx=Math.max(1,...d.hours.map(x=>x.in+x.out)),W=24*22,H=90;
let svg='<svg role=img aria-label="Tokens per hour, last 24 hours, input and output" viewBox="0 0 '+W+' '+(H+16)+'" style="width:100%;max-height:150px">';
d.hours.forEach((x,i)=>{const hi=Math.round(x.in/mx*H),ho=Math.round(x.out/mx*H),hr=new Date(x.h*1000).getHours();
svg+='<g><title>'+esc(String(hr).padStart(2,'0')+':00  in '+n(x.in)+'  out '+n(x.out))+'</title><rect x="'+(i*22+2)+'" y="'+(H-hi)+'" width="18" height="'+hi+'" fill="var(--acc)"/><rect x="'+(i*22+2)+'" y="'+(H-hi-ho)+'" width="18" height="'+ho+'" fill="var(--warn)"/>'+(i%3==0?'<text x="'+(i*22+2)+'" y="'+(H+12)+'" font-size="9" fill="var(--mut)">'+String(hr).padStart(2,'0')+'</text>':'')+'</g>'});
svg+='</svg>';
h+='<h3 class=mut style="font-size:.8rem;margin:.8rem 0 .2rem">Tokens per hour (24 h) <span style="color:var(--acc)">&#9632;</span> input <span style="color:var(--warn)">&#9632;</span> output</h3>'+svg;
const tbl=(title,rows,tot)=>{let s='<div class=col><h3>'+esc(title)+'</h3><table><tr><th>name</th><th class=num>turns</th><th class=num>new input</th><th class=num>cached</th><th class=num>output</th><th class=num>share</th><th class=num>est. cost</th></tr>';
rows.slice(0,8).forEach(r=>{const tk=r.in+r.out,sh=tot?tk/tot:0;s+='<tr><td>'+esc(r.name)+'</td><td class=num>'+r.turns+'</td><td class=num>'+n(r.in)+'</td><td class=num>'+n(r.cached||0)+'</td><td class=num>'+n(r.out)+'</td><td class=num>'+(sh*100).toFixed(0)+'%<div class=bar><i style="width:'+Math.round(sh*100)+'%"></i></div></td><td class=num>'+usd(r.cost)+'</td></tr>'});
return s+'</table></div>'};
const tot7=w.in+w.out;
h+='<div class=cols>'+tbl('By role (7 d)',d.week_roles,tot7)+tbl('By model (7 d)',d.week_models,tot7)+'</div>';
h+='<div class=mut style="font-size:.75rem;margin-top:.5rem">Token source: '+esc(d.token_source)+(d.token_source==='session'?' (OpenClaw session files; format '+esc(d.session_format)+')':' (gateway usage field only; agent/member turns not yet counted)')
+'. Prices: '+esc(d.prices_status)+'. A model with no price shows cost "unknown", never $0.'+(t.unknown?' '+t.unknown+' turn(s) reported no usage (counted as unknown, not zero).':'')+'</div>';
el.innerHTML=h}"""


def collect(rt) -> dict:
    try:
        env = getattr(rt, "env", None)
        usage.ingest_sessions(usage.homes_for(env), env)
        if not usage.writable(env):
            s = usage.summary(env)
            s["store_writable"] = False
            return s
        s = usage.summary(env)
        s["store_writable"] = True
        return s
    except Exception as exc:   # noqa: BLE001
        return {"available": False, "error": f"usage unavailable: {type(exc).__name__}"}


def ISSUES(data) -> list:
    out = []
    if not isinstance(data, dict) or data.get("available") is False:
        return out
    if data.get("store_writable") is False:
        out.append({"severity": "warning", "title": "LLM usage store is not writable", "detail": "Usage cannot be recorded; check permissions on <data>/usage."})
    t = data.get("today") or {}
    if t.get("turns", 0) >= 5 and (t.get("error_rate") or 0) > 0.2:
        out.append({"severity": "warning", "title": "High LLM error rate", "detail": f"{round(t['error_rate'] * 100)}% of {t['turns']} turns failed in the last 24 h."})
    w = data.get("week") or {}
    tot = (w.get("in") or 0) + (w.get("out") or 0)
    for r in data.get("week_roles") or []:
        tk = r["in"] + r["out"]
        if tot >= 10000 and tk / tot > 0.5 and len(data["week_roles"]) > 1:
            out.append({"severity": "info", "title": f"'{r['name']}' uses {round(tk / tot * 100)}% of LLM tokens (7 d)", "detail": "One role dominates consumption."})
    return out
