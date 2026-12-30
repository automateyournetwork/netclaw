"""Outbound-only, machine-only iN2N member for a single Nexus evidence check.

The provider is a private mTLS endpoint behind a management tunnel. It owns
external credentials and heavy dependencies. Only a pyATS member forwards a
fixed set of the switch's structured show-command inputs to its local provider.
"""

import asyncio
import http.client
import ipaddress
import json
import os
from pathlib import Path
import signal
import ssl

from bgp.federation.internal_security import dial_options
from bgp.federation.manager import FederationManager
from bgp.federation.runtime import selected
from bgp.federation.service import FederationService
from nxos.fabric import Fabric, read_json, validate
from specialties import PORT, REQUEST, SPECIALTIES, name_for

READS = ("ospf", "isis", "evpn", "nve", "vni", "l2", "interface", "links", "resources")


def verify(member, device, directory):
    env = {"NETCLAW_NXOS_DEVICE": device, "NETCLAW_NXOS_DIR": "/run/nexus"}
    source = Fabric(env)
    snap = source.view()
    if snap["state"] not in ("current", "partial") or snap["tables"]["host"] != device:
        raise ValueError("Fresh local data required")
    t = snap["tables"]
    payload = dict(device=device, version=t["version"]["version"], at=snap["finished"])
    if member == "pyats":
        bundle = read_json(source.path)
        validate(bundle)
        if bundle["finished"] != snap["finished"] or bundle["reads"]["host"].strip() != device:
            raise ValueError("Sample changed")
        payload["reads"] = {k: bundle["reads"][k] for k in READS if k in t and k in bundle["reads"]}
    raw = json.dumps(payload, separators=(",", ":"))
    if len(raw) > 524288:
        raise ValueError("Input exceeds check limit")
    host = ipaddress.IPv4Address(os.environ["NETCLAW_NXOS_RELAY_HOST"])
    if not host.is_private or host.is_multicast or host.is_unspecified:
        raise ValueError
    ctx = ssl.create_default_context(cafile=str(directory / "ca.pem"))
    ctx.load_cert_chain(str(directory / "member.pem"), str(directory / "member.key"))
    conn = http.client.HTTPSConnection(str(host), 28182, timeout=19, context=ctx)
    try:
        conn.request("POST", "/verify/" + member, raw, {"Content-Type": "application/json"})
        reply = conn.getresponse()
        data = reply.read(24577)
        if reply.status != 200 or len(data) > 24576:
            raise ValueError("Private provider unavailable")
        result = json.loads(data)
    finally:
        conn.close()
    if (
        result.get("device") != device
        or result.get("member") != member
        or result.get("at") != snap["finished"]
        or result.get("version") != payload["version"]
    ):
        raise ValueError("Check returned different evidence")
    if member == "pyats":
        for row in result["checks"]:
            name = row["key"]
            if name not in READS:
                raise ValueError
            local = len(t[name]) if name in t and isinstance(t[name], list) else None
            if name == "links":
                import re

                local = (
                    sum(
                        bool(re.fullmatch(r"Eth\d+/\d+(?:/\d+)?", r["interface"]))
                        for r in t.get("links", [])
                    )
                    if name in t
                    else None
                )
            if name == "resources":
                local = t.get("resources", {}).get("cpu")
            row["edge"] = local
            row["state"] = (
                "unknown"
                if local is None or row["genie"] is None
                else "agrees"
                if abs(local - row["genie"]) < 0.1
                else "review"
            )
        result["state"] = "review" if any(r["state"] != "agrees" for r in result["checks"]) else "agrees"
    if member == "netbox" and result.get("state") == "matched" and "links" in t:
        names = {
            r["interface"].replace("Ethernet", "Eth")
            for r in t["links"]
            if r["interface"].startswith("Eth") and r["state"] == "connected"
        }
        known = {n.replace("Ethernet", "Eth") for n in result.pop("interfaces")}
        result.update(missing=sorted(names - known)[:40], observed=len(names), documented=len(known))
        if names - known:
            result["state"] = "drift"
    return json.dumps(result, separators=(",", ":"), allow_nan=False)


class Member(FederationService):
    async def local_member_check(self, skill, text):
        if skill != SPECIALTIES[self.profile] or text != REQUEST:
            raise ValueError("Unsupported task")
        return await asyncio.to_thread(verify, self.profile, self.device, self.directory)


async def run():
    os.umask(0o077)
    env = os.environ
    device = env["NETCLAW_NXOS_DEVICE"]
    risk = name_for(device)
    member = env["NETCLAW_NXOS_MEMBER"]
    specialty = SPECIALTIES[member]
    identity = risk + "/" + member
    directory = Path("/members") / member
    env.update(
        HOME=str(directory),
        OPENCLAW_STATE_DIR=str(directory / "home"),
        N2N_ROLE="member",
        N2N_RISK_NAME=risk,
        N2N_ENABLED_STACKS="in2n",
        N2N_MEMBER_ID=identity,
        N2N_MEMBER_SCOPE=json.dumps([specialty]),
    )
    rt = selected().fence()
    if rt.home != directory / "home":
        raise ValueError
    env["N2N_BASE_DIR"] = str(rt.base)
    db = FederationManager(base_dir=str(rt.base))
    try:
        agent = Member(
            local_as=int(env["NETCLAW_LOCAL_AS"]),
            router_id=env["NETCLAW_ROUTER_ID"],
            display_name=identity,
            manager=db,
        )
        agent.profile, agent.device, agent.directory = member, device, directory
        enrollment = agent.risk.protected_enrollment() or {}
        if (
            agent.risk.role() != "member"
            or agent.risk.self_member_id() != identity
            or not agent.risk.risk_anchor()
            or enrollment.get("installation_id") != rt.installation
            or enrollment.get("member_id") != identity
            or agent.member_scope != {specialty}
            or agent.protected_enabled
        ):
            raise ValueError("Expected one pre-enrolled, scoped member")
        await agent.start_runtime()
        try:
            await serve(agent, identity)
        finally:
            await agent.stop_runtime()
    finally:
        db.close()


async def serve(agent, identity):
    """Python is PID 1 in this role. Docker stop must also interrupt a pending dial."""
    loop = asyncio.get_running_loop()
    task = asyncio.current_task()
    stopping = False

    def stop():
        nonlocal stopping
        if not stopping:
            stopping = True
            task.cancel()

    signals = (signal.SIGTERM, signal.SIGINT)
    for sig in signals:
        loop.add_signal_handler(sig, stop)
    delay = 2
    try:
        while not stopping:
            channel = agent.border_channel
            if channel is None or getattr(channel, "_closed", True):
                try:
                    host, port, opts = dial_options(agent, "127.0.0.1", PORT)
                    await agent.dial_border(host, port, **opts)
                    print(identity, "connected", flush=True)
                    delay = 2
                except Exception as exc:
                    print(identity, "disconnected", type(exc).__name__, flush=True)
                    delay = min(60, delay * 2)
            await asyncio.sleep(delay)
    except asyncio.CancelledError:
        if not stopping:
            raise
    finally:
        stopping = True
        try:
            channel = agent.border_channel
            if channel is not None and not channel._closed:
                await channel.close()
        finally:
            for sig in signals:
                loop.remove_signal_handler(sig)


if __name__ == "__main__":
    asyncio.run(run())
