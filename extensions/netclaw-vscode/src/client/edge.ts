/**
 * NetClaw Edge Border profile (UNPUBLISHED CANDIDATE; the release gate stands, owner approval is required).
 *
 * An Edge Border (a Catalyst 9300 running NetClaw) passes cloud-Border discovery and advertises `capabilities.edgeProfile`
 * (server: mcp-servers/catalyst-edge-mcp/vscode_profile.py). This module has NO vscode import so every adapter is unit-testable:
 * runtime detection, the route allow-list, and the data adapters behind each native view.
 * Nothing here changes how an ordinary Border is discovered or used: `edgeProfile()` is undefined for every runtime that does not carry
 * a valid edgeProfile block, and every Edge code path starts with it.
 */
type Json = Record<string, any>;
const object = (v: any): v is Json => v !== null && typeof v === "object" && !Array.isArray(v);

export const EDGE_FEATURES = ["connect", "sign-in", "status", "findings", "timeline", "why", "ask", "cards", "members", "neighbours", "chat", "refconfig", "handoff"] as const;
export type EdgeProfile = { schema: 1; features: string[]; edgePath: string; explainAsk: boolean; writes: false };
export const NOT_ON_EDGE = "This feature is not available on an Edge Border. Use the CatClaw views, or open /edge in your browser.";

/** The validated edgeProfile block of a runtime, or undefined (every ordinary Border). Strict: unknown shapes are NOT an Edge. */
export function edgeProfile(runtime: unknown): EdgeProfile | undefined {
  const r = runtime as Json, p = r?.capabilities?.edgeProfile;
  if (!object(r) || r.kind !== "openclaw" || r.role !== "border" || !object(p) || p.schema !== 1 || !Array.isArray(p.features) ||
    p.features.length > 32 || p.features.some((f: unknown) => typeof f !== "string" || !/^[a-z-]{1,24}$/.test(f)) || p.writes !== false ||
    typeof p.edgePath !== "string" || !/^\/[a-z/]{1,20}$/.test(p.edgePath)) return undefined;
  return { schema: 1, features: [...p.features], edgePath: p.edgePath, explainAsk: p.explainAsk === true, writes: false };
}
export const edgeHas = (runtime: unknown, feature: string) => !!edgeProfile(runtime)?.features.includes(feature);

const edgeRoutes: [string, RegExp][] = [
  ["GET", /^\/api\/hud\/edge\/(status|findings|cards|timeline|members|neighbours|refconfig|refconfig\/running)$/],
  ["GET", /^\/api\/hud\/edge\/cards\/[A-Za-z0-9:_.-]{1,60}$/],
  ["GET", /^\/api\/hud\/edge\/(timeline|explain)\?[A-Za-z0-9:_.=&%-]{1,200}$/],
  ["POST", /^\/api\/hud\/edge\/(handoff|explain\/ask)$/],
  ["GET", /^\/api\/(gateway\/status|chat\/gateway|chat\/conversations|chat\/models)$/],
  ["POST", /^\/api\/chat(\/gateway\/wake|\/conversations)?$/],
];
/** The only routes the Edge client may call: the profile's own and the Edge chat. Nothing generic. */
export const edgeRouteAllowed = (method: string, route: string) => edgeRoutes.some(([m, re]) => m === method && re.test(route));

/** Pages the embed may open (the first path segment set the Edge serves); anything else is refused before the proxy is touched. */
export const EDGE_PAGES = { dashboard: "/edge", viz: "/edge/viz", chat: "/chat", timeline: "/edge#timeline", mobile: "/edge/mobile" } as const;
export const edgeBrowserUrl = (origin: string, path: string) => origin.replace(/\/$/, "") + path;

// ---- findings -> tree + Problems -------------------------------------------------------------------------------------------------
export type Finding = { severity: "critical" | "warning" | "info" | "ok"; text: string; evidence: string; card: string; card_title: string };
const sev = (v: unknown): Finding["severity"] => (["critical", "warning", "info", "ok"] as const).includes(v as any) ? v as Finding["severity"] : "info";
export function findingRows(data: Json): Finding[] {
  const rows = Array.isArray(data?.findings) ? data.findings : [];
  return rows.slice(0, 500).filter(object).map(f => ({ severity: sev(f.severity), text: String(f.text ?? "").slice(0, 240), evidence: String(f.evidence ?? "").slice(0, 240),
    card: /^[A-Za-z0-9:_.-]{1,60}$/.test(String(f.card)) ? String(f.card) : "unknown", card_title: String(f.card_title ?? f.card ?? "").slice(0, 80) }));
}
export const SEVERITY_ORDER = ["critical", "warning", "info", "ok"] as const;
export function groupFindings(rows: Finding[]): { severity: Finding["severity"]; cards: { card: string; title: string; findings: Finding[] }[] }[] {
  return SEVERITY_ORDER.map(severity => {
    const byCard = new Map<string, { card: string; title: string; findings: Finding[] }>();
    for (const f of rows.filter(r => r.severity === severity)) {
      const g = byCard.get(f.card) ?? { card: f.card, title: f.card_title || f.card, findings: [] };
      g.findings.push(f); byCard.set(f.card, g);
    }
    return { severity, cards: [...byCard.values()] };
  }).filter(g => g.cards.length);
}
/** LSP-ish severity numbers (vscode.DiagnosticSeverity: Error 0, Warning 1, Information 2, Hint 3). `ok` produces no diagnostic. */
export function diagnosticSeverity(s: Finding["severity"]): 0 | 1 | 2 | undefined { return s === "critical" ? 0 : s === "warning" ? 1 : s === "info" ? 2 : undefined; }
export function diagnosticsByCard(rows: Finding[]): Map<string, { severity: 0 | 1 | 2; message: string }[]> {
  const out = new Map<string, { severity: 0 | 1 | 2; message: string }[]>();
  for (const f of rows) {
    const s = diagnosticSeverity(f.severity); if (s === undefined) continue;
    out.set(f.card, [...(out.get(f.card) ?? []), { severity: s, message: f.text + (f.evidence ? " (" + f.evidence + ")" : "") }]);
  }
  return out;
}

// ---- status bar ------------------------------------------------------------------------------------------------------------------
export type Chip = { colour: "green" | "yellow" | "red" | "unknown"; reason: string };
export function statusChip(data: Json): Chip {
  const c = data?.catclaw, st = String(c?.status ?? "").toLowerCase();
  const colour = ["green", "ok", "healthy"].includes(st) ? "green" : ["yellow", "warn", "warning", "degraded"].includes(st) ? "yellow" : ["red", "critical", "bad", "down"].includes(st) ? "red" : "unknown";
  return { colour, reason: String(c?.reason ?? "").replace(/[\u0000-\u001f\u007f-\u009f]/g, " ").slice(0, 240) || (colour === "unknown" ? "CatClaw has not reported a colour yet." : "") };
}
export const chipIcon = (c: Chip) => c.colour === "green" ? "$(pass-filled)" : c.colour === "yellow" ? "$(warning)" : c.colour === "red" ? "$(error)" : "$(question)";

// ---- timeline / cards / members / neighbours ------------------------------------------------------------------------------------------
export type TimelineEpisode = { id: string; title: string; severity: string; detail: string[]; card?: string; episode: boolean };
const when = (t: unknown) => typeof t === "number" && Number.isFinite(t) ? new Date(t * 1000).toISOString().replace("T", " ").slice(0, 19) + "Z" : undefined;
const itemLine = (i: Json) => [when(i.t), i.title ?? i.text, i.detail ?? i.evidence].filter(v => v !== undefined && v !== "").map(v => String(v).slice(0, 240)).join(" · ");
/** timeline.timeline()'s `entries`: an episode (summary + items) or a single item. */
export function timelineRows(data: Json): TimelineEpisode[] {
  return (Array.isArray(data?.entries) ? data.entries : []).slice(0, 200).filter(object).map((e: Json, i: number) => {
    const it = object(e.item) ? e.item : undefined, items = Array.isArray(e.items) ? e.items.filter(object) : it ? [it] : [];
    const card = [e, it, ...items].map(x => x?.card).find(c => typeof c === "string" && /^[A-Za-z0-9:_.-]{1,60}$/.test(c));
    return { id: String(e.id ?? it?.id ?? i), episode: e.type === "episode", severity: String(e.severity ?? "info"), ...(card ? { card } : {}),
      title: String(e.summary ?? it?.title ?? "Event").slice(0, 200), detail: e.type === "episode" ? items.slice(0, 30).map(itemLine) : it ? [itemLine(it)] : [] };
  });
}
export type CardRow = { id: string; title: string; section: string; core: boolean };
export function cardRows(data: Json): CardRow[] {
  return (Array.isArray(data?.cards) ? data.cards : []).filter(object).filter((c: Json) => /^[A-Za-z0-9:_.-]{1,60}$/.test(String(c.id)))
    .map((c: Json) => ({ id: String(c.id), title: String(c.title ?? c.id).slice(0, 80), section: String(c.section ?? "overview").slice(0, 20), core: c.kind === "core" }));
}
export function cardsBySection(rows: CardRow[]) { const m = new Map<string, CardRow[]>(); for (const r of rows) m.set(r.section, [...(m.get(r.section) ?? []), r]); return [...m.entries()]; }
export type MemberRow = { name: string; state: string; where: string; live: boolean; detail: string; mode?: "hot" | "warm" | "cold" };
export const modeLabel = (m?: string) => m === "hot" ? "hot (running)" : m === "warm" ? "warm (ready)" : m === "cold" ? "cold (asleep, wakes on demand)" : "";
export function memberRows(data: Json): MemberRow[] {
  return (Array.isArray(data?.members) ? data.members : []).filter(object).map((m: Json) => ({
    name: String(m.name ?? m.member_id ?? "member").slice(0, 80), state: String(m.state ?? "unknown"), where: ["on_box", "remote", "edge"].includes(m.where) ? m.where : "on_box", live: m.live === true,
    ...(["hot", "warm", "cold"].includes(m.mode) ? { mode: m.mode as "hot" | "warm" | "cold" } : {}),
    detail: [m.profile, typeof m.last_result === "string" ? m.last_result.slice(0, 120) : undefined, m.last_seen_s !== undefined && m.last_seen_s !== null ? `seen ${m.last_seen_s}s ago` : undefined, Array.isArray(m.skills) ? `${m.skills.length} skills` : undefined].filter(Boolean).join(" · ") }));
}
export type NeighbourRow = { protocol: string; verdict: string; detail: string };
export function neighbourRows(data: Json): NeighbourRow[] {
  const r = object(data?.routing) ? data.routing : {};
  return Object.entries(r).filter(([, v]) => object(v)).map(([k, v]: [string, any]) => ({ protocol: k.slice(0, 20), verdict: String(v.verdict ?? "unknown"), detail: String(v.detail ?? v.reason ?? v.summary ?? "").slice(0, 200) }));
}

// ---- Why? / card page (all text is escaped; the webview runs no script) ---------------------------------------------------------------
export const esc = (v: unknown) => String(v ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]!));
export function cardPageHtml(card: string, data: Json, explain?: Json, nonce = ""): string {
  const checks = Array.isArray(explain?.checks) ? explain!.checks.filter(object) : [];
  const sentence = explain?.reason ?? "";
  const cmds = Array.isArray(explain?.commands) ? explain!.commands.slice(0, 20) : [];
  return `<!doctype html><html><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'nonce-${esc(nonce)}'"></head>` +
    `<body style="font-family:var(--vscode-font-family);padding:1rem"><h2>${esc(explain?.title ?? card)}</h2>` +
    (explain?.verdict ? `<p><b>${esc(explain.verdict)}</b> · ${esc(explain.measured ?? "")}</p>` : "") +
    (sentence ? `<p><b>In plain words:</b> ${esc(sentence)}</p>` : "") +
    `<h3>Why?</h3>` + (checks.length ? "<ul>" + checks.slice(0, 50).map((c: Json) => `<li>[${esc(c.status)}] ${esc(c.headline)}${c.value ? ": <code>" + esc(c.value) + "</code>" : ""}</li>`).join("") + "</ul>" : "<p>No evidence was reported for this card.</p>") +
    (cmds.length ? "<h3>Read-only commands behind it</h3><ul>" + cmds.map((c: unknown) => `<li><code>${esc(c)}</code></li>`).join("") + "</ul>" : "") +
    (explain?.would_change ? `<p><b>What would change it:</b> ${esc(explain.would_change)}</p>` : "") +
    `<h3>Card data</h3><pre style="white-space:pre-wrap">${esc(JSON.stringify(data, null, 2).slice(0, 60000))}</pre>` +
    (explain !== undefined ? `<h3>Ask NetClaw</h3><textarea id="q" rows="3" style="width:100%" placeholder="Ask about this card (read-only)"></textarea><button id="ask">Ask NetClaw</button><pre id="a" style="white-space:pre-wrap"></pre>` +
      `<script nonce="${esc(nonce)}">const v=acquireVsCodeApi();document.getElementById('ask').onclick=()=>v.postMessage({type:'ask',card:${JSON.stringify(card).replace(/</g, "\\u003c")},question:document.getElementById('q').value});` +
      `addEventListener('message',e=>{if(e.data&&e.data.type==='answer')document.getElementById('a').textContent=String(e.data.text).slice(0,20000)});</script>` : "") +
    `</body></html>`;
}

// ---- reference config ----------------------------------------------------------------------------------------------------------------
/** Pair the reference file's text with the running sections the Edge returned, for the diff editor. */
export function runningText(data: Json): string {
  const sections = object(data?.sections) ? data.sections : {};
  return Object.entries(sections).map(([k, v]: [string, any]) => `! ===== show running-config | section ${k} =====\n` + (v?.text ?? (v?.error ? "! could not be read (" + String(v.error).slice(0, 40) + ")" : "")).toString().trimEnd()).join("\n!\n") + "\n";
}

// ---- chat ------------------------------------------------------------------------------------------------------------------------
export type GatewayPill = { state: "ready" | "asleep" | "waking" | "unknown"; text: string };
export function gatewayPill(data: Json): GatewayPill {
  const st = String(data?.state ?? (data?.asleep ? "asleep" : data?.waking ? "waking" : data?.ok === false ? "unknown" : "ready"));
  const state = (["ready", "asleep", "waking"] as const).find(s => s === st) ?? "unknown";
  return { state, text: state === "ready" ? "NetClaw is awake" : state === "asleep" ? "NetClaw is asleep (it will wake for your message)" : state === "waking" ? "NetClaw is waking up…" : "NetClaw gateway state unknown" };
}
export function chatReply(data: Json): string {
  if (typeof data?.response === "string") return data.response.slice(0, 200000);
  throw Error(typeof data?.error === "string" ? data.error.slice(0, 300) : "NetClaw did not answer.");
}
export const sanitizeThread = (v: unknown) => typeof v === "string" && /^chat-[A-Za-z0-9-]{1,80}$/.test(v) ? v : undefined;
