/**
 * Spec 209 T073 (G12): the VS Code owner flows in an actual extension host against a live
 * three-node named-local group (R20A topology T2) and a real local HUD.
 *
 * Driven by scripts/editor-r20a.mjs. Every check uses the real extension commands and the
 * workbench UI (Playwright over CDP); the provider sign-in and approval run in a separate
 * Chromium. The only test-only change in this host is a name map for the lab names to
 * 127.0.0.1 (the same mapping the matrix cells pass as --resolve); TLS is never relaxed here.
 * Private configuration: R20A_T2_CONFIG (0600 JSON). The report is written to NETCLAW_TEST_REPORT
 * and holds no cookie, code, password or identifier values.
 */
const vscode = require("vscode"), fs = require("node:fs"), dns = require("node:dns"),
  assert = require("node:assert/strict"), { execFileSync } = require("node:child_process"), path = require("node:path");

exports.run = async () => {
  const cfg = JSON.parse(fs.readFileSync(process.env.R20A_T2_CONFIG, "utf8"));
  const report = { schema_version: 1, suite: "r20a-t073", editor: vscode.version, flows: {}, complete: false };
  const t0 = Date.now();
  const flow = (name, ok, extra = {}) => { report.flows[name] = { status: ok ? "pass" : "fail", elapsed_ms: Date.now() - t0, ...extra }; console.log("T073", name, ok ? "pass" : "fail"); return ok; };
  const evidence = (name, data) => fs.writeFileSync(path.join(cfg.evidence, name), data, { mode: 0o600 });

  // Lab names resolve to loopback only inside this host (stand-in for the cells' --resolve).
  const names = new Set(cfg.hosts), lookup = dns.lookup;
  dns.lookup = function (host, options, callback) {
    if (typeof options === "function") { callback = options; options = {}; }
    if (names.has(host)) return options && options.all ? callback(null, [{ address: "127.0.0.1", family: 4 }]) : callback(null, "127.0.0.1", 4);
    return lookup.call(this, host, options, callback);
  };

  // Observe the extension's own transport (never synthesize a response).
  const originalFetch = globalThis.fetch, seen = [];
  let ownerHeaders, localKeySent = false;
  globalThis.fetch = async (url, init = {}) => {
    const u = new URL(url), h = { ...(init.headers || {}) };
    seen.push({ method: init.method || "GET", origin: u.origin, path: u.pathname });
    if (u.pathname === "/api/hud/owner/session" && (init.method || "GET") === "GET" && h.Cookie) ownerHeaders = h;
    if (u.pathname === "/api/hud/session" && init.method === "POST" && h["X-NetClaw-Local-Key"]) localKeySent = /^[a-f0-9]{64}$/.test(h["X-NetClaw-Local-Key"]);
    return originalFetch(url, init);
  };
  // Poll a node directly with a captured session cookie (installation header per node).
  const pollAll = async (headers) => {
    const out = [];
    for (const n of cfg.nodes) {
      // The session cookie name carries the node's installation (as cell.mjs's poll does).
      const cookie = String(headers.Cookie).replace(/_[a-f0-9-]{36}=/, "_" + n.installation + "=");
      const r = await originalFetch(n.origin + "/api/hud/owner/session", { headers: { ...headers, Cookie: cookie, "X-NetClaw-Installation": n.installation }, redirect: "error", cache: "no-store" });
      out.push(r.status);
    }
    return out;
  };
  const site = (node, verb) => execFileSync(cfg.python, ["-I", path.join(cfg.repo, "labs/cloud/r20a/site.py"), "--node", node, verb, "edge"], { env: cfg.siteEnv, timeout: 60000, stdio: "pipe" });

  const { chromium } = require(cfg.playwright);
  const cdp = await chromium.connectOverCDP("http://127.0.0.1:" + process.env.NETCLAW_TEST_CDP_PORT, { noDefaults: true });
  const page = cdp.contexts().flatMap(c => c.pages()).find(p => p.url().includes("workbench"));
  assert.ok(page, "workbench page");
  page.setDefaultTimeout(30000);
  const browser = await chromium.launch({ executablePath: cfg.chrome, headless: true, args: ["--no-first-run", ...cfg.chromeArgs] });
  const quick = () => page.locator(".quick-input-widget input").first();
  // Filter the quick pick by its label and accept with Enter (clicks race the list animation).
  const pick = async text => {
    const row = page.locator(".quick-input-list .monaco-list-row").filter({ hasText: text });
    await row.first().waitFor({ state: "visible" });
    await quick().fill(text);
    await page.locator(".quick-input-list .monaco-list-row.focused").filter({ hasText: text }).first().waitFor({ state: "visible" });
    await quick().press("Enter");
  };
  const dialogButton = async name => { const b = page.getByRole("button", { name, exact: true }); await b.waitFor({ state: "visible" }); return b; };

  const extension = vscode.extensions.getExtension("NetClaw.netclaw");
  const api = await extension.activate();

  // Device sign-in through the extension command, approved in a separate browser.
  const deviceSignIn = async (label) => {
    const running = vscode.commands.executeCommand("netclaw.ownerSignIn");
    await pick(cfg.providerLabel);
    const authorize = await dialogButton("Use another browser");
    const text = await page.locator(".monaco-dialog-box").innerText();
    const code = /enter ([A-F0-9]{6}-[A-F0-9]{6})/.exec(text)?.[1], uri = /Open (https:\/\/\S+?\/auth\/sso\/verify)/.exec(text)?.[1];
    const started = /started at (\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ)/.exec(text)?.[1];
    assert.ok(code && uri && started, "dialog shows the code, page and start time");
    evidence(label + "-vscode-code.png", await page.screenshot());
    await page.waitForTimeout(400); await authorize.click({ force: true });
    const ctx = await browser.newContext(), web = await ctx.newPage();
    web.setDefaultTimeout(30000);
    await web.goto(uri);
    await web.locator("input[name=userCode]").fill(code);
    await web.getByRole("button", { name: "Check this code" }).click();
    const confirm = await web.locator("body").innerText();
    const startMatches = confirm.includes(started);
    evidence(label + "-confirm.png", await web.screenshot());
    evidence(label + "-confirm.txt", confirm + "\n---\nvscode started: " + started);
    await web.getByRole("button", { name: "Continue to sign in" }).click();
    await web.locator("#username").waitFor();
    await web.locator("#username").fill(cfg.kcUser);
    await web.locator("#password").fill(fs.readFileSync(cfg.kcPasswordFile, "utf8").trim());
    await web.locator("#kc-login").click();
    await web.getByRole("button", { name: /^Approve sign-in for/ }).click();
    await web.getByText("NetClaw sign-in approved").waitFor();
    evidence(label + "-approved.png", await web.screenshot());
    await ctx.close();
    const accepted = await running;
    return { startMatches, accepted: accepted !== false };
  };

  try {
    // 1. Add the T2 group through the native UI (trust gate shows the bundle's anchor).
    const adding = vscode.commands.executeCommand("netclaw.addConnection");
    await pick("Cloud Border");
    const input = async (title, value) => {
      await page.locator(".quick-input-widget .quick-input-title").filter({ hasText: title }).first().waitFor({ state: "visible" });
      await quick().fill(value); await quick().press("Enter");
    };
    await input("Name this connection", "R20A T2 group");
    await input("Cloud Border URL", cfg.origin);
    const trust = await Promise.race([dialogButton("Trust cluster"),
      Promise.resolve(adding).then(() => { throw Error("addConnection ended without the trust prompt"); }, e => { throw Error("addConnection failed: " + (e?.message || e)); })]);
    const anchorShown = (await page.locator(".monaco-dialog-box").innerText()).includes(cfg.anchor);
    await page.waitForTimeout(400); await trust.click({ force: true }); await adding;
    const profile = api.connection.profile;
    flow("connect_cluster_trust", anchorShown && Boolean(profile?.cluster) && profile.cluster.pin.anchor_key_id === cfg.anchor);

    // 2. SSO device flow with the approval page.
    const signIn = await deviceSignIn("signin");
    const session = api.connection.owner.sessionState;
    flow("sso_device_flow", signIn.accepted && signIn.startMatches && Boolean(session?.authenticated) && session.sso_provider === cfg.providerId,
      { start_time_matched: signIn.startMatches });

    // 3. Current user and role indicator (status bar, CLI-10).
    let status = "";
    for (let i = 0; i < 50 && !status.includes("· Operator · via " + cfg.providerId); i++) { status = await page.locator(".part.statusbar").first().innerText().catch(() => ""); await new Promise(r => setTimeout(r, 200)); }
    evidence("indicator.png", await page.screenshot());
    const name = session?.principal?.display_name;
    flow("current_user_indicator", Boolean(name) && status.includes("R20A T2 group") && status.includes(name + " · Operator · via " + cfg.providerId), { expected_shape: "<label> · <display name> · Operator · via <provider>" });

    // 4. Transient error keeps the session (CLI-01): stop node 0's edge, check, restart.
    await api.connection.owner.inspectSession();
    const captured = ownerHeaders;
    assert.ok(captured, "owner session headers observed");
    const baseline = await pollAll(captured);
    site(cfg.nodes[0].dir, "stop");
    let transient = false;
    try { await api.connection.owner.inspectSession(); } catch (error) { transient = true; report.transient_error = String(error?.message || error).slice(0, 120); }
    const keptLocally = api.connection.owner.sessionUnconfirmed || Boolean(api.connection.owner.sessionState);
    site(cfg.nodes[0].dir, "start");
    let recovered;
    for (let i = 0; i < 40 && !recovered; i++) { try { recovered = await api.connection.owner.inspectSession(); } catch { await new Promise(r => setTimeout(r, 500)); } }
    // Reconnect from SecretStorage as well: the saved cookie survived the outage.
    await api.connection.connect(api.connection.profile);
    const restored = api.connection.owner.sessionState;
    flow("transient_error_keep", transient && keptLocally && recovered?.authenticated === true && restored?.authenticated === true && baseline.every(s => s === 200),
      { baseline });

    // 5. Sign-out revokes the server session on every node.
    const signingOut = vscode.commands.executeCommand("netclaw.ownerSignOut");
    await signingOut;
    const after = await pollAll(captured);
    flow("signout_revocation", after.every(s => s === 401) && !api.connection.owner.sessionState, { after });

    // 5b. Sign-out while the group is unreachable keeps a pending revocation and retries it on
    // connect (CLI-08). Every node's edge is stopped: with one node down the client fails over.
    const second = await deviceSignIn("signin2");
    await api.connection.owner.inspectSession();
    const captured2 = ownerHeaders;
    const base2 = await pollAll(captured2);
    for (const n of cfg.nodes) site(n.dir, "stop");
    const result = await api.connection.signOut();
    const during = await pollAll(captured2).catch(() => null);
    for (const n of cfg.nodes) site(n.dir, "start");
    report.pending_signout = { revoked: result.revoked, retry_until_present: Number.isFinite(result.until) };
    let after2;
    for (let i = 0; i < 40; i++) {
      try { await api.connection.connect(api.connection.profile); after2 = await pollAll(captured2); if (after2.every(s => s === 401)) break; } catch { /* edge restarting */ }
      await new Promise(r => setTimeout(r, 500));
    }
    flow("signout_pending_revocation", second.accepted && base2.every(s => s === 200) && result.revoked === false && after2?.every(s => s === 401),
      { baseline: base2, after: after2, group_unreachable_during: during === null });

    // 6. Local HUD key (FR-004): the extension sends X-NetClaw-Local-Key from local-access.json.
    const refused = await originalFetch(cfg.localHud.url + "/api/hud/session", { method: "POST", headers: { "Content-Type": "application/json", Origin: cfg.localHud.url }, body: "{}" });
    const refusedCode = refused.status === 401 ? (await refused.json().catch(() => ({}))).code : refused.status;
    const local = await api.profiles.save({ label: "R20A local HUD", url: cfg.localHud.url, installationId: cfg.localHud.installationId, harness: "openclaw" });
    await api.connection.connect(local);
    const runtime = await api.connection.request("GET", "/api/runtime");
    // A protected route: anonymous is refused; the extension's request is admitted after it
    // establishes the session with the private key (401 local_auth_required → key → retry).
    const anon = await originalFetch(cfg.localHud.url + "/api/graph");
    let protectedOk = false;
    try { await api.connection.request("GET", "/api/graph"); protectedOk = true; } catch (error) { report.local_protected_error = String(error?.message || error).slice(0, 160); }
    flow("local_hud_key", localKeySent && protectedOk && anon.status === 401 && runtime.installationId === cfg.localHud.installationId && refusedCode === "local_auth_required",
      { without_key: refusedCode, anonymous_protected: anon.status, key_header_sent: localKeySent, protected_admitted: protectedOk, installation_matched: runtime.installationId === cfg.localHud.installationId });

    report.complete = true;
  } catch (error) {
    report.error = String(error?.stack || error).slice(0, 1500);
    try { evidence("failure.png", await page.screenshot()); } catch { /* best effort */ }
    try { report.notifications = (await page.locator(".notifications-toasts").innerText()).slice(0, 600); } catch { /* none */ }
  } finally {
    globalThis.fetch = originalFetch; dns.lookup = lookup;
    report.requests = seen.length;
    if (report.error) report.recent = seen.slice(-8).map(s => s.method + " " + s.path);
    fs.writeFileSync(process.env.NETCLAW_TEST_REPORT, JSON.stringify(report, null, 2), { mode: 0o600 });
    await browser.close().catch(() => {}); await cdp.close().catch(() => {});
  }
  if (!report.complete || Object.values(report.flows).some(f => f.status !== "pass")) throw Error("T073 flows failed: " + JSON.stringify(report.flows));
};
