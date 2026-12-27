/**
 * CatClaw inside VS Code: native views for an Edge Border (UNPUBLISHED CANDIDATE; release gate stands).
 * Everything here is inert unless the connected runtime carries a valid `capabilities.edgeProfile` (client/edge.ts) AND the person is signed in
 * with their switch account. Reads only; the Edge's own changes (switch, model, members, NetBox) stay on its web pages behind privilege 15,
 * X-Edge-Action and their own confirmation. No switch password is ever placed in a URL: the browser handoff uses a one-use 60 s ticket.
 */
import * as vscode from "vscode";
import { randomBytes } from "node:crypto";
import type { Connection } from "../connection/connect";
import type { OwnerClient } from "../client/owner";
import {
  edgeProfile, edgeBrowserUrl, findingRows, groupFindings, diagnosticsByCard, statusChip, chipIcon, timelineRows, cardRows, cardsBySection,
  memberRows, neighbourRows, cardPageHtml, runningText, gatewayPill, chatReply, sanitizeThread, modeLabel, EDGE_PAGES, NOT_ON_EDGE, type Finding, type Chip,
} from "../client/edge";
import { startEdgeProxy, type EdgeProxy } from "../client/edgeproxy";

type Json = Record<string, any>;
type Node = { label: string; description?: string; tooltip?: string; icon?: string; children?: Node[]; command?: vscode.Command };

class ListTree implements vscode.TreeDataProvider<Node> {
  private emitter = new vscode.EventEmitter<void>();
  readonly onDidChangeTreeData = this.emitter.event;
  roots: Node[] = [];
  set(nodes: Node[]) { this.roots = nodes; this.emitter.fire(); }
  getChildren(n?: Node) { return n ? n.children ?? [] : this.roots; }
  getTreeItem(n: Node) {
    const t = new vscode.TreeItem(n.label, n.children?.length ? vscode.TreeItemCollapsibleState.Collapsed : vscode.TreeItemCollapsibleState.None);
    t.description = n.description; t.tooltip = n.tooltip; t.command = n.command;
    if (n.icon) t.iconPath = new vscode.ThemeIcon(n.icon);
    return t;
  }
}
const sevIcon = (s: string) => s === "critical" ? "error" : s === "warning" ? "warning" : s === "ok" ? "pass" : "info";
const SCHEME = "catclaw";

export function registerEdge(context: vscode.ExtensionContext, connection: Connection) {
  const sub = (d: vscode.Disposable) => context.subscriptions.push(d);
  const trees = { findings: new ListTree(), timeline: new ListTree(), cards: new ListTree(), members: new ListTree(), neighbours: new ListTree() };
  for (const [k, t] of Object.entries(trees)) sub(vscode.window.createTreeView("catclaw." + k, { treeDataProvider: t }));
  const status = vscode.window.createStatusBarItem(vscode.StatusBarAlignment.Left, 39); status.command = "netclaw.catclaw.whyRed"; sub(status);
  const diagnostics = vscode.languages.createDiagnosticCollection("CatClaw"); sub(diagnostics);
  const docs = new Map<string, string>();
  const docChanged = new vscode.EventEmitter<vscode.Uri>(); sub(docChanged);
  sub(vscode.workspace.registerTextDocumentContentProvider(SCHEME, { onDidChange: docChanged.event, provideTextDocumentContent: u => docs.get(u.toString()) ?? "This CatClaw document is no longer available." }));
  let findings: Finding[] = [], chip: Chip = { colour: "unknown", reason: "" }, thread: string | undefined, timer: NodeJS.Timeout | undefined, busy = false;

  let proxy: EdgeProxy | undefined, proxyOrigin: string | undefined, proxyStarting: Promise<EdgeProxy> | undefined;
  async function stopProxy() { const p = proxy; proxy = undefined; proxyOrigin = undefined; proxyStarting = undefined; if (p) await p.stop().catch(() => undefined); }
  const client = (): OwnerClient | undefined => { const o = connection.owner; return o && edgeProfile(o.runtime) && o.sessionState ? o : undefined; };
  const need = (): OwnerClient => { const c = client(); if (!c) throw Error("Connect to an Edge Border and sign in with your switch account first (NetClaw: Sign in to cloud Border)."); return c; };
  const get = (c: OwnerClient, route: string) => c.edgeRequest(route);
  const setDoc = (uri: vscode.Uri, text: string) => { docs.set(uri.toString(), text); docChanged.fire(uri); return uri; };

  async function refresh() {
    const edge = connection.owner && edgeProfile(connection.owner.runtime);
    void vscode.commands.executeCommand("setContext", "netclaw.edgeMode", !!edge);
    const c = client();
    if (!c) void stopProxy();      // signed out / disconnected / a different connection: the embed (and its cookie) go away with it
    if (!edge || !c) { status.hide(); diagnostics.clear(); for (const t of Object.values(trees)) t.set(edge ? [{ label: "Sign in with your switch account to load CatClaw.", icon: "key", command: { command: "netclaw.ownerSignIn", title: "Sign in" } }] : []); return; }
    if (busy) return; busy = true;
    try {
      type R = PromiseSettledResult<Json>;
      const [st, fi, ti, ca, me, ne] = await Promise.allSettled(["status", "findings", "timeline", "cards", "members", "neighbours"].map(k => get(c, "/api/hud/edge/" + k))) as [R, R, R, R, R, R];
      const failed = (r: PromiseSettledResult<Json>) => r.status === "rejected" ? [{ label: "Could not load", description: (r.reason?.message ?? "").slice(0, 120), icon: "warning" } as Node] : undefined;
      if (st.status === "fulfilled") chip = statusChip(st.value);
      status.text = `${chipIcon(chip)} CatClaw`; status.tooltip = new vscode.MarkdownString(`**Edge Border** · CatClaw is **${chip.colour}**\n\n${chip.reason}\n\n_Click for Why?_`);
      status.backgroundColor = chip.colour === "red" ? new vscode.ThemeColor("statusBarItem.errorBackground") : chip.colour === "yellow" ? new vscode.ThemeColor("statusBarItem.warningBackground") : undefined; status.show();
      if (fi.status === "fulfilled") {
        findings = findingRows(fi.value);
        trees.findings.set(groupFindings(findings).map(g => ({ label: g.severity[0]!.toUpperCase() + g.severity.slice(1), description: String(g.cards.reduce((n, x) => n + x.findings.length, 0)), icon: sevIcon(g.severity),
          children: g.cards.map(card => ({ label: card.title, description: String(card.findings.length), children: card.findings.map(f => ({ label: f.text, description: f.evidence, tooltip: f.evidence, icon: sevIcon(f.severity),
            command: { command: "netclaw.catclaw.openCard", title: "Open", arguments: [card.card] } })) })) })));
        diagnostics.clear();
        for (const [card, ds] of diagnosticsByCard(findings)) {
          const uri = setDoc(vscode.Uri.parse(`${SCHEME}://edge/${card}`), findings.filter(f => f.card === card).map(f => `[${f.severity}] ${f.text}${f.evidence ? "\n    " + f.evidence : ""}`).join("\n") + "\n");
          diagnostics.set(uri, ds.map(d => { const x = new vscode.Diagnostic(new vscode.Range(0, 0, 0, 1), d.message, d.severity as vscode.DiagnosticSeverity); x.source = "CatClaw"; return x; }));
        }
      } else trees.findings.set(failed(fi)!);
      trees.timeline.set(ti.status === "fulfilled" ? [{ label: String(ti.value.headline ?? "Timeline"), icon: "history" }, ...timelineRows(ti.value).map(e => ({ label: e.title, description: e.severity, icon: sevIcon(e.severity), children: e.detail.map(d => ({ label: d })),
        command: e.card ? { command: "netclaw.catclaw.openCard", title: "Why?", arguments: [e.card] } : undefined }))] : failed(ti)!);
      trees.cards.set(ca.status === "fulfilled" ? cardsBySection(cardRows(ca.value)).map(([sec, rows]) => ({ label: sec === "core" ? "Core dashboard cards" : sec, description: String(rows.length), icon: "folder", children: rows.map(r => ({ label: r.title, description: r.id, icon: "dashboard",
        command: { command: "netclaw.catclaw.openCard", title: "Open", arguments: [r.id] } })) })) : failed(ca)!);
      trees.members.set(me.status === "fulfilled" ? memberRows(me.value).map(m => ({ label: m.name, description: `${m.mode ? m.mode + " · " : ""}${m.state} · ${m.where === "remote" ? "NCFED remote" : m.where === "edge" ? "phone" : "on box"}`, tooltip: [modeLabel(m.mode), m.detail].filter(Boolean).join(" · "), icon: m.live ? "pass" : "circle-outline" })) : failed(me)!);
      trees.neighbours.set(ne.status === "fulfilled" ? neighbourRows(ne.value).map(n => ({ label: n.protocol, description: n.verdict, tooltip: n.detail, icon: n.verdict === "healthy" ? "pass" : "warning" })) : failed(ne)!);
    } finally { busy = false; }
  }
  sub(connection.changed.event(() => { void refresh(); }));
  timer = setInterval(() => { if (client()) void refresh(); }, 60000); sub({ dispose: () => clearInterval(timer) });
  void refresh();

  const cmd = (name: string, fn: (...a: any[]) => unknown) => sub(vscode.commands.registerCommand("netclaw.catclaw." + name, async (...a: any[]) => {
    try { return await fn(...a); } catch (e) { void vscode.window.showErrorMessage(e instanceof Error ? e.message : "CatClaw action failed."); }
  }));
  cmd("refresh", refresh);
  cmd("whatCanIDo", () => vscode.commands.executeCommand("workbench.action.openWalkthrough", "NetClaw.netclaw#netclaw.catclaw", false));
  async function openBrowser(next: string) {
    const c = need(), r = await c.edgeRequest("/api/hud/edge/handoff", "POST", { next });
    if (typeof r.path !== "string" || !r.path.startsWith("/edge-profile/open?ticket=")) throw Error("The Edge did not return a browser link.");
    await vscode.env.openExternal(vscode.Uri.parse(edgeBrowserUrl(c.base, r.path)));
  }
  // The Edge pages cannot be framed (X-Frame-Options: DENY, frame-ancestors 'none', SameSite=Strict cookie). They are shown inside VS Code through a
  // loopback-only proxy in this extension host (client/edgeproxy.ts) that holds the Edge page cookie and strips the frame headers, displayed in VS Code's
  // built-in Simple Browser. Chosen over our own webview+iframe because Simple Browser is the same iframe mechanism with VS Code's own port mapping
  // (it works when the extension host is remote), navigation bar and reload, and needs no extra code or CSP of ours. If the embed cannot start (setting
  // off, Simple Browser disabled, ticket refused) we fall back to the system browser with a one-use ticket, exactly as before.
  sub({ dispose: () => { void stopProxy(); } });
  async function ensureProxy(c: OwnerClient): Promise<EdgeProxy> {
    if (proxy && proxyOrigin === c.base) return proxy;
    if (proxyStarting && proxyOrigin === c.base) return proxyStarting;
    await stopProxy(); proxyOrigin = c.base;
    const starting = startEdgeProxy({ origin: c.base, ticket: async () => {
      const r = await need().edgeRequest("/api/hud/edge/handoff", "POST", { next: "/edge" });
      if (typeof r.path !== "string") throw Error("no ticket");
      return r.path;
    } }).then(p => { if (proxyStarting !== starting) { void p.stop(); throw Error("superseded"); } proxy = p; return p; });
    proxyStarting = starting; return starting;
  }
  let lastFallback: string | undefined;
  async function openPage(path: string, handoffNext: string) {
    const c = need();
    if (vscode.workspace.getConfiguration("netclaw").get<boolean>("edge.embedPages", true)) {
      try {
        const p = await ensureProxy(c), url = p.url(path);
        // sign-in ticket + page existence check through the proxy itself (a 404 means this Edge does not serve that page)
        const probe = await fetch(url.split("#")[0]!, { method: "GET", redirect: "manual", signal: AbortSignal.timeout(30000) });
        await probe.body?.cancel();
        if (probe.status === 404) throw Error("This Edge does not serve " + path.split("#")[0] + ".");
        if (probe.status >= 400) throw Error("The Edge refused the embedded page (HTTP " + probe.status + ").");
        await vscode.commands.executeCommand("simpleBrowser.api.open", vscode.Uri.parse(url), { viewColumn: vscode.ViewColumn.Active });
        return;
      } catch (e) {
        if (e instanceof Error && /does not serve/.test(e.message)) throw e;
        lastFallback = e instanceof Error ? e.message.slice(0, 200) : "unknown";
        void vscode.window.showInformationMessage("Could not show the page inside VS Code; opening it in your browser instead.");
      }
    }
    return openBrowser(handoffNext);
  }
  cmd("openDashboard", () => openPage(EDGE_PAGES.dashboard, "/edge")); cmd("openViz", () => openPage(EDGE_PAGES.viz, "/edge/viz"));
  cmd("openChatPage", () => openPage(EDGE_PAGES.chat, "/chat")); cmd("openTimeline", () => openPage(EDGE_PAGES.timeline, "/edge"));
  cmd("openMobile", () => openPage(EDGE_PAGES.mobile, "/edge/mobile"));
  cmd("openInBrowser", async (page?: string) => openBrowser(["/edge", "/edge/viz", "/chat", "/edge/mobile"].includes(String(page)) ? String(page) : "/edge"));
  /** For tests and diagnostics only: what each CatClaw view currently shows (labels only) and the status bar text. Read-only, in-process, no tokens. */
  sub(vscode.commands.registerCommand("netclaw.catclaw._snapshot", async () => {
    await refresh();
    const flat = (ns: Node[]): any[] => ns.map(n => ({ label: n.label, description: n.description, children: flat(n.children ?? []) }));
    return { trees: Object.fromEntries(Object.entries(trees).map(([k, t]) => [k, flat(t.roots)])), status: { text: status.text, visible: !!client(), colour: chip.colour }, findings: findings.length };
  }));
  /** For tests and diagnostics only: the live embed's port (never the token). */
  sub(vscode.commands.registerCommand("netclaw.catclaw._embedState", () => ({ running: !!proxy, port: proxy?.port, origin: proxyOrigin, stats: proxy?.stats, lastFallback, ...(process.env.NETCLAW_EDGE_TEST === "1" && proxy ? { testUrl: proxy.url("/edge") } : {}) })));

  cmd("whyRed", async () => {
    const worst = findings.find(f => f.severity === "critical") ?? findings.find(f => f.severity === "warning");
    if (worst) return vscode.commands.executeCommand("netclaw.catclaw.openCard", worst.card);
    void vscode.window.showInformationMessage(chip.reason ? `CatClaw is ${chip.colour}: ${chip.reason}` : "CatClaw has no findings to explain right now.");
  });
  cmd("openCard", async (card?: string) => {
    const c = need(); card = card ?? (await vscode.window.showQuickPick(cardRows(await get(c, "/api/hud/edge/cards")).map(r => ({ label: r.title, description: r.id, id: r.id })), { title: "CatClaw card" }) as any)?.id;
    if (typeof card !== "string" || !/^[A-Za-z0-9:_.-]{1,60}$/.test(card)) return;
    const [data, why] = await Promise.allSettled([get(c, "/api/hud/edge/cards/" + card), get(c, "/api/hud/edge/explain?card=" + encodeURIComponent(card))]);
    const panel = vscode.window.createWebviewPanel("catclaw.card", "CatClaw: " + card, vscode.ViewColumn.Beside, { enableScripts: true });
    const nonce = randomBytes(16).toString("base64");
    const profile = edgeProfile(c.runtime)!;
    panel.webview.html = cardPageHtml(card, data.status === "fulfilled" ? data.value : { unavailable: (data as any).reason?.message ?? "" }, why.status === "fulfilled" ? why.value : { reason: "", checks: [] }, profile.explainAsk ? nonce : "");
    panel.webview.onDidReceiveMessage(async (m: Json) => {
      if (m?.type !== "ask" || typeof m.card !== "string" || m.card !== card) return;
      try {
        if (!profile.explainAsk) throw Error("This Edge does not offer Ask NetClaw yet (it lacks the explain/ask route).");
        const r = await need().edgeRequest("/api/hud/edge/explain/ask", "POST", { card, question: String(m.question ?? "").slice(0, 500), ...(thread ? { thread } : {}) }, { "X-Edge-Action": "explain" }, 300000);
        thread = sanitizeThread(r.thread) ?? thread;
        void panel.webview.postMessage({ type: "answer", text: String(r.answer ?? r.message ?? "") });
      } catch (e) { void panel.webview.postMessage({ type: "answer", text: e instanceof Error ? e.message : "Ask failed." }); }
    });
  });

  // ---- reference config ----------------------------------------------------------------------------------------------------------------------
  const refUri = vscode.Uri.parse(`${SCHEME}://edge/reference/parent-switch-reference.cfg`), runUri = vscode.Uri.parse(`${SCHEME}://edge/running/running-config-sections.cfg`);
  cmd("openRefConfig", async () => {
    const r = await get(need(), "/api/hud/edge/refconfig"); setDoc(refUri, String(r.text ?? ""));
    const doc = await vscode.workspace.openTextDocument(refUri);
    const langs = await vscode.languages.getLanguages(), ios = ["cisco-ios", "cisco", "ios", "cisco-config"].find(l => langs.includes(l));
    await vscode.window.showTextDocument(ios ? await vscode.languages.setTextDocumentLanguage(doc, ios) : doc, { preview: false });
  });
  cmd("diffRefConfig", async () => {
    const c = need(); const [ref, run] = await Promise.all([get(c, "/api/hud/edge/refconfig"), get(c, "/api/hud/edge/refconfig/running")]);
    setDoc(refUri, String(ref.text ?? "")); setDoc(runUri, runningText(run));
    await vscode.commands.executeCommand("vscode.diff", refUri, runUri, "Reference config ↔ running-config sections (secrets withheld)");
  });

  // ---- chat: @catclaw ------------------------------------------------------------------------------------------------------------------------
  const participant = vscode.chat.createChatParticipant("netclaw.catclaw", async (request, _ctx, stream, token) => {
    const c = client(); if (!c) { stream.markdown("Connect to an Edge Border and sign in with your switch account first."); return {}; }
    try {
      const pill = gatewayPill(await get(c, "/api/chat/gateway").catch(() => ({ state: "unknown" })));
      stream.progress(pill.text);
      if (pill.state === "asleep") await c.edgeRequest("/api/chat/gateway/wake", "POST", {}).catch(() => undefined);
      if (!thread) thread = sanitizeThread((await c.edgeRequest("/api/chat/conversations", "POST", {})).thread);
      const reply = await c.edgeRequest("/api/chat", "POST", { message: request.prompt.slice(0, 20000), hudThread: thread }, undefined, 900000);
      if (token.isCancellationRequested) return {};
      stream.markdown(chatReply(reply));
    } catch (e) { stream.markdown("**CatClaw could not answer:** " + (e instanceof Error ? e.message : "unknown error")); }
    return {};
  });
  sub(participant);
}
export { NOT_ON_EDGE };
