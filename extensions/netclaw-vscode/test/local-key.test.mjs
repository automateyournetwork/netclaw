// Spec 209 FR-004 / G12: the VS Code client authenticates to the local HUD.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import http from "node:http";
import { once } from "node:events";
import { load } from "./load.mjs";

const { HudClient, readLocalHudKey } = await load("src/client/hud.ts");
const ID = "7d0c2a8e-1b7f-4a7e-9f0e-3c4d5e6f7a8b";
const KEY = "a".repeat(64);

function home(t, value = { schemaVersion: 1, installationId: ID, key: KEY }, mode = 0o600) {
  const root = fs.mkdtempSync(path.join(os.tmpdir(), "vscode-local-key-"));
  t.after(() => fs.rmSync(root, { recursive: true, force: true }));
  fs.mkdirSync(path.join(root, "netclaw-hud"), { mode: 0o700 });
  const file = path.join(root, "netclaw-hud", "local-access.json");
  fs.writeFileSync(file, JSON.stringify(value), { mode });
  fs.chmodSync(file, mode);
  return { root, file };
}

test("reads only an owner-private key for the expected installation", (t) => {
  const { root, file } = home(t);
  const env = { HOME: os.tmpdir(), XDG_CONFIG_HOME: path.join(root, "none"), NETCLAW_LOCAL_HUD_HOMES: root };
  assert.equal(readLocalHudKey(ID, env), KEY);
  assert.equal(readLocalHudKey("b0b0b0b0-0000-4000-8000-000000000000", env), undefined);
  assert.equal(readLocalHudKey(undefined, env), undefined);
  fs.chmodSync(file, 0o644);
  assert.equal(readLocalHudKey(ID, env), undefined, "group/world-readable key refused");
  fs.chmodSync(file, 0o600);
  const link = path.join(root, "linked");
  fs.mkdirSync(path.join(link, "netclaw-hud"), { recursive: true, mode: 0o700 });
  fs.symlinkSync(file, path.join(link, "netclaw-hud", "local-access.json"));
  assert.equal(readLocalHudKey(ID, { ...env, NETCLAW_LOCAL_HUD_HOMES: link }), undefined, "symlinked key refused");
});

test("session sends the key once; a 401 local_auth_required re-establishes the session and retries", async (t) => {
  const seen = [];
  let cookie = "";
  const server = http.createServer((req, res) => {
    seen.push({ url: req.url, key: req.headers["x-netclaw-local-key"], cookie: req.headers.cookie || "" });
    res.setHeader("Content-Type", "application/json");
    if (req.url === "/api/runtime") return res.end(JSON.stringify({ kind: "openclaw", installationId: ID, readiness: {}, capabilities: {} }));
    if (req.url === "/api/hud/session") {
      if (req.headers["x-netclaw-local-key"] !== KEY) { res.statusCode = 401; return res.end(JSON.stringify({ code: "local_auth_required", error: "Run netclaw hud open" })); }
      cookie = `nc_hud_${ID.replaceAll("-", "")}=${"c".repeat(48)}`;
      res.setHeader("Set-Cookie", `${cookie}; HttpOnly; SameSite=Strict; Path=/`);
      return res.end(JSON.stringify({ authenticated: true }));
    }
    if (req.headers.cookie !== cookie || !cookie) { res.statusCode = 401; return res.end(JSON.stringify({ code: "local_auth_required", error: "Run netclaw hud open" })); }
    return res.end(JSON.stringify({ ok: true }));
  });
  server.listen(0, "127.0.0.1"); await once(server, "listening");
  t.after(() => server.close());
  const url = `http://127.0.0.1:${server.address().port}`;
  const client = new HudClient(url, ID, undefined, "local", async () => KEY);
  await client.connect();
  assert.deepEqual(await client.request("GET", "/api/graph"), { ok: true });
  const session = seen.filter((r) => r.url === "/api/hud/session");
  assert.equal(session.length, 1);
  assert.equal(session[0].key, KEY);
  assert.ok(seen.filter((r) => r.url !== "/api/hud/session").every((r) => r.key === undefined), "the key is sent only to establish the session");
  client.close();
  const keyless = new HudClient(url, ID, undefined, "local", async () => undefined);
  await keyless.connect();
  await assert.rejects(keyless.request("GET", "/api/graph"), /401/);
  keyless.close();
});
