"""Loopback mTLS adapter for machine-only Nexus members behind a management tunnel.

Bind only to the management host loopback. Configure one switch per process.
The member and device are assigned by its client certificate. There are no
arbitrary targets, CLI, URL, secret, prompt, credentials or write parameters.
"""

import json
import os
import re
import ssl
import subprocess
import sys
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from specialties import SPECIALTIES, name_for
from verify_genie import COMMANDS

HERE = Path(__file__).resolve().parent
PSIRT = (HERE / "../../../mcp-servers/cisco-psirt-mcp").resolve()
CVE = r"CVE-[0-9]{4}-[0-9]{4,11}"
KEV_URL = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"
VERSION = r"[0-9]{1,2}\.[0-9]{1,2}\([0-9]{1,3}[A-Za-z0-9.]*\)[A-Za-z0-9.]{0,12}"


def clipped(v):
    return " ".join(str(v).split())[:180]


def inventory(device):
    url = os.environ["NETBOX_URL"].rstrip("/")
    parts = urlsplit(url)
    if (
        (
            parts.scheme != "https"
            and not (parts.scheme == "http" and parts.hostname in ("localhost", "127.0.0.1", "::1"))
        )
        or parts.username
        or parts.password
        or parts.query
        or parts.fragment
    ):
        raise ValueError("NetBox requires HTTPS or loopback")
    token = os.environ["NETBOX_TOKEN"]
    if not token:
        raise ValueError
    headers = {
        "Authorization": ("Bearer " if token.startswith("nbt_") else "Token ") + token,
        "Accept": "application/json",
    }
    with httpx.Client(headers=headers, timeout=6, trust_env=False, follow_redirects=False) as client:

        def page(endpoint, **params):
            res = client.get(url + "/api/dcim/" + endpoint + "/", params=params)
            res.raise_for_status()
            return res.json()

        data = page(
            "devices", name=device, limit=2, fields="id,name,status,device_type,site", omit="config_context"
        )
        devices = data["results"]
        if not devices and data.get("count") == 0:
            return dict(state="absent", count=0)
        if data.get("next") or len(devices) != 1 or devices[0]["name"] != device:
            return dict(state="ambiguous", count=len(devices))
        dev = devices[0]
        interfaces = []
        for offset in range(0, 1000, 100):
            rows = page("interfaces", device_id=int(dev["id"]), fields="id,name", limit=100, offset=offset)
            interfaces.extend(clipped(r["name"]) for r in rows["results"])
            if not rows.get("next"):
                break
        else:
            return dict(state="incomplete", count=1)
        return dict(
            state="matched",
            count=1,
            site=clipped(dev["site"]["name"]),
            model=clipped(dev["device_type"]["model"]),
            interfaces=interfaces,
        )


def advisory(version):
    if not re.fullmatch(VERSION, version):
        raise ValueError
    # Reuse the kit's reviewed Cisco client, version normalization and advisory cache.
    if str(PSIRT) not in sys.path:
        sys.path.insert(0, str(PSIRT))
    from server import check_version

    observed = time.time()
    response = check_version("nxos", version)
    if response["outcome"] not in ("advisories_found", "none_published"):
        raise ValueError("Cisco PSIRT unavailable")
    if response["cache"] == "hit":
        age = response["cache_age_seconds"]
        if type(age) is not int or not 0 <= age < 86400:
            raise ValueError("Invalid Cisco cache age")
        # The disk cache rounds elapsed seconds down. Use the older bound.
        observed -= age + 1
    elif response["cache"] not in ("miss", "refreshed"):
        raise ValueError("Unknown Cisco cache state")
    records = response["advisories"]
    if (
        not isinstance(records, list)
        or (response["outcome"] == "advisories_found") != bool(records)
        or response["advisory_count"] != len(records)
    ):
        raise ValueError("Inconsistent Cisco results")
    items = []
    truncated = len(records) > 36
    seen = set()
    for a in records[:36]:
        if not re.fullmatch(r"cisco-sa-[A-Za-z0-9_-]{2,92}", a["advisory_id"]):
            raise ValueError
        if a["advisory_id"] in seen or not isinstance(a["cves"], list):
            raise ValueError("Invalid Cisco advisory")
        seen.add(a["advisory_id"])
        refs = [s for s in a["cves"] if isinstance(s, str) and re.fullmatch(CVE, s)][:30]
        truncated |= len(refs) != len(a["cves"])
        items.append(
            dict(
                id=a["advisory_id"],
                title=clipped(a["title"]),
                severity=clipped(a["severity"]),
                cves=refs,
                updated=clipped(a.get("last_updated", "")),
            )
        )
    return dict(
        state=response["outcome"],
        count=len(records),
        advisories=items,
        truncated=truncated,
        observed=observed,
        source="Cisco PSIRT openVuln",
        applicability="Release match only. Check model, features and vendor conditions.",
    )


def nvd(ids):
    if not ids:
        return dict(state="no references", records=[], missing=[], source="Cisco PSIRT")
    if len(ids) > 100 or any(not re.fullmatch(CVE, c) for c in ids):
        raise ValueError
    headers = {"Accept": "application/json"}
    if os.environ.get("NVD_API_KEY"):
        headers["apiKey"] = os.environ["NVD_API_KEY"]
    with httpx.Client(timeout=10, trust_env=False) as client:
        r = client.get(
            "https://services.nvd.nist.gov/rest/json/cves/2.0",
            params={"cveIds": ",".join(ids)},
            headers=headers,
        )
        r.raise_for_status()
        data = r.json()
    rows = []
    seen = set()
    for record in data["vulnerabilities"]:
        c = record["cve"]
        if c["id"] not in ids or c["id"] in seen:
            raise ValueError
        seen.add(c["id"])
        metric = next(
            (
                m["cvssData"]
                for version in ("cvssMetricV40", "cvssMetricV31", "cvssMetricV30", "cvssMetricV2")
                for m in c.get("metrics", {}).get(version, [])
                if "cvssData" in m
            ),
            {},
        )
        rows.append(
            dict(
                id=c["id"],
                status=clipped(c["vulnStatus"]),
                score=metric.get("baseScore"),
                severity=clipped(metric.get("baseSeverity", "Unknown")),
                cvss=metric.get("version"),
            )
        )
    missing = sorted(set(ids) - seen)
    return dict(
        state="partial" if missing else "verified",
        source="NVD · Cisco PSIRT references",
        records=rows,
        missing=missing,
        count=len(rows),
    )


def kev(ids):
    """Compare locally. Neither the query nor any provider credential goes to CISA."""
    body = bytearray()
    started = time.monotonic()
    with (
        httpx.Client(timeout=4, trust_env=False, follow_redirects=False) as client,
        client.stream("GET", KEV_URL, headers={"Accept-Encoding": "identity"}) as response,
    ):
        if response.status_code != 200:
            raise ValueError("Incomplete CISA catalog")
        for chunk in response.iter_raw():
            if len(body) + len(chunk) > 6 * 1024 * 1024 or time.monotonic() - started > 5:
                raise ValueError("CISA catalog exceeds budget")
            body.extend(chunk)
    catalog = json.loads(body)
    release = catalog["dateReleased"]
    if not isinstance(release, str) or not re.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:\.[0-9]+)?Z", release
    ):
        raise ValueError("Invalid CISA date")
    stamp = datetime.fromisoformat(release)
    rows = catalog["vulnerabilities"]
    if (
        not isinstance(rows, list)
        or not rows
        or type(catalog["count"]) is not int
        or catalog["count"] != len(rows)
        or not re.fullmatch(r"[0-9]{4}\.[0-9]{2}\.[0-9]{2}(?:\.[0-9]+)?", catalog["catalogVersion"])
        or stamp.timestamp() > time.time() + 5
        or stamp.year < 2021
    ):
        raise ValueError("Invalid CISA catalog")
    listed = {r["cveID"] for r in rows}
    if len(listed) != len(rows) or not all(re.fullmatch(CVE, x) for x in listed):
        raise ValueError("Invalid CISA identifiers")
    return {"date": stamp.date().isoformat(), "checked": len(ids), "ids": sorted(listed.intersection(ids))}


def enrich(ids):
    if not ids:
        return nvd([])
    failures = (
        httpx.HTTPError,
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        OverflowError,
        RecursionError,
    )
    try:
        result = nvd(ids)
    except failures:
        result = {"state": "partial", "count": 0, "records": [], "missing": ids, "source": "NVD unavailable"}
    try:
        result["kev"] = kev(ids)
    except failures:
        # An absent catalog is unknown. Keep any NVD evidence.
        result["kev"] = None
    return result


class Provider:
    def __init__(self, device):
        name_for(device)
        self.device = device
        self.lock = threading.Lock()
        self.cache = {}

    def security(self, version, member):
        with self.lock:

            def cached(key, fetch):
                now = time.time()
                old = self.cache.get(key)
                if old and 0 <= now - old["observed"] < 3600:
                    return old
                result = fetch()
                result.setdefault("observed", now)
                if len(self.cache) > 8:
                    self.cache.clear()
                if result["state"] != "partial" and result.get("kev", True) is not None:
                    self.cache[key] = result
                return result

            found = cached(("psirt", version), lambda: advisory(version))
            if member == "psirt":
                return found
            ids = sorted({cve for r in found["advisories"] for cve in r["cves"]})
            limited = found["truncated"] or len(ids) > 100
            ids = ids[:100]
            out = cached(("cve", version, tuple(ids)), lambda: enrich(ids))
            return dict(
                out,
                state="partial" if limited else out["state"],
                observed=min(found["observed"], out["observed"]),
            )

    def check(self, member, request):
        expected = {"device", "version", "at"}
        if member == "pyats":
            expected.add("reads")
        if member not in SPECIALTIES or request.get("device") != self.device or set(request) != expected:
            raise ValueError
        version = request["version"]
        if not re.fullmatch(VERSION, version) or not -5 <= time.time() - request["at"] <= 150:
            raise ValueError
        if member == "netbox":
            result = inventory(self.device)
        elif member == "pyats":
            readings = request["reads"]
            if not readings or any(
                k not in COMMANDS or not isinstance(v, str) or len(v) > 262144 for k, v in readings.items()
            ):
                raise ValueError
            env = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "LANG", "TMPDIR")}
            completed = subprocess.run(
                [os.environ["NEXUS_PYATS_PYTHON"], "-I", str(HERE / "verify_genie.py"), "--health"],
                env=env,
                timeout=15,
                check=True,
                input=json.dumps(readings).encode(),
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
            )
            parsed = json.loads(completed.stdout)
            result = {
                "state": "parsed",
                "checks": parsed["checks"],
                "aetest": parsed["aetest"],
                "source": "pyATS Genie and AEtest · same sample",
            }
        else:
            result = self.security(version, member)
        return dict(result, device=self.device, member=member, version=version, at=request["at"])


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        try:
            cn = next(
                v
                for subject in self.connection.getpeercert()["subject"]
                for name, v in subject
                if name == "commonName"
            )
            name = self.path.removeprefix("/verify/")
            if (
                name not in SPECIALTIES
                or cn != self.server.provider.device + "." + name
                or self.headers.get("Content-Type") != "application/json"
            ):
                return self.send_error(403)
            size = int(self.headers["Content-Length"])
            if size < 1 or size > 524288 or self.headers.get("Transfer-Encoding"):
                return self.send_error(413)
            request = json.loads(self.rfile.read(size))
            if not self.server.slots.acquire(blocking=False):
                return self.send_error(429)
            try:
                result = self.server.provider.check(name, request)
            finally:
                self.server.slots.release()
            body = json.dumps(result, separators=(",", ":"), allow_nan=False).encode()
            if len(body) > 24576:
                raise ValueError
        except Exception as exc:
            print("Risk check unavailable", type(exc).__name__, file=sys.stderr, flush=True)
            return self.send_error(503)
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def serve(device, directory, port):
    os.umask(0o077)
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain(directory / "server.pem", directory / "server.key")
    tls.load_verify_locations(cafile=str(directory / "ca.pem"))
    tls.verify_mode = ssl.CERT_REQUIRED
    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as s:
        s.slots = threading.BoundedSemaphore(4)
        s.provider = Provider(device)
        s.socket = tls.wrap_socket(s.socket, server_side=True)
        s.serve_forever()


if __name__ == "__main__":
    serve(
        os.environ["NETCLAW_NXOS_DEVICE"],
        Path(os.environ["NEXUS_PROVIDER_TLS"]),
        int(os.environ["NEXUS_PROVIDER_PORT"]),
    )
