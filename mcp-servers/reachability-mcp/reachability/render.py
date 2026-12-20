# NetClaw communication analysis (issue #481), Apache-2.0. Standard library only.
"""Visual output for an analysis result (spec 275, AC36).

Three renderings of the same result dictionary (`AnalysisResult.as_dict()`), each carrying its evidence:

* `mermaid(result)`: a Mermaid flowchart, for chat surfaces and Markdown. Each hop is a node coloured by its
  decision; edges name the egress interface and next hop; load-balancer legs and return paths are separate
  subgraphs; root causes are attached to the hop that drops.
* `svg(result)`: a self-contained SVG. One lane per path, one box per hop; every box has a tooltip with the detail and
  the evidence it rests on; a legend explains the colours.
* `html(result)`: a self-contained, script-free report (a restrictive Content-Security-Policy, no external resource):
  verdict and scope, the SVG, root causes, recommendations, policy decisions, transformations, legs, limitations,
  conflicts and the evidence table (class, source, observation, age).

Device output is untrusted (AC53): every string is escaped for the format it lands in, and nothing from a device
becomes markup, a link or a Mermaid directive.
"""

from __future__ import annotations

import html as _html
import re

COLORS = {'forward': '#2e7d32', 'deliver': '#1b5e20', 'drop': '#c62828', 'unknown': '#f9a825', 'unmanaged': '#757575'}
VERDICT_COLORS = {'ALLOWED': '#2e7d32', 'BLOCKED': '#c62828', 'CONDITIONAL': '#f9a825', 'INDETERMINATE': '#757575'}
MAX_PATHS = 12
MAX_HOPS = 24


def _esc(s):
    return _html.escape('' if s is None else str(s), quote=True)


def _mm(s, limit=60):
    """Text safe inside a quoted Mermaid label: no quotes, brackets, pipes, backticks, angle brackets or newlines."""
    t = re.sub(r'[\"\'`<>\[\]{}()|#;\\]', ' ', '' if s is None else str(s))
    t = re.sub(r'\s+', ' ', t).strip()
    return (t[:limit - 1] + '…') if len(t) > limit else t


def _paths(result):
    return (result.get('paths') or [])[:MAX_PATHS]


def mermaid(result):
    req = result.get('request') or {}
    lines = ['flowchart LR',
             f'  title_["{_mm(_flow(req), 80)} : {_mm(result.get("verdict"))} ({_mm(result.get("verdict_scope"))})"]:::title']
    cls = set()
    causes = {}
    if result.get('platform_gaps'):
        lines.append(f'  platformGaps["Platform evidence gaps: {len(result["platform_gaps"])}"]:::cause')
    for c in result.get('root_causes') or []:
        if c.get('device'):
            causes.setdefault(c['device'], []).append(c.get('statement'))
    for pi, p in enumerate(_paths(result)):
        pid = f'p{pi}'                                    # identifiers come from positions, never from device text
        lines.append(f'  subgraph {pid}["{_mm(p["id"])} · {_mm(p["direction"])} · {_mm(p["status"])}"]')
        lines.append('    direction LR')
        prev = None
        for k, h in enumerate((p.get('hops') or [])[:MAX_HOPS]):
            nid = f'p{pi}h{k}'
            label = f'{_mm(h["device"], 30)}<br/>{_mm(h["decision"])}' + (f'<br/>vrf {_mm(h["vrf"], 20)}' if h.get('vrf') not in (None, 'default') else '')
            lines.append(f'    {nid}["{label}"]:::{_mm(h["decision"]) or "unknown"}')
            cls.add(h['decision'])
            if prev is not None:
                edge = _mm(' '.join(x for x in (prev[1].get('egress'), ('via ' + prev[1]['next_hop']) if prev[1].get('next_hop') else None) if x), 40)
                lines.append(f'    {prev[0]} -->|"{edge}"| {nid}' if edge else f'    {prev[0]} --> {nid}')
            if h['decision'] == 'drop' and h['device'] in causes:
                cid = nid + '_cause'
                lines.append(f'    {cid}["root cause: {_mm(causes[h["device"]][0], 90)}"]:::cause')
                lines.append(f'    {nid} -.- {cid}')
            prev = (nid, h)
        lines.append('  end')
    for li, leg in enumerate(result.get('legs') or []):
        lid = f'leg{li}'
        lines.append(f'  {lid}["{_mm(leg["leg"])}: {_mm(leg.get("member") or leg.get("virtual"), 40)} {_mm(leg["status"])}"]:::leg')
    for k, v in COLORS.items():
        lines.append(f'  classDef {k} fill:{v},color:#fff,stroke:#222')
    lines.append('  classDef cause fill:#ffebee,color:#b71c1c,stroke:#c62828')
    lines.append('  classDef leg fill:#e3f2fd,color:#0d47a1,stroke:#1565c0')
    lines.append(f'  classDef title fill:{VERDICT_COLORS.get(result.get("verdict"), "#757575")},color:#fff,stroke:#222')
    return '\n'.join(lines) + '\n'


def _flow(req):
    src = (req.get('source') or {}).get('address') if isinstance(req.get('source'), dict) else req.get('source')
    dst = (req.get('destination') or {}).get('address') if isinstance(req.get('destination'), dict) else req.get('destination')
    port = req.get('destination_ports')
    return f'{src} to {dst} {req.get("protocol") or ""}{"/" + str(port) if port else ""}'


def svg(result, width=1100):
    box_w, box_h, gap, lane_h, top = 170, 58, 46, 96, 70
    paths = _paths(result)
    evidence = {e['id']: e for e in result.get('evidence') or []}
    longest = max([min(len(p.get('hops') or []), MAX_HOPS) for p in paths] + [1])
    width = max(width, 40 + longest * (box_w + gap))
    height = top + max(len(paths), 1) * lane_h + 70
    v = result.get('verdict') or 'INDETERMINATE'
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
           f'role="img" aria-label="{_esc("Communication analysis: " + _flow(result.get("request") or {}) + " " + v)}" font-family="sans-serif">',
           f'<rect width="{width}" height="{height}" fill="#fafafa"/>',
           f'<rect x="10" y="10" width="{width - 20}" height="40" rx="6" fill="{VERDICT_COLORS.get(v, "#757575")}"/>',
           f'<text x="24" y="36" font-size="18" fill="#fff">{_esc(_flow(result.get("request") or {}))} — {_esc(v)} '
           f'({_esc(result.get("verdict_scope"))})</text>']
    if result.get('platform_gaps'):
        out.append(f'<text x="24" y="64" font-size="12" fill="#8b2200">Platform evidence gaps: '
                   f'{len(result["platform_gaps"])}</text>')
    for li, p in enumerate(paths):
        y = top + li * lane_h
        out.append(f'<text x="14" y="{y + 10}" font-size="12" fill="#333">{_esc(p["id"])} · {_esc(p["direction"])} · '
                   f'<tspan fill="{VERDICT_COLORS.get(p["status"], "#333")}">{_esc(p["status"])}</tspan> — {_esc(_short(p.get("reason"), 120))}</text>')
        for k, h in enumerate((p.get('hops') or [])[:MAX_HOPS]):
            x = 20 + k * (box_w + gap)
            color = COLORS.get(h['decision'], '#757575')
            ev = '; '.join(f"{i} {evidence[i]['classification']} {evidence[i]['observation']}" for i in h.get('evidence') or [] if i in evidence)
            tip = f"{h['device']} {h['decision']}: {h.get('detail') or ''}" + (f'\nevidence: {ev}' if ev else '')
            out.append(f'<g><title>{_esc(tip)}</title>'
                       f'<rect x="{x}" y="{y + 18}" width="{box_w}" height="{box_h}" rx="6" fill="{color}" stroke="#222"/>'
                       f'<text x="{x + 8}" y="{y + 38}" font-size="13" fill="#fff">{_esc(_short(h["device"], 22))}</text>'
                       f'<text x="{x + 8}" y="{y + 56}" font-size="11" fill="#fff">{_esc(h["decision"])}'
                       f'{(" · " + _esc(_short(h["vrf"], 12))) if h.get("vrf") not in (None, "default") else ""}</text>'
                       f'<text x="{x + 8}" y="{y + 70}" font-size="9" fill="#fff">{_esc(_short(" ".join(h.get("evidence") or []), 30))}</text></g>')
            if k:
                ax = x - gap
                label = _short(' '.join(z for z in ((p['hops'][k - 1].get('egress') or ''),) if z), 20)
                out.append(f'<line x1="{ax}" y1="{y + 47}" x2="{x - 4}" y2="{y + 47}" stroke="#333" stroke-width="2"/>'
                           f'<polygon points="{x - 4},{y + 42} {x + 2},{y + 47} {x - 4},{y + 52}" fill="#333"/>'
                           f'<text x="{ax + 2}" y="{y + 40}" font-size="9" fill="#333">{_esc(label)}</text>')
    ly = height - 34
    for k, (name, color) in enumerate(COLORS.items()):
        out.append(f'<rect x="{20 + k * 120}" y="{ly}" width="14" height="14" fill="{color}"/>'
                   f'<text x="{40 + k * 120}" y="{ly + 12}" font-size="12" fill="#333">{_esc(name)}</text>')
    if len(result.get('paths') or []) > MAX_PATHS:
        out.append(f'<text x="{20 + len(COLORS) * 120}" y="{ly + 12}" font-size="12" fill="#333">'
                   f'{len(result["paths"]) - MAX_PATHS} more path(s) in the structured result</text>')
    out.append('</svg>')
    return '\n'.join(out)


def _short(s, n):
    s = '' if s is None else str(s)
    return s if len(s) <= n else s[:n - 1] + '…'


def _table(title, headers, rows):
    if not rows:
        return ''
    head = ''.join(f'<th>{_esc(h)}</th>' for h in headers)
    body = ''.join('<tr>' + ''.join(f'<td>{_esc(c)}</td>' for c in r) + '</tr>' for r in rows)
    return f'<h2>{_esc(title)}</h2><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'


def _list(title, items):
    if not items:
        return ''
    return f'<h2>{_esc(title)}</h2><ul>' + ''.join(f'<li>{_esc(i)}</li>' for i in items) + '</ul>'


def html(result):
    v = result.get('verdict') or 'INDETERMINATE'
    ev = result.get('evidence') or []
    policy = [(p['id'], c.get('kind') or 'acl', c.get('device'), c.get('acl') or c.get('interface') or '', c.get('decision'),
               (c.get('entry') or {}).get('text') or (c.get('entry') or {}).get('name') or c.get('note') or '')
              for p in result.get('paths') or [] for c in p.get('policy') or []]
    parts = [
        '<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">',
        "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'; img-src data:\">",
        f'<title>{_esc("Communication analysis " + _flow(result.get("request") or {}))}</title>',
        '<style>body{font-family:sans-serif;margin:24px;color:#222}table{border-collapse:collapse;margin:8px 0 16px}'
        'td,th{border:1px solid #ccc;padding:4px 8px;font-size:13px;text-align:left;vertical-align:top}th{background:#eee}'
        f'.verdict{{display:inline-block;padding:6px 12px;border-radius:6px;color:#fff;background:{VERDICT_COLORS.get(v, "#757575")}}}'
        '.svg{overflow-x:auto;border:1px solid #ddd}pre{white-space:pre-wrap;font-size:12px}</style></head><body>',
        f'<h1>{_esc(_flow(result.get("request") or {}))}</h1>',
        f'<p><span class="verdict">{_esc(v)}</span> scope: {_esc(result.get("verdict_scope"))} · analysis {_esc(result.get("id"))}'
        f' · mode {_esc(result.get("mode"))}</p>',
        '<p>Advisory and read-only: nothing was changed. ALLOWED covers the routing, forwarding and policy evaluated here; '
        'it does not prove that a service listens or that the application works.</p>',
        f'<div class="svg">{svg(result)}</div>',
        _list('Root causes', [c.get('statement') for c in result.get('root_causes') or []]),
        _list('Contributing factors', [c.get('statement') for c in result.get('contributing') or []]),
        _list('Hypotheses', [f"{h.get('statement')} (needs: {h.get('needs')})" for h in result.get('hypotheses') or []]),
        _list('Recommendations (advisory)', [r.get('action') for r in result.get('remediation') or []]),
        _table('Policy decisions', ['path', 'kind', 'device', 'list / interface', 'decision', 'entry'], policy),
        _table('Transformations', ['device', 'rule', 'original', 'translated'],
               [(t.get('device'), t.get('rule') or t.get('kind'), t.get('original'), t.get('translated')) for t in result.get('transformations') or []]),
        _table('Load-balancer legs', ['leg', 'member / virtual', 'to', 'status', 'reason'],
               [(l['leg'], l.get('member') or l.get('virtual'), l.get('to'), l['status'], l.get('reason')) for l in result.get('legs') or []]),
        _list('Conflicts', [f"{c.get('kind')}: {c.get('explanation')}" for c in result.get('conflicts') or []]),
        _list('Limitations', result.get('limitations') or []),
        _table('Evidence', ['id', 'class', 'device', 'source', 'observation', 'summary', 'age (s)', 'stale'],
               [(e['id'], e['classification'], e.get('device'), e['source'], e['observation'], e['summary'],
                 round(((e.get('freshness') or {}).get('age_ms') or 0) / 1000), (e.get('freshness') or {}).get('stale')) for e in ev]),
        f'<h2>Explanation</h2><pre>{_esc(result.get("explanation"))}</pre>',
        '</body></html>']
    return '\n'.join(p for p in parts if p)


RENDERERS = {'mermaid': mermaid, 'svg': svg, 'html': html}


def render(result, fmt):
    if fmt not in RENDERERS:
        raise ValueError(f'unknown visual format {fmt!r}; one of {", ".join(RENDERERS)}')
    return RENDERERS[fmt](result)


__all__ = ['mermaid', 'svg', 'html', 'render', 'RENDERERS']
