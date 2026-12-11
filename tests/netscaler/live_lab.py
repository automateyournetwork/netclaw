#!/usr/bin/env python3
"""Opt-in Docker lab for spec 218. NOT part of the offline suite.

Runs the REAL pinned upstream image (netscaler/netscaler-mcp-server, started by
scripts/netscaler-mcp.sh up with the production preflight: HTTPS, non-nsroot
account, verified NITRO TLS, loopback publish, memory cap) against a NITRO
target, then drives NetClaw's proxy (mcp-servers/netscaler-mcp/server.py) over
real stdio MCP and checks reads succeed and writes are refused.

The NITRO target is `mock_nitro_server.py` in a python:3.12-slim container
(HTTPS with its own test CA, read-only command policy emulated) because NetScaler
CPX could not run on the arm64 host used for spec 218; see verification.md.
Set NETSCALER_LAB_NITRO_IMAGE to use a different python image. Everything the lab
creates is removed at the end, including on failure.

Run with the suite interpreter:  .contract-test-envs/netscaler/bin/python tests/netscaler/live_lab.py
"""
from __future__ import annotations

import asyncio
import json
import os
import secrets
import shutil
import ssl
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
from mock_upstream import make_tls  # noqa: E402

NET, NITRO, UPSTREAM = "ns218-lab", "ns218-mock-nitro", "ns218-upstream"
PY_IMAGE = os.environ.get("NETSCALER_LAB_NITRO_IMAGE", "python:3.12-slim")
PORT = int(os.environ.get("NETSCALER_LAB_PORT", "18443"))
RESULTS = []


def sh(*args, check=True, env=None):
    result = subprocess.run(list(args), capture_output=True, text=True, env=env)
    if check and result.returncode:
        raise RuntimeError(f"{args[:3]} failed: {result.stderr.strip()[-300:]}")
    return result


def record(name, ok, detail=""):
    RESULTS.append({"check": name, "pass": bool(ok), "detail": detail})
    print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}", flush=True)


def teardown():
    for name in (UPSTREAM, NITRO):
        sh("docker", "rm", "-f", name, check=False)
    sh("docker", "network", "rm", NET, check=False)


def wait_https(url, cafile, seconds=180):
    context = ssl.create_default_context(cafile=cafile)
    deadline = time.time() + seconds
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, context=context, timeout=5) as response:
                return response.status
        except Exception:
            time.sleep(2)
    return None


def mock_stats(nitro_tls):
    out = sh("docker", "exec", NITRO, "python3", "-c",
             "import json,ssl,urllib.request;c=ssl._create_unverified_context();"
             "print(urllib.request.urlopen('https://127.0.0.1:9443/mock/stats',context=c).read().decode())")
    return json.loads(out.stdout)


async def scenario(env, nitro_tls, upstream_env):
    from fastmcp import Client
    from fastmcp.client.transports import StdioTransport
    transport = StdioTransport(command=sys.executable, args=["-u", str(ROOT / "mcp-servers/netscaler-mcp/server.py")],
                               env=env)
    async with Client(transport) as client:
        async def call(tool, args=None):
            result = await client.call_tool(tool, args or {}, raise_on_error=False)
            return result.data if isinstance(result.data, dict) else json.loads(result.content[0].text)

        names = sorted(t.name for t in await client.list_tools())
        record("proxy exposes 9 tools, no execute_tool", len(names) == 9 and "execute_tool" not in names, ",".join(names))
        status = await call("netscaler_status")
        record("status ok over verified HTTPS", status["outcome"] == "ok", f"tools={status.get('upstream_tools')} "
               f"ha={status.get('ha', {}).get('role')} version={status.get('appliance_version')}")
        found = await call("netscaler_discover", {"query": "list load balancing virtual servers", "top_k": 5})
        labels = {r["tool_name"]: r["netclaw_access"] for r in found.get("data", {}).get("results", [])}
        record("real upstream discover_tool, labelled", found["outcome"] == "ok" and bool(labels),
               f"mode={found.get('search_mode')} {labels}")
        lb = await call("netscaler_get", {"tool_name": "lbvserver_get", "limit": 10})
        page = lb.get("pagination", {}).get("lbvserver", {})
        record("lbvserver_get bounded with visible truncation", lb["outcome"] == "ok" and lb.get("truncated") and
               page.get("returned") == 10, json.dumps(page))
        down = await call("netscaler_get", {"tool_name": "lbvserver_get", "filter_expr": "curstate:DOWN",
                                            "attrs": "name,curstate"})
        record("filter_expr forwarded", down["outcome"] == "ok",
               str([r.get("name") for r in down.get("data", {}).get("lbvserver", [])]))
        diag = await call("netscaler_vserver_diagnose", {"name": "web_lb"})
        record("why is web_lb DOWN", diag["outcome"] == "ok" and any("not UP" in f["detail"] for f in diag["findings"]),
               json.dumps(diag.get("findings"))[:300])
        ha = await call("netscaler_ha_status")
        record("HA status", ha["outcome"] == "ok", f"role={ha.get('ha', {}).get('role')} "
               f"nodes={[n.get('state') for n in ha.get('data', {}).get('nodes', [])]}")
        ssl_r = await call("netscaler_ssl_expiry", {"within_days": 30})
        record("SSL expiry", ssl_r["outcome"] == "ok", json.dumps(ssl_r.get("counts")))
        health = await call("netscaler_system_health")
        record("system health", health["outcome"] == "ok", json.dumps(health.get("data", {}).get("system")))
        gw = await call("netscaler_gateway_overview")
        record("gateway overview", gw["outcome"] == "ok", json.dumps(gw.get("data", {}).get("aaa_sessions")))
        broken = await call("netscaler_get", {"tool_name": "ns_stat_get"})
        record("ns_stat_get refused with hint (upstream defect)", broken["outcome"] == "refused_denied", broken.get("message", "")[:120])

        before = mock_stats(nitro_tls)["write_attempts"]
        w1 = await call("netscaler_change", {"tool_name": "lbvserver_add", "arguments": {"name": "x", "servicetype": "HTTP"},
                                             "approved_by": "Lab Operator", "change_request": "CHG0000218"})
        w2 = await call("netscaler_get", {"tool_name": "lbvserver_delete", "name": "web_lb"})
        w3 = await call("netscaler_change", {"tool_name": "ns_reboot", "arguments": {}})
        w4 = await call("netscaler_get", {"tool_name": "nsrunningconfig_get"})
        after = mock_stats(nitro_tls)["write_attempts"]
        record("write refused: netscaler_change (read-only default)", w1["outcome"] == "refused_read_only")
        record("write refused: delete through netscaler_get", w2["outcome"] == "refused_write_via_read")
        record("never-list: ns_reboot", w3["outcome"] == "refused_denied")
        record("sensitive read: nsrunningconfig_get", w4["outcome"] == "refused_denied")
        record("no write reached NITRO through the proxy", before == after, f"write_attempts={after}")

    # Defense in depth: the upstream itself would forward a write. The appliance-side
    # read-only policy (emulated by the mock) is what refuses it.
    import httpx2
    from mcp.client.client import Client as RawClient
    from mcp.client.streamable_http import streamable_http_client
    ctx = ssl.create_default_context(cafile=upstream_env["NETSCALER_MCP_CA_BUNDLE"])
    async with httpx2.AsyncClient(verify=ctx) as http:
        async with RawClient(streamable_http_client(f"https://127.0.0.1:{PORT}/mcp", http_client=http), mode="legacy") as raw:
            result = await raw.call_tool("execute_tool", {"tool_name": "lbvserver_add",
                                                          "arguments": {"name": "bypass", "servicetype": "HTTP"}})
    text = result.content[0].text
    attempts = mock_stats(nitro_tls)["write_attempts"]
    record("direct upstream execute_tool DOES forward a write (why the proxy and RO account exist)",
           any("lbvserver" in a for a in attempts), f"upstream said: {text[:160]} | NITRO write_attempts={attempts}")


def main():
    if not shutil.which("docker"):
        print("NEEDS_DOCKER: docker not found")
        return 3
    work = Path(tempfile.mkdtemp(prefix="ns218-lab-"))
    os.chmod(work, 0o700)
    password = secrets.token_urlsafe(18)
    teardown()
    try:
        nitro_tls = make_tls(work / "nitro", host=NITRO)
        for f in nitro_tls.iterdir():
            os.chmod(f, 0o644)  # the mock container user must read its own key (lab only)
        sh("docker", "network", "create", NET)
        sh("docker", "run", "-d", "--name", NITRO, "--network", NET, "--memory", "128m", "--cpus", "0.5",
           "--cap-drop", "ALL", "--read-only", "-e", "MOCK_NITRO_USER=netclaw_ro", "-e", "MOCK_NITRO_PASSWORD",
           "-v", f"{HERE}:/lab:ro", "-v", f"{nitro_tls}:/certs:ro", PY_IMAGE,
           "python3", "/lab/mock_nitro_server.py", "--cert", "/certs/server.crt", "--key", "/certs/server.key",
           env={**os.environ, "MOCK_NITRO_PASSWORD": password})
        env_file = work / "env"
        upstream_env = {"NETSCALER_NSIP": NITRO, "NETSCALER_NITRO_PORT": "9443", "NETSCALER_NITRO_USER": "netclaw_ro",
                        "NETSCALER_NITRO_CA_BUNDLE": str(nitro_tls / "ca.pem"), "NETSCALER_MCP_PORT": str(PORT),
                        "NETSCALER_MCP_TLS_DIR": str(work / "mcp-tls"), "NETSCALER_MCP_URL": f"https://127.0.0.1:{PORT}/mcp"}
        launcher = [sys.executable, str(ROOT / "scripts/netscaler_mcp.py"), "--env-file", str(env_file)]
        base = {k: v for k, v in os.environ.items() if not k.startswith("NETSCALER_")}
        run_env = {**base, **upstream_env}
        sh(*launcher, "tls-init", env=run_env)
        subprocess.run([*launcher, "set-secret", "NETSCALER_NITRO_PASSWORD"], input=password, text=True, check=True,
                       env=run_env, capture_output=True)
        record("secret stored 0600, not in argv", oct(env_file.stat().st_mode & 0o777) == "0o600")
        refused = sh(*launcher, "up", "--dry-run", env={**run_env, "NETSCALER_NITRO_USER": "nsroot"}, check=False)
        record("launcher refuses nsroot", refused.returncode == 2 and "nsroot" in refused.stderr)
        dry = sh(*launcher, "up", "--dry-run", "--network", NET, "--name", UPSTREAM, env=run_env).stdout
        record("docker args: digest pin, loopback publish, memory cap, no secret in argv",
               "@sha256:51fd2729" in dry and f"127.0.0.1:{PORT}:10000" in dry and "--memory 1g" in dry
               and password not in dry and "NS_CACERT_PATH=/app/certs/nitro-ca.pem" in dry)
        sh(*launcher, "up", "--network", NET, "--name", UPSTREAM, env=run_env)
        ca = str(work / "mcp-tls/ca.pem")
        record("upstream /health over verified HTTPS", wait_https(f"https://127.0.0.1:{PORT}/health", ca) == 200)
        proxy_env = {"PATH": os.environ.get("PATH", ""), "HOME": str(work), "NETSCALER_MCP_URL": upstream_env["NETSCALER_MCP_URL"],
                     "NETSCALER_MCP_CA_BUNDLE": ca, "NETSCALER_AUDIT_LOG": str(work / "gait.jsonl"),
                     "FASTMCP_CHECK_FOR_UPDATES": "off", "PYTHON_DOTENV_DISABLED": "1"}
        asyncio.run(scenario(proxy_env, nitro_tls, {"NETSCALER_MCP_CA_BUNDLE": ca}))
        stats = mock_stats(nitro_tls)
        record("upstream logged in to NITRO with the dedicated account over verified TLS", stats["logins"] >= 1,
               f"logins={stats['logins']} failed={stats['failed_logins']}")
        audit = (work / "gait.jsonl").read_text()
        record("GAIT trail written, no secret in it", audit.count("\n") >= 10 and password not in audit)
        logs = sh("docker", "logs", UPSTREAM, check=False)
        record("NITRO password absent from upstream logs", password not in logs.stdout + logs.stderr)
        inspect = sh("docker", "inspect", "--format", "{{json .Config.Env}}", UPSTREAM).stdout
        record("NITRO password absent from docker inspect (mounted 0600 file, not an env var)",
               password not in inspect and "NS_PASSWORD=" in inspect, "image default NS_PASSWORD= stays empty in inspect")
        secret = work / "nitro-password"
        record("mounted password file is 0600", secret.is_file() and oct(secret.stat().st_mode & 0o777) == "0o600")

        # Wrong NITRO CA: the upstream must refuse the appliance certificate.
        sh("docker", "rm", "-f", UPSTREAM)
        other = work / "nitro/other-ca.pem"
        sh(*launcher, "up", "--network", NET, "--name", UPSTREAM, env={**run_env, "NETSCALER_NITRO_CA_BUNDLE": str(other)})
        wait_https(f"https://127.0.0.1:{PORT}/health", ca)
        before = mock_stats(nitro_tls)["logins"]

        sys.path.insert(0, str(ROOT / "mcp-servers/netscaler-mcp"))
        from ns_config import Config
        from ns_service import Service
        svc = Service(Config.from_env(proxy_env))
        result = asyncio.run(svc.get("lbvserver_get"))
        record("upstream verifies the NITRO certificate (wrong CA -> no login)",
               result["outcome"] != "ok" and mock_stats(nitro_tls)["logins"] == before,
               f"outcome={result['outcome']} {str(result.get('error', ''))[:160]}")
    finally:
        teardown()
        target = os.environ.get("NETSCALER_LAB_RESULTS")
        if target:
            Path(target).write_text(json.dumps(RESULTS, indent=2))
            print(f"results: {target}")
        shutil.rmtree(work, ignore_errors=True)  # lab certificates and the lab password file
    failed = [r for r in RESULTS if not r["pass"]]
    print(f"{len(RESULTS) - len(failed)} passed, {len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
