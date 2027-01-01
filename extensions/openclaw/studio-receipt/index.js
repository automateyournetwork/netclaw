"use strict";

// Private webchat commands. No model callbacks, shell evaluation or delivery adapters.
const childProcess = require("node:child_process");
const fs = require("node:fs");
const path = require("node:path");

const NAME = /^[a-z][a-z0-9-]{0,47}$/;
const VERSION = /^v[1-9][0-9]{0,7}$/;
const RUN_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/;
const SOURCES = new Map([
  ["ops", "REVIEWED OPERATIONS"], ["cml", "READ-ONLY CML"],
  ["mcp", "READ-ONLY CML MCP + pyATS MCP / SSH"],
  ...["healthy", "down", "busy", "missing", "gap"].map(scenario => [scenario, "SYNTHETIC " + scenario]),
]);
const COMMANDS = {
  receipt: ["NAME RUN_UUID", "Look up the original verified NetClaw receipt."],
  report: ["NAME RUN_UUID", "Display a verified NetClaw run as a structured Markdown report."],
  run: ["NAME vN native|swamp SOURCE", "Run an approved NetClaw version once and return its verified report."],
  history: ["NAME [vN] [LIMIT]", "Show the latest verified NetClaw runs, newest first."],
  compare: ["NAME vN [PAIRS]", "Compare adjacent native and Swamp runs of one version."],
  usage: ["NAME [vN] [LIMIT]", "Show verified token usage and execution time by engine."],
  schedule: ["help", "Schedule a saved NetClaw workflow with OpenClaw cron or manage existing schedules."],
  studio: ["run NAME vN with native|swamp on SOURCE or /studio show history for NAME vN",
           "Run a saved version or show its history using an explicit phrase without a model turn."],
};
const UNAVAILABLE = {
  schedule: "Schedule unconfirmed. Check /studio-schedule list and OpenClaw cron before retrying.",
  receipt: "Receipt unavailable. Check the saved run and local Studio setup.",
  report: "Report unavailable. Check the saved run and local Studio setup.",
  history: "History unavailable. Check the saved name, version and local Studio setup.",
  usage: "Usage unavailable. Check the saved name, version and local Studio setup.",
  compare: "Comparison unavailable. Check history for adjacent native and Swamp pairs of one version and source.",
};

const SCHEDULE_HELP = [
  "OpenClaw cron · private reports · no model turn",
  "/studio-schedule create NAME vN native|swamp SOURCE daily HH:MM IANA_ZONE",
  "/studio-schedule create NAME vN native|swamp SOURCE once YYYY-MM-DDTHH:MM:SSZ",
  "Use a saved version and its source. Daily uses a 24-hour clock, e.g. 07:00 America/Toronto.",
  "Choose a UTC time at least 60 seconds ahead for one run. Keep the GAIT workspace active.",
  "/studio-schedule list",
  "/studio-schedule show SCHEDULE_UUID",
  "/studio-schedule remove SCHEDULE_UUID",
  "Removal stops future starts and keeps reports. Use show to find the run UUID.",
].join("\n");
const INSTANT = /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$/;
function scheduleRequest(parts) {
  const [action, ...args] = parts;
  if (action === "list" && !args.length ||
      ["show", "remove"].includes(action) && args.length === 1 && RUN_ID.test(args[0])) {
    return { verb: "schedule", action, id: args[0], argv: ["manage", ...parts] };
  }
  if (action !== "create" || !parse("run", args.slice(0, 4).join(" "))) return null;
  const [, , , , type, time, zone] = args;
  const once = args.length === 6 && type === "once" && INSTANT.test(time);
  const daily = args.length === 7 && type === "daily" && /^(?:[01]\d|2[0-3]):[0-5]\d$/.test(time) &&
    zone.length <= 64 && /^(?:UTC|[A-Za-z]+(?:\/[A-Za-z0-9_+-]+){1,3})$/.test(zone);
  if (!once && !daily) return null;
  return { verb: "schedule", action, argv: ["manage", ...parts] };
}

// Render only validated fields. Never relay diagnostics or other gateway jobs to chat.
function scheduleReply(stdout, request) {
  const { status, items, error, id } = JSON.parse(stdout);
  const errors = new Map([
    ["time", "Check the time and IANA zone. One-time runs need a valid UTC time at least 60 seconds ahead."],
    ["workflow", "Check the saved version, source, approvals and engine. Only repeatable workflows can be scheduled."],
    ["unknown", "Unknown Studio schedule. Use /studio-schedule list to find the schedule UUID."],
    ["limit", "Studio retains up to 20 schedules. Remove a finished schedule before creating another."],
  ]);
  if (errors.has(error)) return errors.get(error);
  if (request.action === "remove" && status === "removed" && id === request.id) {
    return "Removed Studio schedule " + id + ". Future starts stopped. In-flight runs and saved reports are retained.";
  }
  const heading = new Map([["created", "Created Studio schedule"], ["existing", "Already registered"],
    ["list", "Studio schedules"], ["show", "Studio schedule"]]);
  if (!heading.has(status) || (request.action === "create" ? !["created", "existing"].includes(status)
      : request.action !== status) || !Array.isArray(items) || items.length > 20 ||
      (status !== "list" && items.length !== 1)) throw Error();
  if (!items.length) return "No Studio schedules. Use /studio-schedule help to create one.";
  const lines = [heading.get(status) + " · OpenClaw cron · no model turn"];
  for (const item of items) {
    const { id, args, when, state, next, slot, run } = item;
    const check = scheduleRequest(["create", ...args, ...when]);
    if (!RUN_ID.test(id) || (request.id && request.id !== id) || !check ||
        args.length !== 4 || [...args, ...when].some(x => typeof x !== "string" || /\s/.test(x)) ||
        (request.action === "create" && check.argv.join(" ") !== request.argv.join(" ")) ||
        !["pending", "active", "queued", "running", "unlinked", "disabled", "unconfirmed", "completed", "removing"].includes(state) ||
        (next !== null && !INSTANT.test(next)) || (slot !== null && !INSTANT.test(slot)) ||
        (run !== null && (!slot || !RUN_ID.test(run)))) throw Error();
    lines.push("", "Schedule " + id + " · " + state, args.join(" ") + " · " + when.join(" "));
    if (next || !["queued", "running"].includes(state)) lines.push("Next UTC · " + (next ?? "none"));
    if (slot) lines.push((state === "running" ? "Current slot · " : "Last slot · ") + slot);
    if (run && state === "queued") lines.push("These commands open the previous slot.");
    if (run) lines.push("/studio-report " + args[0] + " " + run, "/studio-receipt " + args[0] + " " + run);
    if (["pending", "unlinked", "unconfirmed", "removing"].includes(state)) {
      lines.push("Check OpenClaw cron and /studio-history " + args[0] + " " + args[1] + " before retrying.");
    }
    if (status !== "list") lines.push("/studio-schedule show " + id, "/studio-schedule remove " + id);
  }
  lines.push("", "Reports stay private. Removal keeps history and GAIT evidence.");
  return lines.join("\n");
}

function within(value, limit) {
  return /^[1-9][0-9]?$/.test(value) && Number(value) <= limit;
}

// Only explicit positional requests. Never forward a free-form command line or CLI flags.
function parse(verb, args) {
  if (verb === "studio") {
    // Do not infer defaults or forward unrecognized input to a model.
    if (typeof args !== "string" || args.length > 120 || /[^a-zA-Z0-9 -]/.test(args)) return null;
    const words = args.split(" ");
    if (words.length === 7 && ["run", "rerun"].includes(words[0].toLowerCase()) &&
        words[3] === "with" && words[5] === "on") {
      return parse("run", [words[1], words[2], words[4], words[6]].join(" "));
    }
    if (words.length === 5 && words[0].toLowerCase() === "show" && words[1] === "history" &&
        words[2] === "for" && VERSION.test(words[4])) {
      return parse("history", words.slice(3).join(" "));
    }
    return null;
  }
  if (verb === "schedule") {
    if (typeof args !== "string" || args.length > 192 || /[^a-zA-Z0-9_+:/ -]/.test(args)) return null;
    return scheduleRequest(args.split(" "));
  }
  if (typeof args !== "string" || args.length > 120) return null;
  const [name, ...rest] = args.split(" ");
  if (!NAME.test(name)) return null;
  const [first, second, third] = rest;
  if (verb === "run") {
    if (rest.length !== 3 || !VERSION.test(first) || !["native", "swamp"].includes(second) ||
        !SOURCES.has(third)) return null;
    return { verb, name, version: first, engine: second, source: third, argv: ["_run", name, ...rest] };
  }
  if (verb === "receipt" || verb === "report") {
    if (rest.length !== 1 || !RUN_ID.test(first)) return null;
    const argv = [verb, name, first];
    if (verb === "report") argv.push("--markdown");
    return { verb, name, run: first, argv };
  }
  if (verb === "compare") {
    const pairs = second ?? "1";
    if (rest.length > 2 || !VERSION.test(first) || !within(pairs, 50)) return null;
    return { verb, name, version: first, pairs,
      argv: ["compare", name, first, "--pairs", pairs, "--markdown"] };
  }
  const version = VERSION.test(first) ? first : undefined;
  const limit = (version ? second : first) ?? "10";
  if (rest.length > (version ? 2 : 1) || !within(limit, 20)) return null;
  return { verb, name, version, limit: Number(limit), argv: [verb, name, ...rest] };
}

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

function validReport(lines, { name, run, version, engine, source }) {
  // The local runner verifies GAIT. Validate the single document before displaying live Markdown.
  const title = /^# ([a-z][a-z0-9-]{0,47}) (v[1-9][0-9]{0,7}) · (?:HEALTHY|WARNING|INCOMPLETE|CRITICAL)$/;
  const meta = /^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+00:00 · (native|swamp) · ([A-Za-z /+-]+) · \d+(?:\.\d+)? ms$/;
  const head = title.exec(lines[0]);
  const info = meta.exec(lines[2]);
  if (head?.[1] !== name || !info || !Array.from(SOURCES.values()).includes(info[2]) ||
      (version && (head[2] !== version || info[1] !== engine || info[2] !== SOURCES.get(source))) ||
      lines[1] !== "" || lines[3] !== "") return false;
  // An explicit execution must be the verified direct-command projection, never
  // a relay result with model counters or a transcript score.
  if (engine) {
    const usage = lines.indexOf("## Chat usage");
    if (!lines.some(line => line.startsWith("- Notes · ") &&
        line.endsWith("Direct Studio command. No model turn to measure.")) ||
        usage < 0 || lines[usage + 4] !== "| — | — | — | — | — | — | — |" ||
        lines[usage + 8] !== "| — | — | — | — |") return false;
  }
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
  return RUN_ID.test(id) && (!run || id === run) && (info[1] === "swamp" ? uuid.test(swamp) : swamp === "—") &&
    (baseline === "—" || uuid.test(baseline) || digest.test(baseline)) &&
    digest.test(definition) && digest.test(result) && /^(?:[a-f0-9]{40}|[a-f0-9]{64})$/.test(commit) &&
    format === "netclaw.report.v1";
}

function validComparison(lines, { name, version, pairs }) {
  const meta = /^Adjacent pairs · (\d+) · ([a-z]+) · Native first (\d+) · Swamp first (\d+)$/.exec(lines[2]);
  if (lines[0] !== "# " + name + " " + version + " · Native and Swamp" || lines[1] || lines[3] ||
      !meta || meta[1] !== pairs ||
      !SOURCES.has(meta[2]) || Number(meta[3]) + Number(meta[4]) !== Number(pairs) ||
      !/^Saved definition · \x60[a-f0-9]{64}\x60$/.test(lines[4])) return false;
  const sections = ["## Outcomes", "## Chat accuracy", "## Timing and usage", "## Interpretation"];
  if (lines.slice(1).filter(line => line.includes("#")).join("\n") !== sections.join("\n") ||
      lines[6] !== sections[0] || !lines.some(line => line.startsWith("| Workflow (ms) | " + pairs + " |")) ||
      !lines.some(line => line.startsWith("| Total tokens | ")) ||
      !lines.at(-1).endsWith("the number of failed attempts outside this selection.")) return false;
  return lines.slice(5).every(line => !/[^a-zA-Z0-9 .,:+%()|/—·Δ#-]|:\/\/|www\./i.test(line) &&
    (line === "" || sections.includes(line) || /^\|.*\|$/.test(line) ||
     /^- (?:Same status|Same result digest|Pairs with different results) · /.test(line) ||
     /^(?:Each check |Each row |Cached share |Pairs follow |The selected records )/.test(line)));
}

function validTimeline(lines, { verb, name, version, limit }) {
  const summary = /^(All versions|v[1-9][0-9]{0,7}) · ([1-9][0-9]?) runs? · newest first · GAIT verified$/.exec(lines[1]);
  if (lines[0] !== "Studio " + verb + " · " + name || !summary || summary[1] !== (version ?? "All versions") ||
      Number(summary[2]) > limit || lines.some(line => /[^a-zA-Z0-9 .,:+%()/—·-]|:\/\/|www\./i.test(line))) return false;
  let cursor = 2;
  if (verb === "usage" && lines[cursor++] !== "Tokens · cached input / uncached input / output / total") return false;
  const ids = new Set();
  const engines = new Set();
  for (let i = 0; i < Number(summary[2]); i++) {
    if (lines[cursor++] !== "") return false;
    const parts = lines[cursor++]?.split(" · ");
    if (parts?.length !== 5 || !RUN_ID.test(parts[0]) || ids.has(parts[0]) || !VERSION.test(parts[1]) ||
        (version && parts[1] !== version) || !["native", "swamp"].includes(parts[2]) || !SOURCES.has(parts[3]) ||
        !["HEALTHY", "WARNING", "INCOMPLETE", "CRITICAL"].includes(parts[4])) return false;
    ids.add(parts[0]);
    engines.add(parts[2]);
    if (!lines[cursor++]?.includes("workflow ")) return false;
  }
  if (verb === "history") return cursor === lines.length;
  if (lines[cursor++] !== "" || lines[cursor++] !== "Engine totals · measured tokens only") return false;
  for (const engine of ["native", "swamp"]) {
    if (!engines.has(engine)) continue;
    const counts = /^(native|swamp) · \d+ measured · \d+ direct · \d+ unknown$/.exec(lines[cursor++]);
    if (counts?.[1] !== engine || !/^(?:\d+|—)(?: \/ (?:\d+|—)){3}$/.test(lines[cursor++])) return false;
  }
  return cursor === lines.length;
}

function validOutput(lines, request) {
  switch (request.verb) {
    case "receipt": return validReceipt(lines, request.name, request.run);
    case "report":
    case "run": return validReport(lines, request);
    case "compare": return validComparison(lines, request);
    case "history":
    case "usage": return validTimeline(lines, request);
    default: return false;
  }
}

function execute(config, request) {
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
  const schedule = request.verb === "schedule";
  const entry = owned(path.join(scripts, schedule ? "workflow-schedule.py" : "workflow-chat.py"), true);
  if (schedule && (workspace !== path.join(state, "workspace") || !owned(config.openclawBinDir))) {
    throw Error("Check schedule setup");
  }
  const options = {
    cwd: workspace, shell: false, encoding: "utf8", maxBuffer: 128 * 1024,
    // Leave room for every step in a guarded Swamp graph plus GAIT verification.
    timeout: request.verb === "run" ? 2400000 : schedule ? 60000 : 20000,
    env: {
      HOME: home, LANG: "C.UTF-8", PATH: "/usr/bin:/bin",
      NETCLAW_RUNTIME: "openclaw", OPENCLAW_STATE_DIR: state,
    },
  };
  if (request.verb === "run") {
    if (workspace !== path.join(state, "workspace")) throw Error("Wrong workspace");
    if (request.engine === "swamp") {
      options.env.SWAMP_NO_TELEMETRY = "1";
      if (config.swampBinDir !== undefined) {
        const bin = owned(config.swampBinDir);
        if (/[:\x00-\x1f\x7f]/.test(bin)) throw Error("Invalid PATH entry");
        const cli = owned(path.join(bin, "swamp"), true);
        fs.accessSync(cli, fs.constants.X_OK);
        options.env.PATH += ":" + bin;
      }
    }
  }
  return new Promise((resolve, reject) => {
    childProcess.execFile("/usr/bin/python3", ["-I", entry, ...request.argv], options,
      (error, stdout, stderr) => {
        if (error || stderr || typeof stdout !== "string" || !stdout.endsWith("\n") ||
            /[\x00-\x09\x0b-\x1f\x7f]|~~~|```/.test(stdout) ||
            (!schedule && !validOutput(stdout.slice(0, -1).split("\n"), request))) {
          reject(Error("Studio command failed"));
          return;
        }
        try {
          resolve(schedule ? scheduleReply(stdout, request) + "\n" : stdout);
        } catch {
          reject(Error("Invalid schedule response"));
        }
      });
  });
}

module.exports = {
  id: "netclaw-studio-receipt",
  name: "NetClaw Workflow Studio",
  register(api) {
    const config = api.pluginConfig || {};
    let running = false;
    for (const [command, [usage, description]] of Object.entries(COMMANDS)) {
      const name = command === "studio" ? command : "studio-" + command;
      api.registerCommand({
        name, description,
        acceptsArgs: true, requireAuth: true, requiredScopes: ["operator.admin"], channels: ["webchat"],
        async handler(ctx) {
          const request = parse(command, ctx?.args);
          const verb = request?.verb ?? command;
          const run = verb === "run";
          const schedule = verb === "schedule";
          if (!admitted(ctx) || ((run || schedule) && (ctx.agentId !== "main" || !ctx.sessionKey))) {
            return { text: "Studio commands require a private administrator webchat." };
          }
          if (run && config.enableRun !== true) return { text: "Studio execution is disabled on this gateway." };
          if (schedule && (config.enableRun !== true || config.enableSchedule !== true)) {
            return { text: "Studio scheduling is disabled. Check enableRun and enableSchedule." };
          }
          if (schedule && (!ctx.args || ctx.args === "help")) return { text: SCHEDULE_HELP };
          if (!request) return { text: "Use /" + name + " " + usage };
          // Never queue, retry or race a second execution. Readers remain independent.
          if (run && running) return { text: "A Studio run is in progress. No second run was started." };
          if (run) running = true;
          try {
            const result = await execute(config, request);
            return { text: ["receipt", "history", "usage", "schedule"].includes(verb) ?
              "```text\n" + result + "```" : result };
          } catch {
            // Never expose partial output, unverified reports, paths or child diagnostics.
            return { text: run ?
              `Run unconfirmed. Check /studio-history ${request.name} ${request.version} 2 before retrying.` :
              UNAVAILABLE[verb] };
          } finally {
            if (run) running = false;
          }
        },
      });
    }
  },
};
