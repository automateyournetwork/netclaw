const assert = require("node:assert/strict");
const fs = require("node:fs");
const vscode = require("vscode");

exports.run = async () => {
  const cfg = JSON.parse(
    fs.readFileSync(process.env.NETCLAW_CLOUD_CONFIG, "utf8"),
  );
  const { chromium } = require(process.env.NETCLAW_TEST_PLAYWRIGHT);
  const browser = await chromium.connectOverCDP(
    "http://127.0.0.1:" + process.env.NETCLAW_TEST_CDP_PORT,
    { noDefaults: true },
  );
  const steps = [];
  const mark = (step, complete = false) => {
    steps.push(step);
    fs.writeFileSync(
      process.env.NETCLAW_TEST_REPORT,
      JSON.stringify({ complete, editor: vscode.version, steps }),
      { mode: 0o600 },
    );
  };
  const command = (name) => vscode.commands.executeCommand("netclaw." + name);
  try {
    const page = browser
      .contexts()
      .flatMap((c) => c.pages())
      .find((p) => p.url().includes("workbench"));

    page.setDefaultTimeout(20000);
    const panel = page.locator(".quick-input-widget"),
      rows = panel.locator(".quick-input-list .monaco-list-row");
    const pick = (text) =>
      rows
        .filter({ has: page.getByText(text, { exact: true }) })
        .first()
        .click();
    const enter = async (title, value) => {
      await panel.getByText(title, { exact: true }).first().waitFor();
      const field = panel.locator("input").first();
      await field.fill(value);
      await field.press("Enter");
    };
    const api = await vscode.extensions
      .getExtension("NetClaw.netclaw")
      .activate();
    let running = command("addConnection");
    await pick("Cloud Border");
    await enter("Name this connection", "Team knowledge acceptance");
    await enter("Cloud Border URL", cfg.origin);
    await running;
    assert.ok(
      api.connection.owner,
      "The editor must connect to the protected Border",
    );
    mark("Protected Border profile connected");
    let lastSignIn = 0;
    async function login(name) {
      // The shared Border permits ten login attempts per minute across clients.
      const wait = lastSignIn + 15000 - Date.now();
      if (wait > 0) await new Promise((resolve) => setTimeout(resolve, wait));
      lastSignIn = Date.now();
      running = command("ownerSignIn");
      await enter("Border username", name);
      await enter(
        "Sign in to cloud Border",
        fs.readFileSync(cfg.passwordFiles[name], "utf8").trim(),
      );
      await running;
      assert.equal(api.connection.owner.workspaceAccess, true);
      running = command("openNamedWorkspace");
      await enter("Private workspace", "Team knowledge");
    }
    // Webview documents are replaced after each acknowledged action.
    async function target(selector, text) {
      const deadline = Date.now() + 25000;
      while (Date.now() < deadline) {
        for (const frame of page.frames()) {
          if (frame === page.mainFrame()) continue;
          const item = frame
            .locator(selector)
            .filter(text ? { hasText: text } : {})
            .first();
          if (await item.isVisible().catch(() => false)) return item;
        }
        await new Promise((r) => setTimeout(r, 80));
      }
      throw Error("Missing webview control " + selector + " " + (text || ""));
    }
    const click = async (label) => (await target("button", label)).click();
    const fill = async (name, value) =>
      (await target('[name="' + name + '"]')).fill(value);
    const content = async () =>
      (await target("h1", "Team knowledge")).locator("..").innerText();
    async function logout() {
      const tab = vscode.window.tabGroups.all
        .flatMap((g) => g.tabs)
        .find((t) => t.label === "Team knowledge");
      assert.ok(tab);
      await vscode.window.tabGroups.close(tab);
      await running;
      await command("ownerSignOut");
    }
    const title = "Code ISE session recovery " + Date.now(),
      remedy =
        "Review the supplicant trust store and restore the intended trust anchor.";
    const summary =
      "Recurring campus EAP-TLS authentication failures reported ISE failure 12514 after a trust store change.";
    async function draft(name, manual = false) {
      await click(
        manual ? "Choose personal memory" : "Suggest a personal finding",
      );
      const source = await target('button[data-action="draft"]');
      await source.click();
      await fill("title", name);
      await fill("summary", summary);
      await fill("recommendation", remedy);
      await fill("technologies", "ISE, RADIUS");
      await fill("profile", cfg.profile);
      await click("Preview for team");
      await target("h2", "Confirm what the team will receive");
      const preview = await content();
      for (const s of [
        name,
        remedy,
        summary,
        "knowledge:team",
        "digest",
        "source",
        "devices",
      ])
        assert.ok(preview.includes(s), s);
    }
    async function search(query) {
      await fill("query", query);
      await click("Search team knowledge");
      await target("h2", "Published search results");
      return content();
    }
    await login(cfg.author);
    await draft(title + " discarded");
    await click("Back to team knowledge");
    await logout();
    await login(cfg.reviewer);
    await click("Assigned reviews");
    await target("h2", "Assigned reviews");
    assert.ok(!(await content()).includes(title + " discarded"));
    await logout();
    mark("A cancelled author preview did not enter the independent inbox");
    await login(cfg.author);
    await draft(title, true);
    await click("Submit to independent review");
    await target("p[role=status]", "Proposal");
    await logout();
    await login(cfg.reader);
    assert.ok(
      !(
        await search("campus certificate authentication intermittently fails")
      ).includes(title),
    );
    await logout();
    mark("An ordinary reader could not retrieve the pending proposal");
    await login(cfg.reviewer);
    await click("Assigned reviews");
    await click(title);
    await target("dt", "recommendation");
    const review = await content();
    for (const s of [remedy, summary, "author", "source", "digest"])
      assert.ok(review.includes(s), s);
    await click("Approve publication");
    await target("p[role=status]", "Decision recorded");
    await logout();
    mark(
      "A distinct assigned account inspected the exact recommendation and approved it",
    );
    await login(cfg.reader);
    assert.ok(
      (
        await search("campus certificate authentication intermittently fails")
      ).includes(title),
    );
    await click(title);
    await target("button", "Verify applicability");
    const unverified = await content();
    for (const s of ["reviewer", "source", "confidence", "reason", "devices"])
      assert.ok(unverified.includes(s), s);
    assert.ok(!unverified.includes(remedy));
    await click("Verify applicability");
    await target("dt", "checkedAt");
    assert.ok((await content()).includes(remedy));
    await logout();
    mark(
      "Scoped published retrieval showed provenance and revealed the remedy following a fresh verified read",
      true,
    );
  } finally {
    await browser.close();
  }
};
