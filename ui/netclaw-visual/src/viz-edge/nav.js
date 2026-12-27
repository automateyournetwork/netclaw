// Collapsible side navigation for the Edge live-telemetry page. Reads the existing DOM only: it never writes to the canvases, never
// touches the data wiring, and proxies the existing controls by clicking them, so main.js stays the single owner of page state.
import { PANELS, loadNavState, saveNavState, setHidden, currentCard, cardFromHash } from './navstate.js';

const $ = (id) => document.getElementById(id);
const NARROW = () => window.matchMedia('(max-width:900px)').matches;
const REDUCED = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches || ($('reduced') && $('reduced').checked);

let storage = null;
try { storage = window.localStorage; storage && storage.getItem('x'); } catch { storage = null; }
const st = loadNavState(storage);
const persist = () => saveNavState(storage, st);

// ---- show / hide the sidebar ------------------------------------------------------------------------------------------------------
function setToggleLabel() {
  const t = $('navtoggle'); if (!t) return;
  const open = NARROW() ? document.body.classList.contains('navopen') : !document.body.classList.contains('navoff');
  t.setAttribute('aria-expanded', String(open));
  t.setAttribute('aria-label', open ? 'Hide the side menu' : 'Show the side menu');
}
function navOpen(on) { document.body.classList.toggle('navopen', !!on); setToggleLabel(); }

function initToggle() {
  const t = $('navtoggle'); if (!t) return;
  if (st.off && !NARROW()) document.body.classList.add('navoff');
  setToggleLabel();
  t.addEventListener('click', () => {
    if (NARROW()) {
      navOpen(!document.body.classList.contains('navopen'));
      if (document.body.classList.contains('navopen')) { const a = document.querySelector('#sidenav a[aria-current]') || document.querySelector('#sidenav a'); if (a) a.focus(); }
    } else {
      const off = !document.body.classList.contains('navoff');
      document.body.classList.toggle('navoff', off); st.off = off; persist(); setToggleLabel();
      window.dispatchEvent(new Event('resize'));   // the canvases are wider/narrower now
    }
  });
  $('navback').addEventListener('click', () => { navOpen(false); t.focus(); });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && document.body.classList.contains('navopen')) { navOpen(false); t.focus(); }
  });
  window.matchMedia('(max-width:900px)').addEventListener('change', () => { document.body.classList.remove('navopen'); setToggleLabel(); });
}

// ---- jump links, scroll position ---------------------------------------------------------------------------------------------------
const links = () => [...document.querySelectorAll('#sidenav a[data-card]')];

function revealCard(id) {
  if (st.hidden.includes(id)) { st.hidden = setHidden(st.hidden, id, false); persist(); applyHidden(); }
}

function goTo(id, push) {
  const c = $(id); if (!c) return;
  revealCard(id);
  c.scrollIntoView({ behavior: REDUCED() ? 'auto' : 'smooth', block: 'start' });
  const h = c.querySelector('h2');
  if (h) { h.setAttribute('tabindex', '-1'); h.focus({ preventScroll: true }); }
  c.classList.remove('flash'); void c.offsetWidth; c.classList.add('flash'); setTimeout(() => c.classList.remove('flash'), 1600);
  if (push !== false && location.hash !== '#' + id) history.replaceState(null, '', '#' + id);
  markCurrent(id);
  lockUntil = performance.now() + (REDUCED() ? 300 : 1300);
  if (NARROW()) navOpen(false);
}

function markCurrent(id) {
  for (const a of links()) { if (a.dataset.card === id) a.setAttribute('aria-current', 'location'); else a.removeAttribute('aria-current'); }
}

function visibleCards() { return PANELS.map((p) => $(p[0])).filter((c) => c && c.offsetParent !== null); }

let spyPending = false, lockUntil = 0;
function spy() {
  if (spyPending) return; spyPending = true;
  requestAnimationFrame(() => {
    spyPending = false;
    if (performance.now() < lockUntil) return;   // a link was just chosen: keep it current while the page scrolls there
    const rects = visibleCards().map((c) => { const r = c.getBoundingClientRect(); return { id: c.id, top: r.top, bottom: r.bottom }; })
      .sort((a, b) => a.top - b.top);
    const atBottom = window.scrollY + window.innerHeight >= document.documentElement.scrollHeight - 2;
    const id = currentCard(rects, Math.max(80, window.innerHeight * 0.25), atBottom, window.innerHeight);
    if (id) markCurrent(id);
  });
}

function initLinks() {
  for (const a of links()) a.addEventListener('click', (e) => { e.preventDefault(); goTo(a.dataset.card); });
  window.addEventListener('scroll', spy, { passive: true });
  window.addEventListener('resize', spy);
  window.addEventListener('hashchange', () => { const id = cardFromHash(location.hash); if (id) goTo(id, false); });
  const first = cardFromHash(location.hash);
  if (first) setTimeout(() => goTo(first, false), 400); else spy();
}

// ---- panels shown ------------------------------------------------------------------------------------------------------------------
function applyHidden() {
  for (const [id] of PANELS) { const c = $(id); if (c) c.classList.toggle('navhid', st.hidden.includes(id)); }
  for (const cb of document.querySelectorAll('#navshow input[data-show]')) cb.checked = !st.hidden.includes(cb.dataset.show);
  for (const a of links()) { const li = a.closest('li'); if (li) li.classList.toggle('navoffcard', st.hidden.includes(a.dataset.card)); }
  window.dispatchEvent(new Event('resize'));   // a re-shown 3D stage needs its size back
  spy();
}

function initPanels() {
  const ul = $('navshow'); if (!ul) return;
  for (const [id, label] of PANELS) {
    const li = document.createElement('li'), lab = document.createElement('label'), cb = document.createElement('input');
    cb.type = 'checkbox'; cb.dataset.show = id;
    cb.addEventListener('change', () => { st.hidden = setHidden(st.hidden, id, !cb.checked); persist(); applyHidden(); });
    lab.append(cb, ' ' + label); li.append(lab); ul.append(li);
  }
  $('nav-showall').addEventListener('click', () => { st.hidden = []; persist(); applyHidden(); });
  applyHidden();
}

const pulls = [];
const syncAll = () => pulls.forEach((f) => f());

// ---- view controls: proxies for the page's own controls (main.js owns the state) -------------------------------------------------
function proxyRadios(navName, realName) {
  const mine = [...document.querySelectorAll(`input[name=${navName}]`)], real = [...document.querySelectorAll(`input[name=${realName}]`)];
  if (!mine.length || !real.length) return;
  const pull = () => { const on = real.find((r) => r.checked); for (const m of mine) m.checked = !!on && m.value === on.value; };
  for (const m of mine) m.addEventListener('change', () => { const r = real.find((x) => x.value === m.value); if (r && !r.checked) r.click(); });
  for (const r of real) r.addEventListener('change', pull);
  pulls.push(pull); pull();
}
function proxyCheck(navId, realId, invert) {
  const mine = $(navId), real = $(realId); if (!mine || !real) return;
  const pull = () => { mine.checked = invert ? real.getAttribute('aria-pressed') === 'true' : real.checked; };
  mine.addEventListener('change', () => { if (invert) real.click(); else if (real.checked !== mine.checked) real.click(); });
  real.addEventListener(invert ? 'click' : 'change', () => setTimeout(pull, 0));
  if (invert) new MutationObserver(pull).observe(real, { attributes: true, attributeFilter: ['aria-pressed'] });
  pulls.push(pull); pull();
}
function initControls() {
  if (!$('pause') || !$('units')) return;   // not the live page (defensive)
  proxyRadios('navwin', 'win'); proxyRadios('navov', 'ov');
  proxyCheck('nav-pause', 'pause', true); proxyCheck('nav-reduced', 'reduced'); proxyCheck('nav-onlyup', 'onlyup');
  $('navctl').hidden = false;
  setTimeout(syncAll, 1500);                                  // main.js sets some values (reduce motion) without an event
  $('sidenav').addEventListener('focusin', syncAll);
}

// ---- selected port: a read-only copy of the faceplate's detail panel ----------------------------------------------------------------
function initSelected() {
  const src = $('detail'), dst = $('navsel'); if (!src || !dst) return;
  let pending = false;
  const copy = () => {
    pending = false;
    const kids = [...src.childNodes].map((n) => n.cloneNode(true));
    for (const k of kids) if (k.querySelectorAll) { k.removeAttribute && k.removeAttribute('id'); k.querySelectorAll('[id]').forEach((e) => e.removeAttribute('id')); }
    dst.replaceChildren(...kids);
  };
  new MutationObserver(() => { if (!pending) { pending = true; requestAnimationFrame(copy); } })
    .observe(src, { childList: true, subtree: true, characterData: true, attributes: true });
  copy();
}

function init() { initToggle(); initLinks(); initPanels(); initControls(); initSelected(); }
if (typeof document !== 'undefined') {
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
}
