#!/usr/bin/env python3
"""Opt-in Spec 232 acceptance. Real OpenClaw Gateway with deterministic loopback provider and MCP fixtures.

Supply the absolute openclaw.mjs from the pinned installation. No vendor access or paid model is needed.
The batch fixture exposes only advance_read(), a test callback over a preconstructed ReadRun. It is
never registered on an operator installation. Token counts require a cached cl100k_base tokenizer.
"""
import argparse
import contextlib
import json
import os
from pathlib import Path
import re
import secrets
import socket
import subprocess
import tempfile
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from common import CANARY, cisco_iq as iq, run
import mock_server
from test_bounded_reads import ACCOUNT, ASSET
from test_scale import Campaign, discovery
from test_upgrade import BUNDLE, customized, deploy, snapshot


def multiple(value):
    return {"content": [{"type": "text", "text": json.dumps(value)}], "structuredContent": value}


def latest(body):
    text = next(m["content"] for m in reversed(body["messages"]) if m["role"] == "tool")
    start = text.index('{"status":')
    return json.JSONDecoder().raw_decode(text[start:])[0]


def reference(result):
    assert result["status"] == "completed" and result["value"]["truncated"] is True
    handle = result["value"]["reference"]
    assert re.fullmatch(r"result_[a-zA-Z0-9_-]+", handle["id"])
    return handle


class Provider:
    """Controlled OpenAI-compatible completions. Measure actual serialized messages, not billed usage."""

    def __init__(self, encoding):
        self.encoding = encoding
        self.start("native")

    def start(self, mode):
        self.mode = mode
        self.responses = self.inputs = self.outputs = 0
        self.error = None
        self.summary = {}
        self.presented = []

    def decide(self, body):
        turn = self.responses
        names = {t["function"]["name"] for t in body.get("tools", [])}
        assert names == {"exec", "wait"}, names
        if turn > 1:
            previous = latest(body)
            self.presented.append(len(json.dumps(previous).encode()))
        if self.mode == "border":
            if turn == 1:
                return """const hits=await catalog.search("discover");
return {direct:hits.some(t=>t.name==="MCP.ciscoIqMcp.discover")}"""
            assert previous["value"]["direct"] is False
            assert previous["telemetry"]["sources"]["mcp"] == 0
            self.summary["mcpTools"] = 0
            return None
        if self.mode == "expired":
            if turn == 1:
                return ('try {await results.load(' + json.dumps(self.handle) +
                        ');return {expired:false}} catch(e){return {expired:true,code:e.code}}')
            assert previous["value"]["expired"] is True
            self.summary["expired"] = True
            return None
        if self.mode != "native":
            if turn == 1:
                return '''const [next]=await catalog.search("advance_read");
const batch=await Promise.allSettled([next({}),next({}),next({})]);
const values=batch.map(o=>o.value?.structuredContent);
return {statuses:values.map(v=>v?.status),evidence:values[0]?.evidence}'''
            assert previous["status"] == "completed", previous
            telemetry = previous["telemetry"]
            assert telemetry["sources"]["mcp"] == 1 and telemetry["catalogSize"] == 1, telemetry
            assert telemetry["callCount"] == 3
            if self.mode == "normal":
                evidence = previous["value"]["evidence"]
                assert evidence["requested"] == 360 and evidence["A"] == 180
                assert evidence["B"] == 36 and evidence["C"] == 144
                assert evidence["observedAt"] and evidence["sourcePages"] == 49
            self.summary.update(nestedCalls=3, statuses=previous["value"]["statuses"])
            return None
        if turn == 1:
            return 'const [read]=await catalog.search("skills_read");return await read({name:"cisco-iq"})'
        if turn == 2:
            handle = reference(previous)
            self.summary["skillSavedBytes"] = handle["bytes"]
            return ('const v=await results.load(' + json.dumps(handle["id"]) +
                    ');return {name:v.name,chars:v.content.length}')
        if turn == 3:
            assert previous["value"] == {"name": "cisco-iq", "chars": len((BUNDLE / "SKILL.md").read_text())}
            self.summary["skillChars"] = previous["value"]["chars"]
            return '''const hits=await catalog.search("discover");
const find=hits.find(t=>t.name==="MCP.ciscoIqMcp.discover");
return await find({intent:"resolve physical inventory"})'''
        if turn == 4:
            ref = reference(previous)
            self.handle = ref["id"]
            self.summary["discoverySavedBytes"] = ref["bytes"]
            assert ASSET not in ref.get("preview", "")
            return ('const v=await results.load(' + json.dumps(self.handle) + ');' +
                    '''const rows=v.structuredContent.entities;
const matches=rows.filter(r=>r.kind==="entity"&&r.name==="asset.physicalAsset");
return {count:rows.length,names:matches.map(r=>r.name)}''')
        assert turn == 5 and previous["value"] == {"count": 400, "names": [ASSET]}, previous
        assert previous["telemetry"]["callCount"] == 2
        self.summary["discoveryRows"] = 400
        return None

    def respond(self, body):
        self.responses += 1
        try:
            assert self.responses <= 6
            code = self.decide(body)
        except Exception as exc:
            self.error = exc
            code = None
        message = {"role": "assistant", "content": "Synthetic run complete."}
        if code:
            arguments = json.dumps({"title": "Inspecting local evidence", "code": code})
            message.update(content=None, tool_calls=[{"id": f"turn-{self.responses}", "type": "function",
                                                     "function": {"name": "exec", "arguments": arguments}}])
        if self.encoding:
            self.inputs += len(self.encoding.encode_ordinary(json.dumps(
                {"messages": body["messages"], "tools": body.get("tools", [])}, separators=(",", ":"))))
            self.outputs += len(self.encoding.encode_ordinary(json.dumps(message, separators=(",", ":"))))
        return message

    def metrics(self):
        if self.error:
            raise self.error
        return {**self.summary, "scriptedResponses": self.responses, "cacheReadTokens": 0, "cacheWriteTokens": 0,
                "inputTokens": self.inputs if self.encoding else None,
                "outputTokens": self.outputs if self.encoding else None, "presentedBytes": self.presented}


def provider_handler(provider):
    class Local(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            if self.path != "/v1/chat/completions":
                self.send_error(404)
                return
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            message = provider.respond(body)
            done = "tool_calls" if "tool_calls" in message else "stop"
            chunk = {"id": "fixture", "model": "iq-local", "object": "chat.completion.chunk",
                     "created": int(time.time())}
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            if "tool_calls" in message:
                message["tool_calls"][0]["index"] = 0
            for delta, reason in ((message, None), ({}, done)):
                chunk["choices"] = [{"index": 0, "delta": delta, "finish_reason": reason}]
                self.wfile.write(("data: " + json.dumps(chunk) + "\n\n").encode())
            self.wfile.write(b"data: [DONE]\n\n")

    return Local


def gateway(executable, temp, provider_url, url, modes, model, prepare):
    """A fresh home, temporary random gateway key, no other channels or operator credentials."""
    state = temp / "state"
    state.mkdir(parents=True)
    agents = customized(temp)
    before = snapshot(temp)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = dict(HOME=str(temp), PATH=os.environ["PATH"], OPENCLAW_STATE_DIR=str(state),
               OPENCLAW_CONFIG_PATH=str(state / "openclaw.json"), OPENCLAW_GATEWAY_TOKEN=secrets.token_hex(32),
               OPENCLAW_NO_ONBOARD="1", OPENCLAW_HIDE_BANNER="1", OPENCLAW_NO_RESPAWN="1",
               OPENCLAW_DISABLE_BONJOUR="1", OPENCLAW_SKIP_CHANNELS="1", OPENCLAW_SKIP_CRON="1",
               OPENCLAW_SKIP_BROWSER_CONTROL_SERVER="1", OPENCLAW_SKIP_GMAIL_WATCHER="1",
               OPENCLAW_SKIP_CANVAS_HOST="1", NO_PROXY="127.0.0.1,localhost")
    command = ["node", str(executable)]
    kw = {"env": env, "cwd": temp}

    def cli(*args):
        response = subprocess.run([*command, *args, "--json"], **kw, capture_output=True, text=True, timeout=95)
        if response.returncode:
            raise RuntimeError(f"Gateway CLI failed for {args[0]}. Check the isolated runtime version.")
        return json.loads(response.stdout)

    def visible(agent):
        return {s["name"] for s in cli("skills", "list", "--agent", agent)["skills"] if s.get("modelVisible") and not s.get("blockedByAgentFilter")}

    direct = modes[0] == "native"
    allowed = ["skills_read", "cisco-iq-mcp__*"] if direct else ["cisco-iq-mcp__advance_read"]
    agents["defaults"] = {"model": {"primary": "fixture/iq-local"}, "skipBootstrap": True, "heartbeat": {"every": "0m"}}
    agents["entries"]["border"]["tools"] = {"deny": ["bundle-mcp"]}
    config = {
        "gateway": {"port": port, "mode": "local", "bind": "loopback", "auth": {"mode": "token"},
                    "controlUi": {"enabled": False}},
        "update": {"checkOnStart": False}, "agents": agents,
        "models": {"providers": {"fixture": {
            "api": "openai-completions", "apiKey": "local-dummy", "baseUrl": provider_url,
            "models": [{"id": "iq-local", "name": "IQ local", "contextWindow": 128000, "maxTokens": 4096}]}}},
        "tools": {"allow": allowed, "codeMode": {"enabled": True, "executor": "quickjs", "maxOutputBytes": 3000}},
        "mcp": {"servers": {iq.SERVER_KEY: {**iq.registration("us"), "url": url,
                                           "toolFilter": {"include": list(iq.READ_TOOLS) if direct else ["advance_read"]}}}},
    }
    config_path = state / "openclaw.json"
    config_path.write_text(json.dumps(config))
    (state / ".env").write_text("CISCO_IQ_API_KEY=" + CANARY + "\n")
    deploy(temp)
    if direct:
        assert "cisco-iq" not in visible("cisco")
    agents["entries"]["cisco"]["skills"].append("cisco-iq")
    config_path.write_text(json.dumps(config))
    assert cli("config", "validate")["valid"]
    if direct:
        specialist, border = visible("cisco"), visible("border")
        assert {"local-only", "cisco-iq"} <= specialist and "local-only" in border and "cisco-iq" not in border
    assert snapshot(temp / "cisco/skills/cisco-iq") == snapshot(BUNDLE)
    assert all((temp / path).read_bytes() == data for path, data in before.items())
    out = {}
    with (temp / "gateway.log").open("w") as log:
        process = subprocess.Popen([*command, "gateway", "run", "--port", str(port), "--bind", "loopback"],
                                   stdout=log, stderr=subprocess.STDOUT, **kw)
        try:
            for _ in range(200):
                if process.poll() is not None:
                    raise RuntimeError("Isolated gateway exited before readiness")
                try:
                    with urllib.request.urlopen(f"http://127.0.0.1:{port}/healthz", timeout=1):
                        break
                except OSError:
                    time.sleep(.2)
            else:
                raise TimeoutError("Gateway never became ready")
            for mode in modes:
                prepare(mode)
                model.start(mode)
                session = "native" if mode == "expired" else mode
                agent = "border" if mode == "border" else "cisco"
                response = cli("agent", "--agent", agent, "--session-key", f"agent:{agent}:iq-{session}",
                               "--message", "Inspect synthetic Cisco IQ evidence " + mode, "--timeout", "70")
                metrics = model.metrics()
                meta = response["result"]["meta"]
                assert response["summary"] == "completed" and not meta["aborted"] and model.responses
                assert meta["agentMeta"]["agentHarnessId"] == "openclaw" and meta["agentMeta"]["provider"] == "fixture"
                out[mode] = {**metrics, "gatewayDurationMs": meta["durationMs"]}
        finally:
            process.terminate()
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
                raise
    return out


def acceptance(executable, encoding):
    version = json.loads((executable.parent / "package.json").read_text())["version"]
    assert version == "2026.10.35", "Use the pinned isolated OpenClaw runtime"
    model = Provider(encoding)
    results = {"openclaw": version, "tokenizer": encoding.name if encoding else None}
    with contextlib.ExitStack() as stack:
        root = Path(stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        provider = ThreadingHTTPServer(("127.0.0.1", 0), provider_handler(model))
        threading.Thread(target=provider.serve_forever, daemon=True).start()
        stack.callback(provider.server_close)
        stack.callback(provider.shutdown)
        provider_url = f"http://127.0.0.1:{provider.server_port}/v1"
        direct, url, seen = mock_server.make(tools=mock_server.DOCUMENTED, protocol="2025-06-18",
                                              tool_results={"discover": multiple(discovery())})
        stack.callback(direct.shutdown)
        results.update(gateway(executable, root / "direct", provider_url, url,
                               ("native", "expired", "border"), model, lambda _: None))
        assert [c["name"] for c in seen["calls"]] == ["discover"]
        results["native"]["discoveryInvocations"] = len(seen["calls"])
        campaigns = {}
        current = None

        def prepare(mode):
            nonlocal current
            home = root / mode
            home.mkdir()
            assert run(["enable", "--region", "us", "--account", ACCOUNT, "--key-stdin"], CANARY, home).rc == 0
            current = Campaign(mode, home=home)
            stack.callback(current.close)
            if mode == "local":
                assert results["expired"]["expired"]
                current.owner.stop_local()
            campaigns[mode] = current

        def advance(args):
            assert not args
            report = current.owner.execute()
            compact = {"status": report["status"]}
            if report["status"] == "COMPLETE":
                compact["evidence"] = {**current.summary(), "observedAt": current.raw[-1]["retrievedAt"]}
            return multiple(compact)

        # A test callback only. No raw Cisco IQ MCP, helper launch, shell, filesystem or delegation tools.
        tool = {"name": "advance_read", "description": "Advance the one preapproved fixture request",
                "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False}}
        fixture, url, calls = mock_server.make(tools=[tool], protocol="2025-06-18", tool_results={"advance_read": advance})
        stack.callback(fixture.shutdown)
        expected = {"normal": ("COMPLETE", 50), "one": ("BUDGET_EXHAUSTED", 1), "throttle": ("TOOL_ERROR", 8),
                    "local": ("LOCAL_RESULT_UNAVAILABLE", 0), "account": ("ACCOUNT_MISMATCH", 1)}
        results.update(gateway(executable, root / "bounded", provider_url, url, tuple(expected), model, prepare))
        assert len(calls["calls"]) == 3 * len(expected)
        for mode, (status, count) in expected.items():
            campaign = campaigns[mode]
            assert len(campaign.seen["calls"]) == count
            assert results[mode].pop("statuses") == [status] * 3
            results[mode].update(status=status, backendCalls=count)
            if mode == "normal":
                results[mode].update(campaign.summary())
    return results


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Acceptance requires normal Python assertions")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gateway", type=Path, help="absolute path to pinned openclaw.mjs")
    parser.add_argument("--tokens", action="store_true", help="measure serialized JSON with cached tiktoken cl100k_base")
    options = parser.parse_args()
    tokenizer = None
    if options.tokens:
        import tiktoken
        tokenizer = tiktoken.get_encoding("cl100k_base")
    print(json.dumps(acceptance(options.gateway.resolve(), tokenizer), indent=2))
