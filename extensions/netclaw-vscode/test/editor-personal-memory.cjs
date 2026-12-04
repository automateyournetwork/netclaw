const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vscode = require("vscode");

// Native extension-host qualification with two accounts on an HTTPS Border.
// The launcher's private config supplies the origin and password-file paths.
exports.run = async () => {
  const cfg = JSON.parse(
    fs.readFileSync(process.env.NETCLAW_CLOUD_CONFIG, "utf8"),
  );
  const { chromium } = require(process.env.NETCLAW_TEST_PLAYWRIGHT);
  const browser = await chromium.connectOverCDP(
    "http://127.0.0.1:" + process.env.NETCLAW_TEST_CDP_PORT,
    { noDefaults: true },
  );
  const fn = (name) => vscode.commands.executeCommand("netclaw." + name);
  const steps = [];
  const mark = (step, complete = false) => {
    steps.push(step);
    fs.writeFileSync(
      process.env.NETCLAW_TEST_REPORT,
      JSON.stringify({ complete, editor: vscode.version, steps }),
      { mode: 0o600 },
    );
  };
  try {
    const page = browser
      .contexts()
      .flatMap((c) => c.pages())
      .find((p) => p.url().includes("workbench"));
    page.setDefaultTimeout(16000);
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
    await vscode.workspace
      .getConfiguration("files")
      .update("simpleDialog.enable", true, vscode.ConfigurationTarget.Global);
    let command = fn("addConnection");
    await pick("Cloud Border");
    await enter("Name this connection", "Personal memory acceptance");
    await enter("Cloud Border URL", cfg.origin);
    await command;
    async function login(who) {
      command = fn("ownerSignIn");
      await enter("Border username", who);
      await enter(
        "Sign in to cloud Border",
        fs.readFileSync(cfg.passwordFiles[who], "utf8").trim(),
      );
      await command;
      assert.equal(api.connection.owner.workspaceAccess, true);
    }
    async function open() {
      command = fn("openNamedWorkspace");
      await pick("Personal memory");
      await rows.getByText("Export personal memories").waitFor();
    }
    const own = (who) => rows.filter({ hasText: who }).first();
    const end = async () => {
      await panel.locator("input").first().press("Escape");
      await command;
    };
    await login(cfg.first);
    await open();
    await own(cfg.first).waitFor();
    await pick("Search personal memories");
    await enter("Search personal memories", "Amber cable");
    await own(cfg.first).click();
    await pick("Read full memory");
    const until = Date.now() + 12000;
    let tab;
    while (!tab && Date.now() < until) {
      tab = vscode.window.tabGroups.all
        .flatMap((g) => g.tabs)
        .find((t) => t.label === "Personal memory");
      await new Promise((r) => setTimeout(r, 80));
    }
    assert.ok(tab);
    await vscode.window.tabGroups.close(tab);
    await command;
    mark(
      "Search returned the captured finding and opened the native private reader",
    );
    const corrected = "Editor corrected memory " + Date.now();
    await open();
    await own(cfg.first).click();
    await pick("Correct memory");
    await enter("Correct personal memory", corrected);
    await own(corrected).waitFor();
    await pick("Export personal memories");
    const destination = path.join(
      path.dirname(process.env.NETCLAW_TEST_REPORT),
      "personal-memories.json",
    );
    await enter("Export personal memories", destination);
    await command;
    const result = JSON.parse(fs.readFileSync(destination, "utf8"));
    assert.equal(result.schemaVersion, 1);
    const memory = result.memories.find((r) => r.content === corrected);
    assert.ok(memory);
    assert.ok(!JSON.stringify(result).includes(cfg.second));
    mark(
      "Revision correction and fresh export through the native save picker matched",
    );
    await open();
    await own(corrected).click();
    await pick("Erase memory");
    await pick("Keep memory");
    await command;
    await fn("ownerSignOut");
    await login(cfg.second);
    await open();
    await own(cfg.second).waitFor();
    assert.equal(await rows.filter({ hasText: corrected }).count(), 0);
    await pick("Search personal memories");
    await enter("Search personal memories", corrected);
    await rows.getByText("Show all memories").waitFor();
    assert.equal(await rows.filter({ hasText: corrected }).count(), 0);
    await end();
    mark(
      "Second account returned its own record and zero matches for the first account's corrected finding",
    );
    await fn("ownerSignOut");
    await login(cfg.first);
    await open();
    await own(corrected).click();
    await pick("Erase memory");
    await pick("Confirm erasure");
    await rows.getByText("Export personal memories").waitFor();
    assert.equal(await rows.filter({ hasText: corrected }).count(), 0);
    await end();
    await fn("ownerSignOut");
    mark("Confirmed erasure removed the original from the owner list", true);
  } finally {
    await browser.close();
  }
};
