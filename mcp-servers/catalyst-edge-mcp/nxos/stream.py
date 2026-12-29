"""OpenConfig state streaming and independently measured NX-API port rates."""

import asyncio
from collections import deque
import json
from pathlib import Path
import re
import time


def name(value):
    match = re.fullmatch(r"(?i)eth(?:ernet)?([0-9]{1,3}(?:/[0-9]{1,3}){1,2})", str(value))
    return "Eth" + match[1] if match else None


def counters(text):
    columns = None
    result = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) < 2:
            continue
        if parts[0] == "Port":
            columns = parts[1] if parts[1] in ("InOctets", "OutOctets") else None
        elif columns and (port := name(parts[0])) and re.fullmatch(r"\d{1,20}", parts[1]):
            target = result.setdefault(port, {})
            if columns in target:
                raise ValueError("Duplicate counter")
            target[columns] = int(parts[1])
    complete = {k: v for k, v in result.items() if len(v) == 2}
    if not complete:
        raise ValueError("No counters")
    return complete


def openconfig(payload):
    root = json.loads(payload)
    rows = root.get("interfaces", root).get("interface", [])
    result = {}
    for row in rows[:1024]:
        port = name(row.get("name"))
        if not port:
            continue
        state = row.get("state", {})
        up = state.get("oper-status")
        if up not in {"UP", "DOWN", "LOWER_LAYER_DOWN", "DORMANT", "UNKNOWN", "NOT_PRESENT", "TESTING"}:
            continue
        counts = state.get("counters") or {}
        props = row.get("ethernet", {}).get("state", {})
        speed = re.fullmatch(r"(?:.*:)?SPEED_(\d+)([MGT])B", str(props.get("port-speed")))
        result[port] = dict(
            state=up,
            mtu=state.get("mtu"),
            speed=int(speed[1]) * {"M": 10**6, "G": 10**9, "T": 10**12}[speed[2]] if speed else None,
            rx=counts.get("in-octets"),
            tx=counts.get("out-octets"),
        )
    if not result:
        raise ValueError("No interface data")
    return result


def measured(old, new, period, speed):
    if old is None or new is None or not 1 <= period <= 45:
        return None
    delta = new - old
    rate = round(delta * 8 / period, 2)
    if delta < 0 or (speed and rate > speed * 1.02):
        return None
    return rate


class PortStream:
    def __init__(self):
        self.ports = {}
        self.previous = {}
        self.samples = deque(maxlen=240)
        self.last_state = None
        self.last_counters = None
        self.detail = None
        self.mismatch = set()

    def capture(self, values, now):
        frame = {}
        period = now - (self.last_counters or now)
        suspect = set()
        for port, raw in values.items():
            prev = self.previous.get(port, {})
            other = self.ports.get(port, {})
            rates = {}
            for col, key in (("InOctets", "rx"), ("OutOctets", "tx")):
                rates[key + "_bps"] = measured(prev.get(col), raw[col], period, other.get("speed"))
                other_count = str(other.get(key))
                if other_count.isdigit() and int(other_count) > max(raw[col] * 10000, 2**32):
                    suspect.add(port)
            frame[port] = rates
        self.mismatch = suspect
        self.previous = values
        self.last_counters = now
        self.samples.append((now, frame))

    async def poll(self, cfg, show):
        while True:
            try:
                text = await asyncio.to_thread(show, cfg, "show interface counters")
                self.capture(counters(text), time.time())
            except Exception:
                self.previous = {}
            await asyncio.sleep(15)

    async def stream(self, cfg):
        import grpc
        from pygnmi.spec.v080 import gnmi_pb2 as pb
        from pygnmi.spec.v080.gnmi_pb2_grpc import gNMIStub

        target = cfg["gnmi"]
        creds = grpc.ssl_channel_credentials(root_certificates=Path(target["ca"]).read_bytes())
        options = [("grpc.max_receive_message_length", 2097152), ("grpc.enable_http_proxy", 0)]
        if target.get("server_name"):
            options.append(("grpc.ssl_target_name_override", target["server_name"]))
        metadata = (("username", cfg["username"]), ("password", cfg["password"]))
        async with grpc.aio.secure_channel(
            f"{target['host']}:{target.get('port', 50051)}", creds, options
        ) as ch:
            stub = gNMIStub(ch)
            caps = await stub.Capabilities(pb.CapabilityRequest(), metadata=metadata, timeout=8)
            enc = next(k for k in (pb.JSON, pb.JSON_IETF) if k in caps.supported_encodings)
            path = pb.Path(origin="openconfig", elem=[pb.PathElem(name="interfaces")])
            sub = pb.SubscriptionList(
                subscription=[pb.Subscription(path=path, mode=pb.SAMPLE, sample_interval=15000000000)],
                mode=pb.SubscriptionList.STREAM,
                encoding=enc,
            )
            call = stub.Subscribe(metadata=metadata)
            try:
                await call.write(pb.SubscribeRequest(subscribe=sub))
                while True:
                    reply = await asyncio.wait_for(call.read(), timeout=50)
                    if reply is grpc.aio.EOF:
                        raise ValueError("stream closed")
                    for update in reply.update.update:
                        payload = update.val.json_val or update.val.json_ietf_val
                        if not payload:
                            continue
                        self.ports = openconfig(payload)
                        self.last_state = time.time()
                        self.detail = f"STREAM /interfaces · {len(self.ports)} physical ports · {len(caps.supported_models)} models"
            finally:
                call.cancel()

    def view(self, tables, now):
        rows = []
        live = self.last_counters and now - self.last_counters < 45
        fresh = self.last_state and now - self.last_state < 50
        current = self.samples[-1][1] if live else {}
        for r in tables.get("links", []):
            port = name(r["interface"])
            if not port:
                continue
            observed = self.ports.get(port, {}) if fresh else {}
            rate = current.get(port, {})
            speed = observed.get("speed")
            if not speed and str(r.get("speed", "")).isdigit():
                speed = int(r["speed"]) * 1000000
            rx, tx = rate.get("rx_bps"), rate.get("tx_bps")
            if not speed or rx is None or tx is None or max(rx, tx) > speed * 1.02:
                util = None
                if speed and any(v and v > speed * 1.02 for v in [rx, tx]):
                    rx = tx = None
            else:
                util = round(100 * max(rx, tx) / speed, 4)
            admin = observed.get("state")
            up = admin == "UP" if admin else r["state"] == "connected"
            rows.append(
                dict(
                    name=port,
                    up=up,
                    state=admin or r["state"],
                    speed_bps=speed,
                    mtu=observed.get("mtu") or r.get("mtu"),
                    source="gNMI" if admin else "NX-OS",
                    errors=sum((r.get("counters") or {}).values()) if r.get("counters") else None,
                    rates=dict(rx_bps=rx, tx_bps=tx, util_pct=util),
                )
            )
        return dict(
            last_state=self.last_state,
            last_counters=self.last_counters,
            rate_state="live" if live else "waiting",
            interfaces=rows,
            suspect=sorted(self.mismatch),
            history=[
                dict(
                    at=ts,
                    ports={
                        p: [v["rx_bps"], v["tx_bps"]]
                        for p, v in d.items()
                        if v["rx_bps"] or v["tx_bps"] or p in self.ports and self.ports[p]["state"] == "UP"
                    },
                )
                for ts, d in list(self.samples)[-60:]
            ],
        )
