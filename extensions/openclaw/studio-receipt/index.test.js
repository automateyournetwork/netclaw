"use strict";

const assert = require("node:assert/strict");
const childProcess = require("node:child_process");
const fs = require("node:fs");
const os = require("node:os");
const path = require("node:path");
const test = require("node:test");
const plugin = require("./index.js");
const manifest = require("./openclaw.plugin.json");

const FENCE = "```";
const run = "00000000-bbbb-4000-8aaa-001122334455";
const ctx = {
  channel: "webchat", channelId: "webchat", agentId: "main", sessionKey: "agent:main:main",
  isAuthorizedSender: true, gatewayClientScopes: ["operator.read", "operator.admin"],
  args: "morning " + run,
};
const sha = "1".repeat(40);
const report = "**HEALTHY** · 2026-12-31T09:00:01+00:00 · run " + run +
  "\nmorning v2 · swamp · REVIEWED OPERATIONS\nPrivate report · {}\n" +
  "GAIT commit " + sha + " · operation " + run + "\n";
const external = "11111111-bbbb-4000-8aaa-001122334455";
const markdown = [
  "# morning v2 · HEALTHY", "", "2026-12-31T09:00:01+00:00 · swamp · REVIEWED OPERATIONS · 1203.5 ms", "",
  "## Findings", "",
  "- Alerts · none", "- Gaps · none", "- Advice · none", "- Notes · none", "- Assessment threshold (%) · —", "",
  "## Workflow steps", "",
  "| Step | Operation | After | Status | Time (ms) |", "|---|---|---|---|---:|",
  "| power | `cml-lab-lifecycle.status` | none | succeeded | 100.1 |",
  "| r | `studio.report` | power | succeeded | 0.5 |", "",
  "## Measurements", "", "- **power** · state STARTED · routers 6 · booted 6", "",
  "## Provider calls", "", "| Provider and tool | Calls | Total time (ms) |", "|---|---:|---:|",
  "| cml-mcp · get_cml_labs | 1 | 50.5 |", "| cml-mcp · get_nodes_for_cml_lab | 1 | 40.2 |", "",
  "## Chat usage", "",
  "| Model calls | Cached input | Uncached input | Output | Reasoning within output | Total | Turn (ms) |",
  "|---:|---:|---:|---:|---:|---:|---:|", "| 1 | 1200 | 304 | 100 | 10 | 1604 | 5098 |", "",
  "| Exact model reply | All IDs present | Key lines present | Gateway (ms) |",
  "|---|---|---|---:|", "| True | True | True | 5102 |", "",
  "A dash indicates unavailable or inapplicable data.", "", "## Evidence", "",
  "- Run · `" + run + "`", "- Swamp run · `" + external + "`", "- Baseline · `—`",
  "- Definition · `" + "d".repeat(64) + "`", "- Result · `" + "c".repeat(64) + "`",
  "- GAIT commit · `" + sha + "`", "- Format · `netclaw.report.v1`", "",
].join("\n");

function fixture(t) {
  const home = fs.mkdtempSync(path.join(fs.realpathSync(os.tmpdir()), "studio-receipt-"));
  const state = path.join(home, ".openclaw");
  const checkout = path.join(home, "netclaw");
  const workspace = path.join(state, "workspace");
  const entry = path.join(checkout, "scripts", "workflow-chat.py");
  fs.mkdirSync(workspace, { recursive: true, mode: 0o700 });
  fs.mkdirSync(path.dirname(entry), { recursive: true, mode: 0o700 });
  fs.writeFileSync(entry, "", { mode: 0o600 });
  const previous = process.env;
  process.env = { HOME: home, OPENCLAW_STATE_DIR: state, PATH: "/untrusted", PYTHONPATH: "/untrusted",
                  OPENCLAW_GATEWAY_TOKEN: "private", N2N_GAIT_DIR: "/untrusted" };
  t.after(() => {
    process.env = previous;
    fs.rmSync(home, { recursive: true, force: true });
  });
  const calls = [];
  const result = { error: null, stdout: report, stderr: "" };
  t.mock.method(childProcess, "execFile", (binary, argv, options, callback) => {
    calls.push({ binary, argv, options });
    callback(result.error, result.stdout, result.stderr);
  });
  const commands = [];
  plugin.register({ pluginConfig: { workspace, checkout }, registerCommand: cmd => commands.push(cmd) });
  assert.deepEqual(commands.map(cmd => cmd.name), ["studio-receipt", "studio-report"]);
  return { command: commands[0], handler: commands[0].handler, structured: commands[1],
           home, state, workspace, entry, calls, result };
}

test("registers only the authorized internal lookup and returns the original bytes in a code block", async t => {
  const f = fixture(t);
  assert.equal(manifest.id, plugin.id);
  assert.deepEqual(manifest.configSchema.required, ["checkout", "workspace"]);
  assert.equal(manifest.configSchema.additionalProperties, false);
  assert.equal(f.command.name, "studio-receipt");
  assert.equal(f.command.requireAuth, true);
  assert.equal(f.command.acceptsArgs, true);
  assert.deepEqual(f.command.requiredScopes, ["operator.admin"]);
  assert.deepEqual(f.command.channels, ["webchat"]);
  assert.deepEqual(await f.handler(ctx), { text: FENCE + "text\n" + report + FENCE });
  assert.deepEqual(f.calls, [{
    binary: "/usr/bin/python3", argv: ["-I", f.entry, "receipt", "morning", run],
    options: {
      cwd: f.workspace, shell: false, encoding: "utf8", timeout: 20000, maxBuffer: 128 * 1024,
      env: { HOME: f.home, LANG: "C.UTF-8", PATH: "/usr/bin:/bin",
             NETCLAW_RUNTIME: "openclaw", OPENCLAW_STATE_DIR: f.state },
    },
  }]);
});

test("rejects external or unproven callers before argument or storage checks", async t => {
  const f = fixture(t);
  for (const change of [
    { channel: "slack" }, { channel: undefined }, { channelId: "telegram" }, { isAuthorizedSender: false },
    { isAuthorizedSender: undefined }, { isAuthorizedSender: "true" }, { gatewayClientScopes: undefined },
    { gatewayClientScopes: ["operator.write"] }, { gatewayClientScopes: "operator.admin" },
    { gatewayClientScopes: ["operator.admin-extra"] }, { agentId: "worker" },
    { sessionKey: "agent:main:slack:channel:C123" }, { sessionKey: "agent:other:main" },
  ]) {
    const answer = await f.handler({ ...ctx, ...change });
    assert.match(answer.text, /require a private administrator webchat/);
    assert.match((await f.structured.handler({ ...ctx, ...change })).text, /require a private administrator webchat/);
  }
  assert.equal(f.calls.length, 0);
});

test("refuses noncanonical names, UUIDs, flags and extra arguments", async t => {
  const f = fixture(t);
  for (const args of [
    null, undefined, ["morning " + run], "morning", "Morning " + run, "../morning " + run,
    "--help " + run, "x".repeat(49) + " " + run, "morning " + run + " run",
    "morning " + run.toUpperCase(), "morning " + run.replace("-4", "-1"),
    "morning " + run.replace("-8", "-7"), "morning " + run + "\n", "morning;id " + run,
  ]) {
    assert.match((await f.handler({ ...ctx, args })).text, /Use \/studio-receipt/);
    assert.match((await f.structured.handler({ ...ctx, args })).text, /Use \/studio-report/);
  }
  assert.equal(f.calls.length, 0);
});

test("64-digit evaluation commits work with optional SDK fields absent", async t => {
  const f = fixture(t);
  f.result.stdout = report.replace(sha, "b".repeat(64));
  const { channelId, agentId, sessionKey, ...minimal } = ctx;
  assert.deepEqual(await f.handler(minimal), { text: FENCE + "text\n" + f.result.stdout + FENCE });
});

test("does not surface failed, mismatched, injected or incomplete output", async t => {
  const f = fixture(t);
  for (const stdout of [
    report.slice(0, -1), report.replace(sha, "0"), report.replace("morning", "other"),
    report.replace(run, "other"), report.replace("operation " + run, "operation other"),
    report + "Lookup GAIT commit " + sha + "\n", report.replace("Private", FENCE),
    report.replace("Private", "GAIT commit "), report.replace("Private", "\x1b[31mPrivate"),
  ]) {
    f.result.stdout = stdout;
    assert.match((await f.handler(ctx)).text, /^Receipt unavailable\./);
  }
  f.result.stdout = report;
  f.result.stderr = "private diagnostics";
  assert.match((await f.handler(ctx)).text, /^Receipt unavailable\./);
  f.result.stderr = "";
  f.result.error = Error("private details");
  assert.match((await f.handler(ctx)).text, /^Receipt unavailable\./);
});

test("refuses protected, alternate and unsafe runtime locations before launching Python", async t => {
  const f = fixture(t);
  for (const key of ["NETCLAW_R17_NAMED_EXECUTION", "N2N_PROTECTED_OPERATIONS",
                     "NETCLAW_PROTECTED_ROLE_CONTRACT", "NETCLAW_RUNTIME", "OPENCLAW_STATE_DIR"]) {
    const prior = process.env[key];
    process.env[key] = "1";
    assert.match((await f.handler(ctx)).text, /^Receipt unavailable\./);
    assert.match((await f.structured.handler(ctx)).text, /^Report unavailable\./);
    if (prior === undefined) delete process.env[key];
    else process.env[key] = prior;
  }
  fs.chmodSync(f.entry, 0o666);
  assert.match((await f.handler(ctx)).text, /^Receipt unavailable\./);
  assert.match((await f.structured.handler(ctx)).text, /^Report unavailable\./);
  fs.renameSync(f.entry, f.entry + ".saved");
  fs.chmodSync(f.entry + ".saved", 0o600);
  fs.symlinkSync(f.entry + ".saved", f.entry);
  assert.match((await f.handler(ctx)).text, /^Receipt unavailable\./);
  assert.match((await f.structured.handler(ctx)).text, /^Report unavailable\./);
  assert.equal(f.calls.length, 0);
});

test("returns one verified Markdown document with the same isolated process and scope", async t => {
  const f = fixture(t);
  assert.equal(f.structured.requireAuth, true);
  assert.equal(f.structured.acceptsArgs, true);
  assert.deepEqual(f.structured.requiredScopes, ["operator.admin"]);
  assert.deepEqual(f.structured.channels, ["webchat"]);
  await f.handler(ctx);
  f.result.stdout = markdown;
  assert.deepEqual(await f.structured.handler(ctx), { text: markdown });
  assert.deepEqual(f.calls[1], { ...f.calls[0], argv: ["-I", f.entry, "report", "morning", run, "--markdown"] });
  const native = markdown.replace(" · swamp · ", " · native · ").replace(external, "—")
    .replace(sha, "e".repeat(64)).replace("REVIEWED OPERATIONS", "READ-ONLY CML MCP + pyATS MCP / SSH");
  f.result.stdout = native;
  assert.deepEqual(await f.structured.handler(ctx), { text: native });
  assert.equal(f.calls.length, 3);
});

test("withholds incomplete, unrelated, unsafe and ambiguous Markdown and child diagnostics", async t => {
  const f = fixture(t);
  const unavailable = { text: "Report unavailable. Check the saved run and local Studio setup." };
  for (const stdout of [
    report, markdown.slice(0, -1), markdown + markdown, markdown + "private output\n",
    markdown.replace(run, external), markdown.replace("morning", "morning2"), markdown.replace("v2 ", "v0 "),
    markdown.replace("HEALTHY", "UNKNOWN"), markdown.replace(sha, "0"), markdown.replace(external, "—"),
    markdown.replace(" · swamp · ", " · native · "), markdown.replace("Baseline · `—`", "Baseline · `private`"),
    markdown.replace("d".repeat(64), "a"), markdown.replace("c".repeat(64), "b"),
    markdown.replace("netclaw.report.v1", "netclaw.report.v2"), markdown.replace("## Findings", "## Chat usage"),
    markdown.replace("## Measurements", "## Measurements\n# other v2 · WARNING"),
    markdown.replace("## Evidence", "- Run · `" + run + "`\n## Evidence"),
    markdown.replace("## Evidence", "- GAIT commit · `" + sha + "`\n## Evidence"),
    ...["[click](https://example.test)", "![image](file:///secret)", "<img>", "@everyone", "https://example.test",
        "\x1b[31m", FENCE, "\u202e", "\nprivate diagnostic"].map(text => markdown.replace("none", text)),
  ]) {
    f.result.stdout = stdout;
    assert.deepEqual(await f.structured.handler(ctx), unavailable);
  }
  f.result.stdout = markdown;
  assert.match((await f.handler(ctx)).text, /^Receipt unavailable\./);
  f.result.stderr = "private diagnostics";
  assert.deepEqual(await f.structured.handler(ctx), unavailable);
  f.result.stderr = "";
  f.result.error = Error("private details");
  assert.deepEqual(await f.structured.handler(ctx), unavailable);
});
