import React, { useEffect, useState } from 'react';
import { displayedCard, safeEdgeUrl } from '../hud-server/catclaws-model.js';
import { workspaceFetch } from '../shared/runtime-client.js';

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

export function CatClawCard({ card, focused, onRefresh }) {
  const href = safeEdgeUrl(card.edge_url);
  const light = card.stale ? 'STALE' : WORD[card.status];
  const tally = s => card.checks.filter(c => c.status === s).length;
  return <article id={`cc-${card.slug}`} className={`cc-card cc-${card.stale ? 'stale' : card.status}${focused ? ' cc-focus' : ''}`} aria-label={`${card.name}: ${light}`}>
    <header>
      <div><h2>{card.name}</h2><small>{card.device.hostname}{card.device.release ? ` · ${card.nexus ? 'NX-OS' : 'IOS XE'} ${card.device.release}` : ''}</small></div>
      <span className="cc-light" role="status"><i aria-hidden="true"/>{light}</span>
    </header>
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
  </article>;
}

export default function CatClaws({ source, focus, onRefresh }) {
  const [now, setNow] = useState(Date.now);
  const payload = source?.payload, cards = Array.isArray(payload?.cards)
    ? payload.cards.map(c => displayedCard(c, payload.generatedAt, source.state === 'available', now)) : [];
  useEffect(() => {
    const update = () => setNow(Date.now());
    const timer = setInterval(update, 5000);
    document.addEventListener('visibilitychange', update);
    return () => { clearInterval(timer); document.removeEventListener('visibilitychange', update); };
  }, []);
  useEffect(() => { if (focus) document.getElementById(`cc-${focus}`)?.scrollIntoView({ block: 'center' }); }, [focus, cards.length]);
  const count = s => cards.filter(c => !c.stale && c.status === s).length;
  const stale = cards.filter(c => c.stale).length;
  return <div className="cc-page">
    <p className="cc-summary" role="status">{!source ? 'Reading federated claws…' : source.state !== 'available' ? 'The Border could not read federated health.' :
      cards.length ? `${cards.length} federated claw${cards.length === 1 ? '' : 's'} · ${count('red')} red · ${count('yellow')} yellow · ${count('green')} green · ${stale} stale` : 'No federated claw is advertising a health card yet.'}</p>
    <div className="cc-grid">{cards.map(c => <CatClawCard key={c.slug} card={c} focused={c.slug === focus}
      onRefresh={source.state === 'available' ? onRefresh : null}/>)}</div>
  </div>;
}
