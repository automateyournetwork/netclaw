"""Dual-side audit records for N2N invocations and chat (FR-015, FR-022).

Writes remote_invocation_record rows to federation.db and stores result payloads
under ~/.openclaw/n2n/results/. Emits a GAIT reference per Constitution IV when
a GAIT hook is available; otherwise records the intent in the row for later
reconciliation.
"""

import json
import logging
import os
import tempfile
import time
from pathlib import Path
from typing import Optional

logger = logging.getLogger("n2n.audit")

# Feature 100 (FR-003): outcomes an operator may need to act on, emitted at WARNING so
# refusals can be isolated by severity alone (`journalctl -p warning | grep AUDIT[`).
#
# Keyed off `outcome`, deliberately NOT off `decision`. The refusal *reasons*
# (not_allowlisted, approval_required, not_found, out_of_scope, guardrail_blocked)
# already all resolve to outcome="denied", so one rule covers every branch — whereas a
# denial-decision list would silently drift as handlers are added, which is exactly how
# this class of defect appears in the first place.
_ACTIONABLE_OUTCOMES = frozenset({"denied", "timeout", "error"})


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


class Auditor:
    def __init__(self, manager):
        self.manager = manager
        self.results_dir = manager.base_dir / "results"
        # GAIT trail lives beside the SQLite DB (per-manager), so it is isolated
        # in tests and equals ~/.openclaw/n2n/gait for a live Border (feature 057).
        self.gait_dir = manager.base_dir / "gait"

    def protected(self, event, record):
        """Mandatory structured GAIT boundary for the explicitly selected profile."""
        from .gait import emit_protected
        return emit_protected(event, record=record, gait_dir=self.gait_dir)

    def store_result(self, request_id: str, payload) -> str:
        """Persist a result payload, return its file reference."""
        # Request ids belong to peers and are not globally unique. Never use
        # one as a shared result filename or overwrite an earlier reference.
        data = json.dumps(payload, default=str, indent=2)
        fd, name = tempfile.mkstemp(prefix="result-", suffix=".json", dir=self.results_dir)
        try:
            with os.fdopen(fd, "w") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
        except Exception:
            Path(name).unlink(missing_ok=True)
            raise
        return name

    def record(self, *, direction: str, peer_identity: str, target_type: Optional[str],
               target_name: Optional[str], request_id: Optional[str] = None, decision: str,
               outcome: str, result_ref: Optional[str] = None,
               requested_at: Optional[str] = None, channel_kind: str = "en2n",
               linked_record_id: Optional[int] = None,
               event: Optional[str] = None, actor: Optional[str] = None) -> int:
        """Insert an audit row (FR-015; feature 056 adds channel_kind + linking).

        `channel_kind` discriminates eN2N vs iN2N so the Border's one audit query
        covers both tiers (FR-024). `linked_record_id` joins an external request
        to the internal delegation it triggered (FR-025).

        Feature 057 (C2): `event` (delegation|enrollment|removal|quarantine) and
        `actor` thread through to the GAIT git immutable trail. When omitted, the
        event type is inferred from the decision so existing 056 callers keep
        working without a git commit being mislabeled."""
        conn = self.manager._conn
        row_id = None
        # Insert first (SQLite is authoritative) so we can cross-reference the row id.
        cur = conn.execute(
            "INSERT INTO remote_invocation_record (direction, peer_identity, target_type, "
            "target_name, request_id, decision, outcome, requested_at, completed_at, "
            "result_ref, gait_ref, channel_kind, linked_record_id) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (direction, peer_identity, target_type, target_name, request_id, decision,
             outcome, requested_at or _now(), _now(), result_ref,
             None, channel_kind, linked_record_id))
        row_id = cur.lastrowid
        conn.commit()
        # Best-effort immutable GAIT commit (Constitution IV); never blocks the row.
        gait_ref = self._gait_ref(
            peer_identity=peer_identity, decision=decision, event=event, actor=actor,
            target=target_name, channel_kind=channel_kind, row_id=row_id)
        if gait_ref:
            conn.execute("UPDATE remote_invocation_record SET gait_ref=? WHERE id=?",
                         (gait_ref, row_id))
            conn.commit()
        # Feature 100 (FR-003/005/032): the SINGLE operator-facing line for this call,
        # enriched in place. Do not add a second logging call anywhere on this path —
        # FR-032 caps volume at one line per audit write, and every inbound handler
        # routes every decision branch through here, so a duplicate would double the
        # log for all 8+ handlers at once.
        #
        # `req=` joins this line to its remote_invocation_record row without guesswork
        # (FR-005) — the request_id was always persisted, just never logged, which is
        # why detecting a call meant polling the database. Truncated to 10 chars to
        # match the existing gait= convention, and omitted entirely when absent.
        level = logging.WARNING if outcome in _ACTIONABLE_OUTCOMES else logging.INFO
        logger.log(level, "AUDIT[%s] %s %s %s/%s → %s/%s%s%s",
                   channel_kind, direction, peer_identity,
                   target_type, target_name, decision, outcome,
                   f" req={str(request_id)[:10]}" if request_id else "",
                   f" gait={gait_ref[:10]}" if gait_ref else "")
        return row_id

    # feature 060: credential-lifecycle events. Written to the dedicated
    # rotation_event table AND mirrored to GAIT so the immutable trail carries
    # every rotation/refusal (FR-016; Constitution IV).
    ROTATION_EVENT_KINDS = (
        "renewed", "rotated", "overlap-opened", "overlap-closed",
        "renewal-failed", "emergency-rekey", "verify-refused",
    )

    def record_cert_event(self, *, kind: str, subject_identity: str,
                          credential_id: Optional[int] = None,
                          detail: Optional[str] = None) -> int:
        """Record a credential-lifecycle event (feature 060). Returns the row id."""
        if kind not in self.ROTATION_EVENT_KINDS:
            raise ValueError(f"unknown rotation event kind: {kind}")
        conn = self.manager._conn
        cur = conn.execute(
            "INSERT INTO rotation_event (subject_identity, credential_id, kind, detail, at) "
            "VALUES (?,?,?,?,?)",
            (subject_identity, credential_id, kind, detail, _now()))
        row_id = cur.lastrowid
        conn.commit()
        self._gait_ref(peer_identity=subject_identity, decision=kind, event=f"cert-{kind}",
                       target=subject_identity, row_id=row_id)
        logger.info("cert-event %s subject=%s%s", kind, subject_identity,
                    f" ({detail})" if detail else "")
        return row_id

    def recent_cert_events(self, limit: int = 50) -> list:
        rows = self.manager._conn.execute(
            "SELECT * FROM rotation_event ORDER BY event_id DESC LIMIT ?", (limit,))
        return [dict(r) for r in rows]

    def recent(self, peer_identity: Optional[str] = None, limit: int = 50) -> list:
        conn = self.manager._conn
        if peer_identity:
            rows = conn.execute(
                "SELECT * FROM remote_invocation_record WHERE peer_identity=? "
                "ORDER BY id DESC LIMIT ?", (peer_identity, limit))
        else:
            rows = conn.execute(
                "SELECT * FROM remote_invocation_record ORDER BY id DESC LIMIT ?", (limit,))
        return [dict(r) for r in rows]

    # Map an audit decision to a GAIT event type when the caller didn't specify.
    _DECISION_EVENT = {
        "enrolled": "enrollment", "enroll": "enrollment",
        "removed": "removal", "remove": "removal",
        "quarantined": "quarantine", "quarantine": "quarantine",
    }

    def _gait_ref(self, *, peer_identity: str, decision: str, event: Optional[str] = None,
                  actor: Optional[str] = None, target: Optional[str] = None,
                  channel_kind: str = "en2n", row_id: Optional[int] = None) -> Optional[str]:
        """Emit an immutable GAIT git commit for this federation event and return
        its SHA (stored in the gait_ref column). Best-effort — the SQLite row is
        authoritative and a GAIT failure only drives posture degraded in
        production (feature 057, Constitution IV / FR-010..012)."""
        try:
            from . import gait
            ev = event or self._DECISION_EVENT.get(decision, "delegation")
            return gait.emit(ev, actor=actor or "border", subject=peer_identity,
                             target=target, channel_kind=channel_kind, sqlite_row_id=row_id,
                             gait_dir=self.gait_dir)
        except Exception:
            return None


def named_checkpoint(directory, audience, key_pem):
    """Seal the verified GAIT head with a separately controlled P-256 witness key."""
    import base64
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from .gait import named_head
    from .protected_contract import encode, require
    head = named_head(directory, audience)
    key = serialization.load_pem_private_key(key_pem, password=None)
    require(isinstance(key, ec.EllipticCurvePrivateKey) and isinstance(key.curve, ec.SECP256R1))
    signature = key.sign(b'netclaw.named-audit.witness.v1\0'+encode(head), ec.ECDSA(hashes.SHA256()))
    return {'head':head, 'signature':base64.b64encode(signature).decode('ascii')}


def verify_named_checkpoint(directory, audience, checkpoint, certificate):
    import base64
    from cryptography import x509
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from .gait import named_head
    from .protected_contract import ProtectedError, encode, exact, require
    exact(checkpoint, 'head signature')
    head = checkpoint['head']
    exact(head, 'schema audience sequence hash')
    require(head['schema'] == 1 and head['audience'] == audience and type(head['sequence']) is int and head['sequence'] > 0)
    key = x509.load_pem_x509_certificate(certificate).public_key()
    require(isinstance(key, ec.EllipticCurvePublicKey) and isinstance(key.curve, ec.SECP256R1))
    try:
        key.verify(base64.b64decode(checkpoint['signature'], validate=True),
                   b'netclaw.named-audit.witness.v1\0'+encode(head), ec.ECDSA(hashes.SHA256()))
    except (ValueError, TypeError, InvalidSignature):
        raise ProtectedError('untrusted_audit_checkpoint',403) from None
    return named_head(directory, audience, anchor=head)
