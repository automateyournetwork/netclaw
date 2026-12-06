import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { build } from "esbuild";

const require = createRequire(import.meta.url);
const bundle = await build({
  entryPoints: ["src/views/team-knowledge.ts"],
  bundle: true,
  write: false,
  platform: "node",
  format: "cjs",
  external: ["vscode"],
});
const entry = {
  id: "00000000-0000-4000-8000-000000000208",
  digest: "a".repeat(64),
  title: "Campus ISE",
  summary: "A scoped finding",
  recommendation: "private remedy",
};
function open(transport) {
  let receive, dispose, cancel;
  const listener = { dispose() {} };
  const webview = {
    html: "",
    onDidReceiveMessage(fn) {
      receive = fn;
      return listener;
    },
  };
  const panel = {
    webview,
    onDidDispose(fn) {
      dispose = fn;
      return listener;
    },
    dispose() {
      dispose?.();
    },
  };
  const token = {
    onCancellationRequested(fn) {
      cancel = fn;
      return listener;
    },
    isCancellationRequested: false,
  };
  const vscode = {
    window: { createWebviewPanel: () => panel },
    ViewColumn: { Active: 1 },
  };
  const module = { exports: {} };
  new Function("require", "module", "exports", bundle.outputFiles[0].text)(
    (id) => (id === "vscode" ? vscode : require(id)),
    module,
    module.exports,
  );
  const client = {
    sessionState: { expires_ms: Date.now() + 60000 },
    workspace: (_, body) => transport(body),
  };
  const running = module.exports.openTeamKnowledge(client, {}, token, () => {});
  return {
    webview,
    close: async () => {
      cancel();
      await running;
    },
    send: async (action, fields = {}, id = entry.id) => {
      const generation = JSON.parse(
        webview.html.match(/api\.postMessage\(\{generation:("[^"]+")/)[1],
      );
      await receive({ generation, action, fields, id });
    },
  };
}
test("a changed assigned digest cannot authorize a native review decision", async () => {
  const calls = [];
  const f = open(async (body) => {
    calls.push(body.action);
    return {
      entries: [
        {
          ...entry,
          digest: calls.length <= 2 ? entry.digest : "b".repeat(64),
        },
      ],
    };
  });
  try {
    await f.send("inbox");
    await f.send("open");
    assert.match(f.webview.html, /private remedy/);
    await f.send("approve");
    assert.deepEqual(calls, [
      "knowledge_inbox",
      "knowledge_inbox",
      "knowledge_inbox",
    ]);
    assert.match(f.webview.html, /This assigned review changed/);
  } finally {
    await f.close();
  }
});
test("a search or stale verification response cannot reveal an attached remedy", async () => {
  const f = open(async (body) =>
    body.action === "knowledge_search"
      ? { entries: [entry] }
      : { verified: true, stale: true, recommendation: entry.recommendation },
  );
  try {
    await f.send("search", { query: "radius" });
    await f.send("open");
    assert.doesNotMatch(f.webview.html, /private remedy/);
    await f.send("verify");
    assert.doesNotMatch(f.webview.html, /private remedy/);
  } finally {
    await f.close();
  }
});
