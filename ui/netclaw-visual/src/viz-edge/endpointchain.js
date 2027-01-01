// Endpoint chain card (c-endpoints, spec 9003 T12): follow one IP or MAC from the ARP/ND entry to the MAC table, the VLAN, the port and its neighbour.
// It reads ONLY the signed-in, no-store route GET /edge/api/endpoints/trace (the same route the /edge card uses). Nothing is invented: a missing read, an
// ambiguous result, a failed read and "not in the tables" are each said in words. Every device string goes in through textContent. Nothing is stored in this
// page: the address you type is sent to this switch's own app and is not kept, logged or sent anywhere else.
import { $, el } from './vizkit.js';

const IPV4 = /^\d{1,3}(?:\.\d{1,3}){3}$/;
const IPV6 = /^[0-9a-f:]{2,45}$/i;
const MACRE = /^(?:[0-9a-f]{4}[.\-:]?[0-9a-f]{4}[.\-:]?[0-9a-f]{4}|(?:[0-9a-f]{2}[:\-]){5}[0-9a-f]{2})$/i;
const VRFRE = /^[A-Za-z0-9][A-Za-z0-9_.\-]{0,31}$/;
const KIND = { access_direct: 'ok', access_shared: 'warn', behind_trunk: 'info', behind_bundle: 'info', behind_neighbour: 'info', ambiguous: 'warn', no_l2_entry: 'warn', switch: 'info', unknown_port: 'warn', gateway: 'info', unresolved: 'warn' };
export const GLYPH = { ok: '\u2713', warn: '!', info: 'i', bad: '\u2715' };

/** Validate what the operator typed -> {query} or {error}. Pure. Only an IP or a MAC (plus an optional VRF name) is ever sent. */
export function parseInput(raw, vrf) {
  const q = String(raw || '').trim();
  const v = String(vrf || '').trim();
  if (!q) return { error: 'Enter an IP address or a MAC address.' };
  if (v && !VRFRE.test(v)) return { error: 'The VRF name is not valid.' };
  const params = new URLSearchParams();
  if (MACRE.test(q)) params.set('mac', q);
  else if ((IPV4.test(q) && q.split('.').every((n) => Number(n) <= 255)) || (q.includes(':') && IPV6.test(q))) { params.set('ip', q); if (v) params.set('vrf', v); }
  else return { error: 'That is not an IP address or a MAC address.' };
  return { query: params.toString() };
}

/** The chain as ordered, plain objects the renderer can draw. Pure. -> {state, message, chains:[{title, verdict, tone, text, steps:[{step,detail,source}], candidates}], limits, sampled_at} */
export function chainModel(t) {
  if (!t || typeof t !== 'object') return { state: 'error', message: 'No answer came back.', chains: [], limits: [] };
  if (t.available === false) return { state: 'unavailable', message: String(t.error || 'The switch tables could not be read.'), chains: [], limits: [] };
  const chains = Array.isArray(t.chains) ? t.chains : [];
  const out = chains.slice(0, 20).map((c) => {
    const a = c.attachment || {};
    const cands = Array.isArray(a.candidates) ? a.candidates.slice(0, 8).map((p) => ({ port: String(p.port ?? ''), kind: String(p.kind ?? 'unknown'), facts: Array.isArray(p.facts) ? p.facts.slice(0, 8).map(String) : [] })) : [];
    return {
      title: [c.ip ? String(c.ip) : null, c.mac ? String(c.mac) : null, c.vlan != null ? `VLAN ${c.vlan}` : null, c.vrf ? `VRF ${c.vrf}` : null].filter(Boolean).join(' \u00b7 ') || 'entry',
      verdict: String(a.verdict || c.kind || 'unknown'), tone: KIND[a.verdict || c.kind] || 'info', text: String(a.text || ''),
      steps: Array.isArray(c.steps) ? c.steps.slice(0, 12).map((s) => ({ step: String(s.step ?? ''), detail: String(s.detail ?? ''), source: String(s.source ?? '') })) : [], candidates: cands,
    };
  });
  const limits = Array.isArray(t.limits) ? t.limits.slice(0, 4).map(String) : [];
  if (!out.length) return { state: 'empty', message: `Nothing in the tables for ${t.scope || 'that'} right now. It may have aged out, or the switch has not learned it.`, chains: [], limits, sampled_at: t.sampled_at };
  const notes = [];
  if (t.ambiguous) notes.push('The same address appears more than once (for example in more than one VRF); every chain is shown.');
  if (t.truncated) notes.push('More entries matched than are shown.');
  return { state: 'ok', message: notes.join(' '), chains: out, limits, sampled_at: t.sampled_at, count: Number(t.count) || out.length };
}

function draw(box, m) {
  box.textContent = '';
  if (m.state !== 'ok') { const d = el('div', 'nodata'); d.appendChild(el('b', '', m.state === 'empty' ? 'Not found' : 'No data')); d.append(' \u00b7 ' + m.message); box.appendChild(d); }
  else if (m.message) box.appendChild(el('p', 'mut sm', m.message));
  for (const c of m.chains) {
    const card = el('div', 'hwsec');
    card.appendChild(el('h3', '', c.title));
    const flow = el('ol', 'chainflow'); flow.setAttribute('aria-label', 'Evidence chain');
    for (const s of c.steps) { const li = el('li'); li.append(el('b', '', s.step + ': '), el('span', '', s.detail)); if (s.source) li.appendChild(el('span', 'mut sm', '  (' + s.source + ')')); flow.appendChild(li); }
    card.appendChild(flow);
    const v = el('p', 'lv ' + c.tone, `${GLYPH[c.tone] || '?'} ${c.verdict.replace(/_/g, ' ')}: ${c.text}`); card.appendChild(v);
    for (const p of c.candidates) { const r = el('div', 'mut sm', `${p.port} \u2014 ${p.kind}${p.facts.length ? '; ' + p.facts.join('; ') : ''}`); card.appendChild(r); }
    box.appendChild(card);
  }
  if (m.sampled_at) box.appendChild(el('p', 'mut sm', 'Read from the switch tables at ' + new Date(m.sampled_at * 1000).toLocaleTimeString() + '.'));
  for (const l of m.limits) box.appendChild(el('p', 'mut sm', l));
}

let started = false;
export function initEndpointChain() {
  if (started || !$('c-endpoints')) return;
  started = true;
  const box = $('ec-out'), form = $('ec-form');
  box.textContent = 'Enter an address to follow it through the switch tables.';
  form.addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const p = parseInput($('ec-q').value, $('ec-vrf').value);
    if (p.error) { draw(box, { state: 'error', message: p.error, chains: [], limits: [] }); return; }
    box.textContent = 'Reading\u2026';
    try {
      const r = await fetch('/edge/api/endpoints/trace?' + p.query, { credentials: 'same-origin', cache: 'no-store', headers: { Accept: 'application/json' } });
      if (r.status === 401) { location.href = '/'; return; }
      if (!r.ok) { draw(box, { state: 'error', message: `The switch app answered HTTP ${r.status}.`, chains: [], limits: [] }); return; }
      draw(box, chainModel(await r.json()));
    } catch (e) { draw(box, { state: 'error', message: 'Could not reach the switch app.', chains: [], limits: [] }); }
  });
}
