// OpenClaw's native dispatch hook runs after channel admission, before the model.
// This private stdio client is never an agent tool. Only message references cross it.
const { createRequire } = require("node:module");
const { readFileSync, existsSync } = require("node:fs");
const { join } = require("node:path");
const ID = "netclaw-network-ops";
const CONFIG = "/run/netclaw-secrets/network-ops.json";
const SDK = "/opt/netclaw/openclaw/node_modules/openclaw/package.json";
const START = /^(?:(?:please|can you|could you|would you|will you)\s+){0,2}(?:run|launch|start|invoke)\s+(?:the\s+)?(?:itential\s+)?netclaw network ops(?:\s+agent)?(?=[\s?:.,!-]|$)/i;
const STATUS = /^(?:status (?:of )?netclaw network ops|netclaw network ops status)[ .?!]*$/i;
const TS = /^[0-9]{10}\.[0-9]{6}$/;

function admission(event, binding) {
  const c = event.ctx || {};
  if (event.isTailDispatch || event.suppressUserDelivery || event.sendPolicy === "deny") return;
  if (c.Provider !== "slack" || c.ChatType !== "channel" || c.InboundEventKind !== "user_request") return;
  if (c.NativeChannelId !== binding.channel || c.GroupSpace !== binding.team || c.SenderId !== binding.owner) return;
  if (c.SenderIsBot || !c.ExplicitlyMentionedBot || c.MentionSource !== "explicit_bot") return;
  if (c.MentionedUserIds?.length !== 1 || c.MentionedUserIds[0] !== binding.bot) return;
  if (c.MessageSids?.length > 1 || c.MessageSidFirst || c.MessageSidLast) return;
  const command = String(c.CommandBody || "").trim().replace(/^[\s,:]+/, "");
  if (!START.test(command) && !STATUS.test(command)) return;
  const thread = c.MessageThreadId || c.ReplyToId || c.MessageSid;
  if (!TS.test(c.MessageSid) || !TS.test(thread) || thread > c.MessageSid) return;
  return { team: c.GroupSpace, channel: c.NativeChannelId, owner: c.SenderId, ts: c.MessageSid, thread };
}

async function connect() {
  const fromGateway = createRequire(SDK);
  const { Client } = fromGateway("@modelcontextprotocol/sdk/client/index.js");
  const { StdioClientTransport } = fromGateway("@modelcontextprotocol/sdk/client/stdio.js");
  const client = new Client({ name: ID, version: "1.0.0" });
  const transport = new StdioClientTransport({
    command: "/opt/netclaw/venvs/n2n/bin/python",
    args: ["-B", "-E", "-s", join(__dirname, "server.py")],
    cwd: __dirname,
    env: { HOME: "/var/lib/netclaw/border", PATH: "/usr/local/bin:/usr/bin:/bin", LANG: "C.UTF-8" },
    stderr: "ignore",
  });
  try {
    await client.connect(transport);
    return client;
  } catch (error) {
    await client.close().catch(() => {});
    throw error;
  }
}

function install(api, binding, open = connect) {
  let connection, timer, stopped = false;
  let serial = Promise.resolve();
  function queue(fn) {
    const result = serial.then(fn);
    serial = result.catch(() => {});
    return result;
  }
  async function call(name, args) {
    if (stopped) return {};
    const client = connection ??= await open();
    try {
      const reply = await client.callTool({ name, arguments: args }, undefined, { timeout: 90000 });
      if (reply.isError || !reply.structuredContent) throw Error("Invalid report receipt");
      return reply.structuredContent;
    } catch {
      connection = undefined;
      await client.close().catch(() => {});
      throw Error("Network Ops connection failed");
    }
  }
  function schedule(ms) {
    if (stopped) return;
    clearTimeout(timer);
    timer = setTimeout(() => queue(check), ms);
    timer.unref?.();
  }
  async function check() {
    try {
      // An idle check touches only the local ledger, including work from a prior process.
      schedule((await call("check_reports", {})).active ? 15000 : 60000);
    } catch {
      api.logger.warn("NetClaw Network Ops status unavailable. Retrying the status check.");
      schedule(60000);
    }
  }
  api.registerService({
    id: ID,
    start() { stopped = false; schedule(1000); },
    async stop() {
      stopped = true;
      clearTimeout(timer);
      await serial;
      await connection?.close().catch(() => {});
      connection = undefined;
    },
  });
  api.on("reply_dispatch", async (event, hooks) => {
    const input = admission(event, binding);
    if (!input || stopped || hooks.abortSignal?.aborted) return;
    let failed = false;
    try {
      const result = await queue(() => call("slack_report", input));
      failed = result.outcome === "verification_unavailable";
      if (result.outcome === "running" || result.outcome === "duplicate") schedule(1500);
    } catch {
      failed = true;
      schedule(15000); // Check existing receipts only. Never resend a launch request.
    }
    if (failed) {
      api.logger.warn("Network Ops request could not be confirmed. No automatic launch retry.");
      try {
        const adapter = await api.runtime.channel.outbound.loadAdapter("slack");
        await adapter.sendText({ cfg: hooks.cfg, accountId: event.ctx.AccountId,
          to: "channel:" + input.channel, threadId: input.thread, replyToId: input.thread,
          text: "I couldn’t confirm the Network Ops request. Check Agent Sessions before retrying." });
      } catch { api.logger.warn("Network Ops could not deliver the thread status."); }
    }
    hooks.recordProcessed("completed", { reason: ID });
    hooks.markIdle("message_completed");
    return { handled: true, queuedFinal: false, counts: hooks.dispatcher.getQueuedCounts() };
  }, { priority: 100 });
}

module.exports = {
  id: ID, name: "NetClaw Network Ops",
  register(api) {
    if (!existsSync(CONFIG)) return;
    const binding = JSON.parse(readFileSync(CONFIG, "utf8"));
    install(api, binding);
  },
  admission, install, connect,
};
