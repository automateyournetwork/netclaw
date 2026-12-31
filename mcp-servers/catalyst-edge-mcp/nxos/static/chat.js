(() => {
  const el = document.createElement('a');
  el.href = '/edge';
  el.textContent = '← NexusClaw · ' + document.currentScript.dataset.source;
  el.className = 'nx-return';
  const sheet = document.createElement('link');
  sheet.rel = 'stylesheet';
  sheet.href = '/edge/nexus/chat.css';
  document.head.append(sheet);
  document.body.append(el);
  let draft;
  try {
    const key = 'nexus.draft.' + document.currentScript.dataset.scope;
    const saved = JSON.parse(sessionStorage.getItem(key));
    sessionStorage.removeItem(key);
    const age = Date.now() - saved?.at;
    if (!(age >= 0 && age <= 60000) || typeof saved?.text !== 'string') return;
    draft = saved.text;
  } catch {
    return;
  }
  let tries = 50;
  const timer = setInterval(() => {
    const box = document.querySelector('#standard-chat-message,textarea');
    if (!box && --tries) return;
    clearInterval(timer);
    if (box instanceof HTMLTextAreaElement && !box.value) {
      Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set.call(
        box,
        draft.slice(0, 300),
      );
      box.dispatchEvent(new Event('input', { bubbles: true }));
      box.focus();
    }
  }, 100);
})();
