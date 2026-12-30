"""Fixed read paths for NX-API CLI, DME REST, RESTCONF, NETCONF and gNMI.

Protocol success requires a response with actual data. Transport errors have
fixed labels so credentials, RPC bodies and cookies cannot enter the UI.
"""

import asyncio
import hashlib
import hmac
import http.client
import json
import os
import re
import ssl
import time
import xml.etree.ElementTree as ET
from pathlib import Path

from .access import private_file
from .stream import PortStream

POLL = {
    "nxapi": "NX-API CLI",
    "dme": "NX-API REST",
    "restconf": "RESTCONF",
    "netconf": "NETCONF",
    "gnmi": "gNMI",
}
if os.environ.get("NETCLAW_EDGE_PLATFORM") == "eos":
    POLL = {}  # the host collector is the only read path; no monitoring account enters the app
LIMIT = 2 * 1024 * 1024


class NoData(Exception):
    pass


class Denied(NoData):
    """A valid HTTPS exchange returned an explicit authorization refusal."""


def https(cfg, service, path, body=None, headers=None):
    target = cfg[service]
    context = ssl.create_default_context(cafile=target.get("ca"))
    pin = target.get("sha256", "")
    if pin:
        if not re.fullmatch(r"[0-9a-f]{64}", pin):
            raise ValueError
        # A lab self-signed device certificate is bound to the exact trusted
        # DER fingerprint. Check the live socket before sending credentials.
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
    conn = http.client.HTTPSConnection(target["host"], target.get("port", 443), timeout=7, context=context)
    try:
        conn.connect()
        if pin and not hmac.compare_digest(
            hashlib.sha256(conn.sock.getpeercert(binary_form=True)).hexdigest(), pin
        ):
            raise ssl.SSLError("device identity mismatch")
        conn.auto_open = 0
        conn.request(
            "POST" if body is not None else "GET",
            path,
            json.dumps(body).encode() if body is not None else None,
            {"Content-Type": "application/json", "Accept": "application/json", **(headers or {})},
        )
        res = conn.getresponse()
        raw = res.read(LIMIT + 1)
        if res.status in (401, 403):
            raise Denied
        if res.status != 200 or len(raw) > LIMIT:
            raise NoData
        return json.loads(raw)
    finally:
        conn.close()


def basic(cfg):
    import base64

    return {
        "Authorization": "Basic "
        + base64.b64encode((cfg["username"] + ":" + cfg["password"]).encode()).decode()
    }


def show(cfg, command):
    """Fixed, internally generated reads. Never expose a free-form command API."""
    if not re.fullmatch(r"show [ a-zA-Z0-9./@_-]+", command):
        raise ValueError
    body = {
        "ins_api": {
            "version": "1.0",
            "type": "cli_show_ascii",
            "chunk": "0",
            "sid": "1",
            "input": command,
            "output_format": "json",
        }
    }
    out = https(cfg, "nxapi", "/ins", body, basic(cfg))["ins_api"]["outputs"]["output"]
    if isinstance(out, list) and len(out) == 1:
        out = out[0]
    if (
        not isinstance(out, dict)
        or out.get("input") != command
        or str(out.get("code")) != "200"
        or not isinstance(out.get("body"), str)
    ):
        raise NoData
    return out["body"]


def account_probe(cfg):
    """Authenticate and inspect the caller's own role in one fixed NX-API batch."""
    user = cfg["username"]
    if not re.fullmatch(r"[A-Za-z0-9_.@-]{1,64}", user):
        raise NoData
    role = "show user-account " + user
    body = {
        "ins_api": {
            "version": "1.0",
            "type": "cli_show_ascii",
            "chunk": "0",
            "sid": "1",
            "input": "show hostname ; " + role,
            "output_format": "json",
        }
    }
    results = https(cfg, "nxapi", "/ins", body, basic(cfg))["ins_api"]["outputs"]["output"]
    if not isinstance(results, list) or not 1 <= len(results) <= 2:
        raise NoData

    def result(index, command):
        entry = results[index]
        if (
            isinstance(entry, dict)
            and str(entry.get("code")) == "200"
            and str(entry.get("input")).strip() == command
            and isinstance(entry.get("body"), str)
        ):
            return entry["body"]
        return ""

    host = result(0, "show hostname").strip()
    if not host or (cfg.get("device") and host.casefold() != cfg["device"].casefold()):
        raise NoData
    # AAA can authorize hostname while withholding role inspection.
    return result(1, role) if len(results) == 2 else ""


def nxapi(cfg):
    body = {
        "ins_api": {
            "version": "1.0",
            "type": "cli_show",
            "chunk": "0",
            "sid": "1",
            "input": "show hostname",
            "output_format": "json",
        }
    }
    out = https(cfg, "nxapi", "/ins", body, basic(cfg))["ins_api"]["outputs"]["output"]
    if isinstance(out, list):
        out = out[0]
    if (
        str(out.get("code")) != "200"
        or out.get("input") != "show hostname"
        or not isinstance(out.get("body"), dict)
        or not out["body"].get("hostname")
    ):
        raise NoData
    if cfg.get("device") and out["body"]["hostname"].casefold() != cfg["device"].casefold():
        raise NoData
    return "show hostname · " + str(out["body"]["hostname"])[:64]


def dme(cfg):
    body = {"aaaUser": {"attributes": {"name": cfg["username"], "pwd": cfg["password"]}}}
    login = https(cfg, "dme", "/api/aaaLogin.json", body)
    token = login["imdata"][0]["aaaLogin"]["attributes"]["token"]
    if not token or any(c in token for c in "\r\n;"):
        raise NoData
    headers = {"Cookie": "APIC-cookie=" + token}
    try:
        attrs = https(cfg, "dme", "/api/mo/sys.json", headers=headers)["imdata"][0]["topSystem"]["attributes"]
        if not attrs or not attrs.get("name"):
            raise NoData
    finally:
        try:
            https(
                cfg,
                "dme",
                "/api/aaaLogout.json",
                {"aaaUser": {"attributes": {"name": cfg["username"]}}},
                headers,
            )
        except Exception:
            pass
    return "DME topSystem · name received"


def restconf(cfg):
    for path in (
        "openconfig-system:system/state/hostname",
        "Cisco-NX-OS-device:System?depth=1",
        "ietf-yang-library:modules-state/module-set-id",
    ):
        try:
            data = https(
                cfg,
                "restconf",
                "/restconf/data/" + path,
                headers={**basic(cfg), "Accept": "application/yang-data+json"},
            )
        except Denied:
            raise
        except NoData:
            continue
        if isinstance(data, dict) and any(v and "error" not in k.lower() for k, v in data.items()):
            return path + " · data received"
    raise NoData


def netconf(cfg):
    import paramiko

    target = cfg["netconf"]
    from .netconf import FramingError, Refused, hostname

    with paramiko.SSHClient() as client:
        client.load_host_keys(target["known_hosts"])
        client.connect(
            target["host"],
            port=target.get("port", 830),
            username=cfg["username"],
            password=cfg["password"],
            allow_agent=False,
            look_for_keys=False,
            timeout=7,
            auth_timeout=7,
            banner_timeout=7,
        )
        with client.get_transport().open_session(timeout=7) as ch:
            ch.settimeout(8)
            ch.invoke_subsystem("netconf")
            try:
                return hostname(ch, cfg.get("device"))
            except Refused:
                raise Denied from None
            except (FramingError, ET.ParseError):
                raise NoData from None


def gnmi(cfg):
    import grpc
    from pygnmi.spec.v080 import gnmi_pb2 as pb
    from pygnmi.spec.v080.gnmi_pb2_grpc import gNMIStub

    target = cfg["gnmi"]
    creds = grpc.ssl_channel_credentials(root_certificates=Path(target["ca"]).read_bytes())
    options = [("grpc.max_receive_message_length", LIMIT), ("grpc.enable_http_proxy", 0)]
    if target.get("server_name"):
        options.append(("grpc.ssl_target_name_override", target["server_name"]))
    md = (("username", cfg["username"]), ("password", cfg["password"]))
    with grpc.secure_channel(f"{target['host']}:{target.get('port', 50051)}", creds, options) as ch:
        stub = gNMIStub(ch)
        caps = stub.Capabilities(pb.CapabilityRequest(), metadata=md, timeout=8)
        encoding = next((enc for enc in (pb.JSON, pb.JSON_IETF) if enc in caps.supported_encodings), None)
        if encoding is None:
            raise NoData
        for origin, parts in (
            ("openconfig", ["system", "state", "hostname"]),
            ("device", ["System", "name"]),
        ):
            path = pb.Path(origin=origin, elem=[pb.PathElem(name=p) for p in parts])
            sub = pb.SubscriptionList(
                subscription=[pb.Subscription(path=path, mode=pb.SAMPLE, sample_interval=30000000000)],
                mode=pb.SubscriptionList.ONCE,
                encoding=encoding,
            )
            try:
                responses = stub.Subscribe(
                    iter([pb.SubscribeRequest(subscribe=sub)]), metadata=md, timeout=10
                )
                for res in responses:
                    for v in res.update.update:
                        payload = v.val.json_val or v.val.json_ietf_val
                        if payload and json.loads(payload):
                            return f"ONCE {origin} /{'/'.join(parts)} · {len(caps.supported_models)} models"
            except grpc.RpcError as err:
                if err.code() in (grpc.StatusCode.PERMISSION_DENIED, grpc.StatusCode.UNAUTHENTICATED):
                    raise
    raise NoData


READERS = {"nxapi": nxapi, "dme": dme, "restconf": restconf, "netconf": netconf, "gnmi": gnmi}


class Management:
    def __init__(self, rt):
        self.rt = rt
        self.cfg = {}
        self.last = {}
        self.tasks = []
        self.ports = PortStream()
        self.operator_rest = rt.env.get("NETCLAW_NXOS_RESTCONF") == "operator"
        self.operator_netconf = rt.env.get("NETCLAW_NXOS_NETCONF") == "operator"
        self.history = {}
        for event in rt.events.search(limit=1000):
            self.history[event["source_feed"]] = event["received_at"]
        if rt.env.get("NETCLAW_NXOS_MANAGEMENT"):
            self.cfg = json.loads(private_file(rt.env["NETCLAW_NXOS_MANAGEMENT"]))
            self.cfg["device"] = rt.env.get("NETCLAW_NXOS_DEVICE")
            if not self.cfg.get("username") or not self.cfg.get("password"):
                raise ValueError("Missing NX-OS operator credentials")

    def interactive(self, key):
        return (key == "restconf" and self.operator_rest) or (
            key == "netconf" and self.operator_netconf and key in self.cfg
        )

    def operator_check(self, switch, key="restconf"):
        """One explicit, fixed read using the current human's just-verified HTTPS identity."""
        if not self.interactive(key):
            raise NoData
        if key == "netconf":
            detail = netconf(dict(switch.cfg, netconf=self.cfg["netconf"]))
            self.last[key] = dict(state="verified", last=time.time(), detail=detail + " · operator read")
            return self.last[key]
        cfg = dict(switch.cfg, restconf=switch.cfg["nxapi"])
        path = "/restconf/data/openconfig-system:system/state/hostname"
        data = https(cfg, "restconf", path, headers={**basic(cfg), "Accept": "application/yang-data+json"})
        names = [v for k, v in data.items() if k.split(":")[-1] == "hostname"]
        if names != [cfg["device"]]:
            raise NoData
        self.last["restconf"] = dict(
            state="verified",
            last=time.time(),
            detail="Operator GET · OpenConfig hostname matches · on demand",
        )
        return self.last["restconf"]

    async def _poll(self, key):
        while True:
            try:
                detail = await asyncio.to_thread(READERS[key], self.cfg)
                self.last[key] = dict(state="current", last=time.time(), detail=detail)
            except Denied:
                self.last[key] = dict(
                    state="error",
                    last=self.last.get(key, {}).get("last"),
                    detail="Access denied · polling stopped",
                )
                return
            except Exception as exc:
                reason = (
                    "identity check failed"
                    if isinstance(exc, ssl.SSLError)
                    else "no usable data"
                    if isinstance(exc, NoData)
                    else "read failed"
                )
                self.last[key] = dict(state="error", last=self.last.get(key, {}).get("last"), detail=reason)
            await asyncio.sleep(60)

    async def _live(self):
        import grpc

        while True:
            try:
                await self.ports.stream(self.cfg)
            except grpc.RpcError as exc:
                if exc.code() in (grpc.StatusCode.PERMISSION_DENIED, grpc.StatusCode.UNAUTHENTICATED):
                    self.last["gnmi"] = dict(state="error", detail="Stream access denied · stopped")
                    return
            except Exception:
                pass
            try:
                detail = await asyncio.to_thread(gnmi, self.cfg)
                self.last["gnmi"] = dict(
                    state="current", last=time.time(), detail=detail + " · stream unavailable"
                )
            except Exception:
                self.last["gnmi"] = dict(
                    state="error", last=self.ports.last_state, detail="Stream and one-shot unavailable"
                )
            await asyncio.sleep(60)

    async def start(self):
        for key in POLL:
            if key not in self.cfg or self.interactive(key):
                continue
            self.tasks.append(asyncio.create_task(self._live() if key == "gnmi" else self._poll(key)))
        if "nxapi" in self.cfg:
            self.tasks.append(asyncio.create_task(self.ports.poll(self.cfg, show)))

    async def stop(self):
        for task in self.tasks:
            task.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)

    def status(self):
        out = {}
        for k, name in POLL.items():
            row = self.last.get(k, {}).copy()
            if k == "gnmi" and self.ports.last_state and time.time() - self.ports.last_state < 50:
                out[name] = dict(state="current", last=self.ports.last_state, detail=self.ports.detail)
                continue
            if self.interactive(k):
                out[name] = dict(
                    row or {"state": "on demand", "detail": "Requires an operator read"}, interactive=True
                )
                continue
            if row.get("state") == "current" and time.time() - row["last"] > 150:
                row["state"] = "stale"
            out[name] = row or {
                "state": "waiting" if k in self.cfg else "off",
                "detail": "awaiting first read" if k in self.cfg else "not configured",
            }
        for k, v in self.rt.feeds.status().items():
            name = {"snmp-trap": "SNMPv3", "syslog": "Syslog", "netflow": "NetFlow"}.get(k, k)
            enabled = bool(self.rt._udp) and (
                k != "snmp-trap" or getattr(self.rt, "snmpv3", None) is not None
            )
            last = v.get("last_received")
            if enabled and not last and self.history.get(k):
                out[name] = dict(
                    state="quiet",
                    last=self.history[k],
                    detail="Prior event · awaiting receipt since restart",
                )
                continue
            state = (
                "off"
                if not enabled
                else "waiting"
                if not last
                else "quiet"
                if v["status"] == "stalled"
                else "current"
            )
            kind = "syslog" if k == "syslog" else "snmp"
            relayed = kind in getattr(getattr(self.rt, "nexus_ingress", None), "last", {})
            detail = ("mTLS relay" if k == "syslog" else "authPriv relay") if relayed else "event received"
            out[name] = dict(
                state=state,
                last=last,
                detail=detail if last else "listening · no event yet" if enabled else "listener off",
            )
        return out

    @staticmethod
    def verdict(feeds):
        active = [v["state"] for v in feeds.values() if v["state"] not in ("off", "on demand", "verified")]
        return (
            "disabled"
            if not active
            else "current"
            if all(s in ("current", "quiet") for s in active)
            else "partial"
        )
