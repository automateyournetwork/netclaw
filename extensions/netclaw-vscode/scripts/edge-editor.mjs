// Real VS Code extension-host test for the Edge (CatClaw) mode. Starts the REAL Edge app (test/fixtures/edge-dev-app.py: dev sign-in, canned findings)
// over HTTPS with a throw-away self-signed certificate, then runs test/editor-edge.cjs inside the installed VS Code (--extensionDevelopmentPath).
// Env: EDGE_TEST_PYTHON (a Python with the catalyst-edge requirements), VSCODE_EXECUTABLE (optional; default: download VS Code). Never touches a box or switch.
import fs from "node:fs"; import os from "node:os"; import path from "node:path"; import net from "node:net"; import https from "node:https";
import { fileURLToPath } from "node:url"; import { execFileSync, spawn } from "node:child_process";
import { runTests } from "@vscode/test-electron";
const ext = fileURLToPath(new URL("../", import.meta.url)), repo = path.resolve(ext, "../..");
const py = process.env.EDGE_TEST_PYTHON; if (!py) throw Error("Set EDGE_TEST_PYTHON.");
const work = fs.mkdtempSync(path.join(os.tmpdir(), "netclaw-edge-editor-")), data = path.join(work, "data");
fs.mkdirSync(data); fs.mkdirSync(path.join(work, "user/User"), { recursive: true });
const key = path.join(work, "k.pem"), crt = path.join(work, "c.pem");
execFileSync("openssl", ["req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", key, "-out", crt, "-days", "1", "-subj", "/CN=localhost", "-addext", "subjectAltName=DNS:localhost,IP:127.0.0.1"], { stdio: "pipe" });
const port = await new Promise(r => { const s = net.createServer().listen(0, "127.0.0.1", () => { const p = s.address().port; s.close(() => r(p)); }); });
const cdp = await new Promise(r => { const s = net.createServer().listen(0, "127.0.0.1", () => { const p = s.address().port; s.close(() => r(p)); }); });
const edgeSrc = [path.join(repo, "mcp-servers/catalyst-edge-mcp"), path.join(repo, "mcp-servers/protocol-mcp"), path.join(repo, "scripts"), path.join(repo, "deploy/catalyst-edge"), path.join(ext, "test/fixtures")];
const env = { ...process.env, NETCLAW_EDGE_DATA: data, NETCLAW_EDGE_TLS: "1", SYSLOG_PORT: "0", SNMPTRAP_PORT: "0", NETCLAW_EDGE_FLOW_PORT: "0", C9K_HOST: "", NETCLAW_EDGE_BASELINE: "0",
  PYTHONPATH: edgeSrc.join(":") };
fs.copyFileSync(path.join(ext, "test/fixtures/edge-dev-app.py"), path.join(work, "edge_dev_app.py")); env.PYTHONPATH = work + ":" + env.PYTHONPATH;
const server = spawn(py, ["-m", "uvicorn", "edge_dev_app:build_app", "--factory", "--host", "127.0.0.1", "--port", String(port), "--ssl-keyfile", key, "--ssl-certfile", crt, "--log-level", "info"], { env, cwd: work, stdio: ["ignore", "ignore", fs.openSync(path.join(work, "server.log"), "w")] });
let code = 1;
try {
  const origin = `https://localhost:${port}`; let id;
  for (let i = 0; i < 120 && !id; i++) {
    id = await new Promise(res => https.get(origin + "/api/runtime", { rejectUnauthorized: false }, r => { let b = ""; r.on("data", d => (b += d)); r.on("end", () => { try { res(JSON.parse(b).installationId); } catch { res(undefined); } }); }).on("error", () => res(undefined)));
    if (!id) await new Promise(r => setTimeout(r, 250));
  }
  if (!id) throw Error("the dev Edge did not start; see " + path.join(work, "server.log"));
  fs.writeFileSync(path.join(work, "user/User/settings.json"), JSON.stringify({ "telemetry.telemetryLevel": "off", "update.mode": "none", "extensions.autoUpdate": false, "workbench.startupEditor": "none", "security.workspace.trust.enabled": false }));
  const report = path.join(work, "report.json");
  await runTests({
    ...(process.env.VSCODE_EXECUTABLE ? { vscodeExecutablePath: process.env.VSCODE_EXECUTABLE } : { version: process.env.VSCODE_VERSION || "1.109.0" }),
    extensionDevelopmentPath: ext, extensionTestsPath: path.join(ext, "test/editor-edge.cjs"), reuseMachineInstall: false,
    extensionTestsEnv: { NETCLAW_TEST_URL: origin, NETCLAW_TEST_ID: id, NETCLAW_TEST_REPORT: report, NODE_EXTRA_CA_CERTS: crt, NODE_TLS_REJECT_UNAUTHORIZED: "0", NETCLAW_EDGE_TEST: "1", NETCLAW_TEST_CDP_PORT: String(cdp), NETCLAW_TEST_SHOT: process.env.EDGE_TEST_SHOT || "" },
    launchArgs: ["--user-data-dir", path.join(work, "user"), "--extensions-dir", path.join(work, "extensions"), "--skip-welcome", "--skip-release-notes", "--disable-telemetry", `--remote-debugging-port=${cdp}`, "--disable-workspace-trust", ...(process.env.EDGE_TEST_WORKSPACE ? [process.env.EDGE_TEST_WORKSPACE] : [])],
  });
  console.log(fs.readFileSync(report, "utf8")); code = 0;
} catch (e) { console.error(String(e?.message ?? e)); try { console.error(fs.readFileSync(path.join(work, "report.json"), "utf8")); } catch {} }
finally { server.kill("SIGTERM"); console.log("work dir:", work); }
process.exit(code);
