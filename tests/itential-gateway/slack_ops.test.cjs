const { test } = require("node:test");
const assert = require("node:assert/strict");
const plugin = require("../../mcp-servers/netclaw-border-mcp/slack_ops/index.js");
const b = { team: "T00000001", channel: "C00000001", owner: "U00000001", bot: "U00000002" };
const ts = "1790000001.000100";
function event(overrides = {}) {
  return {
    ctx: {
      Provider: "slack",
      ChatType: "channel",
      InboundEventKind: "user_request",
      NativeChannelId: b.channel,
      GroupSpace: b.team,
      SenderId: b.owner,
      MessageSid: ts,
      ExplicitlyMentionedBot: true,
      MentionSource: "explicit_bot",
      MentionedUserIds: [b.bot],
      AccountId: "default",
      CommandBody:
        "Can you run the NetClaw Network Ops agent ? Can you give me the link to Work Center?",
      Body: "This earlier conversation must stay private",
      ...overrides,
    },
  };
}
test("only references from an explicit, original human request enter the private MCP", () => {
  const accepted = { team: b.team, channel: b.channel, owner: b.owner, ts, thread: ts };
  assert.deepEqual(plugin.admission(event(), b), accepted);
  const thread = "1790000000.123456";
  assert.deepEqual(plugin.admission(event({ MessageThreadId: thread, ReplyToId: ts }), b), {
    ...accepted,
    thread,
  });
  assert.deepEqual(
    plugin.admission(event({ CommandBody: "NetClaw Network Ops status", ReplyToId: thread }), b),
    { ...accepted, thread },
  );
  for (const c of [
    { ChatType: "direct" },
    { GroupSpace: undefined },
    { GroupSpace: "T00000002" },
    { NativeChannelId: "C00000003" },
    { SenderId: "U00000003" },
    { SenderIsBot: true },
    { MessageSids: [ts, thread] },
    { MessageSid: undefined },
    { MentionedUserIds: [] },
    { MentionedUserIds: [b.bot, "U00000003"] },
    { MentionSource: "implicit_thread" },
    { ExplicitlyMentionedBot: false },
    { InboundEventKind: "room_event" },
    { CommandBody: "what is netclaw network ops?" },
    { CommandBody: "I heard: run NetClaw Network Ops" },
    { Provider: "discord" },
    { MessageThreadId: "thread" },
  ])
    assert.equal(plugin.admission(event(c), b), undefined);
  for (const x of [{ sendPolicy: "deny" }, { isTailDispatch: true }, { suppressUserDelivery: true }])
    assert.equal(plugin.admission({ ...event(), ...x }, b), undefined);
});
function fixture(callTool) {
  const calls = [],
    notices = [];
  let service, handler;
  const api = {
    logger: { warn: () => {} },
    registerService(s) {
      service = s;
    },
    on(h, f) {
      assert.equal(h, "reply_dispatch");
      handler = f;
    },
    runtime: {
      channel: { outbound: { loadAdapter: async () => ({ sendText: async (o) => notices.push(o) }) } },
    },
  };
  const hooks = {
    dispatcher: {
      getQueuedCounts() {
        return { final: 0 };
      },
    },
    recordProcessed() {},
    markIdle() {},
    cfg: {},
  };
  plugin.install(api, b, async () => ({
    callTool: async (o) => {
      calls.push(o);
      return callTool(o);
    },
    close: async () => {},
  }));
  return { service, handler, hooks, calls, notices };
}
test("ordinary chat keeps normal routing, report requests stop before the model", async () => {
  const { service, handler, hooks, calls } = fixture(() => ({
    structuredContent: { outcome: "running" },
  }));
  assert.equal(await handler(event({ CommandBody: "help" }), hooks), undefined);
  assert.equal(await handler(event(), { ...hooks, abortSignal: { aborted: true } }), undefined);
  assert.equal((await handler(event(), hooks)).handled, true);
  assert.equal(calls.length, 1);
  assert.equal(calls[0].name, "slack_report");
  assert.deepEqual(Object.keys(calls[0].arguments).sort(), ["channel", "owner", "team", "thread", "ts"]);
  await service.stop();
});
test("uncertain starts never fall through or retry and errors stay in-thread", async () => {
  const { service, handler, hooks, calls, notices } = fixture(() => {
    throw Error("never forward this");
  });
  const thread = "1790000000.123456";
  assert.equal((await handler(event({ MessageThreadId: thread }), hooks)).handled, true);
  assert.equal(calls.length, 1);
  assert.equal(notices.length, 1);
  assert.equal(notices[0].to, "channel:" + b.channel);
  assert.equal(notices[0].replyToId, thread);
  assert.equal(notices[0].threadId, thread);
  assert.equal(notices[0].text.includes("never forward"), false);
  await service.stop();
});
