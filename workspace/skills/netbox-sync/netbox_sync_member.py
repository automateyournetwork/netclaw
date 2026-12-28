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
import argparse, base64, hashlib, json, os, re, sys, time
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
               ("create", "ipam.ip-addresses"): {"address", "status", "assigned_interface"},
               # first-time onboarding (kind "onboard" only): exactly these five creates, never an update, never anything else
               ("create", "dcim.manufacturers"): {"name", "slug"},
               ("create", "dcim.device-types"): {"manufacturer", "model", "slug"},
               ("create", "dcim.sites"): {"name", "slug", "status"},
               ("create", "dcim.device-roles"): {"name", "slug", "color"},
               ("create", "dcim.devices"): {"name", "serial", "device_type", "role", "site", "status", "comments"}}
ONBOARD_TYPES = ("dcim.manufacturers", "dcim.device-types", "dcim.sites", "dcim.device-roles", "dcim.devices")   # dependency order
ONBOARD_ONLY = set(ONBOARD_TYPES)
# fields that name another onboarding object by its natural key; the member turns them into ids
REFS = {"dcim.device-types": {"manufacturer": "dcim.manufacturers"},
        "dcim.devices": {"device_type": "dcim.device-types", "role": "dcim.device-roles", "site": "dcim.sites"}}
# the natural key of each onboarding type (what a lookup and a rollback `expect` use)
NATURAL = {"dcim.manufacturers": "name", "dcim.device-types": "model", "dcim.sites": "name", "dcim.device-roles": "name", "dcim.devices": "name"}


# ---- Ed25519 verification (RFC 8032), copied from ed25519_pure.py; verify only: the member can check an approval, never make one ----
p = 2 ** 255 - 19
d = -121665 * pow(121666, p - 2, p) % p
q = 2 ** 252 + 27742317777372353535851937790883648493

def _sha512(s):
    return hashlib.sha512(s).digest()

def _inv(x):
    return pow(x, p - 2, p)

def _add(P, Q):
    A = (P[1] - P[0]) * (Q[1] - Q[0]) % p
    B = (P[1] + P[0]) * (Q[1] + Q[0]) % p
    C = 2 * P[3] * Q[3] * d % p
    D = 2 * P[2] * Q[2] % p
    E, F, G, H = B - A, D - C, D + C, B + A
    return (E * F % p, G * H % p, F * G % p, E * H % p)

def _mul(s, P):
    Q = (0, 1, 1, 0)
    while s > 0:
        if s & 1:
            Q = _add(Q, P)
        P = _add(P, P)
        s >>= 1
    return Q

def _equal(P, Q):
    return (P[0] * Q[2] - Q[0] * P[2]) % p == 0 and (P[1] * Q[2] - Q[1] * P[2]) % p == 0

_SQRT_M1 = pow(2, (p - 1) // 4, p)

def _recover_x(y, sign):
    if y >= p:
        return None
    x2 = (y * y - 1) * _inv(d * y * y + 1) % p
    if x2 == 0:
        return None if sign else 0
    x = pow(x2, (p + 3) // 8, p)
    if (x * x - x2) % p != 0:
        x = x * _SQRT_M1 % p
    if (x * x - x2) % p != 0:
        return None
    if (x & 1) != sign:
        x = p - x
    return x

_gy = 4 * _inv(5) % p
_gx = _recover_x(_gy, 0)
G = (_gx, _gy, 1, _gx * _gy % p)

def _compress(P):
    zinv = _inv(P[2])
    x, y = P[0] * zinv % p, P[1] * zinv % p
    return int.to_bytes(y | ((x & 1) << 255), 32, "little")

def _decompress(s):
    if len(s) != 32:
        return None
    y = int.from_bytes(s, "little")
    sign, y = y >> 255, y & ((1 << 255) - 1)
    x = _recover_x(y, sign)
    return None if x is None else (x, y, 1, x * y % p)

def ed_verify(public: bytes, msg: bytes, signature: bytes) -> bool:
    if len(public) != 32 or len(signature) != 64:
        return False
    A, R = _decompress(public), _decompress(signature[:32])
    if A is None or R is None:
        return False
    s = int.from_bytes(signature[32:], "little")
    if s >= q:
        return False
    h = int.from_bytes(_sha512(signature[:32] + public + msg), "little") % q
    return _equal(_mul(s, G), _add(R, _mul(h, A)))


APPROVAL_PUB_FILE = "/var/lib/netclaw/netbox-approval/ed25519.pub"
APPROVAL_USED_FILE = os.path.expanduser("~/.netbox-sync-approvals.json")   # fixed: tests replace these module constants, a shell environment cannot


def check_approval(plan, approval_b64, now=None, pub_hex=None, used_file=None):
    """None when a valid, unexpired, unused approval for EXACTLY this plan is present, else why not (fail closed). The nonce is recorded as used."""
    now = time.time() if now is None else now
    if not approval_b64:
        return "approval_required", "No approval was supplied: a plan is applied only with the approval the dashboard recorded for exactly this plan."
    try:
        pub_hex = pub_hex or Path(APPROVAL_PUB_FILE).read_text().strip()      # a fixed path: nothing the environment says can change the key
        pub = bytes.fromhex(pub_hex)
    except (OSError, ValueError):
        return "approval_unverifiable", "The approval verification key is not available here, so nothing is applied."
    try:
        env = json.loads(base64.b64decode(approval_b64))
        raw = env["p"].encode()
        sig = bytes.fromhex(env["s"])
        pay = json.loads(raw)
    except (ValueError, KeyError, TypeError):
        return "approval_invalid", "The approval is not readable."
    if not ed_verify(pub, raw, sig):
        return "approval_invalid", "The approval was not signed by this Border."
    if pay.get("v") != 1 or pay.get("hash") != plan.get("hash") or pay.get("device") != plan.get("device") or pay.get("kind") != plan.get("kind"):
        return "approval_mismatch", "The approval is for a different plan."
    try:
        if float(pay.get("exp", 0)) < now:
            return "approval_expired", "The approval has expired; approve again on the dashboard."
    except (TypeError, ValueError):
        return "approval_invalid", "The approval has no expiry."
    nonce = str(pay.get("nonce") or "")
    uf = Path(used_file or APPROVAL_USED_FILE)
    try:
        import fcntl
        uf.parent.mkdir(parents=True, exist_ok=True)
        with open(str(uf) + ".lock", "w") as lk:
            fcntl.flock(lk, fcntl.LOCK_EX)              # two parallel runs cannot both take the same approval
            try:
                used = json.loads(uf.read_text())
            except (OSError, ValueError):
                used = {}
            if not nonce or nonce in used:
                return "approval_used", "This approval was already used."
            used = {k: v for k, v in used.items() if float(v) > now - 86400}
            used[nonce] = now
            tmp = str(uf) + ".tmp"
            Path(tmp).write_text(json.dumps(used))
            os.replace(tmp, uf)
    except OSError:
        return "approval_unverifiable", "The approval could not be recorded as used, so nothing is applied."
    return None


def plan_hash(plan: dict) -> str:
    body = {"version": plan.get("version"), "kind": plan.get("kind"), "device": plan.get("device"), "ops": plan.get("ops")}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def verify_plan(plan) -> str | None:
    """None when the plan is acceptable, else the reason it is refused."""
    if not isinstance(plan, dict) or plan.get("version") != 1 or plan.get("kind") not in ("push", "rollback", "onboard"):
        return "not a version 1 push/rollback/onboard plan"
    kind = plan["kind"]
    if not isinstance(plan.get("device"), str) or not plan["device"] or not isinstance(plan.get("ops"), list) or not plan["ops"]:
        return "plan has no device or no operations"
    if len(plan["ops"]) > MAX_OPS:
        return f"plan has more than {MAX_OPS} operations"
    if plan_hash(plan) != plan.get("hash"):
        return "plan hash does not match the operations (the plan was altered or corrupted in transit)"
    seen = set()
    for op in plan["ops"]:
        if not isinstance(op, dict) or op.get("op") not in ("update", "create", "delete") or not isinstance(op.get("item"), str):
            return "an operation is malformed"
        key = (op["op"], op.get("object_type"))
        if op["op"] == "delete":              # ONLY a rollback may delete, ONLY an onboarding type, ONLY by recorded id with the expected name
            exp = op.get("expect")
            if kind != "rollback" or op.get("object_type") not in ONBOARD_ONLY or op.get("seq") in seen or not isinstance(op.get("id"), int) \
                    or isinstance(op.get("id"), bool) or not isinstance(exp, dict) or exp.get("field") != NATURAL[op["object_type"]] \
                    or not isinstance(exp.get("value"), str) or not exp["value"]:
                return f"operation delete on {op.get('object_type')} is not permitted"
            seen.add(op.get("seq"))
            continue
        if key not in PLAN_FIELDS or op.get("seq") in seen:
            return f"operation {op.get('op')} on {op.get('object_type')} is not permitted"
        if (op.get("object_type") in ONBOARD_ONLY) != (kind == "onboard") or (kind == "onboard" and op["op"] != "create"):
            return f"{op.get('object_type')} operations are only allowed in an onboarding plan"
        seen.add(op.get("seq"))
        if op["op"] == "update":
            if op.get("field") not in PLAN_FIELDS[key] or not isinstance(op.get("id"), int) or isinstance(op.get("id"), bool) \
                    or "old" not in op or "new" not in op:
                return "an update operation has a forbidden field, no id, or no old/new value"
        else:
            f = op.get("fields")
            if not isinstance(f, dict) or not f or set(f) - PLAN_FIELDS[key] or any(isinstance(v, (dict, list)) for v in f.values()):
                return "a create operation carries fields outside the allow-list"
    return None


def _norm(v):
    return "" if v is None else v


def _results(r):
    return (r or {}).get("results") or []


def find_device(call, name):
    rows = _results(call("netbox_list_objects", {"object_type": "dcim.devices", "filters": {"name": name}, "limit": 2}))
    return rows[0] if len(rows) == 1 else None


def _summ(d):
    return {"id": d["id"], "name": d["name"], "serial": _norm(d.get("serial")), "site": (d.get("site") or {}).get("name")}


def _names(call, otype, key="name", limit=30):
    try:
        return sorted(str(r.get(key)) for r in _results(call("netbox_list_objects", {"object_type": otype, "limit": limit})) if r.get(key))
    except Exception:
        return []


def snapshot(call, name) -> dict:
    rows = _results(call("netbox_list_objects", {"object_type": "dcim.devices", "filters": {"name": name}, "limit": 5}))
    if len(rows) > 1:
        return {"ok": True, "device": None, "case": "multiple", "interfaces": [], "ips": [], "matches": [_summ(d) for d in rows[:5]],
                "message": f"NetBox has {len(rows)} devices named {name}; none was chosen"}
    dev = rows[0] if rows else None
    if not dev:
        near = _results(call("netbox_list_objects", {"object_type": "dcim.devices", "filters": {"name__ic": name}, "limit": 6}))
        if not near:     # a case or domain-suffix difference is the usual cause: try the short name too
            short = name.split(".")[0]
            near = _results(call("netbox_list_objects", {"object_type": "dcim.devices", "filters": {"name__ic": short}, "limit": 6})) if short else []
        if near:
            return {"ok": True, "device": None, "case": "different_name", "interfaces": [], "ips": [], "matches": [_summ(d) for d in near[:6]],
                    "message": f"{name} is not in NetBox, but a device with a similar name is"}
        return {"ok": True, "device": None, "case": "missing", "interfaces": [], "ips": [], "message": f"{name} is not in NetBox",
                "catalog": {"manufacturers": _names(call, "dcim.manufacturers"), "device_types": _names(call, "dcim.device-types", "model", 60),
                            "sites": _names(call, "dcim.sites"), "roles": _names(call, "dcim.device-roles")}}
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
        t = {"dcim.interfaces": "dcim.interface", "ipam.ip-addresses": "ipam.ipaddress", "dcim.manufacturers": "dcim.manufacturer",
             "dcim.device-types": "dcim.devicetype", "dcim.sites": "dcim.site", "dcim.device-roles": "dcim.devicerole", "dcim.devices": "dcim.device"}[otype]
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


def _lookup(call, otype, value):
    key = NATURAL[otype]
    rows = _results(call("netbox_list_objects", {"object_type": otype, "filters": {key: value}, "limit": 3}))
    return rows


def _onboard_item(call, op, refs):
    """(status, detail, recs). Get-or-create by natural key: an object that already exists is reused and NEVER modified, so applying
    the same plan twice creates nothing twice. Only objects this call created are recorded (and so only those can be rolled back)."""
    otype, f = op["object_type"], dict(op["fields"])
    key = NATURAL[otype]
    if otype == "dcim.device-types":      # a model name is only unique per manufacturer
        mid = refs.get(("dcim.manufacturers", f.get("manufacturer")))
        if mid is None:
            return "failed", f"manufacturer {f.get('manufacturer')!r} was not created or found earlier in this plan; nothing changed", []
        rows = [r for r in _lookup(call, otype, f[key]) if (r.get("manufacturer") or {}).get("id") == mid]
    else:
        rows = _lookup(call, otype, f[key])
    if len(rows) > 1 and otype != "dcim.device-types":
        return "failed", f"NetBox has several {otype} named {f[key]!r}; refusing to pick one", []
    if rows:
        if otype == "dcim.devices" and not rows[0].get("id"):
            return "failed", "NetBox returned a device without an id", []
        refs[(otype, f[key])] = rows[0]["id"]
        return "ok", f"{f[key]!r} already exists in NetBox (#{rows[0]['id']}); reused, not modified", []
    for fld, target in REFS.get(otype, {}).items():
        rid = refs.get((target, f.get(fld)))
        if rid is None:
            return "failed", f"{fld} {f.get(fld)!r} was not created or found earlier in this plan; nothing changed", []
        f[fld] = rid
    if otype == "dcim.devices" and f.get("serial"):    # the same physical switch under another name must never become a second device
        other = _results(call("netbox_list_objects", {"object_type": "dcim.devices", "filters": {"serial": f["serial"]}, "limit": 2}))
        if other:
            return "failed", f"serial {f['serial']} already belongs to NetBox device {other[0].get('name')!r}; nothing changed", []
    try:
        r = call("netbox_create_object", {"object_type": otype, "data": f})
        oid = r["id"]
    except Exception as exc:
        return "failed", f"NetBox refused the create: {type(exc).__name__}: {_scrub(str(exc))[:160]}", []
    refs[(otype, op["fields"][key])] = oid
    return "ok", f"created #{oid}", [{"seq": op["seq"], "object_type": otype, "object_id": oid, "changelog_id": _changelog(call, otype, oid)}]


def _delete_item(call, op):
    """Rollback of an onboarding plan: delete ONE object by the recorded id, and only if it still is the object we created."""
    otype = op["object_type"]
    try:
        obj = call("netbox_get_object", {"object_type": otype, "object_id": op["id"]})
    except Exception:
        return "ok", f"{otype} #{op['id']} is already gone; nothing to delete", []
    if _norm(obj.get(op["expect"]["field"])) != op["expect"]["value"]:
        return "failed", f"{otype} #{op['id']} is not {op['expect']['value']!r} any more; it was NOT deleted", []
    if otype == "dcim.devices" and _results(call("netbox_list_objects", {"object_type": "dcim.interfaces", "filters": {"device_id": op["id"]}, "limit": 1})):
        return "failed", "the device now has interfaces in NetBox (added after onboarding); it was NOT deleted. Remove them in NetBox first.", []
    try:
        call("netbox_delete_object", {"object_type": otype, "object_id": op["id"]})
    except Exception as exc:
        return "failed", f"NetBox refused the delete (something still uses it): {_scrub(str(exc))[:140]}", []
    return "ok", f"deleted {otype} #{op['id']}", [{"seq": op["seq"], "object_type": otype, "object_id": op["id"], "changelog_id": None}]


def _scrub(text):
    tok = os.environ.get("NETBOX_TOKEN", "")
    text = str(text)
    if tok:
        text = text.replace(tok, "[redacted]")
    return re.sub(r"(?i)(token|bearer)\s+[A-Za-z0-9._\-]{8,}", r"\1 [redacted]", text)


def apply_plan(call, plan) -> dict:
    why = verify_plan(plan)
    if why:
        return {"ok": False, "code": "plan_refused", "message": why}
    order, by_item = [], {}
    for op in sorted(plan["ops"], key=lambda o: o["seq"]):
        by_item.setdefault(op["item"], []).append(op)
        if op["item"] not in order:
            order.append(op["item"])
    out = []
    if plan["kind"] == "onboard":
        refs, failed = {}, False
        for item in order:
            op = by_item[item][0]
            if failed:       # a dependency failed: do not try the rest, so nothing is created without its parents
                out.append({"item": item, "status": "skipped", "detail": "an earlier step failed; not attempted", "ops": []})
                continue
            status, detail, recs = _onboard_item(call, op, refs)
            failed = status != "ok"
            out.append({"item": item, "status": status, "detail": detail, "ops": recs})
        return {"ok": True, "kind": plan["kind"], "plan_hash": plan["hash"], "device": plan["device"], "results": out}
    deletes_only = all(o["op"] == "delete" for o in plan["ops"])
    dev = None if deletes_only else find_device(call, plan["device"])
    if not dev and not deletes_only:
        return {"ok": False, "code": "no_device", "message": f"{plan['device']} is not in NetBox; nothing changed"}
    stop = False
    for item in order:
        if deletes_only:
            if stop:     # children go first; once one stays, its parents must stay too
                out.append({"item": item, "status": "skipped", "detail": "an earlier delete did not happen; not attempted", "ops": []})
                continue
            status, detail, recs = _delete_item(call, by_item[item][0])
            stop = status != "ok"
        else:
            status, detail, recs = _run_item(call, dev["id"], dev["name"], by_item[item])
        out.append({"item": item, "status": status, "detail": detail, "ops": recs})
    return {"ok": True, "kind": plan["kind"], "plan_hash": plan["hash"], "device": plan["device"], "results": out}


def _member_env():
    """The environment for the NetBox tool server: this process's, with NETBOX_URL / NETBOX_TOKEN filled from the member's own .env when the agent's
    exec dropped them. Values stay in memory; they are never printed."""
    env = os.environ.copy()
    if env.get("NETBOX_URL") and env.get("NETBOX_TOKEN"):
        return env
    for d in (env.get("OPENCLAW_STATE_DIR"), "/var/lib/netclaw/members/netbox"):
        try:
            for line in open(os.path.join(d, ".env"), encoding="utf-8"):
                k, _, v = line.strip().partition("=")
                if k in ("NETBOX_URL", "NETBOX_TOKEN") and v and not env.get(k):
                    env[k] = v.strip().strip('"').strip("'")
        except (OSError, TypeError):
            continue
        if env.get("NETBOX_URL") and env.get("NETBOX_TOKEN"):
            break
    return env


def _tool_error_tail(text):
    """The END of the tool server's stderr (a Python traceback names the real problem on its last lines), scrubbed, never the first 200 characters."""
    lines = [ln.rstrip() for ln in str(text).strip().splitlines() if ln.strip()]
    out = " | ".join(lines[-4:])
    out = re.sub(r"input_value=.*?(?=, input_type=|\])", "input_value=<hidden>", out)     # pydantic echoes the rejected VALUE: never pass that on
    return _scrub(out)[:400]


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
        env = _member_env()
        p = None
        for attempt in range(3):
            p = subprocess.run([sys.executable, mcp_call, f"{server_python} -u {script}", tool, json.dumps(args)],
                               capture_output=True, text=True, timeout=90, env=env, cwd="/")   # fixed folder: no stray .env can be read
            # "No response to initialize" = the tool server died or stalled BEFORE any request reached it, so nothing was sent to NetBox and a retry
            # cannot repeat a write. Anything later than that is never retried here.
            if p.returncode != 0 and "No response to initialize" in (p.stderr or "") and attempt < 2:
                time.sleep(3)
                continue
            break
        if p.returncode != 0:
            raise RuntimeError(_tool_error_tail(p.stderr or p.stdout or "tool call failed"))
        res = json.loads(p.stdout)
        if isinstance(res.get("structuredContent"), dict):
            sc = res["structuredContent"]
            return sc.get("result", sc) if isinstance(sc.get("result", sc), dict) else sc
        return json.loads(res["content"][0]["text"])
    return call


def classify_error(exc):
    """A NetBox failure the operator can act on. Never echoes a token: the text is scrubbed first."""
    raw = _scrub(f"{type(exc).__name__}: {exc}")
    low = raw.lower()
    if any(w in low for w in ("401", "403", "unauthorized", "forbidden", "invalid token", "authentication credentials", "invalid v1 token", "permission denied")):
        return "token_invalid", "NetBox rejected the API token (invalid, expired or without permission). Create or fix the token in NetBox and update the NetBox member."
    if any(w in low for w in ("connect", "timed out", "timeout", "name or service", "resolve", "unreachable", "refused", "ssl", "certificate", "502", "503", "504")):
        return "netbox_unreachable", "NetBox could not be reached from the NetBox member (network, URL or certificate). " + raw[:120]
    return "member_script_error", raw[:200]


def emit(obj):
    print("NETBOX_SYNC_JSON: " + json.dumps(obj, sort_keys=True, separators=(",", ":")))


def main(argv=None, call=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("snapshot"); s.add_argument("--device", required=True)
    a = sub.add_parser("apply"); a.add_argument("--plan-b64"); a.add_argument("--plan-file"); a.add_argument("--approval-b64")
    ns = ap.parse_args(argv)
    try:
        if call is None and not os.environ.get("NETBOX_TOKEN"):
            emit({"ok": False, "code": "token_missing", "message": "The NetBox member has no NetBox API token configured (NETBOX_TOKEN is not set in its environment)."}); return 3
        call = call or mcp_runner()
        if ns.cmd == "snapshot":
            emit(snapshot(call, ns.device)); return 0
        raw = base64.b64decode(ns.plan_b64) if ns.plan_b64 else Path(ns.plan_file).read_bytes()
        plan = json.loads(raw)
        bad = verify_plan(plan)
        if bad:
            emit({"ok": False, "code": "plan_refused", "message": bad}); return 1
        why = check_approval(plan, ns.approval_b64)
        if why:
            emit({"ok": False, "code": why[0], "message": why[1]}); return 1
        out = apply_plan(call, plan)
        emit(out); return 0 if out.get("ok") else 1
    except Exception as exc:
        code, msg = classify_error(exc)
        emit({"ok": False, "code": code, "message": msg}); return 2


if __name__ == "__main__":
    sys.exit(main())
