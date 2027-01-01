// Side-navigation state for the /edge/viz page. Pure functions (no DOM) so they are unit-tested in node.
// State lives only in this browser (localStorage, versioned key). Works without localStorage (memory only).
export const KEY = 'netclaw.edge.viz.nav.v1';
export const PANELS = [   // card id -> label, in the order they are listed under "Panels shown"
  ['c-hero', 'Visual overview'], ['c-river', 'NetFlow flow river'], ['c-nfv', 'NetFlow talkers and history'], ['c-qosv', 'QoS visuals'], ['c-topo', 'Topology map'], ['c-stp', 'Spanning-tree tree'], ['c-endpoints', 'Endpoint chain'], ['c-trend', 'Trends'], ['c-clock', 'Clocks'], ['c-health', 'Health rings'],
  ['c-face', 'Faceplate'], ['c-ports', 'Ports'], ['c-rib', 'CPU, memory, temperature'], ['c-flow', 'Busiest ports'],
  ['c-ev', 'Event rate'], ['c-nf', 'NetFlow'], ['c-qos', 'QoS'], ['c-mem', 'Box memory'], ['c-fed', 'Federation'], ['c-proto', 'Protocol neighbours'],
  ['c-hw', 'Hardware'], ['c-tok', 'Tokenomics'], ['c-mon', 'Traps and monitors'], ['c-src', 'Where this data comes from'],
];
export const CARD_IDS = PANELS.map((p) => p[0]);

export function defaults() { return { v: 1, off: false, hidden: [] }; }

export function loadNavState(storage) {
  const st = defaults();
  let raw = null;
  try { raw = storage && storage.getItem(KEY); } catch { raw = null; }
  if (!raw) return st;
  try {
    const o = JSON.parse(raw);
    if (!o || o.v !== 1) return st;
    st.off = o.off === true;
    if (Array.isArray(o.hidden)) st.hidden = [...new Set(o.hidden.filter((i) => CARD_IDS.includes(i)))];
  } catch { /* corrupt value: defaults */ }
  return st;
}

export function saveNavState(storage, st) {
  if (!storage) return false;
  try { storage.setItem(KEY, JSON.stringify({ v: 1, off: !!st.off, hidden: st.hidden })); return true; } catch { return false; }
}

// Hide or show one panel; returns a new list (never mutates), ignoring ids that are not panels.
export function setHidden(hidden, id, hide) {
  if (!CARD_IDS.includes(id)) return hidden.slice();
  const rest = hidden.filter((x) => x !== id);
  return hide ? [...rest, id] : rest;
}

// The card whose link should be marked current: the first visible card (in page order) that is at or above the reading line,
// else the first visible one. `rects` = [{id, top, bottom}] in page order for the cards that are displayed; `line` = px from viewport top.
export function currentCard(rects, line, atBottom = false, viewH = 0) {
  if (!rects.length) return null;
  if (atBottom && viewH) {   // the page cannot scroll further, so the last cards never reach the reading line: take the last one in view
    const inView = rects.filter((r) => r.top < viewH - 40 && r.bottom > 0);
    if (inView.length) return inView[inView.length - 1].id;
  }
  let cur = rects[0].id;
  for (const r of rects) { if (r.top <= line) cur = r.id; if (r.bottom > line && r.top <= line) return r.id; }
  return cur;
}

// '#c-face' -> 'c-face' when it names a panel; anything else -> null (never trust the hash).
export function cardFromHash(hash) {
  let h = String(hash || '').replace(/^#/, '');
  try { h = decodeURIComponent(h); } catch { return null; }
  return CARD_IDS.includes(h) ? h : null;
}
