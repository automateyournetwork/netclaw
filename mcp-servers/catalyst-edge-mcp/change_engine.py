"""Propose -> approve -> lock -> snapshot -> apply (confirmed commit) -> verify -> confirm or roll back (FR-014..FR-017, FR-022, FR-025)."""
from __future__ import annotations
import json, re, secrets, threading, time
from pathlib import Path
from device import DeviceError
from policy import PolicyError, is_forbidden, is_protected, require_write, APPROVER
from cr_hook import change_hash

CONFIRM_TIMEOUT_S = 120


class ChangeEngine:
    def __init__(self, transport_factory, audit, store_dir, mode="lab", cr_hook=None, verifier=None,
                 evidence=None, state_check=None, snapshot_dir="usbflash1:", clock=time.time):
        self.tf, self.audit, self.mode, self.cr_hook = transport_factory, audit, mode, cr_hook
        self.verifier, self.evidence, self.state_check = verifier, evidence, state_check
        self.snapshot_dir, self.clock = snapshot_dir, clock
        self.dir = Path(store_dir); self.dir.mkdir(parents=True, exist_ok=True)
        self._p: dict[str, dict] = {}
        self._mutex = threading.Lock()   # FR-022: one change in flight

    # -- proposal ---------------------------------------------------------
    def propose(self, session, operation, target, diff, netconf=None, cli=None,
                expect_present=(), expect_absent=()):
        if operation not in ("create", "update", "delete"):
            raise PolicyError("bad_operation", "Operation must be create, update or delete.")
        require_write(session["role"], self.mode, self.cr_hook)
        body = "\n".join(cli or []) + (netconf or "")
        if is_forbidden(body):
            self.audit.record("propose", "refused", actor=session["user"], target=target, session=session["id"], reason="forbidden")
            raise PolicyError("forbidden", "This command is not permitted.")
        pid = "chg-" + secrets.token_hex(5)
        p = {"id": pid, "operator": session["user"], "operation": operation, "target": target, "diff": diff,
             "netconf": netconf, "cli": list(cli or []), "expect_present": list(expect_present),
             "expect_absent": list(expect_absent), "protected": is_protected(body + " " + target),
             "state": "proposed", "approver": None, "snapshot": None, "evidence": None, "created": self.clock()}
        p["change_hash"] = change_hash(p)
        self._p[pid] = p
        self.audit.record("propose", "ok", actor=session["user"], target=target, session=session["id"],
                          proposal_id=pid, protected=p["protected"], operation=operation)
        return self._view(p)

    def approve(self, pid, session, elevated=False):
        p = self._get(pid)
        require_write(session["role"], self.mode, self.cr_hook)
        if p["state"] != "proposed":
            raise PolicyError("bad_state", f"Proposal is {p['state']}.")
        if p["protected"] and not elevated:
            self.audit.record("approve", "refused", actor=session["user"], target=p["target"], session=session["id"],
                              proposal_id=pid, reason="protected_needs_elevated")
            raise PolicyError("elevated_required", "This change touches a protected setting and needs elevated approval.")
        p["state"], p["approver"] = "approved", session["user"]
        self.audit.record("approve", "ok", actor=p["operator"], approver=session["user"], target=p["target"],
                          session=session["id"], proposal_id=pid, elevated=elevated)
        return self._view(p)

    # -- apply ------------------------------------------------------------
    def apply(self, pid, session):
        p = self._get(pid)
        require_write(session["role"], self.mode, self.cr_hook)
        if p["state"] != "approved":
            raise PolicyError("not_approved", "The change must be approved first.")
        if not self._mutex.acquire(blocking=False):
            raise PolicyError("busy", "Another change is in flight; retry shortly.")
        t = self.tf()
        locked = False
        try:
            self._cr_gate(p, session)
            if self.state_check:
                problem = self.state_check(t)
                if problem:
                    self.audit.record("apply", "refused", actor=session["user"], approver=p["approver"], target=p["target"],
                                      session=session["id"], proposal_id=pid, reason=problem)
                    raise PolicyError("unexpected_state", problem)
            t.lock(); locked = True
            p["state"] = "locked"
            snap = f"{self.snapshot_dir}netclaw-edge-{pid}.cfg"
            t.snapshot(snap); p["snapshot"] = snap; p["state"] = "snapshotted"
            self.audit.record("snapshot", "ok", actor=session["user"], target=snap, session=session["id"], proposal_id=pid)
            before = self.evidence("before", p) if self.evidence else None
            via_netconf = bool(p["netconf"])
            if via_netconf:
                t.edit_candidate(p["netconf"]); t.commit_confirmed(CONFIRM_TIMEOUT_S)
            else:
                t.apply_cli(p["cli"])
            p["state"] = "applied"
            ok, why = self._verify(t, p, before)
            if ok:
                if via_netconf:
                    t.confirm()
                p["state"] = "verified"
                self.audit.record("apply", "ok", actor=session["user"], approver=p["approver"], target=p["target"],
                                  session=session["id"], proposal_id=pid, evidence=p["evidence"])
            else:
                self._rollback(t, p, session, via_netconf, why)
            return self._view(p)
        except DeviceError as exc:
            # Management loss or device failure after we started: an unconfirmed commit reverts itself; also restore.
            if p["state"] in ("applied", "snapshotted", "locked"):
                self._safe_restore(p, session, str(exc))
            else:
                p["state"] = "failed"
                self.audit.record("apply", "failed", actor=session["user"], target=p["target"], session=session["id"],
                                  proposal_id=pid, reason=exc.code)
            raise
        finally:
            if locked:
                try:
                    t.unlock()
                except Exception:
                    pass
            self._mutex.release()

    def _cr_gate(self, p, session):
        """FR-026: in production, the CR system must approve this exact change hash right now. Fails closed."""
        if self.mode != "production":
            return
        try:
            h = change_hash(p)
            if h != p.get("change_hash"):
                raise PolicyError("cr_mismatch", "The change was altered after it was proposed; refusing to apply.")
            check = getattr(self.cr_hook, "check", None)
            if check is None:
                raise PolicyError("cr_unconfigured", "No change-request hook is configured; refusing to apply.")
            res = check(p, session, h)
        except PolicyError as exc:
            self.audit.record("apply", "refused", actor=session["user"], approver=p["approver"], target=p["target"],
                              session=session["id"], proposal_id=p["id"], reason=exc.code, change_hash_prefix=p["change_hash"][:24])
            raise
        p["cr"] = res
        self.audit.record("cr.approved", "ok", actor=session["user"], approver=p["approver"], target=p["target"],
                          session=session["id"], proposal_id=p["id"], **res)

    def _verify(self, t, p, before):
        try:
            if self.verifier:
                ok, ev = self.verifier(t, p, before)
                p["evidence"] = ev
                return ok, None if ok else "verifier rejected the result"
            cfg = t.run("show running-config")
            miss = [x for x in p["expect_present"] if x not in cfg]
            extra = [x for x in p["expect_absent"] if x in cfg]
            p["evidence"] = {"missing": miss, "unexpected": extra}
            return (not miss and not extra), (None if not (miss or extra) else "expected state not reached")
        except DeviceError as exc:
            return False, f"lost the device during verification ({exc.code})"

    def _rollback(self, t, p, session, via_netconf, why):
        try:
            if via_netconf:
                t.cancel_commit()
            else:
                t.restore(p["snapshot"])
            p["state"] = "rolled_back"
        except Exception:
            self._safe_restore(p, session, why)
            return
        self.audit.record("rollback", "rolled_back", actor=session["user"], target=p["target"],
                          session=session["id"], proposal_id=p["id"], reason=why)

    def _safe_restore(self, p, session, why):
        try:
            self.tf().restore(p["snapshot"])
            p["state"] = "rolled_back"
            outcome = "rolled_back"
        except Exception:
            p["state"] = "failed"
            outcome = "failed"
        self.audit.record("rollback", outcome, actor=session["user"], target=p["target"], session=session["id"],
                          proposal_id=p["id"], reason=why)

    def rollback(self, pid, session):
        p = self._get(pid)
        require_write(session["role"], self.mode, self.cr_hook)
        if not p.get("snapshot"):
            raise PolicyError("no_snapshot", "This proposal has no snapshot to restore.")
        self._safe_restore(p, session, "operator requested")
        return self._view(p)

    # -- helpers ----------------------------------------------------------
    def _get(self, pid):
        if pid not in self._p:
            raise PolicyError("unknown_proposal", "No such proposal.")
        return self._p[pid]

    @staticmethod
    def _view(p):
        return {k: p[k] for k in ("id", "operation", "target", "diff", "protected", "state", "approver", "snapshot", "evidence", "change_hash")}
