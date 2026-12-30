"""NX-API change records. Changes are typed, human approved and reverified.

The application never retains the operator password or lends the collector
write privileges. The single Edge worker persists an applying marker before
sending commands. An interrupted request is not replayable.
"""

from contextlib import closing
import json
import os
from pathlib import Path
import re
import secrets
import sqlite3
import threading
import time

from auth import AuthError
from auth_backends import _clean_credentials
from policy import APPROVER, PolicyError, require_write
from . import management
from .access import endpoint, level_from_switch
from .collector import COMMANDS
from .fabric import PLATFORM
from .parse import parse_one
from .resources import RESOURCES, digest, observe, plan, refuse, target

TTL = 900


class Switch:
    """Ephemeral operator connection. Only a server-compiled plan reaches configure()."""

    def __init__(self, env, user, password):
        if not _clean_credentials(user, password) or not re.fullmatch(r"[A-Za-z0-9_@.-]{1,64}", user):
            refuse("credentials", "Re-enter your switch password.")
        self.cfg = {
            "nxapi": endpoint(env),
            "username": user,
            "password": password,
            "device": env["NETCLAW_NXOS_DEVICE"],
        }
        management.nxapi(self.cfg)
        if level_from_switch(self.show("show user-account " + user), user) != 15:
            refuse("privilege", "Current switch authority does not permit configuration.")

    def show(self, cmd):
        return management.show(self.cfg, cmd)

    def configure(self, cmds):
        payload = {
            "ins_api": {
                "chunk": "0",
                "version": "1.0",
                "type": "cli_conf",
                "sid": "1",
                "input": " ; ".join(cmds),
                "output_format": "json",
            }
        }
        out = management.https(self.cfg, "nxapi", "/ins", payload, management.basic(self.cfg))
        rows = out["ins_api"]["outputs"]["output"]
        if isinstance(rows, dict):
            rows = [rows]
        return bool(rows) and all(str(r.get("code")) == "200" and not r.get("clierror") for r in rows)

    def guards(self, keys):
        # Compare established neighbors, not counters, uptime or prefix counts.
        out = {}
        for key in keys:
            rows = parse_one(key, self.show(COMMANDS[key]))
            out[key] = sorted(
                "|".join(
                    str(r.get(k, ""))
                    for k in (
                        "vrf",
                        "interface",
                        "ip",
                        "address",
                        "router",
                        "peer",
                        "neighbor",
                        "system",
                        "vni",
                    )
                )
                for r in rows
                if r.get("state", "").lower() in ("full", "up", "established")
            )
        return out


def exact(body, keys):
    if not isinstance(body, dict) or set(body) != set(keys.split()):
        refuse("input", "Unexpected or missing change fields.")


if PLATFORM == "eos":
    from eos.device import Switch
    from eos.resources import RESOURCES, observe, plan, target


class Changes:
    def __init__(self, rt, factory=Switch, clock=time.time):
        self.rt, self.env, self.factory, self.clock = rt, rt.env, factory, clock
        self.lock = threading.Lock()
        self.device = self.env.get("NETCLAW_NXOS_DEVICE", "")
        self.mode = self.env.get("NETCLAW_EDGE_MODE", "")
        self.enabled = bool(
            self.device
            and self.env.get("NETCLAW_NXOS_CHANGE_DEVICE") == self.device
            and self.mode in ("lab", "production")
            and self.env.get("NXOS_HOST")
        )
        self.path = Path(self.env.get("NETCLAW_EDGE_DATA", "/var/lib/netclaw")) / "changes" / "nxos.sqlite"
        self.path.parent.mkdir(exist_ok=True, mode=0o700, parents=True)
        if self.path.is_symlink():
            raise PermissionError("Unsafe change ledger")
        with closing(sqlite3.connect(self.path)) as db:
            os.chmod(self.path, 0o600)
            db.execute(
                "CREATE TABLE IF NOT EXISTS changes(id TEXT PRIMARY KEY, updated REAL NOT NULL, entry TEXT NOT NULL)"
            )
            for change in self._all(db):
                if change["state"] == "applying":
                    change.update(
                        state="unknown",
                        reason="Interrupted after the send marker. Inspect the switch before any further work.",
                    )
                    self._save(db, change)

    def _save(self, db, row):
        row["updated"] = self.clock()
        db.execute(
            "INSERT OR REPLACE INTO changes VALUES(?,?,?)",
            (row["id"], row["updated"], json.dumps(row, allow_nan=False)),
        )
        db.commit()

    @staticmethod
    def _all(db):
        return [json.loads(s) for (s,) in db.execute("SELECT entry FROM changes ORDER BY updated DESC")]

    def view(self, session):
        allowed = session["role"] == APPROVER and self.enabled
        if self.mode == "production" and not (self.rt.cr_hook and self.rt.cr_hook.configured):
            allowed = False
        out = dict(enabled=allowed, device=self.device, mode=self.mode, resources=RESOURCES, items=[])
        if not allowed:
            return out
        with closing(sqlite3.connect(self.path)) as db:
            rows = self._all(db)
        out["uncertain"] = any(r["state"] in ("unknown", "applying", "verification_failed") for r in rows)
        for row in rows[:60]:
            if row["state"] in ("proposed", "approved") and self.clock() > row["expires"]:
                row["state"] = "expired"
            out["items"].append({k: v for k, v in row.items() if k not in ("scope", "guards")})
        return out

    def _audit(self, actor, row, action, state):
        self.rt.audit.record(
            "nxos." + action,
            state,
            actor=actor["user"],
            session=actor["id"],
            target=row["target"],
            approver=row["approver"],
            proposal_id=row["id"],
            change_hash=row["change_hash"],
            baseline=row["baseline"],
            device=self.device,
        )

    def _identity(self):
        ep = endpoint(self.env)
        return digest(dict(endpoint=ep, device=self.device, mode=self.mode))

    @staticmethod
    def _hash(row):
        return digest(
            {
                k: v
                for k, v in row.items()
                if k
                not in (
                    "state",
                    "updated",
                    "change_hash",
                    "approver",
                    "reason",
                    "verified_at",
                    "cr_id",
                    "approval",
                    "verified_digest",
                )
            }
        )

    def _check_access(self, session):
        if not self.enabled:
            refuse("mode", "Change control is not enabled for this switch.")
        require_write(session["role"], self.mode, self.rt.cr_hook)
        sample = self.rt.nexus.view()
        if sample["state"] != "current" or sample["tables"].get("host") != self.device:
            refuse("stale", "Wait for a complete current sample from this switch.")
        return [key for key in ("ospf", "isis", "bgp", "evpn", "nve", "vni") if sample["tables"].get(key)]

    def _connect(self, session, password):
        self.rt.auth.limiter.check(session["source"])
        try:
            sw = self.factory(self.env, session["user"], password)
        except (AuthError, management.NoData, PolicyError):
            self.rt.auth.limiter.fail(session["source"])
            refuse(
                "credentials", "The switch did not confirm your authority. Check your password and role."
            )
        self.rt.auth.limiter.ok(session["source"])
        return sw

    def handle(self, action, session, body):
        if not self.lock.acquire(blocking=False):
            refuse("busy", "Another operator is preparing or applying a change.")
        try:
            with closing(sqlite3.connect(self.path, timeout=3)) as db:
                return self._act(db, action, session, body)
        finally:
            self.lock.release()

    def _act(self, db, action, session, body):
        keys = self._check_access(session)
        rows = self._all(db)
        if any(
            r["state"] in ("applying", "unknown", "verification_failed") for r in rows
        ) and action not in ("read", "cancel", "reconcile"):
            refuse("uncertain", "Check the uncertain operation before proposing another change.")
        if action == "read":
            exact(body, "kind key password")
            key = target(body["kind"], body["key"])
            sw = self._connect(session, body["password"])
            result = observe(sw.show, body["kind"], key)
            self.rt.audit.record(
                "nxos.inspect", "ok", actor=session["user"], session=session["id"], target=key
            )
            return dict(
                key=key, exists=result.current is not None, value=result.current, dependency=result.blocked
            )
        if action == "propose":
            exact(body, "kind key operation value password")
            sw = self._connect(session, body["password"])
            request = {k: body[k] for k in ("kind", "key", "operation", "value")}
            compiled = plan(sw.show, request)
            guards = sw.guards(keys)
            now = self.clock()
            row = dict(
                **compiled,
                id="nx-" + secrets.token_hex(8),
                scope=self._identity(),
                device=self.device,
                mode=self.mode,
                operator=session["user"],
                approver=None,
                state="proposed",
                created=now,
                expires=now + TTL,
                guards=guards,
                rollback_hash=digest(compiled["rollback"]),
                diff="\n".join(compiled["cli"]),
            )
            row["change_hash"] = self._hash(row)
            self._audit(session, row, "propose", "ok")
            self._save(db, row)
            return self._public(row)
        if action not in ("approve", "apply", "cancel", "reconcile"):
            refuse("action", "Unknown change action.")
        fields = {
            "approve": "id hash confirm",
            "apply": "id hash confirm password",
            "cancel": "id hash",
            "reconcile": "id hash confirm password",
        }[action]
        exact(body, fields)
        row = next((r for r in rows if r["id"] == body["id"]), None)
        if (
            not row
            or row["scope"] != self._identity()
            or row["change_hash"] != self._hash(row)
            or body["hash"] != row["change_hash"]
        ):
            refuse("mismatch", "The approved scope or proposal differs. Reload and review it.")
        if action == "cancel":
            if row["state"] not in ("approved", "proposed"):
                refuse("state", "Only pending changes can be withdrawn.")
            row.update(state="cancelled")
            self._audit(session, row, "cancel", "ok")
            self._save(db, row)
            return self._public(row)
        if body["confirm"] != row["target"]:
            refuse("confirmation", "Enter the exact target to confirm this action.")
        if action == "reconcile":
            return self._reconcile(db, session, row, body["password"])
        if not row["created"] <= self.clock() <= row["expires"]:
            refuse("expired", "This proposal expired. Start with a fresh baseline.")
        if action == "approve":
            if row["state"] != "proposed":
                refuse("state", "Only a pending proposal can be approved.")
            if self.mode == "production" and session["user"].casefold() == row["operator"].casefold():
                refuse("review", "Production requires a different approver.")
            row.update(state="approved", approver=session["user"], approval=self.clock())
            self._audit(session, row, "approve", "ok")
            self._save(db, row)
            return self._public(row)
        if row["state"] != "approved" or session["user"] != row["approver"]:
            refuse("approval", "The named approver must explicitly apply this exact change.")
        sw = self._connect(session, body["password"])
        request = dict(kind=row["kind"], key=row["key"], operation=row["operation"], value=row["after"])
        compiled = plan(sw.show, request)
        if any(row[k] != v for k, v in compiled.items()) or sw.guards(keys) != row["guards"]:
            refuse(
                "drift", "Device state changed after the proposal. Withdraw it and prepare a new baseline."
            )
        if self.mode == "production":
            receipt = self.rt.cr_hook.check(row, session, row["change_hash"])
            row["cr_id"] = receipt["cr_id"]
        if self.clock() > row["expires"]:
            refuse("expired", "This proposal expired during verification.")
        self._audit(session, row, "apply", "prepared")
        row.update(state="applying")
        self._save(db, row)
        try:
            ack = sw.configure(compiled["cli"])
            self._verify(row, sw, ack)
        except Exception:
            row.update(
                state="unknown", reason="No trustworthy final read. Inspect this change before any retry."
            )
        try:
            self._audit(session, row, "apply", row["state"])
        except Exception:
            row.update(state="unknown", reason="Audit failure after send. Reconcile the original change.")
        self._save(db, row)
        return self._public(row)

    @staticmethod
    def _public(row):
        return {k: v for k, v in row.items() if k not in ("scope", "guards")}

    def _verify(self, row, sw, ack):
        state = observe(sw.show, row["kind"], row["key"])
        guards = sw.guards(row["guards"])
        if state.current == row["after"] and guards == row["guards"] and ack:
            row.update(state="verified", verified_at=self.clock(), verified_digest=state.fingerprint)
        elif state.fingerprint == row["baseline"] and guards == row["guards"]:
            row.update(
                state="unchanged",
                reason="Post-check found the original state. Nothing was confirmed applied.",
            )
        elif (
            state.current == row["after"]
            and guards != row["guards"]
            and ack
            and not (row["before"] is None and state.blocked)
        ):
            # A confirmed, owned edit regressed a routing guard. Undo only that
            # scoped edit; never replay an ambiguous send or restore the whole box.
            if observe(sw.show, row["kind"], row["key"]) != state:
                refuse("drift", "The edited resource changed again.")
            restored = sw.configure(row["rollback"])
            check = observe(sw.show, row["kind"], row["key"])
            if (
                restored
                and check.fingerprint == row["baseline"]
                and sw.guards(row["guards"]) == row["guards"]
            ):
                row.update(
                    state="rolled_back",
                    reason="Fabric check failed. Verified restoration of the original state.",
                )
            else:
                row.update(
                    state="verification_failed",
                    reason="Restoration is unverified. Review the baseline and rollback.",
                )
        else:
            row.update(
                state="unknown",
                reason="Device acknowledgement or state is inconsistent. Reconcile before continuing.",
            )

    def _reconcile(self, db, session, row, password):
        if row["state"] not in ("unknown", "verification_failed"):
            refuse("state", "This change does not require reconciliation.")
        sw = self._connect(session, password)
        observed = observe(sw.show, row["kind"], row["key"])
        if sw.guards(row["guards"]) != row["guards"]:
            refuse("drift", "Routing checks differ from the original baseline. No write was sent.")
        if observed.fingerprint == row["baseline"]:
            result = "observed_original"
        elif observed.current == row["after"]:
            result = "observed_requested"
        else:
            refuse(
                "drift",
                "The current state matches neither baseline nor requested state. Review the rollback.",
            )
        row.update(
            state=result,
            reason="Original outcome unknown. A separate read confirmed the current state only.",
            verified_digest=observed.fingerprint,
            verified_at=self.clock(),
        )
        self._audit(session, row, "reconcile", row["state"])
        self._save(db, row)
        return self._public(row)
