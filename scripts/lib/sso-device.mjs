import { createHash, randomBytes } from 'node:crypto';
import { setTimeout as wait } from 'node:timers/promises';

function ssoProviders(value) {
  if (!Array.isArray(value?.providers) || value.providers.length > 64) throw Error('Invalid Border provider list.');
  const ids = new Set();
  for (const p of value.providers) {
    if (!p || typeof p.id !== 'string' || !/^[A-Za-z0-9_.-]{1,64}$/.test(p.id) || ids.has(p.id)
        || typeof p.label !== 'string' || !p.label.trim() || p.label.length > 128 || /[\u0000-\u001f\u007f]/.test(p.label)) throw Error('Invalid Border provider list.');
    ids.add(p.id);
  }
  return value.providers.map(({ id, label }) => ({ id, label }));
}

const startTime = value => typeof value === 'string' && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$/.test(value) &&
  Number.isFinite(Date.parse(value)) && new Date(value).toISOString().replace(/\.000Z$/, 'Z') === value;

/** The line a client shows beside the code: the start time to compare with the approval page. */
function startedAtNotice(startedAt) {
  return startedAt ? 'This sign-in started at ' + startedAt + ' (UTC).' +
    ' Approve it only if the Border page shows the same start time.' : '';
}

async function deviceLogin({ origin, provider, client, request, present, signal, renew = false, pause = wait, now = Date.now }) {
  signal.throwIfAborted();
  const verifier = randomBytes(32).toString('base64url');
  const challenge = createHash('sha256').update(verifier).digest('base64url');
  const grant = await request('/api/hud/sso/device', { provider, client, challenge, ...(renew ? {renew:true} : {}) }, signal);
  signal.throwIfAborted();
  const url = new URL(grant.verificationUri);
  if (url.origin !== origin || url.protocol !== 'https:' || url.username || url.password || url.hash || url.search ||
      typeof grant.deviceCode !== 'string' || !/^[A-Za-z0-9_-]{32,256}$/.test(grant.deviceCode) ||
      typeof grant.userCode !== 'string' || !/^[A-Z0-9-]{6,16}$/.test(grant.userCode) ||
      !Number.isSafeInteger(grant.interval) || grant.interval < 1 || grant.interval > 60 ||
      !Number.isSafeInteger(grant.expiresIn) || grant.expiresIn < 1 || grant.expiresIn > 1800 ||
      grant.startedAt !== undefined && !startTime(grant.startedAt)) throw Error('Invalid Border device authorization.');
  const deadline = now() + grant.expiresIn * 1000;
  let interval = grant.interval * 1000;
  // Spec 209 FR-028 (CLI-05): show the Border's UTC start time so the person can compare it
  // with the approval page before approving. Older Borders do not send it.
  await present({ verificationUri: url.href, userCode: grant.userCode, ...(grant.startedAt !== undefined ? { startedAt: grant.startedAt } : {}) });
  while (now() < deadline) {
    signal.throwIfAborted();
    await pause(Math.min(interval, deadline - now()), undefined, { signal });
    if (now() >= deadline) break;
    signal.throwIfAborted();
    try {
      const session = await request('/api/hud/sso/token', { deviceCode: grant.deviceCode, verifier }, signal);
      signal.throwIfAborted();
      return session;
    } catch (error) {
      if (error.code === 'slow_down') interval += 5000;
      else if (error.code !== 'authorization_pending') throw error;
    }
  }
  throw Error('The sign-in code expired. Start a new sign-in.');
}

export { ssoProviders, deviceLogin, startedAtNotice };
