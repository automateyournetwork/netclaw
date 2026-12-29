#!/usr/bin/env python3
"""Model the lab Catalyst 9300 in a NetBox (spec 9000): site, manufacturer, device type, role, device, interfaces.

Idempotent get-or-create, additive only (never deletes or edits what is there).  The NetBox member's drift check compares
this intended state with the switch.  Reads LOCAL_NETBOX_URL / LOCAL_NETBOX_TOKEN and the C9K_* switch login from .env
(never printed).  Interfaces and their admin state come from the live switch (`show ip interface brief`, read only).

    python3 scripts/catalyst-edge/catalyst_netbox_seed.py            # dry run: prints what it would create
    python3 scripts/catalyst-edge/catalyst_netbox_seed.py --apply
    python3 scripts/catalyst-edge/catalyst_netbox_seed.py --remove --apply   # delete exactly what this script creates (dry run without --apply)
    python3 scripts/catalyst-edge/catalyst_netbox_seed.py --reset --apply    # remove, then create again: a clean state for a fresh smoke test
"""
from __future__ import annotations
import argparse, re, sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]   # scripts/, where catalyst_edge.py lives
sys.path.insert(0, str(HERE))
import catalyst_edge as ce  # noqa: E402
import httpx  # noqa: E402

SITE, MFR, MODEL, ROLE = "DevNet Sandbox", "Cisco", "C9300-48T", "Access switch"


def slug(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


_ABBR = {"Ap": "AppGigabitEthernet", "Fo": "FortyGigabitEthernet", "Gi": "GigabitEthernet", "Te": "TenGigabitEthernet",
         "Twe": "TwentyFiveGigE", "Po": "Port-channel", "Vl": "Vlan", "Lo": "Loopback", "Tu": "Tunnel", "Nu": "Null"}


def full_name(n: str) -> str:
    """`show ip interface brief` abbreviates some names; RESTCONF (and so the drift check) uses the full ones."""
    m = re.match(r"^([A-Za-z]+)(\d.*)$", n)
    if m and m.group(1) in _ABBR and not n.startswith(tuple(_ABBR.values())):
        return _ABBR[m.group(1)] + m.group(2)
    return n


def iface_type(name: str) -> str:
    if name.startswith("FortyGigabit"):
        return "40gbase-x-qsfpp"
    if name.startswith("TenGigabit"):
        return "10gbase-x-sfpp"
    if name.startswith("GigabitEthernet"):
        return "1000base-t"
    return "lag" if name.startswith("Port-channel") else "other"


def switch_interfaces(env) -> tuple[str, dict]:
    cli = ce.Cli(env)
    host = ""
    for ln in cli.run("show running-config | include ^hostname", 3).splitlines():
        if ln.startswith("hostname "):
            host = ln.split()[1]
    out = cli.run("show ip interface brief", 5)
    cli.close()
    ifs = {}
    for ln in out.splitlines():
        m = re.match(r"^(\S+)\s+\S+\s+\S+\s+\S+\s+(administratively down|up|down|deleted)\s+(\S+)", ln.strip())
        if m and not m.group(1).startswith(("Interface", "show")):
            ifs[full_name(m.group(1))] = m.group(2) != "administratively down"
    return host or "cat9300", ifs


def remove(c, apply: bool) -> None:
    """Delete only what seed creates: the device (its interfaces go with it), then the role, device type, manufacturer and
    site by their exact names.  Anything NetBox protects (still in use by something else) is reported and left alone."""
    def ids(path, find):
        r = c.get(path, params=find); r.raise_for_status()
        return [x["id"] for x in r.json().get("results", [])]
    plan = [("/api/dcim/devices/", {"site": slug(SITE), "role": slug(ROLE)}, "devices (with their interfaces)"),
            ("/api/dcim/device-roles/", {"name": ROLE}, f"role {ROLE}"),
            ("/api/dcim/device-types/", {"model": MODEL}, f"device type {MODEL}"),
            ("/api/dcim/manufacturers/", {"name": MFR}, f"manufacturer {MFR}"),
            ("/api/dcim/sites/", {"name": SITE}, f"site {SITE}")]
    for path, find, label in plan:
        try:
            found = ids(path, find)
        except httpx.HTTPError:
            found = []   # NetBox answers 400 to a filter naming something it does not have: nothing to remove
        if not found:
            print(f"  absent  {label}"); continue
        for i in found:
            print(f"  {'delete ' if apply else 'would delete'} {label} (id {i})")
            if apply:
                r = c.delete(f"{path}{i}/")
                if r.status_code >= 400:
                    print(f"    left in place (NetBox said {r.status_code}: {r.text[:160]})")
    print("removed" if apply else "dry run only; re-run with --apply")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--remove", action="store_true", help="delete the objects this script creates (by their exact names)")
    ap.add_argument("--reset", action="store_true", help="remove, then create again")
    a = ap.parse_args()
    env = ce.load_env(str(HERE.parent / ".env"))
    url, tok = env.get("LOCAL_NETBOX_URL", "http://127.0.0.1:8000").rstrip("/"), env.get("LOCAL_NETBOX_TOKEN", "")
    if not tok:
        print("LOCAL_NETBOX_TOKEN is not set in .env"); return 2
    h = {"Authorization": f"Token {tok}", "Accept": "application/json"}
    c = httpx.Client(base_url=url, headers=h, timeout=30)
    if a.remove or a.reset:
        remove(c, a.apply)
        if a.remove:
            return 0
    name, ifs = switch_interfaces(env)
    print(f"switch {name}: {len(ifs)} interfaces read")

    def get_or_create(path, find, body, label):
        r = c.get(path, params=find); r.raise_for_status()
        res = r.json().get("results", [])
        if res:
            print(f"  exists  {label}"); return res[0]["id"]
        print(f"  {'create ' if a.apply else 'would create'} {label}")
        if not a.apply:
            return 0
        r = c.post(path, json=body)
        if r.status_code >= 400:
            print(f"    NetBox said {r.status_code}: {r.text[:300]}"); r.raise_for_status()
        return r.json()["id"]

    site = get_or_create("/api/dcim/sites/", {"name": SITE}, {"name": SITE, "slug": slug(SITE), "status": "active"}, f"site {SITE}")
    mfr = get_or_create("/api/dcim/manufacturers/", {"name": MFR}, {"name": MFR, "slug": slug(MFR)}, f"manufacturer {MFR}")
    dtype = get_or_create("/api/dcim/device-types/", {"model": MODEL}, {"manufacturer": mfr, "model": MODEL, "slug": slug(MODEL)}, f"device type {MODEL}")
    role = get_or_create("/api/dcim/device-roles/", {"name": ROLE}, {"name": ROLE, "slug": slug(ROLE), "color": "2196f3"}, f"role {ROLE}")
    dev = get_or_create("/api/dcim/devices/", {"name": name},
                        {"name": name, "device_type": dtype, "role": role, "site": site, "status": "active"}, f"device {name}")
    for ifn, up in sorted(ifs.items()):
        if ifn.startswith(("Vlan", "Loopback", "Null", "Tunnel")):
            continue   # the drift check skips these as well
        if not dev:   # dry run and the device is not there yet: NetBox answers 400 to a filter on a missing device
            print(f"  would create interface {ifn} (enabled={up})"); continue
        get_or_create("/api/dcim/interfaces/", {"device": name, "name": ifn},
                      {"device": dev, "name": ifn, "type": iface_type(ifn), "enabled": up}, f"interface {ifn}")
    print("done" if a.apply else "dry run only; re-run with --apply")
    return 0


if __name__ == "__main__":
    sys.exit(main())
