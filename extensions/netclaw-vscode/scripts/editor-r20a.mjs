// Spec 209 T073: run test/editor-r20a-t2.cjs in an actual VS Code extension host against a live
// R20A T2 group (private config in R20A_T2_CONFIG) and a real local HUD started here.
//   R20A_T2_CONFIG=<0600 json> VSCODE_EXECUTABLE=<Code binary> node scripts/editor-r20a.mjs
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { spawn } from "node:child_process";
import { realHud, freePort } from "../test/real-hud-fixture.mjs";

const extension = fileURLToPath(new URL("../", import.meta.url));
const configPath = process.env.R20A_T2_CONFIG;
if (!configPath || !process.env.VSCODE_EXECUTABLE) throw Error("Set R20A_T2_CONFIG and VSCODE_EXECUTABLE.");
const cfg = JSON.parse(fs.readFileSync(configPath, "utf8"));
const hud = await realHud();
const profile = fs.mkdtempSync(path.join(os.tmpdir(), "netclaw-r20a-t073-")), port = await freePort();
const merged = path.join(profile, "config.json");
fs.writeFileSync(merged, JSON.stringify({ ...cfg, localHud: { url: hud.url, installationId: hud.installationId } }), { mode: 0o600 });
fs.mkdirSync(path.join(profile, "user/User"), { recursive: true });
fs.writeFileSync(path.join(profile, "user/User/settings.json"), JSON.stringify({
  "telemetry.telemetryLevel": "off", "update.mode": "none", "extensions.autoUpdate": false,
  "workbench.startupEditor": "none", "window.dialogStyle": "custom",
  "security.workspace.trust.enabled": true, "security.workspace.trust.startupPrompt": "never",
  // The extension's fetch must use the extension host's Node stack (the lab name map lives there).
  "http.proxySupport": "off", "http.fetchAdditionalSupport": false,
}));
const report = path.join(profile, "report.json");
let code = 0;
try {
  // VS Code refuses modal dialogs (the cluster trust prompt, the device-code prompt) under
  // extensionTestsPath, so, like scripts/editor.mjs for native review, launch a normal
  // development window with a separate observer extension that runs the suite and quits.
  const observer = path.join(profile, "observer"), errorPath = path.join(profile, "driver-error.txt");
  fs.mkdirSync(observer);
  fs.writeFileSync(path.join(observer, "package.json"), JSON.stringify({ name: "netclaw-r20a-observer", publisher: "fixture",
    version: "0.0.0", engines: { vscode: "^1.109.0" }, main: "index.cjs", activationEvents: ["onStartupFinished"] }));
  fs.writeFileSync(path.join(observer, "index.cjs"), `
const fs=require('node:fs'), vscode=require('vscode');
exports.activate=()=>{setImmediate(async()=>{
 try { await require(${JSON.stringify(path.join(extension, "test", "editor-r20a-t2.cjs"))}).run(); }
 catch(error) { fs.writeFileSync(${JSON.stringify(errorPath)},String(error.stack || error)); }
 finally { await vscode.commands.executeCommand('workbench.action.quit'); }
});};`);
  const env = { ...process.env, R20A_T2_CONFIG: merged, NETCLAW_TEST_REPORT: report, NETCLAW_TEST_CDP_PORT: String(port),
    NETCLAW_LOCAL_HUD_HOMES: hud.home, ELECTRON_RUN_AS_NODE: undefined };
  await new Promise((resolve, reject) => {
    const child = spawn(process.env.VSCODE_EXECUTABLE, ["--user-data-dir", path.join(profile, "user"),
      "--extensions-dir", path.join(profile, "extensions"), "--skip-welcome", "--skip-release-notes", "--disable-extensions",
      "--disable-telemetry", `--remote-debugging-port=${port}`, "--extensionDevelopmentPath=" + observer,
      "--extensionDevelopmentPath=" + extension], { env, stdio: "inherit" });
    const timer = setTimeout(() => { child.kill(); reject(Error("editor timed out")); }, 540000);
    child.once("error", e => { clearTimeout(timer); reject(e); });
    child.once("exit", (c, s) => { clearTimeout(timer); c === 0 && !s ? resolve() : reject(Error("editor exited " + c + "/" + s)); });
  });
  if (fs.existsSync(errorPath)) throw Error(fs.readFileSync(errorPath, "utf8"));
} catch (error) {
  code = 1;
  console.error(String(error?.message || error));
} finally {
  if (fs.existsSync(report)) {
    fs.copyFileSync(report, path.join(cfg.evidence, "editor-report.json"));
    console.log(fs.readFileSync(report, "utf8"));
  }
  await hud.close();
  fs.rmSync(profile, { recursive: true, force: true });
}
process.exit(code);
