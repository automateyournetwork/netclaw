"""Read the local operator's bounded, one-way header and flow handoff."""

from __future__ import annotations

import base64
import math
import socket
import stat
import struct
import threading
import time
from collections import deque
from pathlib import Path

from flowstore import PROTO, Decoder, FlowStore

from .fabric import read_json
from .fabric_export import LIMIT, SECONDS, SNAPLEN, Scope, datagram, frames, totals

TTL = 150
NAMES = {9: "NetFlow v9", 10: "IPFIX"}
MAX_WINDOW = 160 * 1024


def checked(window, device, now):
    start, finish = window["started"], window["finished"]
    if not (
        window.get("schema") == 1
        and device
        and window.get("device") == device
        and all(type(t) in (int, float) and math.isfinite(t) for t in (start, finish))
        and 0 <= finish - start <= SECONDS + 10
        and finish <= now + 5
    ):
        raise ValueError("observation scope")
    scope = Scope([p["name"] for p in window["ports"]], window["networks"])
    if now - finish > TTL:
        return None
    rows = []
    messages = []
    samples = {}
    observed = []
    details = []
    for i, port in enumerate(window["ports"]):
        name = port["name"]
        export = 10 if i % 2 == 0 else 9
        if port["version"] != export:
            raise ValueError("unexpected exporter")
        state = port["state"]
        if state not in ("observed", "unavailable", "rejected", "quiet"):
            raise ValueError("port state")
        row = dict(interface="Eth" + name, state=state, format=NAMES[export])
        rows.append(row)
        if state != "observed":
            if "wire" in port or "pcap" in port:
                raise ValueError("unverified packet data")
            continue
        raw = base64.b64decode(port["pcap"], validate=True)
        wire = base64.b64decode(port["wire"], validate=True)
        packets = frames(raw, start, finish, scope)
        seq = struct.unpack_from("!I", wire, 12 if export == 9 else 8)[0]
        uptime = struct.unpack_from("!I", wire, 4)[0] if export == 9 else 0
        original = totals(packets)
        if datagram(export, int(name.split("/")[1]), seq, finish, uptime, original) != wire:
            raise ValueError("capture and exporter disagree")
        records = Decoder().decode(wire, name, finish)
        if len(records) != len(original) or not records:
            raise ValueError("data set missing")
        for r in records:
            key = (
                socket.inet_aton(r["src"]),
                socket.inet_aton(r["dst"]),
                r["sport"],
                r["dport"],
                r["proto"],
                r["tos"],
            )
            if original.pop(key, None) != [r["pkts"], r["bytes"]]:
                raise ValueError("invalid flow")
            observed.append(
                dict(
                    interface=row["interface"],
                    format=row["format"],
                    src=r["src"],
                    dst=r["dst"],
                    proto=PROTO.get(r["proto"], str(r["proto"])),
                    sport=r["sport"],
                    dport=r["dport"],
                    dscp=r["tos"] >> 2,
                    packets=r["pkts"],
                    bytes=r["bytes"],
                )
            )
        row.update(
            records=len(records),
            frames=len(packets),
            bytes=sum(p[1] for p in packets),
            limit=len(packets) >= LIMIT,
        )
        for k, size, wirelen, at in packets[:8]:
            details.append(
                dict(
                    interface=row["interface"],
                    at=at,
                    wire=wirelen,
                    ip_bytes=size,
                    src=socket.inet_ntoa(k[0]),
                    dst=socket.inet_ntoa(k[1]),
                    protocol=PROTO.get(k[4], str(k[4])),
                    src_port=k[2],
                    dst_port=k[3],
                )
            )
        messages.append((wire, row["interface"]))
        samples[name] = raw
    return rows, messages, samples, observed, details


class Traffic:
    """Once per sample, irrespective of how many dashboards are open."""

    def __init__(self, directory, device, clock=time.time):
        self.path = Path(directory) / "latest.json"
        self.device = device
        self.clock = clock
        self.lock = threading.Lock()
        self.until = None
        self.signature = None
        self.view_data = {}
        self.private = {}
        self.history = deque(maxlen=24)
        self.at = 0
        self.store = FlowStore(clock=lambda: self.at)

    def _read(self):
        now = self.clock()
        meta = self.path.lstat()
        if not stat.S_ISREG(meta.st_mode) or meta.st_mode & 0o022:
            raise ValueError("invalid snapshot")
        signature = (meta.st_ino, meta.st_mtime_ns, meta.st_size)
        if signature != self.signature:
            window = read_json(self.path, MAX_WINDOW)
            decoded = checked(window, self.device, now)
            finish = window["finished"]
            if not decoded:
                self.private = {}
                return {"state": "stale", "finished": finish}
            if self.until is not None and finish <= self.until:
                raise ValueError("nonmonotonic observation")
            rows, messages, samples, records, details = decoded
            self.at = finish
            for wire, interface in messages:
                self.store.ingest(wire, interface)
            state = (
                "partial"
                if any(r["state"] in ("rejected", "unavailable") for r in rows)
                else "current"
                if records
                else "quiet"
            )
            self.history.append(
                dict(
                    at=finish,
                    flows=len(records),
                    bytes=sum(r["bytes"] for r in records),
                    packets=sum(r["packets"] for r in records),
                    state=state,
                )
            )
            self.view_data = dict(
                state=state,
                started=window["started"],
                finished=finish,
                source="on-box software",
                ports=rows,
                records=sorted(records, key=lambda r: -r["bytes"])[:64],
                count=len(records),
                headers=details,
                snaplen=SNAPLEN,
                limit=LIMIT,
            )
            self.private = samples
            self.until = finish
            self.signature = signature
        if not -5 <= now - self.until <= TTL:
            self.private = {}
            return {"state": "stale", "finished": self.until}
        self.at = now
        return dict(
            self.view_data,
            summary=self.store.summary(15, 10),
            history=[r for r in self.history if -5 <= now - r["at"] <= 900],
        )

    def _safe(self):
        try:
            return self._read()
        except FileNotFoundError:
            self.private = {}
            return {"state": "off"}
        except (
            OSError,
            ValueError,
            TypeError,
            OverflowError,
            KeyError,
            IndexError,
            AttributeError,
            struct.error,
            RecursionError,
        ):
            self.private = {}
            return {"state": "unavailable"}

    def view(self):
        with self.lock:
            return self._safe()

    def packet(self, port, stamp=None):
        with self.lock:
            state = self._safe()
            if state["state"] not in ("current", "partial") or (
                stamp is not None and str(self.until) != stamp
            ):
                return None
            return self.private.get(port)


def flow_feeds(view):
    """Count only formats selected by the observer and validated this window."""
    if view["state"] == "off":
        return {}
    if not view.get("ports"):
        return {
            "Fabric observation": dict(
                state=view["state"], last=view.get("finished"), detail="No verified current header window."
            )
        }
    result = {}
    for name in NAMES.values():
        rows = [r for r in view["ports"] if r["format"] == name]
        if not rows:
            continue
        count = sum(r.get("records", 0) for r in rows)
        failed = sum(r["state"] in ("rejected", "unavailable") for r in rows)
        status = "partial" if failed else "current" if count else "quiet"
        note = f" · {failed} incomplete" if failed else ""
        result[name] = dict(
            state=status,
            last=view["finished"],
            detail=f"On-box software · {count} decoded records across {len(rows)} sampled ports{note}",
        )
    return result


def project(view, *, operator=False, visual=False):
    """Never turn the capture buffer into a browser download or a model input."""
    result = {
        k: view[k]
        for k in ("state", "started", "finished", "count", "ports", "snaplen", "limit", "source", "history")
        if k in view
    }
    if "summary" in view:
        result["summary"] = {
            k: view["summary"][k] for k in ("window_min", "packets", "bytes", "flows", "ports", "dscp")
        }
        if operator:
            result["summary"]["talkers"] = view["summary"]["talkers"]
            result["summary"]["conversations"] = view["summary"]["conversations"]
            if not visual:
                result["records"] = view["records"]
                result["headers"] = view["headers"]
    return result
