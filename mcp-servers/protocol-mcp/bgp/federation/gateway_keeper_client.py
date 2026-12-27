"""Client for the Edge Border's cold-gateway keeper (deploy/catalyst-edge/risk_warm.py GatewayKeeper), over the warmer's
owner-private unix socket. Inert unless NETCLAW_WARMER_SOCK is set, so every other deployment is unchanged.

  ensure_awake()   wake the gateway if it sleeps and wait for it (first turn after idle pays the start-up, ~30 s)
  begin()/end()    a turn is in flight: the gateway never sleeps under it
"""
import asyncio
import json
import logging
import os
import socket

logger = logging.getLogger(__name__)


def _sock():
    return os.environ.get("NETCLAW_WARMER_SOCK") or ""


def _call(request, timeout):
    path = _sock()
    if not path:
        return {"ok": True, "inert": True}
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(timeout)
    try:
        s.connect(path)
        s.sendall((json.dumps(request) + "\n").encode())
        return json.loads(s.makefile().readline() or "{}")
    except (OSError, ValueError) as exc:
        return {"ok": False, "error": "warmer_unreachable", "detail": str(exc)}
    finally:
        s.close()


def active() -> bool:
    return bool(_sock())


async def state():
    return await asyncio.to_thread(_call, {"op": "gw_status"}, 5)


async def ensure_awake(timeout=None, on_wake=None):
    """Returns the keeper's answer. An unreachable keeper is NOT an error here: the gateway may simply be always-on.
    on_wake(): called once, before waiting, only when the gateway really is asleep (so a caller can tell its own peer)."""
    if not active():
        return {"ok": True, "inert": True}
    if on_wake is not None:
        st = await state()
        if st.get("state") in ("asleep", "waking"):
            try:
                on_wake()
            except Exception as exc:   # noqa: BLE001  an interim notice must never fail the turn
                logger.warning("on_wake notifier failed: %s", exc)
    timeout = float(timeout or os.environ.get("NETCLAW_GATEWAY_WAKE_TIMEOUT_S", "120"))
    out = await asyncio.to_thread(_call, {"op": "gw_wake", "timeout": timeout}, timeout + 10)
    if out.get("error") == "no_gateway_keeper" or out.get("error") == "warmer_unreachable":
        return {"ok": True, "inert": True}
    if not out.get("ok"):
        raise RuntimeError(f"the gateway could not be woken: {out.get('error') or out}")
    if (out.get("waited_s") or 0) > 1:
        logger.info("gateway woke for this turn in %.1fs", out["waited_s"])
    return out


async def begin():
    if active():
        await asyncio.to_thread(_call, {"op": "gw_begin"}, 5)


async def end():
    if active():
        await asyncio.to_thread(_call, {"op": "gw_end"}, 5)
