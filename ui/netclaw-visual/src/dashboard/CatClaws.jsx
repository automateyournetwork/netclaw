import React, { useEffect, useMemo, useState } from 'react';
import { displayedCard, safeEdgeUrl } from '../hud-server/catclaws-model.js';
import { workspaceFetch } from '../shared/runtime-client.js';
import { KINDS, KIND_LABEL, STATES, PAGE_SIZES, defaultQuery, filterClaws, paginate, countClaws, toggle } from './claws-view.js';

// Health cards contain peer-supplied strings. React escapes them and we revalidate the link.
// The only destinations are the advertised HTTPS Edge dashboard and named Nexus dashboard.
const WORD = { green: 'GREEN', yellow: 'YELLOW', red: 'RED' };
const CHECK_WORD = { ok: 'OK', warn: 'Warn', critical: 'Critical', unknown: 'Unknown' };
const ago = s => s == null ? 'unknown' : s < 90 ? `${s}s ago` : s < 5400 ? `${Math.round(s / 60)} min ago` : s < 172800 ? `${Math.round(s / 3600)} h ago` : `${Math.round(s / 86400)} d ago`;
const gauge = (label, v, unit) => <div className="cc-gauge" key={label}><span>{label}</span><strong>{v == null ? '—' : `${v}${unit}`}</strong></div>;

function ReadLatest({ identity, onRefresh }) {
  const [state, setState] = useState('ready');
  const read = async () => {
    setState('reading');
    try {
      const res = await workspaceFetch('/api/catclaws/refresh', { method: 'POST', cache: 'no-store',
        headers: { 'X-NetClaw-Report': identity }, signal: AbortSignal.timeout(25000) });
      if (!res.ok || (await res.json()).current !== true) throw Error('unverified');
      setState('ready');
      onRefresh();
    } catch { setState('unavailable'); }
  };
  return <div className="cc-read">
    <button type="button" onClick={read} disabled={state === 'reading'}>
      {state === 'reading' ? 'Reading report…' : 'Read latest report'}
    </button>
    {state === 'unavailable' && <small role="status">No newer report verified. Try again in 30 seconds.</small>}
  </div>;
}

export function CatClawCard({ card, focused, onRefresh, collapsed = false, onToggle }) {
  const href = safeEdgeUrl(card.edge_url);
  const light = card.stale ? 'STALE' : WORD[card.status];
  const tally = s => card.checks.filter(c => c.status === s).length;
  return <article id={`cc-${card.slug}`} className={`cc-card cc-${card.stale ? 'stale' : card.status}${focused ? ' cc-focus' : ''}`} aria-label={`${card.name}: ${light}`}>
    <header>
      {onToggle && <button type="button" className="cc-fold" aria-expanded={!collapsed} aria-label={`${collapsed ? 'Expand' : 'Minimize'} ${card.name}`} onClick={onToggle}>{collapsed ? '▸' : '▾'}</button>}
      <div><h2>{card.name}</h2><small>{card.device.hostname}{card.device.release ? ` · ${card.nexus ? 'NX-OS' : 'IOS XE'} ${card.device.release}` : ''}</small></div>
      <span className="cc-light" role="status"><i aria-hidden="true"/>{light}</span>
    </header>
    {!collapsed && <>
    <div className="cc-actions">
      <span className="cc-updated">{card.stale ? <><b>Last report {ago(card.age_s)}</b><br/>{card.stale_reason}</> : <>Updated {ago(card.age_s)}</>}</span>
      {href ? <a className="cc-open" href={href} target="_blank" rel="noopener noreferrer">Open {card.nexus ? card.name : 'this claw'} ↗<small>{card.nexus ? 'private network' : 'needs VPN'}</small></a>
        : <span className="cc-open cc-open-off" title="This claw did not advertise a link">No link advertised</span>}
    </div>
    {card.stale && !card.nexus && card.channel_state === 'up' && onRefresh &&
      <ReadLatest key={card.identity} identity={card.identity} onRefresh={onRefresh}/>}
    <p className="cc-reason">{card.stale && <strong>Previous report · </strong>}{card.reason || 'No reason was reported.'}</p>
    {(!card.nexus || Object.values(card.gauges).some(Number.isFinite)) && <div className="cc-gauges" aria-label="Switch resources">
      {gauge('CPU', card.gauges.cpu_pct, '%')}{gauge('Memory', card.gauges.mem_pct, '%')}
      {card.nexus && card.gauges.temp_c == null ? gauge('Temp', 'No reading', '') : gauge('Temp', card.gauges.temp_c, ' °C')}
    </div>}
    {card.nexus && <div className="cc-gauges" aria-label="NexusClaw condition counts">
      {gauge('Incidents', card.nexus.open, '')}{gauge('Uncertain', card.nexus.uncertain, '')}
      {gauge('Observation', card.stale ? 'stale' : card.nexus.current ? 'current' : 'incomplete', '')}
    </div>}
    {card.nexus && !card.assessed && <p className="cc-note"><small>Limited coverage. The incident count excludes specialist findings.</small></p>}
    {card.checks.length > 0 && <details open={!card.stale && card.status !== 'green'}><summary>{card.checks.length} {card.stale ? 'previous ' : ''}checks
      <small className="cc-tally">{tally('critical')} critical · {tally('warn')} warnings · {tally('unknown')} unknown · {tally('ok')} OK</small></summary>
      <ul className="cc-checks">{card.checks.map((c, i) => <li key={`${c.id}-${i}`} className={`cc-check cc-check-${c.status}`}>
        <span className="cc-check-state">{CHECK_WORD[c.status]}</span><span><strong>{c.headline}</strong>{c.evidence && <em> — {c.evidence}</em>}{c.ran_ago_s != null && <small> · {ago(c.ran_ago_s)}</small>}</span></li>)}</ul></details>}
    </>}
  </article>;
}

export default function CatClaws({ source, focus, onRefresh }) {
  const [now, setNow] = useState(Date.now);
  const [q, setQ] = useState(defaultQuery);
  const [folded, setFolded] = useState(() => new Set());
  const payload = source?.payload;
  const cards = useMemo(() => Array.isArray(payload?.cards)
    ? payload.cards.map(c => displayedCard(c, payload.generatedAt, source.state === 'available', now)) : [], [payload, source?.state, now]);
  useEffect(() => {
    const update = () => setNow(Date.now());
    const timer = setInterval(update, 5000);
    document.addEventListener('visibilitychange', update);
    return () => { clearInterval(timer); document.removeEventListener('visibilitychange', update); };
  }, []);
  const filtered = useMemo(() => filterClaws(cards, q), [cards, q]);
  const counts = useMemo(() => countClaws(cards), [cards]);
  // A deep link (#catclaws/<name>) jumps to the page that holds the card.
  useEffect(() => {
    if (!focus) return;
    const at = filtered.findIndex(c => c.slug === focus);
    if (at >= 0) setQ(p => ({ ...p, page: Math.floor(at / p.size) + 1 }));
  }, [focus, filtered.length]);
  const view = paginate(filtered, q.page, q.size);
  useEffect(() => { if (focus) document.getElementById(`cc-${focus}`)?.scrollIntoView({ block: 'center' }); }, [focus, view.page, cards.length]);
  const set = patch => setQ(p => ({ ...p, page: 1, ...patch }));
  const fold = slug => setFolded(p => { const n = new Set(p); n.has(slug) ? n.delete(slug) : n.add(slug); return n; });
  const stale = counts.states.stale + counts.states.offline;
  return <div className="cc-page">
    <p className="cc-summary" role="status">{!source ? 'Reading federated claws…' : source.state !== 'available' ? 'The Border could not read federated health.' :
      cards.length ? `${counts.total} federated claw${counts.total === 1 ? '' : 's'} · ${counts.red} red · ${counts.yellow} yellow · ${counts.green} green · ${stale} stale or offline` : 'No federated claw is advertising a health card yet.'}</p>
    {cards.length > 0 && <div className="cc-toolbar" role="group" aria-label="Filter federated claws">
      <input type="search" aria-label="Search federated claws" placeholder="Search name or identity…" value={q.text} onChange={e => set({ text: e.target.value.slice(0, 80) })}/>
      <span className="cc-chips" aria-label="Kind">{KINDS.filter(k => counts.kinds[k]).map(k =>
        <button type="button" key={k} aria-pressed={q.kinds.includes(k)} onClick={() => set({ kinds: toggle(q.kinds, k) })}>{KIND_LABEL[k]} <small>{counts.kinds[k]}</small></button>)}</span>
      <span className="cc-chips" aria-label="Status">{STATES.map(s =>
        <button type="button" key={s} aria-pressed={q.states.includes(s)} onClick={() => set({ states: toggle(q.states, s) })}>{s[0].toUpperCase() + s.slice(1)} <small>{counts.states[s]}</small></button>)}</span>
      <span className="cc-chips">
        <button type="button" onClick={() => setFolded(new Set(view.items.map(c => c.slug)))}>Collapse all</button>
        <button type="button" onClick={() => setFolded(new Set())}>Expand all</button>
        {(q.kinds.length > 0 || q.states.length > 0 || q.text) && <button type="button" onClick={() => setQ(p => ({ ...defaultQuery(), size: p.size }))}>Clear filters</button>}
      </span>
    </div>}
    {cards.length > 0 && filtered.length === 0 && <p className="cc-summary" role="status">No claw matches these filters.</p>}
    <div className="cc-grid">{view.items.map(c => <CatClawCard key={c.slug} card={c} focused={c.slug === focus}
      collapsed={folded.has(c.slug)} onToggle={() => fold(c.slug)} onRefresh={source.state === 'available' ? onRefresh : null}/>)}</div>
    {view.total > 0 && <nav className="cc-pager" aria-label="Pagination">
      <button type="button" disabled={view.page <= 1} onClick={() => setQ(p => ({ ...p, page: view.page - 1 }))}>‹ Prev</button>
      <span role="status">{view.from}–{view.to} of {view.total} · page {view.page} / {view.pages}</span>
      <button type="button" disabled={view.page >= view.pages} onClick={() => setQ(p => ({ ...p, page: view.page + 1 }))}>Next ›</button>
      <label>Per page <select value={q.size} onChange={e => set({ size: Number(e.target.value) })}>{PAGE_SIZES.map(n => <option key={n} value={n}>{n}</option>)}</select></label>
    </nav>}
  </div>;
}
