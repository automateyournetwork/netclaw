"""Cisco PSIRT openVuln member (spec 9000): authoritative advisories for this switch's IOS XE release.

Read-only. OAuth2 client credentials -> bearer -> GET OSType/iosxe?version=<release>. Only the release string leaves the
box, through the Border's proxy (HTTPS_PROXY -> egress tunnel; hosts id.cisco.com and apix.cisco.com must be allow-listed).
Secrets are read from the env mapping in-process and never appear in results, errors or logs.

Verdicts: healthy (API answered, no advisories), attention (advisories listed with first-fixed), unknown (credentials
missing, auth rejected, API unreachable or an unexpected response). Unknown is never presented as healthy.
"""
from __future__ import annotations
import re
import time
import httpx

TOKEN_URL = "https://id.cisco.com/oauth2/default/v1/token"
API = "https://apix.cisco.com/security/advisories/v2"
ID_KEY, SECRET_KEY = "CISCO_PSIRT_OPENVULN_API_KEY", "CISCO_PSIRT_OPENVULN_CLIENT_SECRET"
SEV_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3, "informational": 4}


def _client(env, timeout=40):
    return httpx.Client(proxy=env.get("HTTPS_PROXY") or None, timeout=timeout, headers={"user-agent": "netclaw-edge/0.1"})


def normalise_release(release: str) -> str:
    """'17.15.01a' and '26.02.01' -> the dotted form PSIRT accepts ('17.15.1a', '26.2.1')."""
    s = (release or "").strip().split()[0] if release else ""
    s = s.split("(NVD")[0].strip()
    return ".".join(str(int(p)) if p.isdigit() else re.sub(r"^0+(?=\d)", "", p) for p in s.split("."))


def _token(c, env) -> str:
    cid, sec = env.get(ID_KEY, ""), env.get(SECRET_KEY, "")
    if not (cid and sec):
        raise _Unknown(f"PSIRT credentials are not configured ({ID_KEY}/{SECRET_KEY})", "no_credentials")
    r = c.post(TOKEN_URL, data={"grant_type": "client_credentials", "client_id": cid, "client_secret": sec},
               headers={"content-type": "application/x-www-form-urlencoded"})
    if r.status_code != 200:
        raise _Unknown(f"Cisco rejected the PSIRT credentials (HTTP {r.status_code})", "auth_rejected")
    tok = r.json().get("access_token")
    if not tok:
        raise _Unknown("Cisco returned no access token", "auth_rejected")
    return tok


class _Unknown(Exception):
    def __init__(self, msg, code):
        super().__init__(msg)
        self.code = code


def _advisory(a: dict) -> dict:
    ff = a.get("firstFixed") or []
    fixed = sorted({f for f in ([ff] if isinstance(ff, str) else ff) if f and f != "NA"})
    try:
        score = float(a.get("cvssBaseScore"))
    except (TypeError, ValueError):
        score = None
    return {"id": a.get("advisoryId"), "title": (a.get("advisoryTitle") or "")[:140], "severity": (a.get("sir") or "").title() or None,
            "cvss": score, "cves": a.get("cves") or [], "first_fixed": fixed[:8], "published": (a.get("firstPublished") or "")[:10],
            "url": a.get("publicationUrl")}


def psirt_check(env, release: str, limit: int = 25) -> dict:
    ver = normalise_release(release)
    out = {"member": "psirt", "release": release, "queried_version": ver, "source": "Cisco PSIRT openVuln", "advisories": [], "notes": []}
    try:
        with _client(env) as c:
            tok = _token(c, env)
            r = c.get(f"{API}/OSType/iosxe", params={"version": ver}, headers={"authorization": f"Bearer {tok}", "accept": "application/json"})
            if r.status_code == 404 and "NO_DATA_FOUND" in r.text:
                items = []   # PSIRT answers 404 NO_DATA_FOUND for a known version with no advisories
            elif r.status_code == 406:
                raise _Unknown(f"PSIRT does not recognise IOS XE version {ver}", "version_not_recognised")
            elif r.status_code == 200:
                items = r.json().get("advisories") or []
            else:
                raise _Unknown(f"PSIRT API returned HTTP {r.status_code}", "api_error")
    except _Unknown as exc:
        return {**out, "ok": False, "status": "unknown", "code": exc.code, "message": str(exc), "verdict": f"UNKNOWN: {exc}", "checked_at": time.time()}
    except httpx.HTTPError as exc:
        msg = f"could not reach Cisco PSIRT ({type(exc).__name__}); is the egress tunnel up and allowing apix.cisco.com and id.cisco.com?"
        return {**out, "ok": False, "status": "unknown", "code": "unreachable", "message": msg, "verdict": "UNKNOWN: " + msg, "checked_at": time.time()}
    except ValueError:
        return {**out, "ok": False, "status": "unknown", "code": "bad_response", "message": "PSIRT returned an unreadable response",
                "verdict": "UNKNOWN: PSIRT returned an unreadable response", "checked_at": time.time()}
    adv = sorted((_advisory(a) for a in items), key=lambda x: (SEV_ORDER.get((x["severity"] or "").lower(), 9), -(x["cvss"] or 0)))
    out["advisory_count"] = len(adv)
    out["by_severity"] = {}
    for a in adv:
        out["by_severity"][a["severity"] or "Unrated"] = out["by_severity"].get(a["severity"] or "Unrated", 0) + 1
    out["advisories"] = adv[:limit]
    out["ok"] = True
    if adv:
        out["status"] = "attention"
        out["verdict"] = f"ATTENTION: {len(adv)} Cisco advisor{'y' if len(adv) == 1 else 'ies'} apply to release {release}"
    else:
        out["status"] = "healthy"
        out["verdict"] = f"HEALTHY: Cisco PSIRT lists no advisories for release {release}"
    out["checked_at"] = time.time()
    return out


_CACHE: dict = {}


def psirt_report(env, release: str, max_age_s: int = 6 * 3600) -> dict:
    """Cached for healthy/attention only; unknown is never cached so a fixed tunnel or credential recovers at once."""
    hit = _CACHE.get(release)
    if hit and time.time() - hit["checked_at"] < max_age_s:
        return {**hit, "cached": True}
    r = psirt_check(env, release)
    if r.get("status") in ("healthy", "attention"):
        _CACHE[release] = r
    return {**r, "cached": False}
