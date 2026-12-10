// Spec 210 T025 (FR-013, SC-006): personal and shared labels in every surface.
import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { createRequire } from "node:module";
import { build } from "esbuild";

const require = createRequire(import.meta.url);
const load = async (entry) => {
  const out = await build({ entryPoints: [entry], bundle: true, write: false, platform: "node", format: "cjs", external: ["vscode"] });
  const module = { exports: {} };
  new Function("require", "module", "exports", out.outputFiles[0].text)(
    (id) => (id === "vscode" ? {} : require(id)), module, module.exports);
  return module.exports;
};
const labels = await load("src/views/scope-labels.ts");

test("open-lab cloud conversations are labelled Shared", () => {
  const value = labels.scopeOf("chat", { profile: { mode: "remote-border" }, owner: { openLab: true } });
  assert.equal(value.scope, "shared");
  assert.match(value.detail, /everyone with access/);
  assert.equal(labels.scopedTitle("NetClaw Chat", value), "NetClaw Chat (Shared)");
  assert.equal(labels.scopeOf("canvas", { profile: { mode: "remote-border" }, owner: { openLab: true } }).scope, "shared");
});

test("local and named conversations are labelled Personal", () => {
  const local = labels.scopeOf("chat", { profile: { mode: "local" } });
  assert.equal(local.scope, "personal");
  assert.match(local.detail, /single-user/);
  const named = labels.scopeOf("chat", { profile: { mode: "remote-border" }, owner: { openLab: false } });
  assert.equal(named.scope, "personal");
  assert.match(named.detail, /signed-in account/);
});

test("workspace, memory and suggestions are Personal; published knowledge is Shared", () => {
  for (const source of ["workspace", "memory", "suggestion"]) assert.equal(labels.scopeOf(source).scope, "personal", source);
  assert.equal(labels.scopeOf("knowledge").scope, "shared");
  assert.match(labels.scopeOf("suggestion").detail, /until a reviewer approves/);
});

test("the badge is escaped and carries the scope", () => {
  const html = labels.scopeBadgeHtml({ scope: "shared", label: "Shared", detail: "<b>x</b> & 'y'" });
  assert.match(html, /data-scope="shared"/);
  assert.match(html, /role="note"/);
  assert.ok(!html.includes("<b>x</b>"));
  assert.match(html, /&lt;b&gt;x&lt;\/b&gt; &amp; &#39;y&#39;/);
  assert.equal(labels.scopeDescription({ label: "Personal" }, "file · ready"), "Personal · file · ready");
  assert.equal(labels.scopeDescription({ label: "Shared" }), "Shared");
});

test("every surface that shows conversations, workspace items or knowledge uses the labels", () => {
  for (const [file, needles] of Object.entries({
    "src/views/chat.ts": ['scopeOf("chat", connection)', "scopeBadgeHtml(", "scopedTitle("],
    "src/views/canvas.ts": ['scopeOf("canvas", connection)', "scopeBadgeHtml(", "scopedTitle("],
    "src/views/named-workspace.ts": ['scopeOf("workspace")', 'scopeOf("knowledge")', 'scopeOf("memory")', "scopeBadgeHtml("],
    "src/views/team-knowledge.ts": ['scopeOf("knowledge")', 'scopeOf("suggestion")'],
  })) {
    const text = fs.readFileSync(file, "utf8");
    for (const needle of needles) assert.ok(text.includes(needle), file + " lacks " + needle);
  }
});

test("role-gated actions stay hidden: admin and resource actions come only from the Border", () => {
  // Account administration is offered only to the owner role, and resource actions only
  // when the Border lists them in `capabilities` (SC-006: a Viewer is offered nothing it cannot do).
  const accounts = fs.readFileSync("src/views/accounts.ts", "utf8");
  assert.match(accounts, /if \(session\.principal\.roles\[0\] === "owner"\)/);
  const access = fs.readFileSync("src/views/resource-access.ts", "utf8");
  assert.match(access, /labels\.filter\(\(\[a\]\) => a && capabilities\.includes\(a\)\)/);
  assert.match(access, /!capabilities\.includes\("decide"\)/);
});
