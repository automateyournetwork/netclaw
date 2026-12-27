// CatClaws (spec 9000): pure model for the CatClaws page. A card per federated CatClaw peer whose inventory carries `catclaw`.
// Everything here is peer-supplied data: it is re-shaped field by field, bounded, and the only link a card can carry is a
// validated https edge_url that the peer advertised itself. No server or browser API is used, so the page and the server share it.
export const STALE_AFTER_MS = 5 * 60 * 1000;
const STATUSES = new Set(['green', 'yellow', 'red']);
const CHECK = new Set(['ok', 'warn', 'critical', 'unknown']);
const text = (v, n = 160) => String(v ?? '').replace(/[\u0000-\u001f\u007f]/g, ' ').replace(/\s+/g, ' ').trim().slice(0, n);
const num = v => (typeof v === 'number' && Number.isFinite(v) ? v : null);

export function slugify(name) {
  return String(name ?? '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 60);
}

// The only URL shape the Edge advertises: https://<host>[:port]/edge — no credentials, query or fragment. Anything else is null.
export function safeEdgeUrl(value) {
  if (typeof value !== 'string' || value.length > 300) return null;
  let u;
  try { u = new URL(value); } catch { return null; }
  if (u.protocol !== 'https:' || u.username || u.password || u.search || u.hash || u.pathname !== '/edge') return null;
  if (!/^[a-z0-9.-]{1,253}$/i.test(u.hostname) || /^\[/.test(u.host)) return null;
  return u.href === value || u.href === value + '/' ? `https://${u.host}/edge` : null;
}

export function projectCard(peer, now = Date.now()) {
  const raw = peer?.inventory?.inventory?.catclaw;
  if (!raw || typeof raw !== 'object' || !STATUSES.has(raw.status)) return null;
  const channel = typeof peer.channel_state === 'string' ? peer.channel_state : null;
  const at = num(raw.updated_at);
  const updatedMs = at == null ? null : at * 1000;
  const ageS = updatedMs == null ? null : Math.max(0, Math.round((now - updatedMs) / 1000));
  const channelDown = channel !== null && channel !== 'up';
  const old = ageS == null || ageS * 1000 > STALE_AFTER_MS;
  const name = text(raw.name, 60) || text(peer.identity, 60) || 'catclaw';
  const g = raw.gauges && typeof raw.gauges === 'object' ? raw.gauges : {};
  return {
    name, identity: text(peer.identity, 80), status: raw.status, reason: text(raw.reason, 320),
    checks: (Array.isArray(raw.checks) ? raw.checks : []).slice(0, 40).filter(c => c && CHECK.has(c.status)).map(c => ({
      id: text(c.id, 60), status: c.status, headline: text(c.headline, 120), evidence: text(c.evidence), ran_ago_s: num(c.ran_ago_s) })),
    gauges: { cpu_pct: num(g.cpu_pct), mem_pct: num(g.mem_pct), temp_c: num(g.temp_c) },
    updated_at: at, age_s: ageS, stale: channelDown || old,
    stale_reason: channelDown ? `channel ${text(channel, 20)}` : old ? 'last update over 5 minutes ago' : null,
    channel_state: channel, edge_url: safeEdgeUrl(raw.edge_url),
    device: { hostname: text(raw.device?.hostname, 60), release: text(raw.device?.release, 40) },
  };
}

// Cards sorted worst first (red, yellow, green; stale last within a colour), each with a unique URL-safe slug.
export function projectCatclaws(peers, now = Date.now()) {
  const order = { red: 0, yellow: 1, green: 2 };
  const used = new Map();
  return (Array.isArray(peers) ? peers : []).map(p => projectCard(p, now)).filter(Boolean)
    .sort((a, b) => order[a.status] - order[b.status] || Number(a.stale) - Number(b.stale) || a.name.localeCompare(b.name))
    .map(c => {
      const base = slugify(c.name) || 'catclaw', n = (used.get(base) || 0) + 1;
      used.set(base, n);
      return { ...c, slug: n === 1 ? base : `${base}-${n}` };
    });
}
