#!/usr/bin/env python3
"""NetClaw gateway service: read-only NetBox queries (stdlib only)."""
import argparse
import json
import os
import sys
import urllib.parse
import urllib.request


def get(base, token, path, params):
    q = urllib.parse.urlencode({k: v for k, v in params.items() if v})
    req = urllib.request.Request(f"{base.rstrip('/')}/api/{path}/?{q}",
                                 headers={"Authorization": f"Bearer {token}", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)

OBJECTS = {"devices": "dcim/devices", "sites": "dcim/sites", "prefixes": "ipam/prefixes",
           "ip_addresses": "ipam/ip-addresses", "vlans": "ipam/vlans", "interfaces": "dcim/interfaces",
           "status": "status"}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--object", default="")
    ap.add_argument("--site", default="")
    ap.add_argument("--name", default="")
    ap.add_argument("--limit", default="")
    a = ap.parse_args()
    base, token = os.environ.get("NETBOX_URL", ""), os.environ.get("NETBOX_TOKEN", "")
    if not base or not token:
        print(json.dumps({"success": False, "error": "NETBOX_URL and NETBOX_TOKEN are required"})); sys.exit(1)
    obj = a.object or "status"
    if obj not in OBJECTS:
        print(json.dumps({"success": False, "error": f"object must be one of {sorted(OBJECTS)}"})); return
    try:
        if obj == "status":
            req = urllib.request.Request(f"{base.rstrip('/')}/api/status/", headers={"Authorization": f"Bearer {token}"})
            with urllib.request.urlopen(req, timeout=30) as r:
                d = json.load(r)
            print(json.dumps({"success": True, "object": obj, "data": {k: d.get(k) for k in ("netbox-version", "python-version", "plugins")}})); return
        limit = int(a.limit) if a.limit.isdigit() else 25
        d = get(base, token, OBJECTS[obj], {"site": a.site, "name": a.name, "limit": min(limit, 200)})
        rows = [{"id": r.get("id"), "name": r.get("name") or r.get("display") or r.get("prefix") or r.get("address"),
                 "status": (r.get("status") or {}).get("value"), "site": (r.get("site") or {}).get("name")}
                for r in d.get("results", [])]
        print(json.dumps({"success": True, "object": obj, "count": d.get("count"), "results": rows}))
    except Exception as e:
        print(json.dumps({"success": False, "error": f"{type(e).__name__}: {e}"}))

if __name__ == "__main__":
    main()
