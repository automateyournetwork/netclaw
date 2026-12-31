const code = new URLSearchParams(location.search).get('e');
const form = document.querySelector('form');
const isViz = new URLSearchParams(location.search).get('view') === 'viz';
// Preserve a local tab through the form and the 303 chain. No user-supplied URL.
const tab = /^#[a-z0-9-]{1,40}$/.test(location.hash) ? location.hash : '';
form.action = (isViz ? '/auth/login?view=viz' : '/auth/login') + tab;
const submit = form.querySelector('button');
form.addEventListener('submit', (event) => {
  if (submit.disabled) {
    event.preventDefault();
    return;
  }
  document.getElementById('error').hidden = true;
  submit.disabled = true;
  submit.textContent = 'Verifying with switch AAA…';
  form.setAttribute('aria-busy', 'true');
});
window.addEventListener('pageshow', () => {
  submit.disabled = false;
  submit.textContent = 'Open dashboard ↗';
  form.removeAttribute('aria-busy');
});
if (code) {
  const el = document.getElementById('error');
  el.hidden = false;
  el.textContent =
    code === '2'
      ? 'Too many attempts. Please wait before retrying.'
      : 'Sign-in failed. Check your credentials.';
}
