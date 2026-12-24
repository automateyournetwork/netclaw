#!/usr/bin/env python3
"""netbox-sync member script (runs ONLY inside the NetBox member; the Border/Edge app never imports or runs it).

  netbox_sync_member.py snapshot --device NAME
  netbox_sync_member.py apply (--plan-b64 B64 | --plan-file PATH)

`snapshot` is read-only. `apply` executes an EXACT plan the Edge app built: it recomputes the plan hash, refuses anything outside
the plan or the allow-list in guard_policy.py, checks every `old` value against NetBox right before changing it (optimistic
concurrency: a mismatch aborts that item and changes nothing in it), never deletes and never touches another device. It talks to
NetBox only through the guarded NetBox CRUD MCP (NETBOX_CRUD_MCP_SCRIPT) via $MCP_CALL; the token lives in the member's environment
and is never read, printed or put on a command line here. Output: one line `NETBOX_SYNC_JSON: {...}`.
"""
from __future__ import annotations
import argparse, base64, hashlib, json, os, sys
from pathlib import Path

_GP = None


def _guard():
    global _GP
    if _GP is None:
        import importlib.util
        script = os.environ.get("NETBOX_CRUD_MCP_SCRIPT", "")
        cands = [Path(script).resolve().parent / "guard_policy.py"] if script else []
        cands.append(Path(__file__).resolve().parents[3] / "mcp-servers" / "netbox-crud-mcp-server" / "guard_policy.py")
        for c in cands:
            if c.is_file():
                spec = importlib.util.spec_from_file_location("netbox_guard_policy", c)
                _GP = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(_GP)
                return _GP
        raise RuntimeError("guard_policy.py not found next to NETBOX_CRUD_MCP_SCRIPT; refusing to run without the allow-list")
    return _GP


MAX_OPS = 60
PLAN_FIELDS = {("update", "dcim.interfaces"): {"enabled", "description"}, ("update", "ipam.ip-addresses"): {"status"},
               ("create", "dcim.interfaces"): {"name", "type", "enabled", "description"},
               ("create", "ipam.ip-addresses"): {"address", "status", "assigned_interface"}}


def plan_hash(plan: dict) -> str:
    body = {"version": plan.get("version"), "kind": plan.get("kind"), "device": plan.get("device"), "ops": plan.get("ops")}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def verify_plan(plan) -> str | None:
    """None when the plan is acceptable, else the reason it is refused."""
    if not isinstance(plan, dict) or plan.get("version") != 1 or plan.get("kind") not in ("push", "rollback"):
        return "not a version 1 push/rollback plan"
    if not isinstance(plan.get("device"), str) or not plan["device"] or not isinstance(plan.get("ops"), list) or not plan["ops"]:
        return "plan has no device or no operations"
    if len(plan["ops"]) > MAX_OPS:
        return f"plan has more than {MAX_OPS} operations"
    if plan_hash(plan) != plan.get("hash"):
        return "plan hash does not match the operations (the plan was altered or corrupted in transit)"
    seen = set()
    for op in plan["ops"]:
        if not isinstance(op, dict) or op.get("op") not in ("update", "create") or not isinstance(op.get("item"), str):
            return "an operation is malformed"
        key = (op["op"], op.get("object_type"))
        if key not in PLAN_FIELDS or op.get("seq") in seen:
            return f"operation {op.get('op')} on {op.get('object_type')} is not permitted"
        seen.add(op.get("seq"))
        if op["op"] == "update":
            if op.get("field") not in PLAN_FIELDS[key] or not isinstance(op.get("id"), int) or isinstance(op.get("id"), bool) \
                    or "old" not in op or "new" not in op:
                return "an update operation has a forbidden field, no id, or no old/new value"
        else:
            f = op.get("fields")
            if not isinstance(f, dict) or not f or set(f) - PLAN_FIELDS[key]:
                return "a create operation carries fields outside the allow-list"
    return None


def _norm(v):
    return "" if v is None else v


def _results(r):
    return (r or {}).get("results") or []


def find_device(call, name):
    rows = _results(call("netbox_list_objects", {"object_type": "dcim.devices", "filters": {"name": name}, "limit": 2}))
    return rows[0] if len(rows) == 1 else None


def snapshot(call, name) -> dict:
    dev = find_device(call, name)
    if not dev:
        return {"ok": True, "device": None, "interfaces": [], "ips": [], "message": f"{name} is not in NetBox"}
    ifs = call("netbox_list_objects", {"object_type": "dcim.interfaces", "filters": {"device_id": dev["id"]}, "limit": 1000})
    ips = call("netbox_list_objects", {"object_type": "ipam.ip-addresses", "filters": {"device_id": dev["id"]}, "limit": 1000})
    if (ifs.get("count") or 0) > len(_results(ifs)) or (ips.get("count") or 0) > len(_results(ips)):
        return {"ok": False, "code": "truncated", "message": "NetBox holds more than 1000 interfaces or IPs for this device; refusing a partial view"}
    return {"ok": True, "device": {"id": dev["id"], "name": dev["name"], "status": (dev.get("status") or {}).get("value")},
            "interfaces": [{"id": i["id"], "name": i["name"], "enabled": bool(i.get("enabled")), "description": _norm(i.get("description")),
                            "type": (i.get("type") or {}).get("value")} for i in _results(ifs)],
            "ips": [{"id": a["id"], "address": a["address"], "status": (a.get("status") or {}).get("value"),
                     "interface": (a.get("assigned_object") or {}).get("name")} for a in _results(ips)]}


def _cur(obj, field):
    v = obj.get(field)
    if isinstance(v, dict) and "value" in v:    # NetBox choice fields come back as {"value":..,"label":..}
        v = v["value"]
    return _norm(v)


def _owned(obj, otype, dev_id):
    if otype == "dcim.interfaces":
        return (obj.get("device") or {}).get("id") == dev_id
    ao = obj.get("assigned_object") or {}
    return (ao.get("device") or {}).get("id") == dev_id


def _changelog(call, otype, oid):
    try:
        t = {"dcim.interfaces": "dcim.interface", "ipam.ip-addresses": "ipam.ipaddress"}[otype]
        rows = _results(call("netbox_list_objects", {"object_type": "core.object-changes",
                                                      "filters": {"changed_object_type": t, "changed_object_id": oid}, "limit": 3}))
        return max((r["id"] for r in rows), default=None)
    except Exception:
        return None


def _iface_by_name(call, dev_id, name):
    rows = _results(call("netbox_list_objects", {"object_type": "dcim.interfaces", "filters": {"device_id": dev_id, "name": name}, "limit": 2}))
    return rows[0] if len(rows) == 1 else None


def _run_item(call, dev_id, devname, ops):
    """(status, detail, [per-op records]). Preflight every op of the item before the first write."""
    recs = []
    for op in ops:                                              # preflight
        if op["op"] == "update":
            obj = call("netbox_get_object", {"object_type": op["object_type"], "object_id": op["id"]})
            if not _owned(obj, op["object_type"], dev_id):
                return "failed", f"{op['object_type']} {op['id']} does not belong to {devname}; nothing changed", recs
            if _cur(obj, op["field"]) != _norm(op["old"]):
                return "failed", (f"NetBox changed since the plan was made: {op['field']} is now {_cur(obj, op['field'])!r}, plan expected "
                                  f"{op['old']!r}; nothing changed for this item"), recs
        elif op["object_type"] == "dcim.interfaces":
            if _iface_by_name(call, dev_id, op["fields"]["name"]):
                return "failed", f"interface {op['fields']['name']} already exists in NetBox; nothing changed", recs
        else:
            if _results(call("netbox_list_objects", {"object_type": "ipam.ip-addresses", "filters": {"address": op["fields"]["address"]}, "limit": 1})):
                return "failed", f"{op['fields']['address']} already exists in NetBox; nothing changed", recs
            if not _iface_by_name(call, dev_id, op["fields"].get("assigned_interface", "")):
                return "failed", "the interface for this IP is not in NetBox on this device; nothing changed", recs
    for op in ops:                                              # execute
        try:
            if op["op"] == "update":
                r = call("netbox_update_object", {"object_type": op["object_type"], "object_id": op["id"],
                                                  "data": {op["field"]: op["new"]}, "partial": True})
                if _cur(r, op["field"]) != _norm(op["new"]):
                    return "failed", f"NetBox did not accept {op['field']}={op['new']!r}", recs
                oid = op["id"]
            elif op["object_type"] == "dcim.interfaces":
                data = dict(op["fields"]); data["device"] = dev_id
                r = call("netbox_create_object", {"object_type": "dcim.interfaces", "data": data}); oid = r["id"]
            else:
                f = op["fields"]; ifc = _iface_by_name(call, dev_id, f["assigned_interface"])
                r = call("netbox_create_object", {"object_type": "ipam.ip-addresses", "data": {
                    "address": f["address"], "status": f.get("status", "active"), "assigned_object_type": "dcim.interface",
                    "assigned_object_id": ifc["id"]}}); oid = r["id"]
            recs.append({"seq": op["seq"], "object_type": op["object_type"], "object_id": oid, "changelog_id": _changelog(call, op["object_type"], oid)})
        except Exception as exc:
            return "failed", f"stopped at operation {op['seq']}: {type(exc).__name__}: {str(exc)[:160]}", recs
    return "ok", f"{len(recs)} operation(s) applied", recs


def apply_plan(call, plan) -> dict:
    why = verify_plan(plan)
    if why:
        return {"ok": False, "code": "plan_refused", "message": why}
    dev = find_device(call, plan["device"])
    if not dev:
        return {"ok": False, "code": "no_device", "message": f"{plan['device']} is not in NetBox; nothing changed"}
    order, by_item = [], {}
    for op in sorted(plan["ops"], key=lambda o: o["seq"]):
        by_item.setdefault(op["item"], []).append(op)
        if op["item"] not in order:
            order.append(op["item"])
    out = []
    for item in order:
        status, detail, recs = _run_item(call, dev["id"], dev["name"], by_item[item])
        out.append({"item": item, "status": status, "detail": detail, "ops": recs})
    return {"ok": True, "kind": plan["kind"], "plan_hash": plan["hash"], "device": plan["device"], "results": out}


# ---- real transport: the guarded MCP through $MCP_CALL (token only in the inherited environment) -----------------------------
def mcp_runner():
    import subprocess
    guard = _guard()
    mcp_call, script = os.environ.get("MCP_CALL"), os.environ.get("NETBOX_CRUD_MCP_SCRIPT")
    if not mcp_call or not script:
        raise RuntimeError("MCP_CALL and NETBOX_CRUD_MCP_SCRIPT must be set in the member environment")

    def call(tool, args):
        guard.check_call(tool, args)                       # the guard also runs inside the server; this is the second lock
        server_python = os.environ.get("NETBOX_CRUD_PYTHON") or sys.executable    # the vendored server needs fastmcp<3 (own venv)
        p = subprocess.run([sys.executable, mcp_call, f"{server_python} -u {script}", tool, json.dumps(args)],
                           capture_output=True, text=True, timeout=90, env=os.environ.copy())
        if p.returncode != 0:
            raise RuntimeError((p.stderr or p.stdout or "tool call failed").strip()[:200])
        res = json.loads(p.stdout)
        if isinstance(res.get("structuredContent"), dict):
            sc = res["structuredContent"]
            return sc.get("result", sc) if isinstance(sc.get("result", sc), dict) else sc
        return json.loads(res["content"][0]["text"])
    return call


def emit(obj):
    print("NETBOX_SYNC_JSON: " + json.dumps(obj, sort_keys=True, separators=(",", ":")))


def main(argv=None, call=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("snapshot"); s.add_argument("--device", required=True)
    a = sub.add_parser("apply"); a.add_argument("--plan-b64"); a.add_argument("--plan-file")
    ns = ap.parse_args(argv)
    try:
        call = call or mcp_runner()
        if ns.cmd == "snapshot":
            emit(snapshot(call, ns.device)); return 0
        raw = base64.b64decode(ns.plan_b64) if ns.plan_b64 else Path(ns.plan_file).read_bytes()
        out = apply_plan(call, json.loads(raw))
        emit(out); return 0 if out.get("ok") else 1
    except Exception as exc:
        emit({"ok": False, "code": "member_script_error", "message": f"{type(exc).__name__}: {str(exc)[:200]}"}); return 2


if __name__ == "__main__":
    sys.exit(main())
