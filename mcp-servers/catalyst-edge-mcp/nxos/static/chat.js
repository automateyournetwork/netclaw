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
  const draft = sessionStorage.getItem('nx-draft');
  if (!draft) return;
  sessionStorage.removeItem('nx-draft');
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
