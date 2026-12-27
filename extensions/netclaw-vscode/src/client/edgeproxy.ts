/**
 * Loopback embed proxy for the Edge pages (UNPUBLISHED CANDIDATE; release gate stands). NO vscode import: unit-testable with a fake upstream.
 *
 * Why: /edge, /edge/viz and /chat send X-Frame-Options: DENY + CSP frame-ancestors 'none' and use SameSite=Strict cookies, so they cannot be framed.
 * The extension host runs this small server on 127.0.0.1 and shows `http://127.0.0.1:<port>/<token>/edge` in VS Code's Simple Browser.
 *
 *  - Bound to 127.0.0.1 only, random port. Every request must carry the Host header `127.0.0.1:<port>` / `localhost:<port>` (DNS-rebinding defence).
 *  - Every request path is prefixed by a 256-bit random token (compared in constant time). The Edge pages use root-absolute URLs (`/edge/api/..`),
 *    so a request WITHOUT the prefix is accepted only if its same-origin Referer carries the prefix; it is then answered with a 307 to the prefixed
 *    path (nothing is rewritten inside page bodies). Anything else gets an empty 404.
 *  - Forwards ONLY to the one connected Edge origin (fixed at start). The Edge session cookie is attached here, server-side; the webview never
 *    receives it (all Set-Cookie headers are dropped) and the browser's own Cookie header is never forwarded.
 *  - Response: X-Frame-Options removed, CSP `frame-ancestors` (and upgrade-insecure-requests) removed, Location rewritten (same Edge origin only;
 *    any other host is refused), CORS headers dropped, `Referrer-Policy: same-origin`. Streaming (SSE, chunked) is piped through unbuffered.
 *  - Request body <= maxRequestBytes (413), non-stream response <= maxResponseBytes (the connection is cut), header/idle timeouts, max connections.
 *  - WebSocket upgrades are refused (the Edge pages use none: fetch + EventSource only). Nothing (header, cookie, body, URL) is ever logged.
 */
import http from "node:http";
import https from "node:https";
import net from "node:net";
import { randomBytes, timingSafeEqual } from "node:crypto";

export type EdgeProxyOptions = {
  /** The connected Edge origin, `https://host[:port]`. `http:` is accepted only with `allowInsecureUpstream` (tests, loopback upstream). */
  origin: string;
  /** Returns `/edge-profile/open?ticket=...` (a one-use ticket from the signed-in owner session). Called when the page cookie is missing or rejected. */
  ticket: () => Promise<string>;
  allowInsecureUpstream?: boolean;
  maxRequestBytes?: number; maxResponseBytes?: number; getTimeoutMs?: number; postTimeoutMs?: number; maxConnections?: number; maxStreamMs?: number;
};
export type EdgeProxy = { port: number; token: string; url(path?: string): string; stop(): Promise<void>; stats: { requests: number; refused: number; renewals: number; lastRenewError?: string } };

const DENY_PATHS = [/^\/edge-profile(\/|$)/, /^\/api\/hud\/owner(\/|$)/];     // credential minting stays with the extension, never the page
const METHODS = new Set(["GET", "HEAD", "POST", "PUT", "DELETE"]);
const FORWARD = new Set(["accept", "accept-language", "accept-encoding", "content-type", "cache-control", "pragma", "if-none-match", "if-modified-since", "range",
  "user-agent", "last-event-id", "x-requested-with", "x-edge-action", "x-netclaw-csrf", "x-netclaw-installation", "sec-fetch-mode", "sec-fetch-dest"]);
const COOKIE_VALUE = /^[\x21\x23-\x2b\x2d-\x3a\x3c-\x5b\x5d-\x7e]{16,512}$/;      // RFC 6265 cookie-octets (the Edge session token is not strictly base64url)

export const isLoopbackHost = (host: string | undefined, port: number) => host === `127.0.0.1:${port}` || host === `localhost:${port}`;

function sameToken(a: string, b: string) {
  const x = Buffer.from(a), y = Buffer.from(b);
  return x.length === y.length && timingSafeEqual(x, y);
}
/** CSP with `frame-ancestors`, `upgrade-insecure-requests` and `block-all-mixed-content` removed (the page is served over plain loopback http). */
export function stripFrameAncestors(csp: string): string {
  return csp.split(";").map(d => d.trim()).filter(d => d && !/^(frame-ancestors|upgrade-insecure-requests|block-all-mixed-content)(\s|$)/i.test(d)).join("; ");
}

export async function startEdgeProxy(opts: EdgeProxyOptions): Promise<EdgeProxy> {
  const up = new URL(opts.origin);
  if (up.pathname !== "/" || up.search || up.hash || up.username || up.password) throw Error("The Edge origin must be a bare origin.");
  if (up.protocol !== "https:" && !(opts.allowInsecureUpstream && up.protocol === "http:")) throw Error("The Edge origin must be https.");
  const upstreamOrigin = up.origin, secure = up.protocol === "https:", transport = secure ? https : http;
  const maxReq = opts.maxRequestBytes ?? 8 * 1024 * 1024, maxRes = opts.maxResponseBytes ?? 64 * 1024 * 1024;
  const getTimeout = opts.getTimeoutMs ?? 60000, postTimeout = opts.postTimeoutMs ?? 900000, maxStreamMs = opts.maxStreamMs ?? 2 * 3600000;
  const token = randomBytes(32).toString("base64url");
  const agent = new transport.Agent({ keepAlive: true, maxSockets: 16 });
  const stats: EdgeProxy["stats"] = { requests: 0, refused: 0, renewals: 0 };
  let cookie = "", renewing: Promise<string> | undefined, stopped = false, port = 0;
  const sockets = new Set<net.Socket>();

  const refuse = (res: http.ServerResponse, status: number, text = "") => {
    stats.refused++;
    res.writeHead(status, { "Cache-Control": "no-store", "Content-Type": "text/plain; charset=utf-8", "X-Content-Type-Options": "nosniff", "Content-Length": Buffer.byteLength(text) });
    res.end(text);
  };

  /** Redeem a one-use ticket against the Edge (no cookies sent) and keep the page cookie in memory only. */
  function redeem(path: string): Promise<string> {
    return new Promise((resolve, reject) => {
      if (!path.startsWith("/edge-profile/open?ticket=")) return reject(Error("The Edge did not return a ticket."));
      const r = transport.request({ host: up.hostname, port: up.port || (secure ? 443 : 80), path, method: "GET", headers: { Host: up.host, Accept: "text/html" }, agent, timeout: 20000 }, res => {
        res.resume();
        for (const c of res.headers["set-cookie"] ?? []) {
          const m = /^nc_edge=([^;]*)/.exec(c);
          if (m && COOKIE_VALUE.test(m[1]!)) return resolve(m[1]!);
        }
        reject(Error("The Edge did not accept the sign-in ticket (status " + res.statusCode + ")."));
      });
      r.on("timeout", () => r.destroy(Error("The Edge did not answer.")));
      r.on("error", reject); r.end();
    });
  }
  const ensureCookie = (renew: boolean) => {
    if (cookie && !renew) return Promise.resolve(cookie);
    if (!renewing) { stats.renewals++; renewing = opts.ticket().then(redeem).then(c => (cookie = c), e => { stats.lastRenewError = (e instanceof Error ? e.message : "failed").slice(0, 160); throw e; }).finally(() => { renewing = undefined; }); }
    return renewing;
  };

  /** Map an upstream Location to the proxy, or undefined if it leaves the Edge origin. */
  function rewriteLocation(loc: string): string | undefined {
    try {
      const u = new URL(loc, upstreamOrigin + "/");
      if (u.origin !== upstreamOrigin) return undefined;
      return "/" + token + u.pathname + u.search + u.hash;
    } catch { return undefined; }
  }
  const stripToken = (path: string) => path === "/" + token ? "/" : path.startsWith("/" + token + "/") ? path.slice(token.length + 1) : undefined;

  function upstreamHeaders(req: http.IncomingMessage, body: Buffer | undefined, page: string, ck: string) {
    const h: Record<string, string> = {};
    for (const [k, v] of Object.entries(req.headers)) if (FORWARD.has(k) && typeof v === "string") h[k] = v.slice(0, 2048);
    h["host"] = up.host; h["cookie"] = "nc_edge=" + ck; h["sec-fetch-site"] = "same-origin";
    // The Edge checks Origin/Referer against its own host for writes: present the request as the Edge page's own (same-origin) request.
    if (req.method !== "GET" && req.method !== "HEAD" || req.headers.origin) h["origin"] = upstreamOrigin;
    if (req.headers.referer) {
      try { const r = new URL(String(req.headers.referer)); h["referer"] = upstreamOrigin + (stripToken(r.pathname) ?? page) + r.search; } catch { h["referer"] = upstreamOrigin + page; }
    }
    if (body) h["content-length"] = String(body.length);
    return h;
  }

  function forward(req: http.IncomingMessage, res: http.ServerResponse, path: string, body: Buffer | undefined, attempt: number) {
    ensureCookie(attempt > 0).then(ck => {
      const isGet = req.method === "GET" || req.method === "HEAD";
      const out = transport.request({ host: up.hostname, port: up.port || (secure ? 443 : 80), method: req.method, path, agent, headers: upstreamHeaders(req, body, path, ck),
        timeout: isGet ? getTimeout : postTimeout }, upstream => {
        const status = upstream.statusCode ?? 502, ct = String(upstream.headers["content-type"] ?? "");
        const stream = ct.startsWith("text/event-stream");
        const loc = typeof upstream.headers.location === "string" ? upstream.headers.location : undefined;
        // An expired page session: the Edge answers 401 or bounces to its sign-in page ("/"). Get a fresh ticket once and replay.
        if (attempt === 0 && (status === 401 || loc !== undefined && status >= 300 && status < 400 && (loc === "/" || loc.startsWith("/?")) && path !== "/" && !path.startsWith("/?"))) {
          upstream.resume(); return forward(req, res, path, body, 1);
        }
        const headers: http.OutgoingHttpHeaders = {};
        for (const [k, v] of Object.entries(upstream.headers)) {
          if (v === undefined) continue;
          if (["set-cookie", "x-frame-options", "strict-transport-security", "location", "referrer-policy", "connection", "keep-alive", "transfer-encoding"].includes(k) || k.startsWith("access-control-")) continue;
          if (k === "content-security-policy" || k === "content-security-policy-report-only") {
            const csp = stripFrameAncestors([v].flat().join(", ")); if (csp) headers[k] = csp; continue;
          }
          headers[k] = v;
        }
        if (loc !== undefined) {
          const next = rewriteLocation(loc);
          if (next === undefined) { upstream.resume(); return refuse(res, 502, "The Edge tried to redirect to another address; the embed refused."); }
          headers["location"] = next;
        }
        headers["referrer-policy"] = "same-origin";
        if (stream) { headers["cache-control"] = "no-store"; headers["x-accel-buffering"] = "no"; }
        res.writeHead(status, headers);
        if (req.method === "HEAD") { res.end(); upstream.resume(); return; }
        let total = 0; const limit = stream ? Infinity : maxRes;
        const timer = stream ? setTimeout(() => { upstream.destroy(); res.destroy(); }, maxStreamMs) : undefined;
        upstream.on("data", (c: Buffer) => { total += c.length; if (total > limit) { upstream.destroy(); res.destroy(); } });
        upstream.on("error", () => res.destroy());
        upstream.on("close", () => { if (timer) clearTimeout(timer); });
        upstream.pipe(res);
        res.on("close", () => { upstream.destroy(); if (timer) clearTimeout(timer); });
      });
      out.on("timeout", () => out.destroy(Error("timeout")));
      out.on("error", () => { if (!res.headersSent) refuse(res, 504, "The Edge did not answer."); else res.destroy(); });
      res.on("close", () => out.destroy());
      out.end(body);
    }, () => { if (!res.headersSent) refuse(res, 401, "The Edge session could not be opened. Sign in again from VS Code (NetClaw: Sign in to cloud Border)."); });
  }

  const server = http.createServer((req, res) => {
    stats.requests++;
    if (stopped || !isLoopbackHost(req.headers.host, port)) return refuse(res, 421);
    if (!METHODS.has(req.method ?? "")) return refuse(res, 405);
    const raw = req.url ?? "";
    if (!raw.startsWith("/") || raw.startsWith("//") || /[\\\u0000-\u001f\u007f]/.test(raw) || raw.length > 4096) return refuse(res, 400);
    const q = raw.indexOf("?"), pathOnly = q < 0 ? raw : raw.slice(0, q);
    const first = pathOnly.split("/")[1] ?? "";
    let page: string | undefined;
    if (first.length === token.length && sameToken(first, token)) page = stripToken(pathOnly) + (q < 0 ? "" : raw.slice(q));
    else {
      // root-absolute URL from a page we served: valid only with our own same-origin Referer; bounce to the prefixed path.
      const site = req.headers["sec-fetch-site"];
      let ok = false;
      try {
        const ref = new URL(String(req.headers.referer ?? ""));
        ok = ref.protocol === "http:" && ref.host === req.headers.host && (site === undefined || site === "same-origin") && ref.pathname.startsWith("/" + token) &&
          (ref.pathname.length === token.length + 1 || ref.pathname[token.length + 1] === "/") && sameToken(ref.pathname.split("/")[1] ?? "", token);
      } catch { ok = false; }
      if (!ok) return refuse(res, 404);
      res.writeHead(307, { Location: "/" + token + raw, "Cache-Control": "no-store", "Referrer-Policy": "same-origin", "Content-Length": 0 }); return void res.end();
    }
    const upPath = page!, upOnly = upPath.split("?")[0]!;
    if (DENY_PATHS.some(re => re.test(upOnly)) || upOnly.split("/").includes("..") || upOnly.includes("%2e%2e") || upOnly.toLowerCase().includes("%2f..")) return refuse(res, 403);
    const declared = Number(req.headers["content-length"] ?? 0);
    if (declared > maxReq) { res.setHeader("Connection", "close"); return refuse(res, 413); }
    if (req.method === "GET" || req.method === "HEAD") { req.resume(); return forward(req, res, upPath, undefined, 0); }
    const chunks: Buffer[] = []; let size = 0, over = false;
    req.on("data", (c: Buffer) => { size += c.length; if (size > maxReq) { over = true; chunks.length = 0; } else if (!over) chunks.push(c); });
    req.on("end", () => over ? refuse(res, 413) : forward(req, res, upPath, Buffer.concat(chunks), 0));
    req.on("error", () => res.destroy());
  });
  server.maxConnections = opts.maxConnections ?? 64;
  server.headersTimeout = 30000; server.requestTimeout = 0; server.keepAliveTimeout = 5000;
  server.on("upgrade", (_req, socket) => { stats.refused++; socket.end("HTTP/1.1 501 Not Implemented\r\nConnection: close\r\nContent-Length: 0\r\n\r\n"); });
  server.on("connection", s => { sockets.add(s); s.on("close", () => sockets.delete(s)); });
  server.on("clientError", (_e, s) => { if (s.writable) s.end("HTTP/1.1 400 Bad Request\r\nConnection: close\r\nContent-Length: 0\r\n\r\n"); });
  await new Promise<void>((resolve, reject) => { server.once("error", reject); server.listen({ host: "127.0.0.1", port: 0, exclusive: true }, () => resolve()); });
  port = (server.address() as net.AddressInfo).port;
  return {
    port, token, stats,
    url: (path = "/edge") => `http://127.0.0.1:${port}/${token}${path.startsWith("/") ? path : "/" + path}`,
    stop: () => new Promise<void>(resolve => {
      stopped = true; cookie = ""; agent.destroy();
      for (const s of sockets) s.destroy();
      server.close(() => resolve());
    }),
  };
}
