"use strict";

// Explicit webchat lookups. No tools, model callbacks or delivery adapters.
const childProcess = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");

const ARGS = /^([a-z][a-z0-9-]{0,47}) ([0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12})$/;
const DENIED = "Studio receipts require a private administrator webchat.";
const UNAVAILABLE = "Receipt unavailable. Check the saved run and local Studio setup.";

function admitted(ctx) {
  return ctx?.channel === "webchat" &&
    (ctx.channelId === undefined || ctx.channelId === "webchat") &&
    ctx.isAuthorizedSender === true &&
    Array.isArray(ctx.gatewayClientScopes) && ctx.gatewayClientScopes.includes("operator.admin") &&
    (ctx.agentId === undefined || ctx.agentId === "main") &&
    (ctx.sessionKey === undefined || (typeof ctx.sessionKey === "string" &&
      /^agent:main:(?:webchat:)?[a-zA-Z0-9_.-]{1,128}$/.test(ctx.sessionKey)));
}

function owned(item, file = false) {
  if (typeof item !== "string" || item === "/" || path.resolve(item) !== item ||
      fs.realpathSync(item) !== item) throw Error("Unexpected path");
  const stat = fs.lstatSync(item);
  if (stat.uid !== process.getuid() || (stat.mode & 0o022) ||
      !(file ? stat.isFile() : stat.isDirectory())) throw Error("Untrusted path");
  return item;
}

function validReceipt(lines, name, run) {
  const commit = /^GAIT commit (?:[a-f0-9]{40}|[a-f0-9]{64}) · operation ([0-9a-f-]+)$/.exec(lines.at(-1));
  return commit?.[1] === run && lines[0].endsWith(" · run " + run) &&
    lines[1]?.startsWith(name + " v") && lines.filter(line => line.includes("GAIT commit ")).length === 1;
}

function validReport(lines, name, run) {
  // The local runner verifies GAIT. Validate the single document before displaying live Markdown.
  const title = /^# ([a-z][a-z0-9-]{0,47}) v[1-9][0-9]{0,7} · (?:HEALTHY|WARNING|INCOMPLETE|CRITICAL)$/;
  const meta = /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+00:00 · (native|swamp) · ([A-Za-z /+-]+) · \d+(?:\.\d+)? ms$/;
  const source = /^(?:REVIEWED OPERATIONS|READ-ONLY CML(?: MCP \+ pyATS MCP \/ SSH)?|SYNTHETIC [a-z]+)$/;
  const info = meta.exec(lines[2]);
  if (title.exec(lines[0])?.[1] !== name || !info || !source.test(info[2]) ||
      lines[1] !== "" || lines[3] !== "") return false;
  const sections = ["## Findings", "## Workflow steps", "## Measurements", "## Provider calls",
                    "## Chat usage", "## Evidence"];
  const headings = lines.slice(1).filter(line => line.includes("#"));
  if (headings.length !== sections.length || headings.some((line, i) => line !== sections[i]) ||
      lines[4] !== sections[0] || lines.at(-9) !== sections.at(-1) || lines.at(-8) !== "") return false;
  // Limit the body to expected rows and reject link markup, HTML, mentions and hidden controls.
  const body = lines.slice(4, -9);
  const row = /^\|.*\|$|^- (?:Alerts|Gaps|Advice|Notes|Assessment threshold \(%\)|\*\*[a-z0-9-]+(?: sample)?\*\*) · /;
  if (body.some(line => /[^a-zA-Z0-9._:+/%*| ·—,#()\x60-]|:\/\/|www\.|GAIT commit/i.test(line) ||
      !(line === "" || sections.includes(line) || line === "No measurements." ||
        line === "A dash indicates unavailable or inapplicable data." || row.test(line)))) {
    return false;
  }
  const fields = ["Run", "Swamp run", "Baseline", "Definition", "Result", "GAIT commit", "Format"];
  const values = lines.slice(-7).map((line, i) => {
    const field = /^- ([A-Za-z ]+) · \x60([^\x60]+)\x60$/.exec(line);
    return field?.[1] === fields[i] ? field[2] : "";
  });
  const [id, swamp, baseline, definition, result, commit, format] = values;
  const uuid = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/;
  const digest = /^[0-9a-f]{64}$/;
  return id === run && (info[1] === "swamp" ? uuid.test(swamp) : swamp === "—") &&
    (baseline === "—" || uuid.test(baseline) || digest.test(baseline)) &&
    digest.test(definition) && digest.test(result) && /^(?:[a-f0-9]{40}|[a-f0-9]{64})$/.test(commit) &&
    format === "netclaw.report.v1";
}

function lookup(config, name, run, structured) {
  const env = process.env;
  if (env.NETCLAW_PROTECTED_ROLE_CONTRACT || env.N2N_PROTECTED_OPERATIONS === "1" ||
      env.NETCLAW_R17_NAMED_EXECUTION === "1") throw Error("Single local operator only");
  const home = owned(env.HOME);
  const state = path.join(home, ".openclaw");
  if ((env.OPENCLAW_STATE_DIR && env.OPENCLAW_STATE_DIR !== state) ||
      (env.NETCLAW_RUNTIME && env.NETCLAW_RUNTIME !== "openclaw")) throw Error("Wrong runtime");
  owned(state);
  const workspace = owned(config.workspace);
  const scripts = owned(path.join(owned(config.checkout), "scripts"));
  const entry = owned(path.join(scripts, "workflow-chat.py"), true);
  const options = {
    cwd: workspace, shell: false, encoding: "utf8", timeout: 20000, maxBuffer: 128 * 1024,
    env: {
      HOME: home, LANG: "C.UTF-8", PATH: "/usr/bin:/bin",
      NETCLAW_RUNTIME: "openclaw", OPENCLAW_STATE_DIR: state,
    },
  };
  return new Promise((resolve, reject) => {
    const args = structured ? ["report", name, run, "--markdown"] : ["receipt", name, run];
    childProcess.execFile("/usr/bin/python3", ["-I", entry, ...args], options,
      (error, stdout, stderr) => {
        if (error || stderr || typeof stdout !== "string" || !stdout.endsWith("\n") ||
            /[\x00-\x09\x0b-\x1f\x7f]|~~~|```/.test(stdout)) {
          reject(Error("Receipt lookup failed"));
          return;
        }
        const lines = stdout.slice(0, -1).split("\n");
        const validate = structured ? validReport : validReceipt;
        if (!validate(lines, name, run)) {
          reject(Error("Incorrect receipt"));
          return;
        }
        resolve(stdout);
      });
  });
}

module.exports = {
  id: "netclaw-studio-receipt",
  name: "NetClaw Studio Receipt",
  register(api) {
    const { checkout, workspace } = api.pluginConfig || {};
    for (const name of ["studio-receipt", "studio-report"]) {
      const structured = name === "studio-report";
      const denied = structured ? "Studio reports require a private administrator webchat." : DENIED;
      const unavailable = structured ? "Report unavailable. Check the saved run and local Studio setup." : UNAVAILABLE;
      api.registerCommand({
        name,
        description: structured ? "Display a verified NetClaw run as a structured Markdown report." :
          "Look up a verified NetClaw composition by name and run UUID.",
        acceptsArgs: true, requireAuth: true, requiredScopes: ["operator.admin"], channels: ["webchat"],
        async handler(ctx) {
          if (!admitted(ctx)) return { text: denied };
          const match = typeof ctx.args === "string" && ARGS.exec(ctx.args);
          if (!match) return { text: "Use /" + name + " NAME RUN_UUID" };
          try {
            const report = await lookup({ checkout, workspace }, match[1], match[2], structured);
            return { text: structured ? report : "```text\n" + report + "```" };
          } catch {
            // Suppress stdout, stderr, arguments and paths on every failure.
            return { text: unavailable };
          }
        },
      });
    }
  },
};
