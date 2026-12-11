"""Deterministic Qualys assessment logic for NetClaw (spec 216). Standard library only.

Takes the JSON envelopes the allowlisted qualys-cli-mcp tools return
(``{"ok", "data", "exit_code", "error", "error_type", "command", "_truncated"}``)
plus the approved NetClaw inventory, and produces one report:

* every inventory device gets a state per assessment type (VM, PC):
  ``assessed`` | ``stale`` | ``not_assessed`` | ``unmatched`` | ``not_visible`` |
  ``unknown`` (service failure or incomplete page) | ``not_configured`` (PC only);
* a service failure or permission denial is recorded ONCE in ``failures`` and
  devices point at it -- it is never repeated per device;
* an empty response is never a pass: "no matching findings" is only reported
  for a device whose last scan is inside the stale window and whose detection
  query was complete;
* a WARNING next-page URL (``id_min=...``) or a ``_truncated`` marker makes the
  affected result ``incomplete``.

The skill follows the same rules in chat; ``scripts/qualys_netclaw.py report``
runs this module for administrators who operate without AI.
"""
from __future__ import annotations

import ipaddress
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlparse

VALIDATION_LABEL = "mock-tested, not live-validated"
PRIORITY_ROLES = ("router", "switch", "firewall")
STATE_ORDER = ("not_visible", "unknown", "not_configured", "unmatched", "not_assessed", "stale", "assessed")

_PERMISSION_RE = re.compile(r"permission|not authori[sz]ed|forbidden|\b403\b|access denied|insufficient privilege", re.I)
_POLICY_BLOCK_RE = re.compile(r"not in allowed list|Write operations are denied|managed by qualys-cli-mcp|Unknown module", re.I)
_RETRYABLE_TYPES = {"rate_limit", "timeout", "server_error"}


# ---------------------------------------------------------------- envelopes --

def _walk(obj, key):
    """Yield every value stored under ``key`` anywhere in a parsed XML-as-JSON tree."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == key:
                yield v
            yield from _walk(v, key)
    elif isinstance(obj, list):
        for item in obj:
            yield from _walk(item, key)


def _as_list(value):
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def next_page(data) -> dict | None:
    """Return the Qualys truncation WARNING (with id_min) if the response has one."""
    for warn in _walk(data, "WARNING"):
        for w in _as_list(warn):
            if isinstance(w, dict) and w.get("URL"):
                q = parse_qs(urlparse(str(w["URL"])).query)
                return {"code": w.get("CODE"), "text": w.get("TEXT"), "url": w["URL"],
                        "id_min": (q.get("id_min") or [None])[0]}
    return None


def classify(resp) -> dict:
    """Classify one tool envelope: ok / permission_denied / blocked_by_policy / service_failure."""
    if not isinstance(resp, dict) or "ok" not in resp:
        return {"status": "service_failure", "kind": "malformed_response", "reason": "response was not a qualys-cli-mcp envelope",
                "incomplete": True, "next_page": None}
    if resp.get("ok"):
        data = resp.get("data")
        page = next_page(data)
        truncated = bool(resp.get("_truncated"))
        return {"status": "ok", "kind": None, "reason": None, "incomplete": bool(page) or truncated,
                "next_page": page, "truncated": truncated}
    err = str(resp.get("error") or "")
    etype = str(resp.get("error_type") or "")
    code = resp.get("exit_code")
    if _POLICY_BLOCK_RE.search(err):
        return {"status": "blocked_by_policy", "kind": "policy", "reason": err, "incomplete": True, "next_page": None}
    if etype == "auth_error" or code == 3 or _PERMISSION_RE.search(err):
        return {"status": "permission_denied", "kind": etype or "auth_error", "reason": err, "incomplete": True, "next_page": None}
    kind = etype if etype in _RETRYABLE_TYPES else ({-1: "timeout", 5: "rate_limit", 6: "timeout", 7: "server_error"}.get(code) or etype or "error")
    return {"status": "service_failure", "kind": kind, "reason": err, "incomplete": True, "next_page": None}


# ------------------------------------------------------------------- parsing --

def parse_time(value) -> datetime | None:
    if not value:
        return None
    s = str(value).strip()
    for fmt in ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S%z", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%m/%d/%Y %H:%M:%S", "%m/%d/%Y"):
        try:
            dt = datetime.strptime(s, fmt)
            return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _iso(dt: datetime | None) -> str | None:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ") if dt else None


def hosts_of(data) -> list[dict]:
    out = []
    for value in _walk(data, "HOST"):
        out.extend(h for h in _as_list(value) if isinstance(h, dict) and ("IP" in h or "ID" in h))
    if not out and isinstance(data, list):  # --all flat shape
        out = [h for h in data if isinstance(h, dict) and "IP" in h]
    return out


def _host_ident(h: dict) -> dict:
    return {"host_id": str(h.get("ID") or ""), "ip": str(h.get("IP") or ""), "dns": h.get("DNS") or "",
            "netbios": h.get("NETBIOS") or "", "os": h.get("OS") or ""}


def normalize_host_list(resp) -> dict:
    return {h["ip"]: h for h in (_host_ident(x) for x in hosts_of((resp or {}).get("data"))) if h["ip"]}


def normalize_scan_coverage(resp) -> dict:
    out = {}
    for h in hosts_of((resp or {}).get("data")):
        rec = _host_ident(h)
        when = (parse_time(h.get("LAST_VM_SCANNED_DATE")) or parse_time(h.get("LAST_SCAN_DATETIME"))
                or parse_time(h.get("LAST_VM_AUTH_SCANNED_DATE")))
        rec["last_vm_scanned"] = when
        rec["authenticated_scan"] = parse_time(h.get("LAST_VM_AUTH_SCANNED_DATE"))
        if rec["ip"]:
            out[rec["ip"]] = rec
    return out


def normalize_detections(resp) -> dict:
    """{ip: [finding, ...]} for confirmed/potential detections (information-gathered excluded)."""
    out: dict[str, list] = {}
    for h in hosts_of((resp or {}).get("data")):
        ident = _host_ident(h)
        dets = []
        for dl in _as_list(h.get("DETECTION_LIST")):
            if isinstance(dl, dict):
                dets.extend(_as_list(dl.get("DETECTION")))
        for d in dets:
            if not isinstance(d, dict):
                continue
            if str(d.get("TYPE", "")).lower() in ("info", "ig"):
                continue
            out.setdefault(ident["ip"], []).append({
                "qid": str(d.get("QID") or ""), "severity": _int(d.get("SEVERITY")), "type": d.get("TYPE"),
                "status": d.get("STATUS"), "first_found": d.get("FIRST_FOUND_DATETIME"),
                "last_found": d.get("LAST_FOUND_DATETIME"), "last_test": d.get("LAST_TEST_DATETIME"),
                "observed": d.get("LAST_FOUND_DATETIME") or d.get("LAST_TEST_DATETIME"),
                "cves": [], "title": None,
            })
        out.setdefault(ident["ip"], [])
    return out


def kb_cves(resp) -> dict:
    """{qid: {"cves": [...], "title": str}} from a KnowledgeBase lookup."""
    out = {}
    for value in _walk((resp or {}).get("data"), "VULN"):
        for v in _as_list(value):
            if not isinstance(v, dict) or not v.get("QID"):
                continue
            cves = []
            for cl in _as_list(v.get("CVE_LIST")):
                if isinstance(cl, dict):
                    cves.extend(str(c.get("ID")) for c in _as_list(cl.get("CVE")) if isinstance(c, dict) and c.get("ID"))
            out[str(v["QID"])] = {"cves": cves, "title": v.get("TITLE")}
    return out


def normalize_posture(resp, policy_id: str) -> dict:
    """{"hosts": {host_id: glossary}, "rows": [...], "policy_title": str|None, "controls": {id: statement}}."""
    data = (resp or {}).get("data")
    glossary_hosts = {}
    controls = {}
    for g in _walk(data, "GLOSSARY"):
        for gl in _as_list(g):
            if not isinstance(gl, dict):
                continue
            for hl in _as_list(gl.get("HOST_LIST")):
                for h in _as_list((hl or {}).get("HOST") if isinstance(hl, dict) else None):
                    if isinstance(h, dict):
                        rec = _host_ident(h)
                        rec["last_compliance_scan"] = parse_time(h.get("LAST_COMPLIANCE_SCAN_DATETIME"))
                        glossary_hosts[rec["host_id"]] = rec
            for cl in _as_list(gl.get("CONTROL_LIST")):
                for c in _as_list((cl or {}).get("CONTROL") if isinstance(cl, dict) else None):
                    if isinstance(c, dict) and c.get("ID"):
                        controls[str(c["ID"])] = {"statement": c.get("STATEMENT"), "criticality": c.get("CRITICALITY")}
    title = None
    for p in _walk(data, "POLICY"):
        for pol in _as_list(p):
            if isinstance(pol, dict) and pol.get("TITLE"):
                title = pol["TITLE"]
    rows = []
    for value in _walk(data, "INFO"):
        for r in _as_list(value):
            if not isinstance(r, dict) or "HOST_ID" not in r:
                continue
            cid = str(r.get("CONTROL_ID") or "")
            rows.append({
                "host_id": str(r.get("HOST_ID")), "control_id": cid, "status": r.get("STATUS"),
                "statement": (controls.get(cid) or {}).get("statement"),
                "criticality": (controls.get(cid) or {}).get("criticality"),
                "evaluated": parse_time(r.get("EVALUATION_DATE")) or parse_time(r.get("POSTURE_MODIFIED_DATE")),
                "first_fail": r.get("FIRST_FAIL_DATE"), "policy_id": str(policy_id),
            })
    for r in rows:  # statements may precede or follow INFO_LIST
        if r["statement"] is None and r["control_id"] in controls:
            r["statement"] = controls[r["control_id"]]["statement"]
            r["criticality"] = controls[r["control_id"]]["criticality"]
    return {"hosts": glossary_hosts, "rows": rows, "policy_title": title, "controls": controls}


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


# ----------------------------------------------------------------- inventory --

def _clean_ip(v) -> str:
    if isinstance(v, dict):
        v = v.get("address") or v.get("display") or ""
    s = str(v or "").split("/")[0].strip()
    try:
        return str(ipaddress.ip_address(s))
    except ValueError:
        return ""


def _name_of(v) -> str:
    if isinstance(v, dict):
        return str(v.get("slug") or v.get("name") or v.get("display") or "")
    return str(v or "")


def normalize_inventory(raw, source: str = "inventory") -> list[dict]:
    """Accept a plain device list, a NetBox/Nautobot devices export, or a pyATS testbed dict."""
    devices = []
    if isinstance(raw, dict) and isinstance(raw.get("devices"), dict):  # pyATS testbed
        source = "pyats-testbed"
        for name, d in raw["devices"].items():
            d = d or {}
            conns = d.get("connections") or {}
            ip = ""
            for c in conns.values():
                if isinstance(c, dict) and c.get("ip"):
                    ip = _clean_ip(c["ip"])
                    break
            custom = d.get("custom") or {}
            devices.append({"name": name, "ip": ip, "serial": str(custom.get("serial") or ""),
                            "platform": str(d.get("platform") or d.get("os") or ""),
                            "role": str(d.get("type") or custom.get("role") or ""), "source": source})
        return devices
    rows = raw.get("results") if isinstance(raw, dict) else raw
    for d in rows or []:
        if not isinstance(d, dict):
            continue
        ip = _clean_ip(d.get("ip") or d.get("primary_ip4") or d.get("primary_ip") or "")
        role = _name_of(d.get("role") or d.get("device_role") or "")
        devices.append({"name": str(d.get("name") or d.get("hostname") or ""), "ip": ip,
                        "serial": str(d.get("serial") or ""), "platform": _name_of(d.get("platform") or d.get("os") or ""),
                        "role": role, "source": d.get("source") or source})
    return devices


def load_inventory(path: str | Path) -> list[dict]:
    p = Path(path)
    text = p.read_text(encoding="utf-8")
    if p.suffix.lower() in (".yaml", ".yml"):
        import yaml  # available in the component venv (qualys-cli depends on PyYAML)
        return normalize_inventory(yaml.safe_load(text), "pyats-testbed")
    return normalize_inventory(json.loads(text))


def is_priority(device: dict) -> bool:
    role = (device.get("role") or "").lower()
    return any(r in role for r in PRIORITY_ROLES)


def _short(name: str) -> str:
    return (name or "").strip().lower().split(".")[0]


def identity(device: dict, qualys: dict | None) -> dict:
    """Verify an IP match with the hostname when both sides carry one."""
    if not qualys:
        return {"match": "none", "verified_by": []}
    names = {_short(qualys.get("dns", "")), _short(qualys.get("netbios", ""))} - {""}
    mine = _short(device.get("name", ""))
    if names and mine:
        if mine in names:
            return {"match": "verified", "verified_by": ["ip", "hostname"]}
        return {"match": "conflict", "verified_by": ["ip"],
                "reason": f"Qualys names {sorted(names)} do not match inventory name {mine!r}"}
    return {"match": "ip_only", "verified_by": ["ip"],
            "reason": "Qualys record carries no DNS/NetBIOS name; serial is not returned by the allowlisted tools"}


# -------------------------------------------------------------------- report --

class _Failures:
    def __init__(self):
        self.items: list[dict] = []
        self._key = {}

    def add(self, service: str, cls: dict, command: str | None = None) -> str:
        key = (service, cls["status"], cls.get("kind"))
        if key not in self._key:
            fid = f"F{len(self.items) + 1}"
            self._key[key] = fid
            self.items.append({"id": fid, "service": service, "status": cls["status"], "kind": cls.get("kind"),
                               "reason": cls.get("reason"), "command": command, "affected_devices": 0})
        return self._key[key]

    def touch(self, fid: str):
        for f in self.items:
            if f["id"] == fid:
                f["affected_devices"] += 1


def _merge(responses, normalizer, failures: _Failures, service: str):
    """Normalize a list of batch envelopes. Returns (merged, failure_id|None, incomplete, pages)."""
    merged: dict = {}
    fid = None
    incomplete = False
    pages = []
    for resp in _as_list(responses):
        cls = classify(resp)
        if cls["status"] != "ok":
            fid = failures.add(service, cls, (resp or {}).get("command") if isinstance(resp, dict) else None)
            continue
        if cls["incomplete"]:
            incomplete = True
            pages.append(cls.get("next_page") or {"truncated": True})
        for k, v in normalizer(resp).items():
            if isinstance(v, list):
                merged.setdefault(k, []).extend(v)
            else:
                merged[k] = v
    return merged, fid, incomplete, pages


def build_report(inventory: list[dict], responses: dict, *, now: datetime | None = None,
                 vm_stale_days: int = 30, pc_stale_days: int = 30, policy_ids: list[str] | None = None) -> dict:
    """responses keys: host_list, scan_coverage, detections, kb (lists of envelopes), posture {policy_id: [envelopes]}."""
    now = now or datetime.now(timezone.utc)
    failures = _Failures()
    host_list, hl_fail, hl_inc, hl_pages = _merge(responses.get("host_list"), normalize_host_list, failures, "vm")
    scans, sc_fail, sc_inc, sc_pages = _merge(responses.get("scan_coverage"), normalize_scan_coverage, failures, "vm")
    dets, det_fail, det_inc, det_pages = _merge(responses.get("detections"), normalize_detections, failures, "vm")
    kb, _kb_fail, _kb_inc, _ = _merge(responses.get("kb"), kb_cves, failures, "vm-kb")
    for findings in dets.values():
        for f in findings:
            meta = kb.get(f["qid"]) or {}
            f["cves"] = meta.get("cves", [])
            f["title"] = meta.get("title")
    vm_fail = next((f for f in (sc_fail, hl_fail, det_fail) if f), None)

    policy_ids = [str(p) for p in (policy_ids if policy_ids is not None else list((responses.get("posture") or {}).keys()))]
    posture = {}
    for pid in policy_ids:
        envs = (responses.get("posture") or {}).get(pid)
        if envs is None:
            posture[pid] = {"fail": None, "incomplete": True, "pages": [], "hosts": {}, "rows": [], "title": None, "missing": True}
            continue
        merged_hosts, merged_rows, title, fail, inc, pages = {}, [], None, None, False, []
        for resp in _as_list(envs):
            cls = classify(resp)
            if cls["status"] != "ok":
                fail = failures.add(f"pc:{pid}", cls, resp.get("command") if isinstance(resp, dict) else None)
                continue
            if cls["incomplete"]:
                inc = True
                pages.append(cls.get("next_page") or {"truncated": True})
            norm = normalize_posture(resp, pid)
            merged_hosts.update(norm["hosts"])
            merged_rows.extend(norm["rows"])
            title = title or norm["policy_title"]
        posture[pid] = {"fail": fail, "incomplete": inc, "pages": pages, "hosts": merged_hosts, "rows": merged_rows, "title": title}

    def failure_status(fid):
        return next(f["status"] for f in failures.items if f["id"] == fid)

    devices = []
    inv_ips = set()
    for dev in sorted(inventory, key=lambda d: (not is_priority(d), d.get("name", ""))):
        ip = dev.get("ip", "")
        inv_ips.add(ip)
        q = scans.get(ip) or host_list.get(ip)
        ident = identity(dev, q)
        entry = {"name": dev.get("name"), "ip": ip, "role": dev.get("role"), "platform": dev.get("platform"),
                 "serial": dev.get("serial") or None, "source": dev.get("source"), "priority": is_priority(dev),
                 "qualys_host_id": (q or {}).get("host_id") or None, "identity": ident}

        # ---- VM ----
        vm = {"state": None, "last_assessed": None, "findings": [], "result": None, "failure": None}
        if not ip:
            vm.update(state="unmatched", result="inventory device has no usable IP; Qualys cannot be queried for it")
        elif vm_fail:
            st = failure_status(vm_fail)
            vm.update(state="not_visible" if st in ("permission_denied", "blocked_by_policy") else "unknown", failure=vm_fail)
            failures.touch(vm_fail)
        elif ident["match"] == "conflict":
            vm.update(state="unmatched", result=ident["reason"])
        elif ip in scans:
            last = scans[ip]["last_vm_scanned"]
            vm["last_assessed"] = _iso(last)
            age = (now - last).days if last else None
            vm["state"] = "assessed" if (age is not None and age <= vm_stale_days) else "stale"
            findings = sorted(dets.get(ip, []), key=lambda f: (-(f["severity"] or 0), f["qid"]))
            vm["findings"] = findings
            if findings:
                vm["result"] = f"{len(findings)} open vulnerability detection(s)"
            elif det_inc:
                vm.update(state="unknown", result="detection results were truncated before this host; incomplete, not clean")
            elif vm["state"] == "assessed":
                vm["result"] = "assessed, no matching vulnerability findings"
            else:
                vm["result"] = f"last VM scan {age} days ago (window {vm_stale_days}); no current findings is not a pass"
        elif ip in host_list:
            vm.update(state="not_assessed", result="known to Qualys but no scanner-based VM scan recorded (inventory presence is not assessment)")
        elif sc_inc or hl_inc:
            vm.update(state="unknown", result="Qualys results were truncated; this IP may be on a later page (incomplete)")
        else:
            vm.update(state="unmatched", result="no Qualys host for this IP")

        # ---- PC ----
        pc = {"state": None, "policies": [], "failure": None}
        if not policy_ids:
            pc["state"] = "not_configured"
        for pid in policy_ids:
            p = posture[pid]
            item = {"policy_id": pid, "policy": p["title"], "state": None, "last_assessed": None,
                    "failed_controls": [], "passed": 0, "errors": 0, "failure": None}
            hid = entry["qualys_host_id"] or next((h for h, g in p["hosts"].items() if g.get("ip") == ip and ip), None)
            rows = [r for r in p["rows"] if hid and r["host_id"] == hid]
            if p.get("missing"):
                item["state"] = "unknown"
                item["result"] = "posture for this policy was not queried"
            elif p["fail"]:
                st = failure_status(p["fail"])
                item.update(state="not_visible" if st in ("permission_denied", "blocked_by_policy") else "unknown", failure=p["fail"])
                failures.touch(p["fail"])
            elif not ip:
                item["state"] = "unmatched"
            elif ident["match"] == "conflict":
                item.update(state="unmatched", result=ident["reason"])
            elif rows:
                evaluated = [r["evaluated"] for r in rows if r["evaluated"]]
                last = max(evaluated) if evaluated else (p["hosts"].get(hid) or {}).get("last_compliance_scan")
                item["last_assessed"] = _iso(last)
                age = (now - last).days if last else None
                item["state"] = "assessed" if (age is not None and age <= pc_stale_days) else "stale"
                for r in rows:
                    s = str(r["status"] or "").lower()
                    if s == "failed":
                        item["failed_controls"].append({"control_id": r["control_id"], "statement": r["statement"],
                                                        "criticality": r["criticality"], "status": r["status"],
                                                        "evaluated": _iso(r["evaluated"])})
                    elif s == "passed":
                        item["passed"] += 1
                    else:
                        item["errors"] += 1
                if p["incomplete"]:
                    item["result"] = "posture rows were truncated; the control list for this device may be incomplete"
                    item["incomplete"] = True
            elif p["incomplete"]:
                item.update(state="unknown", result="posture results were truncated before this host (incomplete, not passed)")
            elif ip in host_list or ip in scans:
                item.update(state="not_assessed", result="known to Qualys but has no posture for this policy")
            else:
                item.update(state="unmatched", result="no Qualys host for this IP")
            pc["policies"].append(item)
        if pc["policies"]:
            pc["state"] = min((i["state"] for i in pc["policies"]), key=STATE_ORDER.index)
        entry["vm"] = vm
        entry["pc"] = pc
        devices.append(entry)

    qualys_only = sorted((set(scans) | set(host_list)) - inv_ips)
    summary = {"vm": {}, "pc": {}}
    for d in devices:
        summary["vm"][d["vm"]["state"]] = summary["vm"].get(d["vm"]["state"], 0) + 1
        summary["pc"][d["pc"]["state"]] = summary["pc"].get(d["pc"]["state"], 0) + 1
    return {
        "generated_at": _iso(now), "validation": VALIDATION_LABEL,
        "windows": {"vm_stale_days": vm_stale_days, "pc_stale_days": pc_stale_days},
        "policy_ids": policy_ids, "failures": failures.items,
        "incomplete": {"vm_scan_coverage": sc_pages if sc_inc else [], "vm_host_list": hl_pages if hl_inc else [],
                       "vm_detections": det_pages if det_inc else [],
                       "pc_posture": {pid: p["pages"] for pid, p in posture.items() if p["incomplete"] and not p.get("missing")}},
        "summary": summary, "devices": devices,
        "qualys_hosts_not_in_inventory": len(qualys_only),
    }


def render_text(report: dict) -> str:
    lines = [f"Qualys network assessment ({report['validation']}) at {report['generated_at']}",
             f"Stale windows: VM {report['windows']['vm_stale_days']} d, PC {report['windows']['pc_stale_days']} d; "
             f"PC policies: {', '.join(report['policy_ids']) or 'none approved (set QUALYS_PC_POLICY_IDS)'}"]
    for f in report["failures"]:
        lines.append(f"FAILURE {f['id']} [{f['service']}] {f['status']} ({f['kind']}): {f['reason']} -- affects {f['affected_devices']} device(s)")
    inc = report["incomplete"]
    if any(inc[k] for k in ("vm_scan_coverage", "vm_host_list", "vm_detections")) or inc["pc_posture"]:
        lines.append(f"INCOMPLETE: results were truncated (next page id_min shown): {json.dumps(inc, default=str)}")
    lines.append(f"Summary VM: {report['summary']['vm']}  PC: {report['summary']['pc']}")
    for d in report["devices"]:
        tag = "*" if d["priority"] else " "
        lines.append(f"{tag} {d['name']} {d['ip']} [{d['role'] or '?'} / {d['platform'] or '?'}] identity={d['identity']['match']}")
        vm = d["vm"]
        lines.append(f"    VM: {vm['state']} last={vm['last_assessed']} {vm.get('result') or ''}{' (see ' + vm['failure'] + ')' if vm['failure'] else ''}")
        for f in vm["findings"]:
            lines.append(f"      QID {f['qid']} sev {f['severity']} {f['status']} observed {f['observed']} CVE {','.join(f['cves']) or '-'} {f['title'] or ''}")
        for p in d["pc"]["policies"]:
            lines.append(f"    PC policy {p['policy_id']} {p['policy'] or ''}: {p['state']} last={p['last_assessed']} "
                         f"failed={len(p['failed_controls'])} passed={p['passed']} errors={p['errors']} {p.get('result') or ''}"
                         f"{' (see ' + p['failure'] + ')' if p['failure'] else ''}")
            for c in p["failed_controls"]:
                lines.append(f"      FAILED control {c['control_id']} [{c['criticality'] or '-'}] {c['statement'] or ''} (evaluated {c['evaluated']})")
        if d["pc"]["state"] == "not_configured":
            lines.append("    PC: not_configured (no approved policy IDs)")
    lines.append(f"Qualys hosts outside the approved inventory in these results: {report['qualys_hosts_not_in_inventory']}")
    return "\n".join(lines)
