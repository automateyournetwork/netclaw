import React, { useEffect } from 'react';
import { safeEdgeUrl } from '../hud-server/catclaws-model.js';

// Health cards contain peer-supplied strings. React escapes them and we revalidate the link.
// The only destinations are the advertised HTTPS Edge dashboard and named Nexus dashboard.
const WORD = { green: 'GREEN', yellow: 'YELLOW', red: 'RED' };
const CHECK_WORD = { ok: 'OK', warn: 'Warn', critical: 'Critical', unknown: 'Unknown' };
const ago = s => s == null ? 'unknown' : s < 90 ? `${s}s ago` : s < 5400 ? `${Math.round(s / 60)} min ago` : s < 172800 ? `${Math.round(s / 3600)} h ago` : `${Math.round(s / 86400)} d ago`;
const gauge = (label, v, unit) => <div className="cc-gauge" key={label}><span>{label}</span><strong>{v == null ? '—' : `${v}${unit}`}</strong></div>;

export function CatClawCard({ card, focused }) {
  const href = safeEdgeUrl(card.edge_url);
  return <article id={`cc-${card.slug}`} className={`cc-card cc-${card.status}${card.stale ? ' cc-stale' : ''}${focused ? ' cc-focus' : ''}`} aria-label={`${card.name}: ${WORD[card.status]}`}>
    <header>
      <div><h2>{card.name}</h2><small>{card.device.hostname}{card.device.release ? ` · ${card.nexus ? 'NX-OS' : 'IOS XE'} ${card.device.release}` : ''}</small></div>
      <span className={`cc-light cc-light-${card.status}`} role="status"><i aria-hidden="true"/>{WORD[card.status]}</span>
    </header>
    <p className="cc-reason">{card.reason || 'No reason was reported.'}</p>
    {(!card.nexus || Object.values(card.gauges).some(Number.isFinite)) && <div className="cc-gauges" aria-label="Switch resources">
      {gauge('CPU', card.gauges.cpu_pct, '%')}{gauge('Memory', card.gauges.mem_pct, '%')}
      {card.nexus && card.gauges.temp_c == null ? gauge('Temp', 'No reading', '') : gauge('Temp', card.gauges.temp_c, ' °C')}
    </div>}
    {card.nexus && <div className="cc-gauges" aria-label="NexusClaw condition counts">
      {gauge('Open', card.nexus.open, '')}{gauge('Uncertain', card.nexus.uncertain, '')}
      {gauge('Observation', card.stale ? 'stale' : card.nexus.current ? 'current' : 'incomplete', '')}
    </div>}
    {card.nexus && card.checks.length === 0 && <p className="cc-note"><small>This switch shared condition counts only.</small></p>}
    {card.checks.length > 0 && <details open={card.status !== 'green'}><summary>{card.checks.length} checks</summary>
      <ul className="cc-checks">{card.checks.map(c => <li key={c.id} className={`cc-check cc-check-${c.status}`}>
        <span className="cc-check-state">{CHECK_WORD[c.status]}</span><span><strong>{c.headline}</strong>{c.evidence && <em> — {c.evidence}</em>}{c.ran_ago_s != null && <small> · {ago(c.ran_ago_s)}</small>}</span></li>)}</ul></details>}
    <footer>
      <span className="cc-updated">{card.stale ? <><b>Stale</b> ({card.stale_reason}) · </> : null}Updated {ago(card.age_s)}</span>
      {href ? <a className="cc-open" href={href} target="_blank" rel="noopener noreferrer">Open {card.nexus ? card.name : 'this claw'} ↗<small>{card.nexus ? 'private network' : 'needs VPN'}</small></a>
        : <span className="cc-open cc-open-off" title="This claw did not advertise a link">{card.nexus ? 'No link advertised by this NexusClaw' : 'No link advertised'}</span>}
    </footer>
  </article>;
}

export default function CatClaws({ source, focus }) {
  const payload = source?.payload, cards = Array.isArray(payload?.cards) ? payload.cards : [];
  useEffect(() => { if (focus) document.getElementById(`cc-${focus}`)?.scrollIntoView({ block: 'center' }); }, [focus, cards.length]);
  const count = s => cards.filter(c => !c.stale && c.status === s).length;
  const stale = cards.filter(c => c.stale).length;
  return <div className="cc-page">
    <p className="cc-summary" role="status">{!source ? 'Reading federated claws…' : source.state !== 'available' ? 'The Border could not read federated health.' :
      cards.length ? `${cards.length} federated claw${cards.length === 1 ? '' : 's'} · ${count('red')} red · ${count('yellow')} yellow · ${count('green')} green · ${stale} stale` : 'No federated claw is advertising a health card yet.'}</p>
    <div className="cc-grid">{cards.map(c => <CatClawCard key={c.slug} card={c} focused={c.slug === focus}/>)}</div>
  </div>;
}
