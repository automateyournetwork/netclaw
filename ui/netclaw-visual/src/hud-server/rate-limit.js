import net from 'node:net';
import { ProtectedError } from './protected-client.js';

// Spec 209 FR-027 (HUD-05, BDR-16): sign-in throttles are per caller, not per process.
// One anonymous caller who floods the password or SSO routes is refused on its own buckets
// (per username+address, then per address). A global ceiling bounds total work. A separate
// break-glass allowance keeps a direct request on the Border host working while the shared
// buckets are exhausted.
export const CLIENT_ADDRESS_HEADER = 'X-NetClaw-Client-Address';
export const LIMITS = Object.freeze({ perIdentity: 5, perAddress: 20, global: 600, breakGlass: 5, windowMs: 60_000 });
const LOOPBACK = new Set(['127.0.0.1', '::1', '::ffff:127.0.0.1']);

export function normalizeAddress(value) {
  if (typeof value !== 'string' || value.length > 64) return null;
  const mapped = /^::ffff:(\d{1,3}(?:\.\d{1,3}){3})$/i.exec(value);
  const candidate = mapped ? mapped[1] : value;
  const kind = net.isIP(candidate);
  return kind ? (kind === 6 ? candidate.toLowerCase() : candidate) : null;
}

function headerCount(req, name) {
  const lower = name.toLowerCase();
  let count = 0;
  for (let i = 0; i < req.rawHeaders.length; i += 2) if (req.rawHeaders[i].toLowerCase() === lower) count++;
  return count;
}

/**
 * The caller's address. `X-NetClaw-Client-Address` is believed only when the installation
 * configured `trustedClientAddressHeader` and the peer is the loopback front that sets it;
 * otherwise the socket address is used. With the header trusted, a loopback request that
 * carries no header came from the Border host itself: that is the break-glass path.
 */
export function clientAddress(req, { trustedHeader = false } = {}) {
  const peer = req.socket?.remoteAddress;
  const socketAddress = normalizeAddress(peer) || 'unknown';
  if (!trustedHeader || !LOOPBACK.has(peer)) return { address: socketAddress, local: false };
  const count = headerCount(req, CLIENT_ADDRESS_HEADER);
  if (count === 0) return { address: socketAddress, local: true };
  const forwarded = count === 1 ? normalizeAddress(req.get?.(CLIENT_ADDRESS_HEADER) ?? req.headers[CLIENT_ADDRESS_HEADER.toLowerCase()]) : null;
  if (!forwarded) throw new ProtectedError('client_address_invalid', 400);
  return { address: forwarded, local: false };
}

export function createRateLimiter({ perIdentity = LIMITS.perIdentity, perAddress = LIMITS.perAddress, global = LIMITS.global,
  breakGlass = LIMITS.breakGlass, windowMs = LIMITS.windowMs, maxKeys = 65536, code = 'rate_limited', now = Date.now } = {}) {
  const buckets = new Map();
  const count = (key, at) => { const b = buckets.get(key); return b && at - b.start < windowMs ? b.count : 0; };
  const bump = (key, at) => {
    const b = buckets.get(key);
    if (b && at - b.start < windowMs) b.count++;
    else buckets.set(key, { start: at, count: 1 });
  };
  const retryAfter = (keys, at) => Math.max(1, Math.ceil(Math.max(...keys.map(k => (buckets.get(k)?.start ?? at) + windowMs - at)) / 1000));
  function prune(at) {
    for (const [key, b] of buckets) if (at - b.start >= windowMs) buckets.delete(key);
  }
  return {
    /**
     * Count one attempt or throw 429 without counting it. A refused attempt never consumes
     * the address or global buckets, so an offender cannot spend other callers' allowance.
     */
    take({ address, identity, local = false }) {
      const at = now();
      if (buckets.size >= maxKeys) prune(at);
      const checks = [];
      if (identity !== undefined) checks.push(['i\u0000' + identity + '\u0000' + address, perIdentity]);
      if (local) checks.push(['b', breakGlass]);
      else checks.push(['a\u0000' + address, perAddress], ['g', global]);
      const over = checks.filter(([key, limit]) => count(key, at) >= limit).map(([key]) => key);
      if (!over.length && buckets.size + checks.filter(([key]) => !buckets.has(key)).length > maxKeys) over.push('g');
      if (over.length) throw Object.assign(new ProtectedError(code, 429), { retryAfter: retryAfter(over, at) });
      for (const [key] of checks) bump(key, at);
    },
    size: () => buckets.size,
  };
}

/** Sets Retry-After for a 429 from `take`. */
export function retryAfterHeader(res, error) {
  if (error?.status === 429 && Number.isSafeInteger(error.retryAfter)) res.set('Retry-After', String(error.retryAfter));
}
