"""Which devices may receive the ANTA credentials (spec 211, Appendix C #27).

anta_run_tests takes `host` per call and authenticates with ANTA_USERNAME /
ANTA_PASSWORD from the environment. Without a check, a prompt-steered call sends
those credentials to any address. ANTA_ALLOWED_HOSTS (comma-separated) lists the
hostnames, IP addresses and CIDRs that may be contacted; "*" restores the old
any-host behaviour as an explicit operator choice. Unset or empty refuses every
run: fail closed. Hostnames match by exact name only -- a CIDR never admits a
name, because the name is resolved again later by the transport.
Stdlib only, so the contract tests run without the ANTA venv.
"""

from __future__ import annotations

import ipaddress
import os


def host_refusal(host: str, raw: str | None = None) -> str | None:
    """Why `host` may not receive the configured credentials, or None if it may."""
    raw = os.environ.get("ANTA_ALLOWED_HOSTS", "") if raw is None else raw
    entries = [e.strip() for e in raw.split(",") if e.strip()]
    if not entries:
        return ("ANTA_ALLOWED_HOSTS is not set. List the EOS devices (hostnames, IPs or "
                "CIDRs) that may receive ANTA_USERNAME/ANTA_PASSWORD, or set it to '*' to "
                "allow any host explicitly.")
    target = (host or "").strip().strip("[]").lower()
    if not target or any(c in target for c in "/@ \t\r\n"):
        return f"{host!r} is not a device address"
    if "*" in entries:
        return None
    try:
        ip = ipaddress.ip_address(target)
    except ValueError:
        ip = None
    for entry in entries:
        entry = entry.strip("[]").lower()
        if entry == target:
            return None
        if ip is not None:
            try:
                if ip in ipaddress.ip_network(entry, strict=False):
                    return None
            except ValueError:
                continue
    return (f"{host!r} is not listed in ANTA_ALLOWED_HOSTS; refusing to send device "
            "credentials to it")
