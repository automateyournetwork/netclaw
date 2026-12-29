"""On-switch incident state. No switch commands, configuration or external notifications.

Sources have independent freshness. A later read of the same snapshot is
not a second witness. Unknown evidence never clears a previous finding.
"""

from hashlib import sha256
from pathlib import Path
import json
import math
import os
import re
import tempfile
import threading
import time

from .insights import RULES, compare, display
from .guidance import GUIDE

# Stable classification, customer impact and first read. Keep evidence separate
# from these instructions, including when displaying peer-reported conditions.
TOPICS = {
    "collector": (
        "Collection",
        "Switch evidence incomplete",
        "Network state may be unknown.",
        "Check the local collector timestamp and the failed reads. Use a fresh switch sample before taking action.",
    ),
    "channel": (
        "Federation",
        "Nexus peer unavailable",
        "Cross-switch evidence is unavailable. A lost agent channel cannot establish a forwarding failure.",
        "Inspect peer identity, last heartbeat and transport. Confirm the physical adjacencies independently.",
    ),
    "parent": (
        "Federation",
        "Gateway connection unavailable",
        "The upstream agent may be unable to retrieve the latest observations.",
        "Check the selected Gateway and its pinned connection. Keep the local journal available.",
    ),
    "trust": (
        "Security",
        "Peer verification failed",
        "Cross-switch reads are suspended while the peer is unverified.",
        "Verify the expected identity and certificate through a trusted channel. Never accept a replacement pin automatically.",
    ),
    "member": (
        "Risk",
        "Risk member unavailable",
        "The affected specialty cannot corroborate new answers.",
        "Check its registration, scope and most recent authenticated heartbeat.",
    ),
    "scope": (
        "Security",
        "Unexpected Risk member scope",
        "The agent must withhold this specialty until its identity and skill assignment are verified.",
        "Compare the member identity and profile with the approved one-skill assignment. Keep the member isolated.",
    ),
    "source": (
        "Collection",
        "Peer sample not usable",
        "The peer is reachable but its evidence cannot establish current health.",
        "Review collection age, sample skew, grant and response identity. Leave existing conclusions open.",
    ),
    "system": (
        "System",
        "Switch resource pressure",
        "Sustained pressure can delay routing and telemetry.",
        "Check per-process load and CPU history. Correlate with adjacency resets before attributing impact.",
    ),
    "underlay": (
        "Underlay",
        "OSPF or transit issue",
        "Fewer transit paths can hide a loss of redundancy.",
        "Check neighbor state, timers, MTU and remote VTEP routes on the surviving paths.",
    ),
    "isis": (
        "Core",
        "IS-IS handoff issue",
        "The campus underlay may lose reachability.",
        "Verify level, circuit and opposite adjacency on the core.",
    ),
    "bgp": (
        "Core",
        "Unicast BGP issue",
        "Tenant routes to external networks may be affected.",
        "Check the address family, peer state, received prefixes and return route.",
    ),
    "evpn": (
        "EVPN",
        "EVPN peering issue",
        "MAC, membership and tenant prefix distribution can be interrupted.",
        "Check underlay loopbacks and peer state, then compare type 2, 3 and 5 routes.",
    ),
    "tunnels": (
        "VXLAN",
        "Tunnel reachability issue",
        "Hosts on different leaves may lose connectivity.",
        "Check the VTEP route and local NVE source before investigating the remote tunnel.",
    ),
    "segments": (
        "VXLAN",
        "VNI issue",
        "One broadcast domain or routed tenant may be affected.",
        "Compare operational VNI membership and VLAN or VRF state.",
    ),
    "tenants": (
        "Tenants",
        "VRF mapping issue",
        "Inter-subnet routing may be affected.",
        "Compare tenant bindings and the routed VNI on both leaves.",
    ),
    "interfaces": (
        "Access",
        "Interface requires review",
        "A local port may lose frames or stop forwarding.",
        "Check error deltas, line state and the attached endpoint. A cumulative counter alone does not prove loss.",
    ),
    "gateways": (
        "Tenants",
        "First-hop issue",
        "Hosts may be unable to route out of the subnet.",
        "Check the SVI, active access VLAN, anycast mode and gateway address.",
    ),
    "replication": (
        "VXLAN",
        "Replication membership issue",
        "Flood delivery may fail despite working unicast.",
        "Compare IMET and the ingress replication list per VNI.",
    ),
    "endpoints": (
        "Endpoints",
        "Endpoint ownership issue",
        "Mobility or duplicate attachment may affect a host.",
        "Confirm the local owner and remote MAC route before intervening.",
    ),
    "redundancy": (
        "Resilience",
        "vPC issue",
        "Dual-attached paths may not provide redundancy.",
        "Review peer adjacency and consistency on each switch.",
    ),
    "resilience": (
        "Resilience",
        "Liveness session issue",
        "A failed session can trigger withdrawal of an otherwise healthy route.",
        "Compare both client registrations and negotiated timers.",
    ),
}
RULEBOOK = {r.code: r for r in RULES}


def issue(key, scope, topic, detail, severity="warning", confirmed=False):
    if scope == "pair":
        rule = RULEBOOK[topic]
        layer, title, impact, action = rule.layer, rule.name, GUIDE[topic][1], rule.next_step
    else:
        layer, title, impact, action = TOPICS[topic]
    return dict(
        key=key,
        scope=scope,
        topic=topic,
        layer=layer,
        title=title,
        detail=display(detail),
        severity=severity,
        why=impact,
        next=action,
        corroborated=confirmed,
    )


def local_conditions(snapshot):
    out = []
    if snapshot["state"] != "current":
        return [
            issue(
                "sample",
                "local",
                "collector",
                snapshot["state"] + " · " + display(sorted(snapshot.get("errors", {}))),
            )
        ]
    for row in snapshot["findings"]:
        key = row["card"]
        if key not in TOPICS or row["severity"] == "info":
            continue
        detail = row["title"] + " · " + row["detail"]
        ident = sha256(row["title"].encode()).hexdigest()[:12]
        out.append(issue(key + "-" + ident, "local", key, detail, row["severity"]))
    return out[:32]


def peer_conditions(status, parent=None):
    wanted = [(status.get("target"), "channel"), (parent, "parent")]
    out = []
    for who, topic in wanted:
        if not who:
            continue
        peer = next((r for r in status["peers"] if r["identity"] == who), None)
        if peer and not peer["pinned"]:
            out.append(issue(topic + "-identity", "agents", "trust", who, "critical"))
        elif not peer or peer["state"] != "federated" or peer["channel_state"] != "up":
            state = peer["channel_state"] if peer else "absent"
            out.append(issue(topic, "agents", topic, f"{who} · {state}"))
    return out


def member_conditions(members):
    out = []
    for row in members["rows"]:
        name = row["name"]
        if row["state"] != "active" or not row["live"]:
            out.append(issue("inactive-" + name, "members", "member", name + " · " + row["state"]))
        elif not row["scoped"]:
            out.append(issue("scope-" + name, "members", "scope", name + " · skill mismatch", "critical"))
    return out


def paired_conditions(comparison):
    out = []
    for row in comparison["checks"]:
        if row["state"] == "aligned":
            continue
        if row["state"] == "unknown":
            out.append(issue("unverified-" + row["id"], "peer", "source", row["title"]))
            continue
        a, b = comparison["devices"]
        desc = f"{a} · {row['left'][:100]} | {b} · {row['right'][:100]}"
        out.append(
            issue(
                "comparison-" + row["id"],
                "pair",
                row["id"],
                desc,
                "critical" if row["state"] == "fault" else "warning",
                True,
            )
        )
    return out


class Ledger:
    def __init__(self, device, path=None):
        self.device = device
        self.path = Path(path) if path else None
        self.live = {}
        self.history = []
        self.seen = {}
        self.lock = threading.RLock()
        self.quota = []
        self.last_pair = None
        if self.path and self.path.exists():
            if self.path.is_symlink() or self.path.stat().st_size > 256_000:
                raise ValueError("Invalid incident record")
            raw = json.loads(self.path.read_bytes())
            if raw["schema"] != 1 or raw["device"] != device:
                raise ValueError("Incident record belongs to another installation")
            self.live = raw["active"]
            self.history = raw["history"]
            self.seen = raw["seen"]
            self.quota = raw["quota"]
            self.last_pair = raw["pair"]

    def persist(self):
        if not self.path:
            return
        data = dict(
            schema=1,
            device=self.device,
            active=self.live,
            history=self.history,
            seen=self.seen,
            quota=self.quota,
            pair=self.last_pair,
        )
        handle, name = tempfile.mkstemp(dir=self.path.parent)
        try:
            with os.fdopen(handle, "w") as f:
                json.dump(data, f, allow_nan=False, separators=(",", ":"))
                f.flush()
                os.fsync(f.fileno())
            os.replace(name, self.path)
        finally:
            Path(name).unlink(missing_ok=True)

    def transition(self, scope, rows, at, valid=True, hold=()):
        """Open on the first defect. Two clean, distinct reads are required to resolve it."""
        with self.lock:
            if not math.isfinite(at) or at <= self.seen.get(scope, 0):
                return False
            self.seen[scope] = at
            changed = False
            found = {r["key"]: r for r in rows}
            for key, row in found.items():
                old = self.live.get(key)
                if row["scope"] != scope or (old and old["scope"] != scope):
                    raise ValueError
                if not old or old["phase"] == "recovering":
                    changed = True
                first = old["first"] if old else at
                count = old["count"] + 1 if old else 1
                self.live[key] = dict(
                    row,
                    first=first,
                    last=at,
                    count=count,
                    clean=0,
                    phase="active" if count > 1 or row["corroborated"] else "observed",
                )
            for key, current in list(self.live.items()):
                if key in found or current["scope"] != scope:
                    continue
                if not valid or key in hold:
                    current.update(clean=0, phase="unknown")
                    continue
                changed = True
                current["clean"] += 1
                current["phase"] = "recovering"
                if current["clean"] >= 2:
                    self.history.insert(0, dict(current, phase="resolved", closed=at))
                    self.history = self.history[:32]
                    del self.live[key]
            if (
                changed
                or scope == "local"
                or any(r["scope"] == scope and r["count"] == 2 for r in self.live.values())
            ):
                self.persist()
            return changed

    def reserve(self, now, event):
        """Count attempts before sending. Reserve capacity for operators and incidents."""
        with self.lock:
            self.quota = [t for t in self.quota if now - t < 86400]
            if len(self.quota) >= 120 or (not event and len(self.quota) >= 96):
                return False
            if self.quota and now - self.quota[-1] < (75 if event else 900):
                return False
            self.quota.append(now)
            self.persist()
            return True

    def record_pair(self, result, task):
        at = result["at"]
        rows = paired_conditions(result)
        hold = set()
        for row in result["checks"]:
            if row["state"] == "unknown":
                hold.add("comparison-" + row["id"])
        with self.lock:
            if self.last_pair and any(
                x <= y for x, y in zip(result["collected"], self.last_pair["collected"])
            ):
                return False
            self.last_pair = {
                k: result[k] for k in ("at", "expires", "skew_s", "devices", "counts", "collected")
            }
            self.last_pair["task"] = task
            self.transition("peer", [r for r in rows if r["scope"] == "peer"], at)
            self.transition("pair", [r for r in rows if r["scope"] == "pair"], at, hold=hold)
            self.persist()
            return True

    def view(self, now):
        with self.lock:

            def copy(row):
                scope = row["scope"]
                age = now - self.seen.get(scope, 0)
                limit = {"agents": 60, "members": 60, "peer": 150, "local": 150, "pair": 150}[scope]
                stale = (
                    age > limit
                    or age < -5
                    or (scope == "pair" and (not self.last_pair or self.last_pair["expires"] < now))
                )
                return dict(row, stale=stale)

            active = sorted(
                (copy(row) for row in self.live.values()),
                key=lambda r: (r["severity"] != "critical", r["first"]),
            )
            pair = dict(self.last_pair, stale=self.last_pair["expires"] < now) if self.last_pair else None
            return dict(
                enabled=True,
                device=self.device,
                active=active,
                history=list(self.history),
                pair=pair,
                seen=dict(self.seen),
                attempts=sum(0 <= now - t < 86400 for t in self.quota),
                at=now,
                limit=120,
                automatic_writes=False,
                delivery="on-request",
            )

    def export(self, now):
        """Only bounded classifications can accompany an authorized observation."""
        view = self.view(now)

        def tag(r):
            return dict(
                topic=r["topic"],
                scope=r["scope"],
                phase=r["phase"],
                severity=r["severity"],
                last=r.get("closed", r["last"]),
            )

        return dict(
            at=self.seen.get("local"),
            open=len(view["active"]),
            conditions=[tag(r) for r in view["active"] if not r["stale"]][:4],
            resolved=[tag(r) for r in view["history"] if 0 <= now - r["closed"] <= 3600][:2],
        )


def read_summary(env, now):
    if env.get("NETCLAW_NXOS_INCIDENTS") != "1":
        return None
    path = Path(env["OPENCLAW_STATE_DIR"]) / "nexus-incidents.json"
    if not path.exists():
        return None
    try:
        state = Ledger(env["NETCLAW_NXOS_DEVICE"], path).export(now)
        if state["at"] and -5 <= now - state["at"] <= 150:
            return state
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        pass
    return None


class Monitor:
    """Lives inside the existing Nexus Border. Compares over its ordinary read grant."""

    def __init__(self, broker, fabric, ledger, parent=""):
        self.broker = broker
        self.fabric = fabric
        self.ledger = ledger
        self.parent = parent
        self.started = None
        self.last_local = None
        self.waiting = False
        self.ready = False

    def sample(self, now):
        state = self.fabric.view()
        valid = state["state"] == "current"
        at = state.get("finished") if valid else None
        if at is not None and self.last_local == at:
            return state, False
        if valid:
            self.last_local = at
        changed = self.ledger.transition("local", local_conditions(state), at if valid else now, valid)
        return state, changed

    def tick(self, now=None):
        fixed_time = now
        now = time.time() if now is None else now
        if self.started is None:
            self.started = now
        state, changed = self.sample(now)
        self.waiting |= changed
        try:
            status = self.broker.status()
        except Exception:
            if self.ready or now - self.started >= 60:
                self.ledger.transition(
                    "agents",
                    [issue("daemon", "agents", "channel", "Local NCFED status unavailable")],
                    now,
                    False,
                )
            return
        conditions = peer_conditions(status, self.parent)
        if conditions and not self.ready and now - self.started < 60:
            return
        self.ready = True
        self.waiting |= self.ledger.transition("agents", conditions, now)
        try:
            members = self.broker.members()
            self.ledger.transition("members", member_conditions(members), now)
        except Exception:
            self.ledger.transition(
                "members", [issue("member", "members", "member", "Risk status unavailable")], now, False
            )
        if any(r["key"].startswith("channel") for r in conditions) or state["state"] != "current":
            return
        if not self.broker.target:
            return
        if not any(
            p["identity"] == self.broker.target
            and p["pinned"]
            and p["state"] == "federated"
            and p["channel_state"] == "up"
            for p in status["peers"]
        ):
            return
        # A changed condition triggers one bounded cross-check. Keep enough
        # daily budget for interactive investigations. Never poll in a loop
        # after a denied request or reuse a cached task as a second witness.
        view = self.ledger.view(now)
        recent = view["pair"]
        recovering = any(
            r["scope"] in ("pair", "peer") and r["phase"] == "recovering" for r in view["active"]
        )
        follow = bool(recent and any(r["scope"] == "pair" and r["count"] == 1 for r in view["active"]))
        due = self.waiting or recovering or follow
        if not self.ledger.reserve(now, due):
            return
        self.waiting = False
        try:
            result = self.broker.request()
            self.observe_pair(state, result, fixed_time)
        except Exception:
            self.ledger.transition(
                "peer",
                [issue("observe", "peer", "source", "No current authenticated peer comparison")],
                now,
                False,
            )
            self.ledger.transition("pair", [], now, False)

    def observe_pair(self, state, result, now=None):
        from .peer import observation

        if result["peer"] != self.broker.target or not re.fullmatch(r"[0-9a-f-]{36}", result["request_id"]):
            raise ValueError
        local = observation(state)
        pair = compare(local, result["observation"], [self.ledger.device, self.broker.device], now)
        return self.ledger.record_pair(pair, result["request_id"])
