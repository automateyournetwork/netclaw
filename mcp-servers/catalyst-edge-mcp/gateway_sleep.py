"""The Edge chat's view of the cold gateway: one request to the RISK warmer's GatewayKeeper over its owner-private unix socket.

Returns None when there is no keeper (no warmer, or an always-on gateway), so callers treat "no keeper" as "gateway is just there"."""
import json
import socket
from pathlib import Path


def socket_path(env) -> Path:
    return Path(env.get("NETCLAW_EDGE_DATA") or env.get("NETCLAW_DATA") or "/var/lib/netclaw") / "run" / "warmer.sock"


def call(env, request, timeout=5):
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect(str(socket_path(env)))
        s.sendall((json.dumps(request) + "\n").encode())
        out = json.loads(s.makefile().readline() or "{}")
    except (OSError, ValueError):
        return None
    finally:
        s.close()
    if out.get("error") in ("no_gateway_keeper", "unknown_op") or out.get("ok") is None:
        return None
    return out
