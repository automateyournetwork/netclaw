import test from "node:test";
import assert from "node:assert/strict";
import http from "node:http";
import { once } from "node:events";
import { load } from "./load.mjs";
const { parseItentialHandoff } = await load("src/client/itential-handoff.ts");
const { HudClient } = await load("src/client/hud.ts");
const id = "33333333-3333-4333-8333-333333333333";
const code = "c".repeat(64);

test("Itential hand-off links: only a host-local HUD and a 64-hex code", () => {
  assert.deepEqual(parseItentialHandoff({ path: "/itential", query: `hud=${encodeURIComponent("http://127.0.0.1:3000")}&code=${code}` }),
    { hud: "http://127.0.0.1:3000", code });
  assert.equal(parseItentialHandoff({ path: "/itential", query: `hud=${encodeURIComponent("http://localhost:3000")}&code=${code}` }).hud, "http://127.0.0.1:3000");
  for (const [path, query] of [
    ["/other", `hud=http%3A%2F%2F127.0.0.1%3A3000&code=${code}`],
    ["/itential", `hud=${encodeURIComponent("https://evil.example")}&code=${code}`],
    ["/itential", `hud=${encodeURIComponent("http://192.168.1.5:3000")}&code=${code}`],
    ["/itential", `hud=${encodeURIComponent("http://127.0.0.1:3000")}&code=xyz`],
  ]) assert.throws(() => parseItentialHandoff({ path, query }));
});

test("the exchange sends the code in a header, no Origin, and keeps the HUD session cookie", async (t) => {
  const seen = [];
  const server = http.createServer((req, res) => {
    seen.push({ url: req.url, headers: req.headers });
    res.setHeader("Content-Type", "application/json");
    if (req.url === "/api/runtime") return res.end(JSON.stringify({ kind: "openclaw", installationId: id, capabilities: {} }));
    res.setHeader("Set-Cookie", `nc_hud_${id.replaceAll("-", "")}=${"a".repeat(48)}; HttpOnly; SameSite=Strict; Path=/`);
    res.end(JSON.stringify({ authenticated: true, username: "pat@example.com" }));
  });
  server.listen(0, "127.0.0.1"); await once(server, "listening"); t.after(() => server.close());
  const saved = [];
  const client = new HudClient(`http://127.0.0.1:${server.address().port}`, id, async (c) => { saved.push(c); });
  await client.connect();
  const who = await client.request("POST", "/api/hud/itential/exchange", undefined, 5000, { "x-netclaw-handoff": code });
  client.close();
  assert.equal(who.username, "pat@example.com");
  const exchange = seen.find((r) => r.url === "/api/hud/itential/exchange");
  assert.equal(exchange.headers["x-netclaw-handoff"], code);
  assert.equal(exchange.headers.origin, undefined);
  assert.equal(exchange.headers["sec-fetch-site"], undefined);
  assert.match(saved.at(-1), /^nc_hud_[a-f0-9]{32}=a{48}$/);
});
