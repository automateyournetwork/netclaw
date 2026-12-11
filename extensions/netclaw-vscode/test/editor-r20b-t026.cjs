/**
 * Spec 210 T026 (G12): approvals, personal memory, team knowledge and scope labels in an actual
 * extension host against a live three-node named-local group (R20A topology T2, local W0).
 *
 * Driven by scripts/editor-r20a.mjs with R20A_T2_SUITE=r20b-t026. Every step uses the real
 * extension commands and the workbench UI (Playwright over CDP): quick picks, input boxes, modal
 * dialogs and the Team knowledge webview. Accounts are named-local (engineer: Engineer
 * prepare/read/diagnose; reviewer: Approver approve, attested by a different manager; owner).
 * The only test-only change in this host is the lab-name map to 127.0.0.1; TLS is never relaxed.
 * Private configuration: R20A_T2_CONFIG (0600 JSON). The report is written to NETCLAW_TEST_REPORT
 * and holds no cookie, password or identifier values.
 */
const vscode = require("vscode"), fs = require("node:fs"), dns = require("node:dns"),
  assert = require("node:assert/strict"), path = require("node:path");

exports.run = async () => {
  const cfg = JSON.parse(fs.readFileSync(process.env.R20A_T2_CONFIG, "utf8"));
  const report = { schema_version: 1, suite: "r20b-t026", editor: vscode.version, flows: {}, checks: {}, complete: false };
  const t0 = Date.now();
  const flow = (name, checks) => {
    const ok = Object.values(checks).every(Boolean);
    report.flows[name] = { status: ok ? "pass" : "fail", elapsed_ms: Date.now() - t0, checks };
    console.log("T026", name, ok ? "pass" : "fail", JSON.stringify(checks));
    return ok;
  };
  const evidence = (name, data) => fs.writeFileSync(path.join(cfg.evidence, name), data, { mode: 0o600 });
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const tag = "T026-" + Date.now().toString(36);
  const stage = name => { report.stage = name; };

  const names = new Set(cfg.hosts), lookup = dns.lookup;
  dns.lookup = function (host, options, callback) {
    if (typeof options === "function") { callback = options; options = {}; }
    if (names.has(host)) return options && options.all ? callback(null, [{ address: "127.0.0.1", family: 4 }]) : callback(null, "127.0.0.1", 4);
    return lookup.call(this, host, options, callback);
  };
  const originalFetch = globalThis.fetch, seen = [];
  globalThis.fetch = async (url, init = {}) => {
    const u = new URL(url);
    const entry = { method: init.method || "GET", path: u.pathname, action: (() => { try { return JSON.parse(init.body).action; } catch { return undefined; } })() };
    seen.push(entry);
    const response = await originalFetch(url, init);
    entry.status = response.status;
    if (response.status >= 400) entry.code = await response.clone().json().then(j => j.code || j.error, () => undefined);
    return response;
  };

  const { chromium } = require(cfg.playwright);
  const cdp = await chromium.connectOverCDP("http://127.0.0.1:" + process.env.NETCLAW_TEST_CDP_PORT, { noDefaults: true });
  const page = cdp.contexts().flatMap(c => c.pages()).find(p => p.url().includes("workbench"));
  assert.ok(page, "workbench page");
  page.setDefaultTimeout(30000);
  const quick = () => page.locator(".quick-input-widget input").first();
  const title = () => page.locator(".quick-input-widget .quick-input-title").first().innerText().catch(() => "");
  const waitTitle = async text => page.locator(".quick-input-widget .quick-input-title").filter({ hasText: text }).first().waitFor({ state: "visible" });
  const rows = async () => (await page.locator(".quick-input-list .monaco-list-row").allInnerTexts()).map(t => t.replace(/\s+/g, " ").trim());
  const pick = async text => {
    const row = page.locator(".quick-input-list .monaco-list-row").filter({ hasText: text });
    await row.first().waitFor({ state: "visible" });
    await quick().fill(text);
    await page.locator(".quick-input-list .monaco-list-row.focused").filter({ hasText: text }).first().waitFor({ state: "visible" });
    await quick().press("Enter");
  };
  const input = async (heading, value) => { await waitTitle(heading); await quick().fill(value); await quick().press("Enter"); };
  const escape = async () => { await page.keyboard.press("Escape"); await sleep(300); };
  const dialogButton = async name => { const b = page.getByRole("button", { name, exact: true }); await b.waitFor({ state: "visible" }); return b; };
  const closeEditors = () => vscode.commands.executeCommand("workbench.action.closeAllEditors");
  // Settle a command that waits for its panel: close editors, then bound the wait.
  const settle = async running => { await closeEditors(); await Promise.race([running.catch(e => { report.checks.lastCommandError = String(e?.message || e).slice(0, 160); }), sleep(5000)]); };
  // The Team knowledge webview. Its document is replaced after every acknowledged action, and a
  // frameLocator chain can wait past its timeout on a replaced out-of-process frame, so (as
  // editor-team-knowledge.cjs does) scan the live frames and poll for a visible control.
  const target = async (selector, text, ms = 25000) => {
    for (const end = Date.now() + ms; Date.now() < end;) {
      for (const frame of page.frames()) {
        if (frame === page.mainFrame()) continue;
        const item = frame.locator(selector).filter(text ? { hasText: text } : {}).first();
        // isVisible has no timeout and can wait on a frame whose context never resolves (a hidden
        // or replaced webview): bound each probe.
        if (await Promise.race([item.isVisible().catch(() => false), sleep(1000).then(() => false)])) return item;
      }
      await sleep(100);
    }
    throw Error("Missing webview control " + selector + " " + (text || ""));
  };
  // Playwright's actionability "stable" check waits for animation frames in the webview's
  // out-of-process frame, which can stop painting (run 2026-12-11, final). The page handles clicks
  // with one delegated document listener, so dispatch the click event on the visible button instead.
  const webClick = async name => { report.webStep = "click " + name; await (await target("button", name)).dispatchEvent("click", undefined, { timeout: 15000 }); };
  const webFill = async (name, value) => { report.webStep = "fill " + name; await (await target('[name="' + name + '"]')).fill(value, { timeout: 15000 }); };
  const webStatus = async text => (await (await target("p[role=status]", text, 30000)).innerText()).trim();
  const webContent = async () => (await target("h1", "Team knowledge")).locator("..").innerText();

  const extension = vscode.extensions.getExtension("NetClaw.netclaw");
  const api = await extension.activate();

  const signIn = async who => {
    stage("sign-in " + who);
    const account = cfg.accounts[who];
    const running = vscode.commands.executeCommand("netclaw.ownerSignIn");
    await page.locator(".quick-input-widget").waitFor({ state: "visible" });
    const heading = await title();
    if (!heading.includes("Border username")) await pick("Named account");
    await sleep(300);
    if (!(await title()).includes("Border username")) await pick("Named account");
    await input("Border username", account.name);
    await input("Sign in to cloud Border", fs.readFileSync(account.passwordFile, "utf8").trim());
    await running;
    const state = api.connection.owner.sessionState;
    assert.ok(state?.authenticated, who + " signed in");
    return state;
  };
  const signOut = async () => { stage("sign-out"); await vscode.commands.executeCommand("netclaw.ownerSignOut"); assert.ok(!api.connection.owner.sessionState, "signed out"); };
  const workspace = () => vscode.commands.executeCommand("netclaw.openNamedWorkspace");
  const createItem = async (kind, heading, content, parent) => {
    const running = workspace();
    await waitTitle("Private workspace");
    await pick("Create workspace item");
    await waitTitle("Item type"); await pick(kind);
    if (parent) { await waitTitle("Select the conversation"); await pick(parent); }
    await input("Workspace title", heading);
    await input("Item content", content);
    await sleep(1500);
    await settle(running);
  };
  // After a correction or erasure the Personal memory picker returns to its list and stays open
  // (by design), so the next openNamedWorkspace would be refused: wait for the list, then close it.
  const closeMemoryList = async () => {
    await page.locator(".quick-input-widget .quick-input-title").filter({ hasText: /^\s*Personal memory\s*$/ }).first().waitFor({ state: "visible" });
    await escape();
  };
  const memoryRows = async () => {
    const running = workspace();
    await waitTitle("Private workspace"); await pick("Personal memory");
    await waitTitle("Personal memory");
    const listed = await rows();
    await escape(); await settle(running);
    return listed;
  };
  const openKnowledge = async () => {
    const running = workspace();
    await waitTitle("Private workspace"); await pick("Team knowledge");
    await target("button", "Assigned reviews");
    // Returned wrapped: an async function that returns the command promise would await the open panel.
    return { running };
  };
  const propose = async (memoryText, finding) => {
    stage("propose " + finding.key);
    const { running } = await openKnowledge();
    await webClick("Choose personal memory");
    report.webStep = "choose memory";
    await (await target('button[data-action="draft"]', memoryText)).dispatchEvent("click", undefined, { timeout: 15000 });
    await webFill("title", finding.title);
    await webFill("summary", finding.summary);
    await webFill("recommendation", finding.recommendation);
    await webFill("technologies", "ospf");
    await webClick("Preview for team");
    await target("h2", "Confirm what the team will receive");
    await webClick("Submit to independent review");
    const status = await webStatus("Proposal");
    evidence("knowledge-proposed-" + finding.key + ".png", await page.screenshot());
    await settle(running);
    return status;
  };
  const decide = async (findingTitle, choice) => {
    stage("decide " + choice);
    const { running } = await openKnowledge();
    await webClick("Assigned reviews");
    await target("h2", "Assigned reviews");
    await webClick(findingTitle);
    await target("dt", "recommendation");
    await webClick(choice);
    const status = await webStatus("Decision recorded");
    evidence("knowledge-" + (choice.startsWith("Approve") ? "approved" : "rejected") + ".png", await page.screenshot());
    await settle(running);
    return status;
  };
  const inboxTitles = async () => {
    stage("inbox");
    const { running } = await openKnowledge();
    await webClick("Assigned reviews");
    await target("h2", "Assigned reviews");
    const text = await webContent();
    await settle(running);
    return text;
  };
  const search = async query => {
    stage("search");
    const { running } = await openKnowledge();
    await webFill("query", query);
    await webClick("Search team knowledge");
    await target("h2", "Published search results");
    const text = await webContent();
    evidence("knowledge-search.png", await page.screenshot());
    await settle(running);
    return text;
  };

  // A step that waits without a timeout (a command promise, a modal) must not hang the host past the
  // driver's limit with no report: bound the whole suite and record the stage it stopped in.
  const steps = async () => {
    stage("connect");
    // 0. Add the T2 group (trust gate shows the bundle's anchor) and sign in as the engineer.
    const adding = vscode.commands.executeCommand("netclaw.addConnection");
    await pick("Cloud Border");
    await input("Name this connection", "R20B T2 group");
    await input("Cloud Border URL", cfg.origin);
    const trust = await Promise.race([dialogButton("Trust cluster"),
      Promise.resolve(adding).then(() => { throw Error("addConnection ended without the trust prompt"); }, e => { throw Error("addConnection failed: " + (e?.message || e)); })]);
    const anchorShown = (await page.locator(".monaco-dialog-box").innerText()).includes(cfg.anchor);
    await sleep(400); await trust.click({ force: true }); await adding;
    assert.ok(anchorShown && api.connection.profile?.cluster?.pin?.anchor_key_id === cfg.anchor, "cluster trusted");
    const engineer = await signIn("engineer");

    stage("scope");
    // 1. Scope labels and role-hidden actions (FR-021/FR-022).
    await vscode.commands.executeCommand("netclaw.openChat"); await sleep(1500);
    const chatTab = await page.locator(".tab").filter({ hasText: "NetClaw Chat" }).first().innerText().catch(() => "");
    const chatBadge = await target(".scope-badge", undefined, 10000).then(b => b.innerText(), () => "");
    evidence("scope-chat.png", await page.screenshot());
    await closeEditors();
    await vscode.commands.executeCommand("netclaw.openCanvas"); await sleep(1500);
    const canvasTab = await page.locator(".tab").filter({ hasText: "Canvas investigations" }).first().innerText().catch(() => "");
    // Chat and Canvas are local-profile views: on a cloud Border profile the extension refuses them
    // ("protected owner operations only"), so they cannot carry a scope label here (run 2026-12-11).
    // VS Code shows only a few toasts at once. With its own startup toasts visible, the refusal can
    // go straight to the notification centre (run 2026-12-11, q2), so read the centre as well.
    await vscode.commands.executeCommand("notifications.showList"); await sleep(800);
    const cloudRefusal = (await page.locator(".notifications-toasts").innerText().catch(() => "")) + "\n" +
      (await page.locator(".notifications-center").innerText().catch(() => ""));
    await vscode.commands.executeCommand("notifications.hideList");
    report.checks.chat_canvas = { chat_tab: Boolean(chatTab), chat_badge: Boolean(chatBadge), canvas_tab: Boolean(canvasTab),
      refusal: cloudRefusal.includes("supports protected owner operations") };
    await closeEditors();
    const wsRunning = workspace();
    await waitTitle("Private workspace");
    const wsTitle = await title(), wsRows = await rows();
    evidence("scope-workspace.png", await page.screenshot());
    await escape(); await settle(wsRunning);
    const engineerAccounts = vscode.commands.executeCommand("netclaw.manageBorderAccounts");
    await page.locator(".quick-input-widget").waitFor({ state: "visible" });
    const engineerAccountView = await title(), engineerAccountRows = await rows();
    await escape(); await settle(engineerAccounts);
    report.checks.engineer_role = engineer.principal?.roles?.[0] ?? null;

    stage("memory");
    // 2. Personal memory: a message is captured, corrected and erased (FR-019/FR-020 client side).
    const conversation = tag + " conversation";
    await createItem("conversation", conversation, "");
    const keepText = tag + " keep: the lab edge uses OSPF area 0 for its loopbacks";
    const eraseText = tag + " erase: the lab edge uses BGP AS 65010";
    await createItem("message", tag + " keep", keepText, conversation);
    await createItem("message", tag + " erase", eraseText, conversation);
    const captured = await memoryRows();
    const savedBoth = captured.some(r => r.includes(keepText)) && captured.some(r => r.includes(eraseText));
    const corrected = tag + " corrected: the lab edge uses BGP AS 65020";
    {
      const running = workspace();
      await waitTitle("Private workspace"); await pick("Personal memory");
      await waitTitle("Personal memory"); await pick(eraseText);
      await waitTitle("Personal memory actions"); await pick("Correct memory");
      await input("Correct personal memory", corrected);
      await closeMemoryList(); await settle(running);
    }
    const afterCorrect = await memoryRows();
    {
      const running = workspace();
      await waitTitle("Private workspace"); await pick("Personal memory");
      await waitTitle("Personal memory"); await pick(corrected);
      await waitTitle("Personal memory actions"); await pick("Erase memory");
      await waitTitle("Erase this personal memory?"); await pick("Confirm erasure");
      await closeMemoryList(); await settle(running);
    }
    const afterErase = await memoryRows();
    evidence("memory-after-erase.txt", afterErase.join("\n").replaceAll(/[0-9a-f-]{36}/g, "<id>"));
    flow("memory_save_correct_erase", {
      captured_from_messages: savedBoth,
      corrected: afterCorrect.some(r => r.includes(corrected)) && !afterCorrect.some(r => r.includes(eraseText)),
      erased: !afterErase.some(r => r.includes(corrected)),
      other_memory_kept: afterErase.some(r => r.includes(keepText)),
    });

    stage("propose");
    // 3. Knowledge: the engineer proposes two findings from personal memory; the author sees no review.
    const approveTitle = tag + " loopbacks in OSPF area 0", rejectTitle = tag + " rejected draft";
    const proposedA = await propose(keepText, { key: "a", title: approveTitle, summary: "Loopbacks are in OSPF area 0.", recommendation: "Keep loopbacks in area 0." });
    const proposedB = await propose(keepText, { key: "b", title: rejectTitle, summary: "A draft the reviewer rejects.", recommendation: "Do not publish." });
    const authorInbox = await inboxTitles();
    await signOut();

    stage("review");
    // 4. The independent reviewer decides (approve one, reject the other), then search finds only the approved one.
    const reviewer = await signIn("reviewer");
    const reviewerInbox = await inboxTitles();
    const approved = await decide(approveTitle, "Approve publication");
    const rejected = await decide(rejectTitle, "Reject proposal");
    const reviewerAccounts = vscode.commands.executeCommand("netclaw.manageBorderAccounts");
    await page.locator(".quick-input-widget").waitFor({ state: "visible" });
    const reviewerAccountView = await title();
    await escape(); await settle(reviewerAccounts);
    await signOut();
    // Published retrieval needs the `read` action, which the Approver-only reviewer does not hold
    // (team_knowledge.authorized_row): search as the engineer, who holds read.
    await signIn("engineer");
    const found = await search("OSPF area 0 loopbacks " + tag);
    await signOut();
    flow("approval_decide", {
      reviewer_sees_both: reviewerInbox.includes(approveTitle) && reviewerInbox.includes(rejectTitle),
      author_cannot_review_own: !authorInbox.includes(approveTitle) && !authorInbox.includes(rejectTitle),
      approve_recorded: approved === "Decision recorded. Entry approved.",
      reject_recorded: rejected === "Decision recorded. Entry rejected.",
    });
    flow("knowledge_publish_review", {
      proposals_pending: proposedA === "Proposal pending." && proposedB === "Proposal pending.",
      published_found: found.includes(approveTitle),
      rejected_not_published: !found.includes(rejectTitle),
    });

    stage("owner");
    // 5. The owner sees account administration that the engineer and reviewer do not.
    await signIn("owner");
    const ownerAccounts = vscode.commands.executeCommand("netclaw.manageBorderAccounts");
    await waitTitle("Manage Border accounts");
    const ownerAccountRows = await rows();
    evidence("owner-accounts.png", await page.screenshot());
    await escape(); await settle(ownerAccounts);
    await signOut();
    flow("scope_labels_role_hidden", {
      // Both refusal paths (assertCloudCommand and Connection.bound) say "supports protected owner operations".
      chat_canvas_local_only: !chatTab && !chatBadge && !canvasTab && cloudRefusal.includes("supports protected owner operations"),
      workspace_title: wsTitle.includes("Private workspace (Personal; team knowledge is Shared)"),
      knowledge_shared: wsRows.some(r => r.startsWith("Team knowledge") && r.includes("Shared")),
      memory_personal: wsRows.some(r => r.startsWith("Personal memory") && r.includes("Personal")),
      engineer_admin_hidden: engineerAccountView.includes("Your current Border password") && !engineerAccountRows.some(r => r.includes("Add account")),
      reviewer_admin_hidden: reviewerAccountView.includes("Your current Border password") && reviewer.principal?.roles?.[0] !== "owner",
      owner_admin_shown: ownerAccountRows.some(r => r.includes("Add account")),
    });
    report.complete = true;
  };
  let deadline;
  try {
    await Promise.race([steps(), new Promise((_, reject) => { deadline = setTimeout(() => reject(Error("suite deadline reached at stage " + report.stage)), 450000); })]);
  } catch (error) {
    report.error = String(error?.stack || error).slice(0, 1500);
    try { evidence("failure.png", await page.screenshot()); } catch { /* best effort */ }
    try { report.frames = page.frames().map(f => (f.isDetached() ? "detached " : "") + f.url().replace(/[?#].*$/, "").slice(0, 80)); } catch { /* best effort */ }
    try { report.notifications = (await page.locator(".notifications-toasts").innerText()).slice(0, 600); } catch { /* none */ }
  } finally {
    clearTimeout(deadline);
    globalThis.fetch = originalFetch; dns.lookup = lookup;
    report.requests = seen.length;
    report.workspace_actions = [...new Set(seen.map(s => s.action).filter(Boolean))].sort();
    if (report.error) report.recent = seen.slice(-14).map(s => s.method + " " + s.path + (s.action ? " " + s.action : "") + " " + s.status + (s.code ? " " + s.code : ""));
    fs.writeFileSync(process.env.NETCLAW_TEST_REPORT, JSON.stringify(report, null, 2), { mode: 0o600 });
    await cdp.close().catch(() => {});
  }
  if (!report.complete || Object.values(report.flows).some(f => f.status !== "pass")) throw Error("T026 flows failed: " + JSON.stringify(report.flows));
};
