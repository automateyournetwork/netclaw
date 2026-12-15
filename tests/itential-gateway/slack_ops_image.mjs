// Run in a disconnected Gateway image as described in spec 230 verification.
// Resolve OpenClaw SDK imports for the separately installed Slack adapter.
import assert from "node:assert/strict";
import { createRequire, registerHooks } from "node:module";
import { readdirSync, readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const oc = "/opt/netclaw/openclaw/node_modules/openclaw";
const adapter = "/opt/netclaw/openclaw-plugins/node_modules/@openclaw/slack/dist";
const gateway = createRequire(oc + "/package.json");
registerHooks({
  resolve(name, context, next) {
    if (name.startsWith("openclaw/"))
      return next(name, { ...context, parentURL: pathToFileURL(oc + "/package.json").href });
    return next(name, context);
  },
});
const bundle = readdirSync(adapter).find((f) => /^pipeline\.runtime-.*\.js$/.test(f));
assert.ok(bundle);
const { prepareSlackMessage } = await import(adapter + "/" + bundle);
const { resolveChannelMessageSourceReplyDeliveryMode } = await import(
  "openclaw/plugin-sdk/channel-outbound"
);
const plugin = gateway("/opt/netclaw/source/mcp-servers/netclaw-border-mcp/slack_ops/index.js");
const b = { team: "T00000001", channel: "C00000001", owner: "U00000001", bot: "U00000002" };
const ts = Math.floor(Date.now() / 1000) - 2 + ".123456";
const channels = { [b.channel]: { enabled: true, requireMention: true } };
const config = {
  enabled: true,
  groupPolicy: "allowlist",
  dmPolicy: "pairing",
  mode: "socket",
  channels,
};
const cfg = { channels: { slack: config }, messages: { ackReaction: "" } };
const account = { accountId: "default", enabled: true, config };
const ctx = {
  cfg,
  accountId: account.accountId,
  botUserId: b.bot,
  teamId: b.team,
  defaultRequireMention: true,
  channelHistories: new Map(),
  historyLimit: 0,
  channelsConfig: channels,
  channelsConfigKeys: Object.keys(channels),
  resolveChannelName: async () => ({ name: "example", type: "channel" }),
  resolveUserName: async () => ({ name: "Operator" }),
  isChannelAllowed: ({ channelId }) => channelId === b.channel,
  app: { client: { conversations: { replies: async () => ({ ok: true, messages: [] }) } } },
  logger: console,
};
const question =
  "Could you run the NetClaw Network Ops agent ? Please share the link to Work Center when a review is ready.";
async function request(text, thread, source = "app_mention", user = b.owner) {
  const message = {
    type: source,
    user,
    team: b.team,
    channel: b.channel,
    channel_type: "channel",
    ts: thread ? Number.parseInt(ts) + 1 + ".000002" : ts,
    thread_ts: thread,
    text: "<@" + b.bot + "> " + text,
  };
  const prepared = await prepareSlackMessage({
    ctx,
    account,
    message,
    opts: { source, wasMentioned: true },
  });
  assert.ok(prepared);
  const event = { ctx: prepared.ctxPayload };
  event.suppressUserDelivery =
    resolveChannelMessageSourceReplyDeliveryMode({ cfg, ctx: event.ctx }) === "message_tool_only";
  return event;
}
const top = await request(question);
assert.deepEqual(plugin.admission(top, b), {
  team: b.team,
  owner: b.owner,
  channel: b.channel,
  thread: ts,
  ts,
});
console.log("Native app_mention -> verified top level command");
assert.deepEqual(
  plugin.admission(await request(question, undefined, "message"), b),
  plugin.admission(top, b),
);
console.log("Native message event and app mention map to the same receipt");
const status = await request("NetClaw Network Ops status", ts);
assert.equal(plugin.admission(status, b).thread, ts);
console.log("Native threaded status -> original conversation");
assert.equal(plugin.admission(await request("What's in the lab?"), b), undefined);
assert.equal(
  plugin.admission(await request(question, undefined, "app_mention", "U00000003"), b),
  undefined,
);
console.log("Ordinary conversation and unbound users bypass the launch path");

// Use the same MCP transport and private server with only synthetic HTTP services.
// No Slack, Itential or model credentials are mounted in this test.
const fixture = readFileSync(new URL("./slack_ops_image_worker.py", import.meta.url), "utf8");
const { Client } = gateway("@modelcontextprotocol/sdk/client/index.js");
const { StdioClientTransport } = gateway("@modelcontextprotocol/sdk/client/stdio.js");

let dispatch,
  service,
  worker,
  warned = 0,
  outcomes = [];
const api = {
  registerService: (s) => (service = s),
  on: (k, fn) => {
    assert.equal(k, "reply_dispatch");
    dispatch = fn;
  },
  logger: {
    warn: () => {
      warned++;
    },
  },
};
const hooks = {
  dispatcher: { getQueuedCounts: () => ({}) },
  recordProcessed: () => {},
  markIdle: () => {},
};
plugin.install(api, b, async () => {
  worker = new Client({ name: "integration-test", version: "1" });
  await worker.connect(
    new StdioClientTransport({
      command: "/opt/netclaw/venvs/n2n/bin/python",
      args: ["-E", "-s", "-B", "-c", fixture, JSON.stringify(b), ts, question],
      cwd: "/opt/netclaw/source/mcp-servers/netclaw-border-mcp/slack_ops",
      env: { HOME: "/tmp", PATH: "/usr/local/bin:/usr/bin:/bin", LANG: "C.UTF-8" },
    }),
  );
  return {
    callTool: async (...args) => {
      const result = await worker.callTool(...args);
      outcomes.push(result.structuredContent?.outcome);
      return result;
    },
    close: () => worker.close(),
  };
});
const poll = async () =>
  (await worker.callTool({ name: "check_reports", arguments: {} })).structuredContent.active;
try {
  assert.ok((await dispatch(top, hooks)).handled);
  assert.ok((await dispatch(await request(question, undefined, "message"), hooks)).handled);
  assert.deepEqual(outcomes, ["running", "duplicate"]);
  assert.ok(await poll());
  assert.ok((await dispatch(status, hooks)).handled);
  assert.equal(await poll(), false);
  const receipts = JSON.parse(readFileSync("/tmp/receipts.json", "utf8"));
  assert.equal(receipts.starts, 1);
  assert.equal(receipts.messages.length, 4);
  assert.match(receipts.messages[0], /Started NetClaw Network Ops/);
  assert.ok(
    receipts.messages[1].includes(
      "https://fixture.example.org/work-center/#/00000000-0000-4000-8000-000000000005",
    ),
  );
  assert.equal(receipts.messages[2], receipts.messages[1]);
  assert.ok(receipts.messages[3].includes("finished."));
  assert.equal(warned, 0);
  console.log(
    "PASS native Slack preparation -> pre-model hook -> real private stdio MCP -> HTTP fixtures: 1 confirmed start, 1 duplicate suppressed, 1 review link + threaded status lookup + finish",
  );
} finally {
  await service.stop();
}
