"use strict";

// An explicit webchat command. No tools, model callbacks or delivery adapters.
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

function lookup(config, name, run) {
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
    childProcess.execFile("/usr/bin/python3", ["-I", entry, "receipt", name, run], options,
      (error, stdout, stderr) => {
        if (error || stderr || typeof stdout !== "string" || !stdout.endsWith("\n") ||
            /[\x00-\x09\x0b-\x1f\x7f]|~~~|```/.test(stdout)) {
          reject(Error("Receipt lookup failed"));
          return;
        }
        const lines = stdout.slice(0, -1).split("\n");
        const commit = /^GAIT commit (?:[a-f0-9]{40}|[a-f0-9]{64}) · operation ([0-9a-f-]+)$/.exec(lines.at(-1));
        if (commit?.[1] !== run || !lines[0].endsWith(" · run " + run) ||
            !lines[1]?.startsWith(name + " v") ||
            lines.filter(line => line.includes("GAIT commit ")).length !== 1) {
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
    api.registerCommand({
      name: "studio-receipt",
      description: "Look up a verified NetClaw composition by name and run UUID.",
      acceptsArgs: true, requireAuth: true, requiredScopes: ["operator.admin"], channels: ["webchat"],
      async handler(ctx) {
        if (!admitted(ctx)) return { text: DENIED };
        const match = typeof ctx.args === "string" && ARGS.exec(ctx.args);
        if (!match) return { text: "Use /studio-receipt NAME RUN_UUID" };
        try {
          const report = await lookup({ checkout, workspace }, match[1], match[2]);
          return { text: "```text\n" + report + "```" };
        } catch {
          // Suppress stdout, stderr, arguments and paths on every failure.
          return { text: UNAVAILABLE };
        }
      },
    });
  },
};
