// The 2.1 identity spec (early slice): who is signed in, on every HUD page. In Itential mode an
// unauthenticated visit goes to the Platform's NetClaw HUD automation, which signs the
// person in and hands back a one-time link. In local mode this shows nothing.
async function show() {
  let response;
  try { response = await fetch('/api/hud/whoami', { credentials: 'same-origin', cache: 'no-store' }); } catch { return; }
  const body = await response.json().catch(() => ({}));
  if (response.status === 401 && body.signIn === 'itential') {
    if (body.signInUrl) { window.location.replace(body.signInUrl); return; }
    return banner('Signed out. Open NetClaw HUD on your Itential Platform to sign in.');
  }
  const who = body.identity;
  if (!who) return;
  const groups = (who.groups || []).join(', ');
  const el = banner(`Signed in as ${who.username} · Itential${groups ? ' · ' + groups : ''}`);
  const out = document.createElement('button');
  out.type = 'button'; out.textContent = 'Sign out';
  out.style.cssText = 'margin-left:8px;font:inherit;background:transparent;color:inherit;border:1px solid currentColor;border-radius:4px;padding:0 6px;cursor:pointer';
  out.onclick = async () => {
    const r = await fetch('/api/hud/signout', { method: 'POST', credentials: 'same-origin' }).then(x => x.json()).catch(() => ({}));
    if (r.signInUrl) window.location.replace(r.signInUrl); else window.location.reload();
  };
  const code = document.createElement('button');
  code.type = 'button'; code.textContent = 'Connect VS Code';
  code.title = 'Open VS Code signed in as you (one-time code, 2 minutes)';
  code.style.cssText = out.style.cssText;
  code.onclick = async () => {
    const r = await fetch('/api/hud/itential/vscode', { method: 'POST', credentials: 'same-origin' }).then(x => x.json()).catch(() => ({}));
    if (typeof r.uri === 'string' && r.uri.startsWith('vscode://netclaw.netclaw/itential?')) window.location.href = r.uri;
    else code.textContent = 'VS Code sign-in unavailable';
  };
  el.append(code, out);
}

function banner(text) {
  const el = document.createElement('div');
  el.setAttribute('role', 'status');
  el.setAttribute('aria-label', 'Signed-in identity');
  el.style.cssText = 'position:fixed;top:8px;right:8px;z-index:2147483647;font:12px/1.6 system-ui,sans-serif;background:rgba(10,20,30,.85);color:#cfe8ff;border:1px solid #2d5b7a;border-radius:6px;padding:2px 8px';
  el.append(document.createTextNode(text));
  (document.body || document.documentElement).append(el);
  return el;
}

if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', show); else show();
