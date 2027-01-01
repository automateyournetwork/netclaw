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

function fixture(t, config = {}) {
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
    if (result.defer) result.defer = callback;
    else callback(result.error, result.stdout, result.stderr);
  });
  const commands = [];
  const pluginConfig = { workspace, checkout, ...config };
  plugin.register({ pluginConfig, registerCommand: cmd => commands.push(cmd) });
  assert.deepEqual(commands.map(cmd => cmd.name), ["studio-receipt", "studio-report", "studio-run",
                                                  "studio-history", "studio-compare", "studio-usage", "studio-schedule", "studio"]);
  const send = (verb, args, changes) => commands.find(c => c.name === (verb === "studio" ? verb : "studio-" + verb))
      .handler({ ...ctx, args, ...changes });
  return { command: commands[0], handler: commands[0].handler, structured: commands[1],
           home, state, workspace, entry, calls, result, pluginConfig, commands, send };
}

test("registers administrator commands and returns original receipt bytes in a code block", async t => {
  const f = fixture(t);
  assert.equal(manifest.id, plugin.id);
  assert.deepEqual(manifest.configSchema.required, ["checkout", "workspace"]);
  assert.equal(manifest.configSchema.additionalProperties, false);
  assert.equal(manifest.configSchema.properties.enableRun.default, false);
  for (const command of f.commands) {
    assert.equal(command.requireAuth, true);
    assert.equal(command.acceptsArgs, true);
    assert.deepEqual(command.requiredScopes, ["operator.admin"]);
    assert.deepEqual(command.channels, ["webchat"]);
  }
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
  const f = fixture(t, { enableRun: true });
  for (const change of [
    { channel: "slack" }, { channel: undefined }, { channelId: "telegram" }, { isAuthorizedSender: false },
    { isAuthorizedSender: undefined }, { isAuthorizedSender: "true" }, { gatewayClientScopes: undefined },
    { gatewayClientScopes: ["operator.write"] }, { gatewayClientScopes: "operator.admin" },
    { gatewayClientScopes: ["operator.admin-extra"] }, { agentId: "worker" },
    { sessionKey: "agent:main:slack:channel:C123" }, { sessionKey: "agent:other:main" },
  ]) {
    for (const command of f.commands) {
      const answer = await command.handler({ ...ctx, ...change });
      assert.match(answer.text, /require a private administrator webchat/);
    }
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

const nativeArgs = "morning v2 native ops";
const direct = markdown.replace("Notes · none", "Notes · Direct Studio command. No model turn to measure.")
  .replace("| 1 | 1200 | 304 | 100 | 10 | 1604 | 5098 |", "| — | — | — | — | — | — | — |")
  .replace("| True | True | True | 5102 |", "| — | — | — | — |");
const native = direct.replace(" · swamp · ", " · native · ").replace(external, "—");
const history = [
  "Studio history · morning", "All versions · 1 run · newest first · GAIT verified", "",
  run + " · v2 · native · ops · HEALTHY", "2026-12-31T09:00:01Z · workflow 25 ms · direct command · no model", "",
].join("\n");
const usage = [
  "Studio usage · morning", "All versions · 1 run · newest first · GAIT verified",
  "Tokens · cached input / uncached input / output / total", "",
  run + " · v2 · native · ops · HEALTHY", "— / — / — / — · direct command · no model · workflow 25 ms", "",
  "Engine totals · measured tokens only", "native · 0 measured · 1 direct · 0 unknown", "— / — / — / —", "",
].join("\n");
const comparison = [
  "# morning v2 · Native and Swamp", "", "Adjacent pairs · 1 · ops · Native first 1 · Swamp first 0", "",
  "Saved definition · \x60" + "d".repeat(64) + "\x60", "",
  "## Outcomes", "", "| HEALTHY | 1 | 1 |", "", "- Same status · 1/1", "- Same result digest · 1/1",
  "- Pairs with different results · none", "", "## Chat accuracy", "", "| Exact model reply | 0 | — | — | — |",
  "", "## Timing and usage", "", "Each row uses pairs with both measurements. Δ is the mean of Swamp minus native.",
  "", "| Workflow (ms) | 1 | 1 | 4 | +3 | 1 | 4 | 1 | 4 |", "| Total tokens | 0 | — | — | — | — | — | — | — |", "",
  "## Interpretation", "", "The selected records cannot establish the number of failed attempts outside this selection.", "",
].join("\n");

test("execution needs explicit opt-in and the main operator's private session", async t => {
  const f = fixture(t);
  for (const enabled of [undefined, false, 1, "true"]) {
    f.pluginConfig.enableRun = enabled;
    assert.match((await f.send("run", nativeArgs)).text, /disabled/);
  }
  f.pluginConfig.enableRun = true;
  for (const change of [{ agentId: undefined }, { sessionKey: undefined }, { sessionKey: "agent:other:main" }]) {
    assert.match((await f.send("run", nativeArgs, change)).text, /require a private administrator/);
  }
  f.pluginConfig.workspace = f.home;
  assert.match((await f.send("run", nativeArgs)).text, /unconfirmed/);
  assert.equal(f.calls.length, 0);
});

test("refuses noncanonical versions, sources, counts, names, flags and extra arguments", async t => {
  const f = fixture(t, { enableRun: true });
  const invalid = {
    run: ["morning", "morning latest native ops", "morning v1 native", "morning v1 default ops",
          "morning v1 native fixture", "morning v1 native OPS", "morning  v1 native ops", nativeArgs + " --force",
          nativeArgs + "\n", "morning v1 native ops;id", "morning v01 native ops", "morning v0 native ops"],
    compare: ["morning", "morning v2 00", "morning v2 51", "morning v2 0", "morning v2 1 1", "morning 1"],
    history: ["morning 0", "morning v2 21", "morning v1 v2", "morning --limit 12", "morning v123456789"],
    usage: ["morning 01", "morning 21", "morning 1 v2", "morning latest", "morning v1 +1", "morning v2 "],
  };
  for (const [verb, examples] of Object.entries(invalid)) {
    for (const args of [undefined, [], null, "", "/tmp/run", "x".repeat(49), "morning\n", ...examples]) {
      assert.ok((await f.send(verb, args)).text.startsWith("Use /studio-" + verb + " "));
    }
  }
  assert.equal(f.calls.length, 0);
});

test("dispatches exactly one isolated command per request with no model relay or inherited credentials", async t => {
  const f = fixture(t, { enableRun: true });
  const bin = path.join(f.home, "bin");
  fs.mkdirSync(bin, { mode: 0o700 });
  fs.writeFileSync(path.join(bin, "swamp"), "", { mode: 0o700 });
  f.pluginConfig.swampBinDir = bin;
  for (const [engine, doc] of [["native", native], ["swamp", direct]]) {
    f.result.stdout = doc;
    assert.deepEqual(await f.send("run", "morning v2 " + engine + " ops"), { text: doc });
    const { binary, argv, options } = f.calls.at(-1);
    assert.equal(binary, "/usr/bin/python3");
    assert.deepEqual(argv, ["-I", f.entry, "_run", "morning", "v2", engine, "ops"]);
    assert.equal(options.timeout, 2400000);
    assert.equal(options.cwd, f.workspace);
    assert.equal(options.shell, false);
    assert.deepEqual(options.env, {
      HOME: f.home, OPENCLAW_STATE_DIR: f.state, LANG: "C.UTF-8", NETCLAW_RUNTIME: "openclaw",
      PATH: "/usr/bin:/bin" + (engine === "swamp" ? ":" + bin : ""),
      ...(engine === "swamp" ? { SWAMP_NO_TELEMETRY: "1" } : {}),
    });
  }
  assert.equal(f.calls.length, 2);
});

test("rejects a writable, nonexecutable or linked Swamp binary before spawning", async t => {
  const f = fixture(t, { enableRun: true });
  const bin = path.join(f.home, "bin"), cli = path.join(bin, "swamp");
  fs.mkdirSync(bin, { mode: 0o700 });
  f.pluginConfig.swampBinDir = bin;
  fs.writeFileSync(cli, "", { mode: 0o600 });
  const invoke = async () => assert.match((await f.send("run", "morning v2 swamp ops")).text, /unconfirmed/);
  await invoke();
  fs.chmodSync(cli, 0o777);
  await invoke();
  fs.chmodSync(cli, 0o700);
  fs.chmodSync(bin, 0o777);
  await invoke();
  fs.chmodSync(bin, 0o700);
  fs.renameSync(cli, cli + ".real");
  fs.symlinkSync(cli + ".real", cli);
  await invoke();
  assert.equal(f.calls.length, 0);
});

test("run responses must match the requested version, engine and source without any retry", async t => {
  const f = fixture(t, { enableRun: true });
  for (const stdout of [direct, native.replace("v2", "v3"), native.replace(run, "unverified-id"),
                        native.replace("Direct Studio command. No model turn to measure.", "none"),
                        native.replace("| — | — | — | — |", "| 1 | — | — | — |"),
                        native.replace("REVIEWED OPERATIONS", "READ-ONLY CML"), native.replace(sha, "bad"),
                        native + "private\n", native + native, ""]) {
    const before = f.calls.length;
    f.result.stdout = stdout;
    assert.match((await f.send("run", nativeArgs)).text, /^Run unconfirmed\. Check \/studio-history/);
    assert.equal(f.calls.length, before + 1);
  }
  f.result.error = Error("private diagnostic");
  f.result.stdout = native;
  assert.match((await f.send("run", nativeArgs)).text, /^Run unconfirmed/);
  f.result.error = null;
  f.result.stdout = native.replace("REVIEWED OPERATIONS", "SYNTHETIC healthy");
  assert.deepEqual(await f.send("run", "morning v2 native healthy"), { text: f.result.stdout });
});

test("never queues a concurrent run or blocks the independent read commands", async t => {
  const f = fixture(t, { enableRun: true });
  f.result.defer = true;
  const first = f.send("run", nativeArgs);
  const callback = f.result.defer;
  f.result.defer = false;
  assert.match((await f.send("run", nativeArgs)).text, /in progress/);
  assert.match((await f.send("studio", "run morning v2 with native on ops")).text, /in progress/);
  f.result.stdout = history;
  assert.deepEqual(await f.send("history", "morning"), { text: FENCE + "text\n" + history + FENCE });
  assert.match((await f.send("run", "other v2 swamp ops")).text, /in progress/);
  assert.equal(f.calls.length, 2);
  callback(null, native, "");
  assert.deepEqual(await first, { text: native });
  f.result.stdout = native;
  assert.deepEqual(await f.send("run", nativeArgs), { text: native });
  assert.equal(f.calls.length, 3);
});

test("scopes history and usage to the requested name, version and count", async t => {
  const f = fixture(t);
  for (const [verb, doc] of [["usage", usage], ["history", history]]) {
    for (const args of ["morning", "morning 20", "morning v2", "morning v2 1"]) {
      f.result.stdout = args.includes("v2") ? doc.replace("All versions", "v2") : doc;
      assert.deepEqual(await f.send(verb, args), { text: FENCE + "text\n" + f.result.stdout + FENCE });
      assert.deepEqual(f.calls.at(-1).argv, ["-I", f.entry, verb, ...args.split(" ")]);
    }
    for (const stdout of [doc.replace("morning", "other"), doc.replace("All versions", "v3"),
                          doc.replace(run, "private"), doc.replace("1 run", "2 runs"), doc + doc,
                          doc.replace("workflow", "workflow @everyone"), doc + "private\n", doc + FENCE + "\n"]) {
      f.result.stdout = stdout;
      assert.match((await f.send(verb, "morning")).text, /unavailable/);
    }
  }
});

test("requests an explicit comparison window and refuses wrong, incomplete or unsafe Markdown", async t => {
  const f = fixture(t);
  for (const pairs of ["1", "50"]) {
    f.result.stdout = comparison.replace("pairs · 1", "pairs · " + pairs)
      .replace("Native first 1", "Native first " + pairs).replace("(ms) | 1", "(ms) | " + pairs);
    assert.deepEqual(await f.send("compare", "morning v2" + (pairs === "1" ? "" : " " + pairs)),
      { text: f.result.stdout });
    assert.deepEqual(f.calls.at(-1).argv, ["-I", f.entry, "compare", "morning", "v2", "--pairs", pairs, "--markdown"]);
  }
  for (const stdout of [comparison.replace("morning", "other"), comparison.replace("v2", "v3"),
                        comparison.replace("Adjacent pairs · 1", "Adjacent pairs · 2"),
                        comparison.replace("Native first 1", "Native first 0"),
                        comparison.replace("## Chat accuracy", "## Missing"),
                        comparison.replace("Total tokens", "[x](https://example.test)"),
                        comparison.replace("\n\n", "\n@everyone\n"), comparison.replace("—", "<img>"),
                        comparison + comparison, comparison + "private\n"]) {
    f.result.stdout = stdout;
    assert.match((await f.send("compare", "morning v2")).text, /unavailable/);
  }
});

test("scheduling requires two explicit opt-ins, the main private session and bounded positional inputs", async t => {
  const f = fixture(t, { enableRun: true });
  assert.equal(manifest.configSchema.properties.enableSchedule.default, false);
  const send = (args, changes) => f.send("schedule", args, changes);
  assert.match((await send("list")).text, /disabled/);
  f.pluginConfig.enableSchedule = true;
  f.pluginConfig.enableRun = false;
  assert.match((await send("list")).text, /disabled/);
  f.pluginConfig.enableRun = true;
  for (const changes of [{ agentId: undefined }, { sessionKey: undefined }]) {
    assert.match((await send("list", changes)).text, /private administrator/);
  }
  assert.match((await send("help")).text, /IANA_ZONE/);
  const base = "create morning v2 native ops ";
  for (const bad of ["fire " + run, "remove all", "list --all", "show " + run + " extra",
                     "create morning latest native ops daily 07:00 UTC",
                     "create morning v2 ssh ops daily 07:00 UTC", "create morning v2 native auto daily 07:00 UTC",
                     base + "daily 24:00 UTC", base + "daily 07:00 ../../tmp", base + "daily 07:00 UTC\n",
                     base + "daily 07:00 UTC;id", base + "daily 07:00 UTC --deliver",
                     base + "once 2027-05-01T12:00:00", base + "once tomorrow"]) {
    assert.match((await send(bad)).text, /Use \/studio-schedule help/);
  }
  assert.equal(f.calls.length, 0);
});

test("routes schedules through a separate fixed command and displays only bound, typed fields", async t => {
  const f = fixture(t, { enableRun: true, enableSchedule: true });
  const entry = path.join(path.dirname(f.entry), "workflow-schedule.py");
  fs.writeFileSync(entry, "", { mode: 0o600 });
  f.pluginConfig.openclawBinDir = f.home;
  const args = ["morning", "v2", "swamp", "ops"];
  const when = ["daily", "07:00", "America/Toronto"];
  const cmd = ["create", ...args, ...when];
  const item = { id: external, args, when, state: "active", next: "2027-05-01T11:00:00Z", slot: null, run: null };
  function send(message, answer) {
    f.result.stdout = JSON.stringify(answer) + "\n";
    return f.send("schedule", message);
  }
  const response = await send(cmd.join(" "), { status: "created", items: [item] });
  assert.match(response.text, /Created Studio schedule/);
  assert.match(response.text, /Next UTC · 2027-05-01T11:00:00Z/);
  assert.deepEqual(f.calls[0].argv, ["-I", entry, "manage", ...cmd]);
  assert.equal(f.calls[0].options.shell, false);
  assert.equal(f.calls[0].options.env.OPENCLAW_GATEWAY_TOKEN, undefined);
  const show = "show " + external;
  for (const state of ["queued", "running"]) {
    const row = { ...item, state, next: null, slot: state === "running" ? item.next : null };
    const { text } = await send(show, { status: "show", items: [row] });
    assert.ok(text.includes(" · " + state));
    assert.doesNotMatch(text, /Next UTC|retrying/);
    if (state === "running") assert.ok(text.includes("Current slot · " + item.next));
  }
  const done = { ...item, state: "completed", next: null, slot: item.next, run };
  const queued = { ...done, state: "queued", when: ["daily", "09:00", "UTC"] };
  const prior = await send(show, { status: "show", items: [queued] });
  assert.ok(prior.text.includes("These commands open the previous slot.\n/studio-report morning " + run));
  assert.ok((await send(show, { status: "show", items: [done] })).text.includes("/studio-report morning " + run));
  for (const wrong of [{ id: run }, { run: "unsafe" }, { args: ["user\n@all", "v2", "swamp", "ops"] },
                       { state: "secret" }, { slot: null }, { next: "/etc/password" }]) {
    assert.match((await send(show, { status: "show", items: [{ ...done, ...wrong }] })).text, /unconfirmed/);
  }
  assert.match((await send(cmd.join(" "), { status: "created", items: [{ ...item,
    args: ["other", "v2", "swamp", "ops"] }] })).text, /unconfirmed/);
  assert.match((await send("remove " + external, { status: "removed", id: run })).text, /unconfirmed/);
  assert.match((await send("remove " + external, { status: "removed", id: external })).text, /Removed/);
  assert.match((await send("list", { status: "list", items: [] })).text, /No Studio schedules/);
  const once = ["create", "morning", "v2", "native", "ops", "once", "2027-05-01T12:00:00Z"];
  assert.match((await send(once.join(" "), { error: "time" })).text, /60 seconds/);
  assert.deepEqual(f.calls.at(-1).argv, ["-I", entry, "manage", ...once]);
});

test("explicit Studio phrases share the exact direct execution and history validators", async t => {
  const f = fixture(t, { enableRun: true });
  for (const [engine, document] of [["native", native], ["swamp", direct]]) {
    f.result.stdout = document;
    assert.equal((await f.send("studio", "Run morning v2 with " + engine + " on ops")).text, document);
    assert.deepEqual(f.calls.at(-1).argv, ["-I", f.entry, "_run", "morning", "v2", engine, "ops"]);
  }
  f.pluginConfig.enableRun = false;
  f.result.stdout = history.replace("All versions", "v2");
  assert.equal((await f.send("studio", "show history for morning v2")).text, FENCE + "text\n" + f.result.stdout + FENCE);
  assert.deepEqual(f.calls.at(-1).argv, ["-I", f.entry, "history", "morning", "v2"]);
  assert.equal(f.calls.length, 3);
});

test("no inferred approval, partial commands, schedule mutation or retries via /studio", async t => {
  const f = fixture(t);
  const phrase = "rerun morning v2 with native on ops";
  assert.match((await f.send("studio", phrase)).text, /disabled/);
  f.pluginConfig.enableRun = true;
  for (const patch of [{ channel: "slack" }, { agentId: "other" }, { sessionKey: "" },
                       { gatewayClientScopes: ["operator.read"] }, { isAuthorizedSender: false }]) {
    assert.match((await f.send("studio", phrase, patch)).text, /private administrator/);
  }
  for (const args of ["run morning", "run morning latest with swamp on ops", "run morning v0 with native on ops",
                      "run morning v1 with auto on ops", "show history for morning", "schedule morning",
                      phrase + " twice", phrase + "\n", phrase + "; pwd", phrase.replace("ops", "prod"),
                      phrase.replace(" v2", "  v2"), "run ../x v1 with native on ops"]) {
    assert.match((await f.send("studio", args)).text, /^Use \/studio /);
  }
  assert.equal(f.calls.length, 0);
  f.result.stdout = direct;
  assert.match((await f.send("studio", phrase)).text, /^Run unconfirmed/);
  assert.equal(f.calls.length, 1);
});
