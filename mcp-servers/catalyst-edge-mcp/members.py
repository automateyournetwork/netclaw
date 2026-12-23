"""Members the Border drives (spec 9000): CVE self-check, NetBox source of truth, on-box pyATS.

All read-only. Each returns plain dicts the HUD, the MCP server and the agent can use alike. Network access is always
through the Border's own proxy (HTTPS_PROXY -> egress tunnel) or a named tunnel forward, never direct.
"""
from __future__ import annotations
import re
import time
import httpx

NVD = "https://services.nvd.nist.gov/rest/json/cves/2.0"
KEV = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"


def _client(env, timeout=40):
    return httpx.Client(proxy=env.get("HTTPS_PROXY") or None, timeout=timeout, headers={"user-agent": "netclaw-edge/0.1"})


def parse_version(show_version: str) -> dict:
    """Pull release and model out of `show version` text."""
    rel = re.search(r"Cisco IOS XE Software, Version\s+(\S+)", show_version)
    model = re.search(r"Model Number\s*:\s*(\S+)", show_version)
    return {"release": rel.group(1) if rel else None, "model": model.group(1) if model else None}


def cve_check(env, release: str, limit: int = 15) -> dict:
    """Self vulnerability check for this switch's release: NVD (by CPE) plus the CISA known-exploited list.

    Only the release string leaves the box. A release too new for NVD returns no CVEs; that is reported plainly, not as
    'safe': absence of data is not proof of absence."""
    out = {"member": "cve", "release": release, "source": ["NVD", "CISA KEV"], "cves": [], "known_exploited": [], "notes": [], "sources_ok": 0}
    if not release:
        return {**out, "ok": False, "message": "No IOS XE release given."}
    shown = release
    release = ".".join(str(int(x)) if x.isdigit() else x for x in release.split("."))   # 26.02.01 -> 26.2.1 (NVD's spelling)
    out["release"] = shown if shown == release else f"{shown} (NVD: {release})"
    cpe = f"cpe:2.3:o:cisco:ios_xe:{release}:*:*:*:*:*:*:*"
    try:
        with _client(env) as c:
            r = c.get(NVD, params={"cpeName": cpe, "resultsPerPage": 200})
            if r.status_code == 200:
                for item in r.json().get("vulnerabilities", []):
                    cve = item["cve"]
                    m = (cve.get("metrics", {}).get("cvssMetricV31") or cve.get("metrics", {}).get("cvssMetricV30") or [{}])[0].get("cvssData", {})
                    out["cves"].append({"id": cve["id"], "score": m.get("baseScore"), "severity": m.get("baseSeverity"),
                                        "summary": next((d["value"] for d in cve.get("descriptions", []) if d["lang"] == "en"), "")[:200]})
                out["sources_ok"] += 1
                out["cves"].sort(key=lambda x: -(x["score"] or 0))
                out["cve_count"] = len(out["cves"])
                out["cves"] = out["cves"][:limit]
            else:
                out["notes"].append(f"NVD returned HTTP {r.status_code}")
            k = c.get(KEV)
            if k.status_code == 200:
                out["sources_ok"] += 1
                ids = {x["id"] for x in out["cves"]}
                for v in k.json().get("vulnerabilities", []):
                    if v.get("vendorProject", "").lower() == "cisco" and "ios xe" in v.get("product", "").lower():
                        out["known_exploited"].append({"id": v["cveID"], "name": v.get("vulnerabilityName"), "added": v.get("dateAdded"),
                                                       "affects_this_release": v["cveID"] in ids})
                out["known_exploited"].sort(key=lambda x: (not x["affects_this_release"], x["added"] or ""), reverse=False)
            else:
                out["notes"].append(f"CISA KEV returned HTTP {k.status_code}")
    except httpx.HTTPError as exc:
        return {**out, "ok": False, "message": f"could not reach the vulnerability sources ({type(exc).__name__}); is the egress tunnel up and allowing them?"}
    if not out["cves"]:
        out["notes"].append("NVD lists no CVEs for this exact release. That can mean none are known, or that the release is newer than NVD's data; "
                            "check Cisco's Security Advisories for the release train before treating it as clean.")
    exposed = [x for x in out["known_exploited"] if x["affects_this_release"]]
    out["ok"] = True
    out["advisories"] = out.get("cve_count", 0)
    if exposed:
        out["status"], out["verdict"] = "attention", f"ATTENTION: {len(exposed)} known-exploited CVE(s) affect release {shown}"
    elif out["sources_ok"] < 2:
        out["status"], out["verdict"] = "unknown", "UNKNOWN: a vulnerability source could not be reached; try again"
    else:
        out["status"] = "healthy"
        out["verdict"] = f"HEALTHY: no known-exploited vulnerabilities affect release {shown}"
        if out["advisories"]:
            out["verdict"] += f" ({out['advisories']} NVD advisory entr{'y' if out['advisories'] == 1 else 'ies'} to review)"
    out["checked_at"] = time.time()
    return out


_CVE_CACHE: dict = {}


def cve_report(env, release: str, max_age_s: int = 6 * 3600) -> dict:
    """Cached check, so the dashboard can show it without hitting NVD on every refresh."""
    hit = _CVE_CACHE.get(release)
    if hit and time.time() - hit["checked_at"] < max_age_s:
        return {**hit, "cached": True}
    r = cve_check(env, release)
    if r.get("status") in ("healthy", "attention"):
        _CVE_CACHE[release] = r
    return {**r, "cached": False}


def _nb(env):
    base = env.get("NETCLAW_NETBOX_URL", "http://127.0.0.1:8000").rstrip("/")
    tok = env.get("NETBOX_TOKEN", "")
    return base, {"Authorization": f"{'Bearer' if tok.startswith('nbt_') else 'Token'} {tok}", "Accept": "application/json"}


def netbox_device(env, name: str) -> dict:
    base, h = _nb(env)
    try:
        r = httpx.get(f"{base}/api/dcim/devices/", params={"name": name}, headers=h, timeout=20)
        r.raise_for_status()
        res = r.json().get("results", [])
        if not res:
            return {"member": "netbox", "ok": True, "found": False, "message": f"{name} is not in NetBox"}
        d = res[0]
        return {"member": "netbox", "ok": True, "found": True, "device": {
            "name": d["name"], "status": d["status"]["value"], "site": (d.get("site") or {}).get("name"),
            "role": (d.get("role") or {}).get("name"), "type": (d.get("device_type") or {}).get("model"),
            "primary_ip": (d.get("primary_ip4") or {}).get("address")}}
    except httpx.HTTPError as exc:
        return {"member": "netbox", "ok": False, "message": f"NetBox unreachable ({type(exc).__name__}); is the workstation route up?"}


def netbox_drift(env, name: str, actual: dict) -> dict:
    """Intended (NetBox) against actual (the switch, from the RESTCONF poller): missing, unexpected, admin-state mismatches."""
    base, h = _nb(env)
    try:
        r = httpx.get(f"{base}/api/dcim/interfaces/", params={"device": name, "limit": 1000}, headers=h, timeout=30)
        r.raise_for_status()
    except httpx.HTTPError as exc:
        return {"member": "netbox", "ok": False, "message": f"NetBox unreachable ({type(exc).__name__})"}
    intended = {i["name"]: bool(i["enabled"]) for i in r.json().get("results", [])}
    live = {n: not v["admin"].endswith("down") for n, v in (actual or {}).items() if not n.startswith(("Vlan", "Loopback", "Null", "Tunnel"))}
    skip = lambda n: n.startswith(("Vlan", "Loopback", "Null", "Tunnel", "AppGigabit", "GigabitEthernet0/0", "Port-channel"))
    missing = sorted(n for n in intended if n not in live and not skip(n))
    unexpected = sorted(n for n in live if n not in intended and not skip(n))
    mismatch = sorted(f"{n}: NetBox enabled={intended[n]}, switch admin-up={live[n]}" for n in intended if n in live and intended[n] != live[n])
    return {"member": "netbox", "ok": True, "interfaces_intended": len(intended), "interfaces_live": len(live),
            "missing_on_switch": missing[:30], "not_in_netbox": unexpected[:30], "state_mismatch": mismatch[:30],
            "in_sync": not (missing or unexpected or mismatch)}


def pyats_call(env, command: str) -> dict:
    url = env.get("NETCLAW_PYATS_URL", "http://127.0.0.1:8770")
    try:
        r = httpx.post(f"{url}/parse", json={"command": command}, timeout=120)
        return r.json()
    except httpx.HTTPError:
        return {"member": "pyats", "ok": False, "code": "member_down",
                "message": "The on-box pyATS member is not running (it is off until enabled)."}


def pyats_health(env) -> dict:
    url = env.get("NETCLAW_PYATS_URL", "http://127.0.0.1:8770")
    try:
        return httpx.get(f"{url}/health", timeout=5).json()
    except httpx.HTTPError:
        return {"ok": False, "member": "pyats", "message": "not running"}
