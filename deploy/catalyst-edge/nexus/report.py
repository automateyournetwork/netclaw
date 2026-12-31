"""Loopback bridge between two isolated containers sharing one network namespace.

Only the peer holds a daemon key. Skill names, destinations and sanitized
advisory inputs are derived here, never supplied as text by the browser.
"""

import http.client
import json
import os
import re
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from nxos.directory import TARGETS, TICKET, Directory
from nxos.fabric import Fabric
from specialties import PROFILES, REQUEST, SPECIALTIES, name_for

IDENTITY = r"as[1-9][0-9]{0,9}-(?:[0-9]{1,3}\.){3}[0-9]{1,3}"
HOST = r"[A-Za-z0-9_.-]{1,63}"


def rpc(path, body=None):
    path_key = Path(os.environ["OPENCLAW_STATE_DIR"]) / "netclaw-federation/daemon-api.env"
    key = next(
        line.split("=", 1)[1].strip()
        for line in path_key.read_text().splitlines()
        if line.startswith("NETCLAW_DAEMON_API_KEY=")
    )
    if not key:
        raise ValueError
    conn = http.client.HTTPConnection("127.0.0.1", 8179, timeout=28 if body else 3)
    try:
        conn.request(
            "POST" if body else "GET",
            "/n2n/" + path,
            json.dumps(body) if body else None,
            {"X-NetClaw-Daemon-Key": key, "Content-Type": "application/json"},
        )
        response = conn.getresponse()
        if response.status != 200:
            raise ValueError
        raw = response.read(262145)
        if len(raw) > 262144:
            raise ValueError
        return json.loads(raw)
    finally:
        conn.close()


class Broker:
    def __init__(self, env, call=rpc):
        self.call = call
        self.identity = f"as{env['NETCLAW_LOCAL_AS']}-{env['NETCLAW_ROUTER_ID']}"
        self.target = env.get("NETCLAW_NXOS_PEER", "")
        self.device = env.get("NETCLAW_NXOS_PEER_DEVICE", "")
        if self.target or self.device:
            if (
                not re.fullmatch(IDENTITY, self.target)
                or self.target == self.identity
                or not re.fullmatch(HOST, self.device)
                or self.device == env["NETCLAW_NXOS_DEVICE"]
            ):
                raise ValueError("Choose a distinct peer and device")
        self.interval = int(env.get("N2N_CHANNEL_HEARTBEAT_S", "30"))
        if self.interval not in (10, 15, 30):
            raise ValueError("Invalid heartbeat")
        self.lock = threading.Lock()
        self.last = None
        self.next_call = 0
        self.risk = name_for(env["NETCLAW_NXOS_DEVICE"]) if env.get("NETCLAW_NXOS_MEMBERS") == "1" else None
        self.local = env["NETCLAW_NXOS_DEVICE"]
        self.checks = {k: threading.Lock() for k in SPECIALTIES}
        self.blocked = {}
        parent = env.get("NETCLAW_NXOS_PARENT", "")
        if parent and (not re.fullmatch(IDENTITY, parent) or parent in (self.target, self.identity)):
            raise ValueError("Invalid decision-support parent")
        self.directory = Directory(self, parent, Fabric(env))
        self.monitor = None
        if env.get("NETCLAW_NXOS_INCIDENTS") == "1":
            from nxos.watch import Ledger, Monitor

            if not self.target:
                raise ValueError("Invalid pair or parent")
            self.monitor = Monitor(
                self,
                self.directory.fabric,
                Ledger(self.local, Path(env["OPENCLAW_STATE_DIR"]) / "nexus-incidents.json"),
                parent,
            )
            self.watch_at = 0
            self.path = Path(env["OPENCLAW_STATE_DIR"]) / "nexus-delivery.json"
            self.publication_env = {
                key: env[key]
                for key in (
                    "OPENCLAW_STATE_DIR",
                    "NETCLAW_NXOS_INCIDENTS",
                    "NETCLAW_NXOS_DEVICE",
                    "NETCLAW_NXOS_HUD_ORIGIN",
                    "NETCLAW_NXOS_HUD_DETAIL",
                )
                if key in env
            }
            self.targets = dict(peer=self.target)
            if parent:
                self.targets["parent"] = parent

    def watch(self, stop):
        while not stop.is_set():
            try:
                self.monitor.tick()
                self.watch_at = time.time()
            except Exception:
                self.watch_at = 0
            stop.wait(self.interval)

    def receipts(self, status, now):
        from nxos.advertise import delivery

        allowed = {
            r["identity"]
            for r in status["peers"]
            if r["state"] == "federated" and r["pinned"] and r["channel_state"] == "up"
        }
        return delivery(self.path, self.identity, self.targets, allowed, now)

    def remote_revision(self, status, now):
        _, remote = self.receipts(status, now)
        return remote.get("local_revision") if remote else None

    def incidents(self):
        if self.monitor is None:
            return {"enabled": False}
        now = time.time()
        result = self.monitor.ledger.view(now)
        result["available"] = bool(self.watch_at and 0 <= now - self.watch_at <= 60)
        from nxos.advertise import projection, publication

        try:
            status = self.status()
        except Exception:
            status = {"peers": []}
        receipts, remote = self.receipts(status, now)
        try:
            current = projection(self.monitor.ledger.export(now), now) if result["available"] else None
        except (ValueError, TypeError, KeyError):
            current = None
        for role, receipt in receipts.items():
            if receipt["state"] != "acknowledged":
                continue
            if not current:
                receipt["state"] = "expired"
                continue
            expected = current
            if role == "parent":
                # Only the parent's revision includes the local assessment. Rebuild it
                # with the publisher's rules and check the live incident state too.
                expected, _ = publication(self.publication_env, now, True)
                if not expected:
                    receipt["state"] = "expired"
                    continue
                base = projection({k: v for k, v in expected.items() if k != "assessment"}, now)
                if base["revision"] != current["revision"]:
                    receipt["state"] = "pending"
                    continue
            if expected["revision"] != receipt["revision"]:
                receipt["state"] = "pending"
        result.update(
            parent=self.monitor.parent,
            peer=self.target,
            last_tick=self.watch_at,
            delivery=receipts,
            remote=remote,
        )
        return result

    def status(self):
        health = self.call("health")
        certs = self.call("certs")
        if certs["cert_mode"] != "enforce" or health["identity"] != self.identity:
            raise ValueError
        pins = {
            p["identity"]
            for p in certs["peers"]
            if p["trust_model"] == "pinned" and p["verify_state"] == "verified"
        }
        peers = []
        for row in health["peers"][:32]:
            identity = row["identity"]
            if not re.fullmatch(IDENTITY, identity):
                continue
            peers.append(
                dict(
                    identity=identity,
                    display_name=str(row.get("display_name") or identity)[:72],
                    state=row["state"],
                    channel_state=row["channel_state"] or "unknown",
                    pinned=identity in pins,
                    target=identity == self.target,
                )
            )
        return dict(
            available=True,
            identity=self.identity,
            peers=peers,
            heartbeat_s=self.interval,
            receive_window_s=90,
            target=self.target,
            device=self.device,
            at=time.time(),
        )

    def members(self):
        if not self.risk:
            return dict(enabled=False, rows=[])
        current = self.call("risk")
        if current["role"] != "border" or current["risk_name"] != self.risk:
            raise ValueError
        listing = {m["member_id"]: m for m in self.call("members")["members"]}
        profiles = []
        for name, skill in SPECIALTIES.items():
            identity = self.risk + "/" + name
            item = listing.get(identity, {})
            scoped = (
                item.get("profile") == PROFILES[name]
                and item.get("specialty_count") == 1
                and item.get("skills") == [skill]
            )
            profiles.append(
                dict(
                    name=name,
                    member=identity,
                    skill=skill,
                    scoped=scoped,
                    state=item.get("state", "absent"),
                    live=item.get("live") is True,
                    heartbeat_age_s=item.get("heartbeat_age_s"),
                )
            )
        return dict(enabled=True, risk=self.risk, rows=profiles)

    def check(self, name):
        lock = self.checks[name]
        if not self.risk or not lock.acquire(blocking=False):
            raise ValueError
        try:
            if self.blocked.get(name, 0) > time.monotonic():
                raise ValueError
            member = next(m for m in self.members()["rows"] if m["name"] == name)
            if not member["live"] or not member["scoped"] or member["state"] != "active":
                raise ValueError
            self.blocked[name] = time.monotonic() + 30
            sent = self.call("route", {"capability": member["skill"], "request_text": REQUEST})
            if sent["member_id"] != member["member"] or not re.fullmatch(r"[\w-]{8,72}", sent["task_id"]):
                raise ValueError
            task = sent["task_id"]
            until = time.monotonic() + 24
            while time.monotonic() < until:
                time.sleep(0.35)
                r = self.call("tasks/" + task)
                if r.get("task_id") != task or r.get("member_id", member["member"]) != member["member"]:
                    raise ValueError
                if r["state"] in ("running", "submitted", "working", "pending"):
                    continue
                if r["state"] != "completed":
                    raise ValueError
                evidence = json.loads(r["output_text"])
                if evidence["device"] != self.local or evidence["member"] != name:
                    raise ValueError
                fresh = next(m for m in self.members()["rows"] if m["name"] == name)
                if (
                    fresh["member"] != member["member"]
                    or not fresh["live"]
                    or not fresh["scoped"]
                    or fresh["state"] != "active"
                    or not -5 <= time.time() - evidence["at"] <= 150
                ):
                    raise ValueError
                return dict(task=task, member=member["member"], result=evidence, at=time.time())
            raise ValueError
        finally:
            lock.release()

    def operator_observation(self):
        """Let the on-box monitor witness a fresh, verified interactive comparison.

        Use the same broker and evidence as the periodic path. The browser
        cannot supply a finding, a task ID or either side of the comparison.
        """
        monitor = self.monitor
        local = monitor.fabric.view() if monitor else None
        result = self.request()
        if (
            monitor
            and not result["cached"]
            and local["state"] == "current"
            and result["observation"]["state"] == "current"
        ):
            monitor.observe_pair(local, result)
        return result

    def request(self):
        if not self.lock.acquire(blocking=False):
            raise ValueError
        try:
            s = self.status()
            if not any(
                p["target"] and p["pinned"] and p["state"] == "federated" and p["channel_state"] == "up"
                for p in s["peers"]
            ):
                self.last = None
                raise ValueError
            if time.monotonic() < self.next_call:
                if not self.last:
                    raise ValueError
                return dict(self.last, cached=True)
            self.next_call = time.monotonic() + 45
            self.last = None
            rid = str(uuid.uuid4())
            r = self.call(
                "invoke",
                dict(
                    peer=self.target, target_type="tool", target_name="nexus-fabric/observe", request_id=rid
                ),
            )
            if r["request_id"] != rid or r["source"] != self.target or r["result"].get("isError"):
                raise ValueError
            items = r["result"]["content"]
            if len(items) != 1 or items[0].get("type") != "text":
                raise ValueError
            payload = items[0]["text"]
            if len(payload.encode()) > 19000:
                raise ValueError
            observation = json.loads(payload)
            if observation["device"] != self.device or observation["schema"] != 1:
                raise ValueError
            if not any(
                p["target"] and p["pinned"] and p["state"] == "federated" and p["channel_state"] == "up"
                for p in self.status()["peers"]
            ):
                raise ValueError
            self.last = dict(peer=self.target, request_id=rid, observation=observation, cached=False)
            return self.last
        finally:
            self.lock.release()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path == "/directory":
            return self.reply(self.server.broker.directory.directory)
        if self.path == "/incidents":
            return self.reply(self.server.broker.incidents)
        if self.path == "/members":
            return self.reply(self.server.broker.members)
        if self.path != "/status":
            return self.send_error(404)
        self.reply(self.server.broker.status)

    def do_POST(self):
        if (
            self.headers.get("Content-Length") != "0"
            or self.headers.get("X-Edge-Read") != "paired"
            or "Origin" in self.headers
            or "Transfer-Encoding" in self.headers
        ):
            return self.send_error(403)
        if self.path == "/observe":
            return self.reply(self.server.broker.operator_observation)
        if self.path == "/refresh-directory":
            return self.reply(lambda: self.server.broker.directory.directory(refresh=True))
        start = re.fullmatch(r"/dispatch/([a-z-]+)/(" + TICKET + ")", self.path)
        if start and start[1] in TARGETS:
            return self.reply(lambda: self.server.broker.directory.start(start[1], start[2]))
        ticket = re.fullmatch(r"/receipt/(" + TICKET + ")", self.path)
        if ticket:
            return self.reply(lambda: self.server.broker.directory.poll(ticket[1]))
        for name in SPECIALTIES:
            if self.path == "/check/" + name:
                return self.reply(lambda: self.server.broker.check(name))
        self.send_error(404)

    def reply(self, call):
        try:
            body = json.dumps(call(), allow_nan=False).encode()
        except Exception:
            return self.send_error(503)
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)


def listener():
    server = ThreadingHTTPServer(("127.0.0.1", 8182), Handler)
    server.broker = Broker(os.environ)
    return server


if __name__ == "__main__":
    with listener() as server:
        server.serve_forever()
