/* Per-operator dashboard preferences. Never store a card body or an observation. */
(() => {
  'use strict';
  const button = document.getElementById('arrange');
  const toolbar = document.getElementById('layout-controls');
  const status = document.getElementById('layout-status');
  const suppressed = new Set(['changes', 'findings', 'issues', 'alerts', 'incidents', 'change', 'controls']);
  const valid = (id) => typeof id === 'string' && /^card-[a-z0-9_-]{1,52}$/i.test(id);
  const defaults = () => ({ order: [], wide: [], half: [], hidden: [], folded: [] });
  let storageKey,
    prefs = defaults(),
    editing = false,
    drag = null,
    grid,
    cards,
    page,
    volatile = false;
  const read = () => {
    const saved = defaults();
    try {
      const value = JSON.parse(localStorage.getItem(storageKey));
      for (const k of Object.keys(saved))
        if (Array.isArray(value?.[k])) saved[k] = [...new Set(value[k].filter(valid))].slice(0, 64);
    } catch {
      /* No state is a valid starting point. */
    }
    return saved;
  };
  const makeButton = (text, action, title) => {
    const b = document.createElement('button');
    b.type = 'button';
    b.textContent = text;
    b.dataset.arrange = action;
    b.title = title;
    b.setAttribute('aria-label', title);
    return b;
  };
  function canHide(card) {
    return (
      !suppressed.has(card.id.slice(5)) &&
      !card.querySelector('.alert, .critical, [data-change], [data-propose]') &&
      page !== 'changes'
    );
  }
  function toggle(list, id, include) {
    const items = prefs[list].filter((x) => x !== id);
    if (include ?? !prefs[list].includes(id)) items.push(id);
    prefs[list] = items;
  }
  function store() {
    try {
      localStorage.setItem(storageKey, JSON.stringify(prefs));
    } catch {
      volatile = true;
    }
  }
  function apply(refocus, action) {
    if (!grid) return;
    const ordered = [...cards.values()].sort((a, b) => {
      const rank = (id) => (prefs.order.includes(id) ? prefs.order.indexOf(id) : Infinity);
      return rank(a.id) - rank(b.id);
    });
    let hidden = 0;
    for (const [index, card] of ordered.entries()) {
      const id = card.id;
      const name = card.querySelector('h2')?.textContent || id;
      const head = card.querySelector('.cardhead');
      const allowed = canHide(card);
      const off = allowed && prefs.hidden.includes(id);
      if (off) hidden++;
      card.hidden = off && !editing;
      card.classList.toggle('nx-hidden', off && editing);
      card.classList.toggle('nx-full', prefs.wide.includes(id));
      card.classList.toggle('nx-half', prefs.half.includes(id));
      card.classList.toggle('nx-folded', allowed && prefs.folded.includes(id) && !editing);
      card.querySelector('.layout-row')?.remove();
      head.querySelector('[data-arrange="fold"]')?.remove();
      if (editing) {
        const tools = document.createElement('div');
        tools.className = 'layout-row';
        const grip = makeButton('⠿ Move', 'grip', 'Drag ' + name + ' or use arrow keys');
        grip.draggable = true;
        const previous = makeButton('↑', 'up', 'Move ' + name + ' earlier');
        const next = makeButton('↓', 'down', 'Move ' + name + ' later');
        previous.disabled = index === 0;
        next.disabled = index + 1 === ordered.length;
        tools.append(grip, previous, next);
        const wide =
          card.classList.contains('nx-full') ||
          (!card.classList.contains('nx-half') && card.classList.contains('wide'));
        const label = wide ? 'Half width' : 'Full width';
        tools.append(makeButton(label, 'size', label + ' for ' + name));
        if (allowed) {
          tools.append(makeButton(off ? 'Show' : 'Hide', 'hide', (off ? 'Show ' : 'Hide ') + name));
        } else {
          const tag = document.createElement('span');
          tag.textContent = 'Always visible';
          tools.append(tag);
        }
        head.before(tools);
      } else if (allowed && !off) {
        const folded = card.classList.contains('nx-folded');
        const fold = makeButton(folded ? '＋' : '−', 'fold', (folded ? 'Expand ' : 'Collapse ') + name);
        fold.setAttribute('aria-expanded', String(!folded));
        head.append(fold);
      }
      grid.append(card);
    }
    toolbar.hidden = !editing;
    button.hidden = cards.size === 0 || page === 'changes';
    button.textContent = editing ? 'Done' : hidden ? 'Layout · ' + hidden + ' hidden' : 'Layout';
    button.setAttribute('aria-pressed', String(editing));
    grid.classList.toggle('nx-edit', editing);
    status.textContent =
      (volatile ? 'Storage unavailable. Changes last until this page closes. ' : '') +
      (hidden ? hidden + ' hidden · ' : '') +
      'Drag a card or use the arrows. Done locks the layout.';
    if (refocus) {
      const target = cards.get(refocus)?.querySelector('[data-arrange="' + action + '"]');
      if (target?.disabled)
        cards.get(refocus)?.querySelector('[data-arrange="grip"]')?.focus({ preventScroll: true });
      else target?.focus({ preventScroll: true });
    }
  }
  function move(id, to, action) {
    const order = Array.from(grid.querySelectorAll(':scope > .card'), (el) => el.id).filter((k) =>
      cards.has(k),
    );
    if (!order.includes(id) || to < 0 || to >= order.length) return;
    order.splice(order.indexOf(id), 1);
    order.splice(to, 0, id);
    prefs.order = order;
    store();
    apply(id, action);
  }
  button.addEventListener('click', () => {
    editing = !editing;
    drag = null;
    apply();
  });
  toolbar.addEventListener('click', (e) => {
    if (!editing) return;
    if (e.target.id === 'layout-reset') {
      prefs = defaults();
      store();
      apply();
    }
    if (e.target.id === 'layout-show') {
      prefs.hidden = [];
      prefs.folded = [];
      store();
      apply();
    }
  });
  const content = document.getElementById('content');
  content.addEventListener('click', (e) => {
    const control = e.target.closest('[data-arrange]');
    const card = control?.closest('.card');
    if (!card || !cards.has(card.id)) return;
    const id = card.id;
    const action = control.dataset.arrange;
    if (action === 'fold' && canHide(card)) toggle('folded', id);
    else if (!editing) return;
    else if (action === 'up' || action === 'down') {
      return move(
        id,
        [...grid.children].filter((el) => cards.has(el.id)).indexOf(card) + (action === 'up' ? -1 : 1),
        action,
      );
    } else if (action === 'hide' && canHide(card)) toggle('hidden', id);
    else if (action === 'size') {
      const wide =
        card.classList.contains('nx-full') ||
        (!card.classList.contains('nx-half') && card.classList.contains('wide'));
      toggle('wide', id, !wide);
      toggle('half', id, wide);
    } else return;
    store();
    apply(id, action);
  });
  content.addEventListener('keydown', (e) => {
    if (
      !editing ||
      e.target.dataset.arrange !== 'grip' ||
      !['ArrowUp', 'ArrowLeft', 'ArrowRight', 'ArrowDown'].includes(e.key)
    )
      return;
    e.preventDefault();
    const card = e.target.closest('.card');
    move(
      card.id,
      [...grid.children].filter((el) => cards.has(el.id)).indexOf(card) +
        (['ArrowUp', 'ArrowLeft'].includes(e.key) ? -1 : 1),
      'grip',
    );
  });
  content.addEventListener('dragstart', (e) => {
    if (!editing || e.target.dataset.arrange !== 'grip') return;
    drag = e.target.closest('.card').id;
    e.dataTransfer.setData('text/plain', drag);
    e.dataTransfer.effectAllowed = 'move';
  });
  content.addEventListener('dragover', (e) => {
    if (editing && drag && e.target.closest('.card')) e.preventDefault();
  });
  content.addEventListener('dragend', () => {
    drag = null;
  });
  content.addEventListener('drop', (e) => {
    const target = e.target.closest('.card');
    if (!editing || !target || !drag) return;
    e.preventDefault();
    const id = drag;
    drag = null;
    move(id, [...grid.children].filter((el) => cards.has(el.id)).indexOf(target), 'grip');
  });
  window.nexusLayout = {
    attach(scope, view) {
      const next = 'nexus.layout.v1.' + scope + '.' + view;
      if (storageKey !== next) {
        storageKey = next;
        prefs = read();
        editing = false;
        drag = null;
      }
      page = view;
      grid = content.querySelector('.grid');
      cards = new Map(
        [...grid.querySelectorAll(':scope > .card')]
          .filter((card) => valid(card.id) && card.querySelector('.cardhead'))
          .map((card) => [card.id, card]),
      );
      apply();
    },
    busy: () => !!drag,
  };
})();
