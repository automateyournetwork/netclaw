"""Bounded, per-recipient Nexus health on the existing authenticated inventory.

The Gateway already caches inventory and acknowledges its version. No new
listener, grant, remote command, webhook or transport is required. The peer
may use a change in the local-only revision to prioritize a normal read.
"""

import asyncio
import json
import math
import os
import re
import tempfile
import time
from hashlib import sha256
from pathlib import Path

from .assessment import grade, headline
from .hud import edge_url
from .hud import fields as hud_fields
from .watch import RULEBOOK, TOPICS, read_summary

TOOL = "nexus-fabric/observe"
PHASES = ("observed", "active", "unknown", "recovering")
STATES = ("offline", "withheld", "pending", "unconfirmed", "acknowledged", "expired", "waiting")
SCOPES = ("pair", "local", "agents", "members", "peer")
IDENTITY = r"as[1-9][0-9]{0,9}-(?:[0-9]{1,3}\.){3}[0-9]{1,3}"


def number(n):
    return type(n) in (int, float) and math.isfinite(n) and n > 0


def projection(source, now):
    """Reconstruct from allowlisted scalar classifications. No free-form text."""
    if not isinstance(source, dict):
        raise ValueError
    at = source["at"]
    if not number(at) or not at - 5 <= now <= at + 150 or type(source["current"]) is not bool:
        raise ValueError
    if any(type(source[k]) is not int or not 0 <= source[k] <= 256 for k in ("open", "uncertain")):
        raise ValueError
    revision = source["local_revision"]
    if (
        source["uncertain"] > source["open"]
        or not isinstance(revision, str)
        or not re.fullmatch("[a-f0-9]{24}", revision)
    ):
        raise ValueError
    data = {k: source[k] for k in ("at", "current", "open", "uncertain", "local_revision")}
    for name, limit in (("conditions", 4), ("resolved", 2)):
        rows = source[name]
        if (
            not isinstance(rows, list)
            or len(rows) > limit
            or (name == "conditions" and len(rows) > data["open"])
        ):
            raise ValueError
        data[name] = []
        for r in rows:
            if (
                not isinstance(r, dict)
                or r["scope"] not in SCOPES
                or r["severity"] not in ("warning", "critical")
            ):
                raise ValueError
            if not isinstance(r["topic"], str) or r["topic"] not in (
                RULEBOOK if r["scope"] == "pair" else TOPICS
            ):
                raise ValueError
            if (
                r["phase"] not in (("resolved",) if name == "resolved" else PHASES)
                or not number(r["last"])
                or r["last"] > now + 5
            ):
                raise ValueError
            if name == "resolved" and now - r["last"] > 3600:
                raise ValueError
            data[name].append({k: r[k] for k in ("scope", "topic", "severity", "phase", "last")})
    state = "yellow" if data["open"] or not data["current"] else "green"
    if any(
        r["severity"] == "critical" and r["phase"] in ("active", "observed") for r in data["conditions"]
    ):
        state = "red"
    if "assessment" in source:
        review = source["assessment"]
        if not isinstance(review, dict) or set(review) != {
            "total",
            "critical",
            "review",
            "unknown",
            "revision",
        }:
            raise ValueError
        if not all(
            type(review[k]) is int and 0 <= review[k] <= 40
            for k in ("total", "critical", "review", "unknown")
        ):
            raise ValueError
        if not 0 < review["total"] or review["total"] < sum(
            review[k] for k in ("critical", "review", "unknown")
        ):
            raise ValueError
        if not isinstance(review["revision"], str) or not re.fullmatch("[a-f0-9]{24}", review["revision"]):
            raise ValueError
        data["assessment"] = dict(review)
        if review["critical"]:
            state = "red"
        elif (review["review"] or review["unknown"]) and state == "green":
            state = "yellow"
    # Time passes without a new condition. Renew the expiry independently.
    change = dict(
        data, conditions=[{k: v for k, v in row.items() if k != "last"} for row in data["conditions"]]
    )
    change.pop("at")
    digest = sha256(json.dumps(change, sort_keys=True).encode()).hexdigest()[:24]
    return dict(data, schema=1, status=state, expires=at + 150, revision=digest)


def read_health(env, now):
    try:
        return projection(read_summary(env, now), now)
    except (ValueError, KeyError, TypeError, OverflowError):
        return None


def publication(env, now, parent):
    # Always bind checks to the incident observation used for this recipient.
    # The leaf-to-leaf schema and its local-only correlation key stay unchanged.
    try:
        sample = read_summary(env, now, local_hud=parent)
        card = projection(sample, now)
        fields = hud_fields(env, card, sample.get("hud"), now) if parent else {}
        if parent and edge_url(env.get("NETCLAW_NXOS_HUD_ORIGIN"), env.get("NETCLAW_NXOS_DEVICE")):
            checks = fields.get("checks") or [
                dict(
                    id="assessment",
                    headline="Parent assessment",
                    status="unknown",
                    evidence="Awaiting a verified local sample.",
                )
            ]
            fields["checks"] = checks
            card = projection(dict(card, assessment=grade(checks)), now)
            priority = {"critical": 0, "warn": 1, "unknown": 2, "ok": 3}
            fields["checks"] = sorted(checks, key=lambda row: priority[row["status"]])
            note = headline(card, fields["checks"])
            if note:
                fields["reason"] = note
        return card, fields
    except (ValueError, KeyError, TypeError, OverflowError, AttributeError, IndexError):
        return None, {}


def received(raw, now):
    try:
        data = projection(raw, now)
        if data == raw:
            return data
    except (ValueError, KeyError, TypeError, OverflowError):
        pass
    return None


def reason(card):
    if not card["current"]:
        return "Switch observation incomplete. Check the local collector."
    n = card["open"]
    if not n:
        return "No open conditions in the monitored local evidence."
    topics = ", ".join(r["topic"] for r in card["conditions"])
    return f"{n} open · {card['uncertain']} uncertain" + (" · " + topics if topics else "")


def eligible(svc, ch, ident):
    """Never pin, grant, book a tool request, or relax visibility here."""
    try:
        from bgp.federation import certs

        if (
            not svc.cert_enforce
            or not ch
            or svc.channels.get(ident) is not ch
            or ch.peer_identity != ident
            or ch._closed
            or ch.attestation != "possession"
            or not (ch.is_initiator or ch.authenticated)
            or not svc.manager.is_federated(ident)
        ):
            return False
        peer = svc.manager.get_peer(ident)
        if not peer or peer["trust_model"] != "pinned" or peer["verify_state"] != "verified":
            return False
        fp = certs.key_fingerprint(ch.cert_pem)
        if (
            not certs.time_valid(ch.cert_pem)
            or not fp
            or fp not in (peer["pinned_fp"], peer.get("pinned_fp_next"))
        ):
            return False
        if not ch.is_initiator:
            path = svc.risk._peer_pin_path(ident)
            if (
                path.is_symlink()
                or not path.is_file()
                or path.stat().st_size > 16384
                or certs.key_fingerprint(path.read_text()) != fp
            ):
                return False
        auth = svc.authz
        grant = auth._find_grant(ident, "tool", TOOL)
        return bool(
            grant
            and not grant["requires_approval"]
            and grant.get("access_class") == "read"
            and not grant.get("revoked_at")
            and auth.effective_class("tool", TOOL) == "read"
            and auth.hold_down_remaining(ident) == 0
            and svc.inventory._visibility("mcp_server", "nexus-fabric", ident)
        )
    except Exception:
        return False


def atomic(path, record):
    handle, name = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(handle, "w") as f:
            json.dump(record, f, allow_nan=False, separators=(",", ":"))
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)


class Publisher:
    def __init__(self, service, env, clock=time.time):
        self.svc = service
        self.env = env
        self.clock = clock
        self.path = Path(env["OPENCLAW_STATE_DIR"]) / "nexus-delivery.json"
        self.targets = {"peer": env["NETCLAW_NXOS_PEER"]}
        if env.get("NETCLAW_NXOS_PARENT"):
            self.targets["parent"] = env["NETCLAW_NXOS_PARENT"]
        if len(set(self.targets.values())) != len(self.targets) or any(
            not re.fullmatch(IDENTITY, ident) or ident == service.local_identity
            for ident in self.targets.values()
        ):
            raise ValueError("Distinct peer and parent identities required")
        self.results = {}
        self.remote = None
        self.remote_channel = None
        self.last_try = {}
        self.published = {}
        self.busy = set()
        self.latest = {}

    def view(self):
        now = self.clock()
        peer = self.targets["peer"]
        remote = None
        if eligible(self.svc, self.remote_channel, peer):
            remote = received(self.remote, now)
        return dict(
            at=now,
            targets=self.targets,
            sender=self.svc.local_identity,
            recipients=self.results,
            remote=remote,
        )

    def save(self):
        atomic(self.path, self.view())

    def receive(self, ch, inventory):
        if ch.peer_identity != self.targets["peer"] or not eligible(self.svc, ch, ch.peer_identity):
            return
        now = self.clock()
        card = received(inventory.get("nexusclaw"), now)
        if card and self.remote and self.remote["at"] > card["at"]:
            return
        self.remote = card
        self.remote_channel = ch
        self.save()

    def extend(self, ch, inventory):
        ident = ch.peer_identity
        if ident not in self.targets.values() or not eligible(self.svc, ch, ident):
            return inventory
        if not any(
            r["name"] == "nexus-fabric" and "observe" in r["invocable_tools"]
            for r in inventory.get("mcp_servers", ())
        ):
            return inventory
        card, fields = publication(self.env, self.clock(), ident == self.targets.get("parent"))
        if not card:
            return inventory
        compatibility = dict(
            status=card["status"],
            reason=reason(card),
            updated_at=card["at"],
            checks=[],
            gauges={},
            name="NexusClaw",
            device={},
            edge_url=None,
        )
        compatibility.update(fields)
        result = dict(inventory, nexusclaw=card, catclaw=compatibility)
        self.svc.inventory._assert_no_secrets(result)
        return result

    def before(self, ch, inv):
        ident = ch.peer_identity
        if ident in self.targets.values():
            self.latest[ident] = (ch, inv["version"])

    def after(self, ch, inv, ack):
        ident = ch.peer_identity
        if self.latest.get(ident) != (ch, inv["version"]):
            return
        role = next((k for k, v in self.targets.items() if v == ident), None)
        if not role:
            return
        card = inv.get("nexusclaw")
        now = self.clock()
        valid = eligible(self.svc, ch, ident)
        if not valid or not card:
            self.results[role] = dict(state="waiting" if valid else "withheld", at=now)
            self.published.pop(ident, None)
        else:
            accepted = (
                isinstance(ack, dict)
                and ack.get("accepted") is True
                and type(ack.get("version")) is int
                and ack["version"] == inv["version"]
                and received(card, now)
            )
            self.results[role] = dict(
                state="acknowledged" if accepted else "unconfirmed",
                at=now,
                version=inv["version"],
                revision=card["revision"],
                expires=card["expires"],
                observed=card["at"],
            )
            if accepted:
                self.published[ident] = ch
        self.save()

    async def refresh(self, role, ident, card):
        now = self.clock()
        result = self.results.get(role, {})
        ch = self.svc.channels.get(ident)
        valid = eligible(self.svc, ch, ident)
        if not valid or not card:
            flag = "offline" if not ch or ch._closed else ("withheld" if not valid else "waiting")
            self.results[role] = dict(state=flag, at=now)
            # Replace a previously shared projection with ordinary inventory
            # while the established channel remains valid. Old cards also expire.
            previous = self.published.pop(ident, None)
            if (
                previous is ch
                and ch
                and not ch._closed
                and self.svc.manager.is_federated(ident)
                and ch.attestation == "possession"
                and (ch.is_initiator or ch.authenticated)
            ):
                await self.svc._advertise_to(ch)
            return
        fresh = (
            result.get("state") == "acknowledged"
            and self.published.get(ident) is ch
            and result["revision"] == card["revision"]
            and 0 <= now - result["at"] < 90
            # A receiver may be ahead of an unsynchronised virtual switch.
            # Publish newer samples early, keeping the original observation
            # time and the 150 s expiry. Do not repeat a sample every tick.
            and (result["expires"] > now + 75 or result["observed"] >= card["at"])
        )
        if fresh or ident in self.busy:
            return
        if result.get("state") == "acknowledged":
            self.results[role] = dict(state="pending", at=now)
        if ident in self.last_try and 0 <= now - self.last_try[ident] < 30:
            return
        self.busy.add(ident)
        self.last_try[ident] = now
        try:
            await self.svc._advertise_to(ch)
        except Exception:
            self.results[role] = dict(state="unconfirmed", at=self.clock())
        finally:
            self.busy.discard(ident)

    async def tick(self):
        now = self.clock()
        await asyncio.gather(
            *(
                self.refresh(k, v, publication(self.env, now, k == "parent")[0])
                for k, v in self.targets.items()
            )
        )
        self.save()

    async def run(self):
        while True:
            try:
                await self.tick()
            except Exception:
                # Never affect reconnect, the CLI or the other capability cards.
                # When publication stops its receipt file ages out independently.
                pass
            await asyncio.sleep(15)


def delivery(path, identity, targets, allowed, now):
    """Never present an old receipt as confirmation of a newer incident."""
    default = {
        name: dict(state="waiting" if ident in allowed else "offline") for name, ident in targets.items()
    }
    try:
        if path.is_symlink() or path.stat().st_size > 16384:
            raise ValueError
        data = json.loads(path.read_bytes())
        if data["targets"] != targets or data["sender"] != identity or not -5 <= now - data["at"] <= 60:
            raise ValueError
        remote = received(data.get("remote"), now) if targets["peer"] in allowed else None
        result = {}
        for role, ident in targets.items():
            if ident not in allowed:
                result[role] = dict(state="offline")
                continue
            row = data["recipients"].get(role, {})
            if row.get("state") not in STATES or not number(row.get("at")) or row["at"] > now + 5:
                result[role] = dict(state="waiting")
                continue
            result[role] = dict(state=row["state"], at=row["at"])
            if (
                type(row.get("version")) is int
                and number(row.get("expires"))
                and number(row.get("observed"))
                and re.fullmatch("[0-9a-f]{24}", str(row.get("revision", "")))
            ):
                result[role].update({k: row[k] for k in ("version", "expires", "observed", "revision")})
                if row["expires"] < now:
                    result[role]["state"] = "expired"
            elif row["state"] == "acknowledged":
                result[role]["state"] = "unconfirmed"
        return result, remote
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError):
        return default, None
