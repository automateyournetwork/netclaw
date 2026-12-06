import test from "node:test";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { build } from "esbuild";

const require = createRequire(import.meta.url);
const bundle = await build({
  entryPoints: ["src/views/personal-memory.ts"],
  bundle: true,
  write: false,
  platform: "node",
  format: "cjs",
  external: ["vscode"],
});
const row = {
  id: "00000000-0000-4000-8000-000000000207",
  revision: "00000000-0000-4000-8000-000000000208",
  conversation: "00000000-0000-4000-8000-000000000209",
  content: "private finding",
  created: Date.now(),
  expires: Date.now() + 60000,
};
class Cancellation {
  handlers = new Set();
  token = {
    isCancellationRequested: false,
    onCancellationRequested: (fn) => {
      this.handlers.add(fn);
      return { dispose: () => this.handlers.delete(fn) };
    },
  };
  cancel() {
    this.token.isCancellationRequested = true;
    for (const fn of this.handlers) fn();
  }
  dispose() {
    this.handlers.clear();
  }
}
function fixture(window, workspace, memory = row) {
  const calls = [],
    module = { exports: {} },
    root = new Cancellation();
  const api = { window, workspace, CancellationTokenSource: Cancellation };
  new Function("require", "module", "exports", bundle.outputFiles[0].text)(
    (id) => (id === "vscode" ? api : require(id)),
    module,
    module.exports,
  );
  const client = {
    sessionState: { expires_ms: Date.now() + 60000 },
    async workspace(_, command) {
      calls.push(command);
      return command.action === "memory_export"
        ? { schemaVersion: 1, memories: [memory] }
        : { memories: [memory] };
    },
  };
  return {
    calls,
    client,
    cancel: () => root.cancel(),
    run: () =>
      module.exports.openPersonalMemory(client, {}, root.token, () => {}),
  };
}
test("a native save picker that outlives the account cannot export", async () => {
  let saved = false;
  const f = fixture(
    {
      showQuickPick: async (rows) => rows.find((r) => r.id === "export"),
      showSaveDialog: async () => {
        f.cancel();
        return { scheme: "file" };
      },
    },
    {
      fs: {
        writeFile: async () => {
          saved = true;
        },
      },
    },
  );
  await assert.rejects(f.run(), /Reopen personal memory/);
  assert.equal(saved, false);
  assert.deepEqual(f.calls, [{ action: "memory_list" }]);
});
test("an explicit export requests fresh data and writes only the personal memory contract", async () => {
  let saved;
  const f = fixture(
    {
      showQuickPick: async (rows) => rows.find((r) => r.id === "export"),
      showSaveDialog: async () => ({ scheme: "file" }),
    },
    {
      fs: {
        writeFile: async (_, bytes) => {
          saved = JSON.parse(bytes.toString());
        },
      },
    },
    { ...row, internalField: "drop" },
  );
  await f.run();
  assert.deepEqual(saved, { schemaVersion: 1, memories: [row] });
  assert.deepEqual(f.calls, [
    { action: "memory_list" },
    { action: "memory_export" },
  ]);
});
test("an expired memory cancels an open correction input", async () => {
  let calls = 0;
  const until = Date.now() + 40;
  const f = fixture(
    {
      showQuickPick: async (rows) =>
        ++calls === 1 ? rows.find((r) => r.id === row.id) : "Correct memory",
      showInputBox: (_opts, token) =>
        new Promise((resolve) =>
          token.onCancellationRequested(() => resolve(undefined)),
        ),
    },
    {},
    { ...row, created: until - 1000, expires: until },
  );
  await f.run();
  assert.deepEqual(f.calls, [{ action: "memory_list" }]);
});
