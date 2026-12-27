"""Trends card (spec 9000 gap g2): sparklines of CPU, memory, temperature and the busiest interfaces from the history store, each with a plain-words flag
'unusual for this hour' (or 'learning' while there is not enough history). Reads only the local history DB; the sampler (history.start) does the switch reads."""
from __future__ import annotations
import time
import cardkit as K
import history as H
from findings import make

ID, TITLE, WIDTH, EVERY = "trends", "Trends and what is normal", 12, 60
SECTION = "telemetry"
WINDOW_S = 3600
POINTS = 60
HTML = '<div id="trends_body" class=mut>Loading...</div>'
JS = K.js("trends", r"""
const spark=pts=>{if(!pts||pts.length<2)return '<span class=mut>no history yet</span>';const w=140,h=28;const ys=pts.map(Number);const lo=Math.min(...ys),hi=Math.max(...ys),r=(hi-lo)||1;
 const p=ys.map((y,i)=>(i*w/(ys.length-1)).toFixed(1)+','+(h-2-(y-lo)*(h-4)/r).toFixed(1)).join(' ');
 return '<svg width="'+w+'" height="'+h+'" viewBox="0 0 '+w+' '+h+'" role=img aria-label="trend"><polyline fill=none stroke="#4aa3ff" stroke-width=1.5 points="'+p+'"/></svg>'};
const lvl=u=>u==='normal'?'ok':u==='learning'?'':'warn';
const fmt=(m,v)=>v==null?'?':m.unit==='bps'?(v>=1e6?(v/1e6).toFixed(1)+' Mbit/s':v>=1e3?(v/1e3).toFixed(1)+' kbit/s':Math.round(v)+' bit/s'):(Math.round(v*10)/10)+' '+m.unit;
const rows=(d.metrics||[]).map(m=>'<tr><td>'+esc(m.label)+'</td><td>'+spark(m.points)+'</td><td>'+esc(fmt(m,m.current))+'</td><td>'+esc(m.usual==null?'learning':fmt(m,m.usual))+'</td><td>'+chip(m.flag,lvl(m.flag))+'</td><td class=mut>'+esc(m.why||'')+'</td></tr>').join('');
html=rows?'<table><tr><th>What</th><th>Last hour</th><th>Now</th><th>Usually</th><th>Is it normal?</th><th></th></tr>'+rows+'</table>':'<p class=mut>No history has been collected yet. Samples are taken every minute.</p>';
html+='<p class=mut>'+esc(d.history_note||'')+'</p>';
""")
_LABEL = {"cpu": ("CPU (1 min)", "%"), "memory": ("Memory", "%"), "temperature": ("Inlet temperature", "C")}


def _fmt(v, unit):
    """One unit family in sentences and table alike: bps shown as kbit/s or Mbit/s, never raw 512345.55 bps."""
    if v is None:
        return "n/a"
    if unit == "bps":
        v = float(v)
        return f"{v / 1e6:.1f} Mbit/s" if v >= 1e6 else f"{v / 1e3:.1f} kbit/s" if v >= 1e3 else f"{round(v)} bit/s"
    return f"{round(float(v), 1):g} {unit}" if isinstance(v, (int, float)) else f"{v} {unit}"


def _pair(r):
    return f"now {_fmt(r['current'], r['unit'])}, usually {_fmt(r['usual'], r['unit'])}"


def _down(series, n=POINTS):
    if len(series) <= n:
        return [round(v, 2) for _, v in series]
    step = len(series) / n
    return [round(sum(v for _, v in series[int(i * step):max(int(i * step) + 1, int((i + 1) * step))]) / max(1, len(series[int(i * step):max(int(i * step) + 1, int((i + 1) * step))])), 2) for i in range(n)]


def _row(h, metric, label, unit):
    s = h.series(metric, WINDOW_S)
    b = h.baseline(metric)
    flag = h.unusual(metric)
    cur = h.current(metric)
    why = {"learning": f"needs more history ({b['n']} samples so far)", "normal": "", "higher than usual": "", "lower than usual": ""}[flag]
    if flag in ("higher than usual", "lower than usual"):
        why = f"{'for this hour of the day' if b['mode'] == 'hourly' else 'compared with the last days'}; normally about {round(b['median'], 1)}"
    return {"metric": metric, "label": label, "unit": unit, "points": _down(s), "current": None if cur is None else round(cur, 2), "usual": None if b["median"] is None else round(b["median"], 2),
            "flag": flag, "mode": b["mode"], "why": why, "n": b["n"]}


def collect(rt):
    try:
        h = H.get(rt)
    except Exception as exc:   # noqa: BLE001
        return {"available": False, "error": f"history store unavailable: {type(exc).__name__}"}
    rows = [_row(h, m, lab, unit) for m, (lab, unit) in _LABEL.items()]
    ports = sorted({x.split(":")[1] for x in h.metrics("if:", since_s=1800)})
    ifrows = []
    for p in ports:
        for k, lab in (("in_bps", "in"), ("out_bps", "out")):
            ifrows.append(_row(h, f"if:{p}:{k}", f"{p} {lab}", "bps"))
    ifrows.sort(key=lambda r: -(r["current"] or 0))
    rows += ifrows[:12]
    f = []
    for r in rows:
        if r["flag"] == "higher than usual":
            f.append(make("warning", f"{r['label']} is higher than usual for this time", _pair(r)))
        elif r["flag"] == "lower than usual":
            f.append(make("warning" if r["unit"] == "bps" and (r["usual"] or 0) > 80000 else "info", f"{r['label']} is lower than usual for this time", _pair(r)))
    learning = [r for r in rows if r["flag"] == "learning" and r["label"] in ("CPU (1 min)", "Memory", "Inlet temperature")]
    if learning and len(learning) == 3:
        f.append(make("info", "The switch is still learning what is normal for it", f"{learning[0]['n']} samples so far; needs {H.MIN_OVERALL_N}"))
    elif not any(x["severity"] in ("warning", "critical") for x in f):
        f.append(make("ok", "CPU, memory, temperature and traffic are in their normal range", f"{len(rows)} series compared"))
    total = h.rows()
    return {"available": True, "metrics": rows, "findings": f, "history_rows": total,
            "history_note": f"{total} samples stored (kept 7 days, one sample a minute). 'Usually' is the median of the past days" + " for the same hour of the day once there is more than a day of history.",
            "explain": "These lines show how busy the switch has been over the last hour and whether that is normal for this time of day, learned from its own past behaviour."}
