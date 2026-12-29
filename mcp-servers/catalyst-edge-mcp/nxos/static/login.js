const code = new URLSearchParams(location.search).get('e');
if (code) {
  const el = document.getElementById('error');
  el.hidden = false;
  el.textContent =
    code === '2'
      ? 'Too many attempts. Please wait before retrying.'
      : 'Sign-in failed. Check your credentials.';
}
