"""Single-operator CML 2.11 IOL XE summary reads using pinned TLS and node IDs."""
import hashlib
import http.client
import ipaddress
import json
import os
import re
import ssl
import uuid

from . import bgp

ERRORS = bgp.READ_ERRORS + (http.client.HTTPException,)


def private_file(path, limit=16384):
    info = path.lstat()
    if (path.is_symlink() or not path.is_file() or info.st_uid != os.getuid()
            or info.st_mode & 0o077 or not 0 < info.st_size <= limit):
        raise ValueError()
    return path.read_text()


def scope(directory, routers, *, mcp=False):
    try:
        cfg = json.loads(private_file(directory / ("mcp-devices.json" if mcp else "cml-devices.json")))
        host = str(ipaddress.IPv4Address(cfg["host"]))
        fingerprint = cfg["certificate_sha256"]
        if not re.fullmatch("[a-f0-9]{64}", fingerprint):
            raise ValueError()
        matches = [lab for lab in [cfg, *cfg.get("additional_labs", [])]
                   if set(routers).issubset(lab["nodes"])]
        if len(matches) != 1:
            raise ValueError()
        lab = matches[0]
        nodes = {name: str(uuid.UUID(lab["nodes"][name])) for name in routers}
        if not nodes or len(set(nodes.values())) != len(routers):
            raise ValueError()
        return dict(host=host, certificate_sha256=fingerprint, lab=str(uuid.UUID(lab["lab"])), nodes=nodes)
    except ERRORS:
        raise bgp.Refused("CML scope unavailable. Check the private CML device mapping.") from None


def request(binding, route, token=None, login=None, summary=False):
    # Trust exactly the operator's leaf certificate, including for a self-signed lab.
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    con = http.client.HTTPSConnection(binding["host"], 443, context=ctx, timeout=45)
    try:
        con.connect()
        peer = con.sock.getpeercert(binary_form=True)
        if hashlib.sha256(peer).hexdigest() != binding["certificate_sha256"]:
            raise bgp.Refused("CML certificate changed. Verify the controller.")
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if login is not None:
            if route != "authenticate":
                raise ValueError()
            body = login
        else:
            if not token:
                raise ValueError()
            headers["Authorization"] = "Bearer " + token
            body = (dict(command=bgp.COMMAND, config_command=False, serial_port=0, timeout=25)
                    if summary else None)
        con.request("POST" if body else "GET", "/api/v0/" + route,
                    body=json.dumps(body) if body else None, headers=headers)
        r = con.getresponse()
        if r.status in (401, 403):
            raise bgp.Refused("CML denied access. Check the current operator session.")
        if r.status != 200:
            raise ValueError()
        raw = r.read(4_000_001)
        if len(raw) > 4_000_000:
            raise ValueError()
        return json.loads(raw)
    finally:
        con.close()


def preflight(spec, directory):
    binding = scope(directory, spec["routers"], mcp=True) if spec.get("mcp") else scope(directory, spec["routers"])
    if binding != spec.get("binding"):
        raise bgp.Refused("CML scope changed. Review a new workflow.")
    try:
        token = private_file(directory / "cml-session").strip()
        if not token:
            raise ValueError()
        paths = {}
        for name, node in binding["nodes"].items():
            path = f'labs/{binding["lab"]}/nodes/{node}'
            info = request(binding, path, token)
            if (info["id"] != node or info["lab_id"] != binding["lab"] or info["label"] != name
                    or info["node_definition"] != "iol-xe" or info["state"] != "BOOTED"):
                raise ValueError()
            paths[name] = path
    except ERRORS:
        raise bgp.Refused("CML preflight failed. Check session, lab and booted IOL XE aliases.") from None
    return binding, token, paths


def capacity(spec, directory):
    """Conservative single-compute gate for the small composer lab."""
    binding, token, paths = preflight(spec, directory)
    try:
        health = request(binding, "system_health", token)
        computes = request(binding, "system_stats", token)["computes"]
        if len(computes) == 1 and health["valid"] is True and health["status"] == "ok":
            stats = next(iter(computes.values()))["stats"]
            if (stats["memory"]["free"] > 6144 * 1048576 and stats["cpu"]["percent"] < 60
                    and stats["cpu"]["load"][0] < 3.5):
                return len(paths)
    except ERRORS:
        pass
    raise bgp.Refused("CML capacity or health gate failed. No router command sent.")


def collect(spec, directory):
    binding, token, paths = preflight(spec, directory)
    observed, unknown = {}, {}
    for name, path in paths.items():
        try:
            raw = request(binding, path + "/cli", token, summary=True)
            observed[name] = bgp.normalize(bgp.parse(raw))
        except ERRORS:
            unknown[name] = "Read failed or incomplete IPv4 summary"
    return observed, unknown
