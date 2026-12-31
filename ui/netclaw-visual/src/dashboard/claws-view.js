// Federated Claws page: pure filter / sort / paginate logic over already-projected cards (see hud-server/catclaws-model.js).
// Filtering and paging run on a derived list so the page renders only one page of cards, however many claws federate.
export const KINDS = ['catalyst', 'nexus', 'arista', 'core', 'itential', 'other'];
export const KIND_LABEL = { catalyst: 'Catalyst', nexus: 'Nexus', arista: 'Arista', core: 'Core', itential: 'Itential', other: 'Other' };
export const STATES = ['online', 'stale', 'offline'];
export const PAGE_SIZES = [12, 24, 48, 96];

// Kind comes from fields the card already carries (the Nexus projection, then the advertised name/identity). Nothing is guessed from addresses.
export function clawKind(card) {
  if (card?.nexus) return 'nexus';
  const t = `${card?.name ?? ''} ${card?.identity ?? ''}`.toLowerCase();
  if (/arista|eos/.test(t)) return 'arista';
  if (/itential|gateway/.test(t)) return 'itential';
  if (/\bcore\b|border/.test(t)) return 'core';
  if (/cat|catalyst|c9\d|edge|ios/.test(t) || /ios xe/i.test(card?.device?.release ?? '')) return 'catalyst';
  return 'other';
}

// online = fresh report; stale = report older than the window or expired; offline = the federation channel is not up.
export function clawState(card) {
  if (card?.channel_state && card.channel_state !== 'up') return 'offline';
  return card?.stale ? 'stale' : 'online';
}

export const defaultQuery = () => ({ kinds: [], states: [], text: '', page: 1, size: 24 });

const norm = s => String(s ?? '').toLowerCase();
export function filterClaws(cards, q = defaultQuery()) {
  const kinds = new Set(q.kinds || []), states = new Set(q.states || []), needle = norm(q.text).trim();
  return (Array.isArray(cards) ? cards : []).filter(c => {
    if (kinds.size && !kinds.has(clawKind(c))) return false;
    if (states.size && !states.has(clawState(c))) return false;
    return !needle || norm(`${c.name} ${c.identity} ${c.device?.hostname} ${c.reason}`).includes(needle);
  });
}

export function paginate(items, page = 1, size = 24) {
  const n = PAGE_SIZES.includes(size) ? size : 24, total = items.length;
  const pages = Math.max(1, Math.ceil(total / n)), p = Math.min(Math.max(1, Math.floor(page) || 1), pages);
  return { page: p, pages, size: n, total, from: total ? (p - 1) * n + 1 : 0, to: Math.min(total, p * n), items: items.slice((p - 1) * n, p * n) };
}

// Counts over the whole fleet (not just the page), for the summary and the filter buttons.
export function countClaws(cards) {
  const out = { total: 0, kinds: {}, states: { online: 0, stale: 0, offline: 0 }, red: 0, yellow: 0, green: 0 };
  for (const c of Array.isArray(cards) ? cards : []) {
    out.total++;
    const k = clawKind(c), s = clawState(c);
    out.kinds[k] = (out.kinds[k] || 0) + 1;
    out.states[s]++;
    if (!c.stale && (c.status === 'red' || c.status === 'yellow' || c.status === 'green')) out[c.status]++;
  }
  return out;
}

export const toggle = (list, value) => list.includes(value) ? list.filter(v => v !== value) : [...list, value];
