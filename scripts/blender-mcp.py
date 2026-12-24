"""Dependency-free MCP stdio adapter for the bundled NetClaw Blender add-on."""
import json
import os
from pathlib import Path
import re
import socket
import stat
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from blender_addon import MAX_BYTES, TOOLS, check, session_dir, require


def request(tool, args):
    check(tool, args)
    root = session_dir()
    with os.fdopen(os.open(root / "session", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as key:
        info = os.fstat(key.fileno())
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and not info.st_mode & 0o077)
        token = key.read(65).decode("ascii")
        require(re.fullmatch("[a-f0-9]{64}", token))
    path = root / "viewer.sock"
    info = path.lstat()
    require(stat.S_ISSOCK(info.st_mode) and info.st_uid == os.getuid())
    payload = json.dumps({"token": token, "tool": tool, "args": args}).encode() + b"\n"
    require(len(payload) <= MAX_BYTES)
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        client.settimeout(10)
        client.connect(str(path))
        client.sendall(payload)
        with client.makefile("rb") as stream:
            reply = json.loads(stream.readline(4096))
    require(reply["ok"] is True)
    return reply["result"]


def handle(msg):
    require(type(msg) is dict and msg.get("jsonrpc") == "2.0")
    method = msg["method"]
    params = msg.get("params", {})
    require(type(params) is dict)
    if method == "initialize":
        version = params.get("protocolVersion")
        if version not in ("2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25"):
            version = "2025-11-25"
        return {"protocolVersion": version, "capabilities": {"tools": {}},
                "serverInfo": {"name": "netclaw-blender", "version": "2.0.0"}}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": [{"name": name, "description": description, "inputSchema": schema}
                          for name, (description, schema) in TOOLS.items()]}
    if method == "tools/call":
        try:
            result = request(params["name"], params.get("arguments", {}))
            return {"content": [{"type": "text", "text": json.dumps(result)}]}
        except Exception:
            return {"isError": True, "content": [{"type": "text", "text":
                    "Topology request refused or unavailable. Check inputs and start a local NetClaw session in Blender."}]}
    raise NotImplementedError


def main():
    while True:
        line = sys.stdin.buffer.readline(MAX_BYTES + 1)
        if not line:
            return
        response = {"jsonrpc": "2.0", "id": None}
        try:
            if len(line) > MAX_BYTES:
                while line and not line.endswith(b"\n"):
                    line = sys.stdin.buffer.readline(MAX_BYTES + 1)
                raise ValueError
            msg = json.loads(line)
            require(type(msg) is dict)
            if "id" not in msg:
                continue
            require(type(msg["id"]) in (str, int))
            response["id"] = msg["id"]
            response["result"] = handle(msg)
        except NotImplementedError:
            response["error"] = {"code": -32601, "message": "Method not found"}
        except Exception:
            response["error"] = {"code": -32600, "message": "Invalid request"}
        print(json.dumps(response), flush=True)


if __name__ == "__main__":
    main()
