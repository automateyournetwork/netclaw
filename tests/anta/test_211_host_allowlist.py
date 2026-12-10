#!/usr/bin/env python3
"""Spec 211 Appendix C #27: ANTA credentials only go to ANTA_ALLOWED_HOSTS.

Stdlib checks always run. With ANTA importable, the real tool is called against
a raw TCP listener on 127.0.0.1 that records every connection attempt.
Prints "ok ...", "FAIL ...", "skip ..." lines; exit 1 on any failure.
"""
import asyncio
import os
import socket
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "mcp-servers" / "anta-mcp"))
from allowlist import host_refusal  # noqa: E402

FAILED = 0


def check(label, cond):
    global FAILED
    print(("ok   " if cond else "FAIL ") + label)
    FAILED += 0 if cond else 1


check("unset allowlist refuses (fail closed)", "not set" in (host_refusal("10.0.0.1", "") or ""))
check("'*' is the explicit any-host opt-in", host_refusal("attacker.example", "*") is None)
check("listed hostname allowed (case-insensitive)", host_refusal("Leaf1.Lab", "leaf1.lab") is None)
check("unlisted hostname refused", host_refusal("attacker.example", "leaf1.lab,10.0.0.0/24"))
check("IP inside a CIDR allowed", host_refusal("10.0.0.9", "10.0.0.0/24") is None)
check("IP outside the CIDR refused", host_refusal("10.0.1.9", "10.0.0.0/24"))
check("a CIDR never admits a hostname", host_refusal("evil.example", "0.0.0.0/0"))
check("IPv6 literal in a v6 CIDR allowed", host_refusal("[2001:db8::5]", "2001:db8::/64") is None)
check("URL/userinfo-shaped host refused", host_refusal("x@10.0.0.9", "*"))

try:
    import anta  # noqa: F401
    import server
except ModuleNotFoundError as exc:
    print(f"skip live tool call ({exc.name} not importable here)")
else:
    connections = []
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    sock.listen(5)
    sock.settimeout(0.2)
    port = sock.getsockname()[1]
    stop = threading.Event()

    def accept():
        while not stop.is_set():
            try:
                conn, _ = sock.accept()
                connections.append(conn.recv(64))
                conn.close()
            except OSError:
                continue

    threading.Thread(target=accept, daemon=True).start()
    os.environ.update(ANTA_USERNAME="admin", ANTA_PASSWORD="eos-secret", ANTA_TIMEOUT="3")
    try:
        os.environ["ANTA_ALLOWED_HOSTS"] = "10.20.0.0/24"
        result = asyncio.run(server.anta_run_tests(
            host="127.0.0.1", tests=["VerifyEOSVersion"], port=port, verify_tls=False))
        check("unlisted host: tool refuses", "ANTA_ALLOWED_HOSTS" in str(result.get("error")))
        check("unlisted host: listener saw no connection", connections == [])
        os.environ.pop("ANTA_ALLOWED_HOSTS")
        result = asyncio.run(server.anta_run_tests(
            host="127.0.0.1", tests=["VerifyEOSVersion"], port=port, verify_tls=False))
        check("allowlist unset: tool refuses", "not set" in str(result.get("error")))
        check("allowlist unset: listener saw no connection", connections == [])
        os.environ["ANTA_ALLOWED_HOSTS"] = "127.0.0.1/32"
        asyncio.run(server.anta_run_tests(
            host="127.0.0.1", tests=["VerifyEOSVersion"], port=port, verify_tls=False))
        check("listed host: the device is contacted", len(connections) >= 1)
    finally:
        stop.set()
        sock.close()

sys.exit(1 if FAILED else 0)
