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
  assert.equal(commands.length, 1);
  return { command: commands[0], handler: commands[0].handler, home, state, workspace, entry, calls, result };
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
    if (prior === undefined) delete process.env[key];
    else process.env[key] = prior;
  }
  fs.chmodSync(f.entry, 0o666);
  assert.match((await f.handler(ctx)).text, /^Receipt unavailable\./);
  fs.renameSync(f.entry, f.entry + ".saved");
  fs.chmodSync(f.entry + ".saved", 0o600);
  fs.symlinkSync(f.entry + ".saved", f.entry);
  assert.match((await f.handler(ctx)).text, /^Receipt unavailable\./);
  assert.equal(f.calls.length, 0);
});
