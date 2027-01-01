"""FederationService — wires manager + channel + inventory into the daemon.

Owns the set of live NCFED channels, registers the lifecycle (n2n/hello,
n2n/consent_state) and capability (n2n/inventory, n2n/inventory_get)
wire methods, and drives outbound channel establishment when both consents are
present (lower-AS initiates). Severing is local-only — no wire method (§13).
"""

import asyncio
import json
import logging
import os
import re
import secrets
import time
from typing import Dict, Optional

from ..constants import NCFED_MAGIC, IN2N_NONCE_SIZE
from .manager import FederationManager, PeerState, peer_identity
from .channel import (
    FederationChannel, read_handshake, build_handshake, RpcError, ERR_NOT_FEDERATED,
)
from .inventory import InventoryBuilder
from .audit import Auditor

logger = logging.getLogger("n2n.service")


def _tasks_now():
    from .tasks import _now
    return _now()


_ISO_UTC = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z\Z")


def _member_completed_at(resp) -> str:
    """H23: a member's own end time for a task when it sends a well-formed,
    non-future one; else the Border's clock (older member code omits it)."""
    now = _tasks_now()
    value = (resp or {}).get("completed_at")
    if isinstance(value, str) and _ISO_UTC.match(value) and value <= now:
        return value
    return now


def _env_int(name: str, default: int) -> int:
    """Read an int from the environment, falling back on anything unparseable.

    Feature 100: these settings are read in FederationService.__init__, which runs
    during daemon startup. A typo in mesh.systemd.env must not stop the mesh from
    booting, so a bad value is reported once and the default is used — never raised.
    """
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw.strip())
    except (TypeError, ValueError):
        logger.warning("Ignoring malformed %s=%r — using default %d", name, raw, default)
        return default


def _cause_sig(exc: BaseException) -> str:
    """Normalized signature of a dial failure cause (feature 100, FR-015).

    Live cause strings carry variably-ordered multi-address lists, e.g.
    "Multiple exceptions: [Errno 111] Connect call failed ('52.9.84.44', 24781),
    [Errno 111] Connect call failed ('13.52.204.76', 24781), ..." — six addresses
    whose ordering changes between attempts. Comparing those verbatim would report a
    changed cause on nearly every attempt and defeat collapsing entirely (baseline.md).

    So the signature is exception class plus errno only: no addresses, no ports, no
    message text. Deliberately coarse — OSError:111 covers every "connection refused"
    regardless of which address in a multi-homed list refused first.
    """
    errno = getattr(exc, "errno", None)
    # Multiple exceptions (asyncio's happy-eyeballs) carry no errno of their own;
    # reach into the first sub-exception so the signature is still discriminating.
    if errno is None:
        sub = getattr(exc, "exceptions", None)
        if sub:
            errno = getattr(sub[0], "errno", None)
    return f"{type(exc).__name__}:{errno if errno is not None else ''}"


class FederationService:
    def __init__(self, *, local_as: int, router_id: str, display_name: str = "",
                 refresh_s: int = 21600, manager: Optional[FederationManager] = None):
        self.local_as = local_as
        self.router_id = router_id
        self.local_identity = peer_identity(local_as, router_id)
        self.display_name = display_name or os.uname().nodename
        self.refresh_s = refresh_s
        self.manager = manager or FederationManager()
        from .runtime import selected
        self.runtime = selected()
        self.execution_broker = None
        self.protected_operations = None
        self.ha_runtime = None
        self.cluster_channels = {}  # separately enrolled Border peers only
        self.border_channels = {}   # HA members: node_id -> outbound iN2N attachment
        self.protected_enabled = os.environ.get('N2N_PROTECTED_OPERATIONS', '') == '1'
        self._protected_from_construction = self.protected_enabled
        protected_markers = ('protected-profile.json', 'enrollment-packet.json',
                             'protected-enrollment-attempt.json', 'ha-required.json')
        if any((self.runtime.state / name).exists() or (self.runtime.state / name).is_symlink()
               for name in protected_markers) and not self.protected_enabled:
            # An owned protected installation cannot fall back to legacy execution
            # because a service environment lost its opt-in flag on restart.
            raise ValueError('protected profile requires N2N_PROTECTED_OPERATIONS=1')
        self.hermes_runtime = None
        self.inventory = InventoryBuilder(self.manager)
        self.audit = Auditor(self.manager)
        self.channels: Dict[str, FederationChannel] = {}
        os.environ["N2N_LOCAL_IDENTITY"] = self.local_identity

        # ── feature 060: secured channels. Default OFF so this code changes
        # nothing until an operator opts in; 'on' upgrades every eN2N channel to
        # TLS + channel-bound auth; 'enforce' additionally refuses cleartext.
        _mode = os.environ.get("N2N_CERT_MODE", "off").strip().lower()
        self.cert_mode = _mode in ("on", "enforce", "true", "1", "yes")
        self.cert_enforce = _mode == "enforce"
        self._host_cred: Optional[tuple] = None   # (cert_pem, key_pem), lazily created
        # Feature 063 (P4): PQ posture. 'opportunistic' offers the hybrid where the
        # stack supports it and accepts classical fallback; 'require' hard-refuses a
        # classical channel — but on a stack that CANNOT do PQ at all, 'require'
        # fails fast at startup rather than silently refusing every peer (FR-011).
        from . import tls as _tls
        self.pq_mode = os.environ.get("N2N_PQ_MODE", "opportunistic").strip().lower()
        self.pq_available = _tls.pq_available()
        if self.pq_mode == "require" and not self.pq_available:
            raise RuntimeError(
                "N2N_PQ_MODE=require but post-quantum key exchange is unavailable on "
                "this crypto stack (needs OpenSSL >= 3.5 / Python >= 3.15 for "
                "X25519MLKEM768 + negotiated-group readout). Use 'opportunistic' or "
                "upgrade the stack.")

        # US2/US3 engines
        from .authorization import Authorizer
        from .invocation import Invoker
        from .chat import ChatManager
        from .tasks import TaskManager
        self.authz = Authorizer(self.manager)
        self.authz.audit = self.audit                    # spec 189: limit events
        self.authz.teardown_hook = self._limit_teardown  # spec 189: max-prefix-style teardown
        self.invoker = Invoker(self)
        self.chat = ChatManager(self)
        self.tasks = TaskManager(self.manager, self.audit,
                                 retention_s=int(os.environ.get("N2N_TASK_RETENTION_S", "3600")))
        from .replication import ReplicationManager
        self.replication = ReplicationManager(self)
        # Optional callback the daemon sets to push approval prompts to the
        # operator's channels (Slack/Webex/CLI) via the gateway (FR-013).
        self.approval_notifier = None

        # US2 auto-reconnect: per-peer ChannelHealth (in-memory) + supervisor.
        self.peer_caps: Dict[str, dict] = {}   # ident -> capability descriptor (US4)
        self.health: Dict[str, dict] = {}   # ident -> {state, attempts, next_retry_at, last_seen}
        self.transport_observations = {}  # registry ID -> bounded local observation
        self._supervisor_task = None
        self._member_reconcile_task = None
        self._readvertise_task = None
        try:   # how often the inventory (health card, posture) is re-pushed to each federated peer; 0 turns it off
            self._readvertise_s = max(0, int(os.environ.get('NETCLAW_ADVERTISE_REFRESH_S', '90')))
        except ValueError:
            self._readvertise_s = 90
        self._reconcile_once = set()
        self._member_reconcile_s = _env_int("N2N_MEMBER_TASK_RECONCILE_S", 60)
        self._backoff_min = _env_int("N2N_RECONNECT_BACKOFF_MIN_S", 5)
        self._backoff_max = _env_int("N2N_RECONNECT_BACKOFF_MAX_S", 60)
        self._unreachable_after = _env_int("N2N_RECONNECT_UNREACHABLE_AFTER", 5)

        # Feature 100 (US2): dead-peer dampening. Defaults preserve today's
        # behavior for any peer that is not *durably* dead — a transient blip
        # keeps the 5s→60s ramp it has always had (FR-012).
        # DAMPEN=0 is a complete bypass restoring per-attempt WARNING logging
        # so an operator can go verbose while diagnosing (FR-028/SC-010).
        self._dampen = _env_int("N2N_RECONNECT_DAMPEN", 1) != 0
        self._dead_ceiling = _env_int("N2N_RECONNECT_DEAD_CEILING_S", 900)
        self._dead_after = _env_int("N2N_RECONNECT_DEAD_AFTER", 20)
        self._endpoint_stale_s = _env_int("N2N_RECONNECT_ENDPOINT_STALE_S", 86400)
        self._summary_interval = _env_int("N2N_RECONNECT_SUMMARY_INTERVAL_S", 300)
        self._stable_after = _env_int("N2N_RECONNECT_STABLE_AFTER_S", 120)

        # Handler map passed to every channel this service creates (per-service,
        # not global — see FederationChannel).
        self.handlers = {
            "n2n/hello": self._on_hello,
            "n2n/consent_state": self._on_consent_state,
            "n2n/endpoint_update": self._on_endpoint_update,
            "n2n/inventory": self._on_inventory,
            "n2n/inventory_get": self._on_inventory_get,
            "n2n/tools/call": self.invoker.handle_tools_call,
            "n2n/tasks/submit": self.invoker.handle_task_submit,
            "n2n/tasks/status": self.invoker.handle_task_status,
            "n2n/tasks/result": self.invoker.handle_task_result,
            "n2n/tasks/cancel": self.invoker.handle_task_cancel,
            "n2n/knowledge/query": self.invoker.handle_knowledge_query,
            "n2n/knowledge/replicate_manifest": self.invoker.handle_replicate_manifest,
            "n2n/knowledge/replicate_batch": self.invoker.handle_replicate_batch,
            "n2n/chat/open": self.chat.handle_chat_open,
            "n2n/chat/message": self.chat.handle_chat_message,
            "n2n/heartbeat": self._on_heartbeat,
        }

        # ── iN2N (feature 056): internal federation within one risk ──────
        from .risk import RiskManager
        from .router import RiskRouter
        self.risk = RiskManager(self.manager)
        from .mobile_enrollment import MobileEnrollment
        self.mobile_enrollment = MobileEnrollment(self)
        self.router = RiskRouter(self.risk)
        self.member_channels: Dict[str, object] = {}   # border side: member_id -> InternalChannel
        # feature 066: border side, node_type='edge' members (phones) — a
        # separate registry from member_channels because edge nodes never
        # carry agent-member capabilities (no BGP/eN2N/inventory dispatch,
        # FR-012) and are addressed by push_to_edge(), not delegate_to_member().
        self.edge_channels: Dict[str, object] = {}
        # Third delivery tier behind live-WS and platform push: a phone with no
        # usable push transport (e.g. iOS without APNs credentials) would
        # otherwise have every push silently dropped while it is backgrounded.
        from .edge_queue import EdgeQueue
        self.edge_queue = EdgeQueue(self.manager)
        self.border_channel = None                      # member side: our channel to the Border
        self.member_last_activity = time.time()         # member side: for cold/on-demand idle-exit
        self._spawning = set()                          # border side: members mid cold-start
        # member side: the capabilities this claw will actually run (its scope).
        # Populated from N2N_MEMBER_SCOPE (JSON list of capability names) or set
        # programmatically; enforced on inbound submits (FR-023).
        self.member_scope = set()
        try:
            import json as _json
            self.member_scope = set(_json.loads(os.environ.get("N2N_MEMBER_SCOPE", "[]")))
        except Exception:
            self.member_scope = set()
        # Border-side iN2N handlers (the member authenticates, then we route to it).
        self._in2n_border_handlers = {
            "in2n/attest": self._in2n_on_attest,
            "in2n/enroll": self._in2n_on_enroll,
            "in2n/hello": self._in2n_on_hello,
            "n2n/inventory": self._in2n_on_member_inventory,
        }
        # Member-side iN2N handlers (the Border delegates work to us).
        self._in2n_member_handlers = {
            "in2n/self-status": self._in2n_self_status,
            "n2n/tasks/submit": self._in2n_member_submit,
            "n2n/tasks/status": self.invoker.handle_task_status,
            "n2n/tasks/result": self.invoker.handle_task_result,
            "n2n/tasks/cancel": self.invoker.handle_task_cancel,
            # spec 121: deterministic tool execution on a member (as opposed to
            # agentic n2n/tasks/submit) had no dispatch entry at all — an inbound
            # n2n/tools/call on an internal channel hit ERR_METHOD_NOT_FOUND
            # unconditionally, regardless of grants. Reuses the same grant-gated
            # Invoker.handle_tools_call already used for eN2N tool calls; see the
            # matching attestation fix in dial_border() below (negotiate.allows()
            # requires attestation=="possession", which an InternalChannel never
            # set despite iN2N's pinned-key signed-nonce handshake actually being
            # a possession proof).
            "n2n/tools/call": self.invoker.handle_tools_call,
        }
        if self.protected_enabled:
            # Refuse every legacy inference/tool route before the first channel starts.
            for method in ('n2n/tools/call', 'n2n/tasks/submit', 'n2n/knowledge/query',
                           'n2n/knowledge/replicate_manifest', 'n2n/knowledge/replicate_batch',
                           'n2n/chat/open', 'n2n/chat/message'):
                if method in self.handlers: self.handlers[method] = self._protected_legacy_refusal
                if method in self._in2n_member_handlers: self._in2n_member_handlers[method] = self._protected_legacy_refusal
            for method, action in {'execution/catalog':'member_catalog', 'execution/submit':'submit',
                                   'execution/status':'member_status', 'execution/result':'member_result',
                                   'execution/ack':'acknowledge', 'execution/named-catalog':'named_catalog',
                                   'execution/named-submit':'named_submit', 'execution/named-result':'named_result', 'execution/named-ack':'named_ack',
                                   'execution/named-device-read':'named_device_read', 'execution/named-device-result':'named_device_result',
                                   'execution/named-change':'named_change_apply',
                                   'execution/named-inventory-resolve':'named_inventory_resolve',
                                   'execution/named-knowledge-fact':'named_knowledge_fact',
                                   'execution/named-evidence':'named_evidence',
                                   'execution/named-change-result':'named_change_result'}.items():
                self._in2n_member_handlers[method] = self._protected_handler(action)
            self._in2n_border_handlers['execution/named-evidence-claim'] = self._protected_handler('named_evidence_claim')
            self._in2n_border_handlers['execution/named-device-claim'] = self._protected_handler('named_device_claim')
            self._in2n_border_handlers['execution/named-change-permit'] = self._protected_handler('named_change_permit')
            self._in2n_border_handlers['execution/named-claim'] = self._protected_handler('named_claim')
            self._in2n_border_handlers['execution/effect-authorize'] = self._protected_handler('effect_authorize')
            # Spec 250: contract v3 analyses. The member asks the Border before every step and model call.
            self._in2n_member_handlers['execution/analysis-catalog'] = self._protected_handler('member_analysis_catalog')
            self._in2n_border_handlers['execution/analysis-step'] = self._protected_handler('analysis_step')
            self._in2n_border_handlers['execution/analysis-model'] = self._protected_handler('analysis_model')
            self._in2n_border_handlers['execution/analysis-memory'] = self._protected_handler('analysis_memory')
            self._in2n_border_handlers['execution/analysis-delegate'] = self._protected_handler('analysis_delegate')
        # feature 066: Border-side handlers for edge (phone) connections. Only
        # the handshake + built-in health methods (FR-012) — never BGP/eN2N/
        # inventory. n2n/edge/message has no server-side handler because it is
        # Border-initiated only (push_to_edge calls it; nothing calls it on us).
        self._edge_border_handlers = {
            "in2n/enroll": self._edge_on_enroll,
            "in2n/hello": self._edge_on_hello,
            "n2n/edge/register_push": self._edge_on_register_push,
            # feature 067: phone-to-Border command channel. n2n/tasks/* are
            # the SAME handler functions the existing iN2N member-facing
            # surface already uses (they're generic over channel.peer_identity,
            # which EdgeChannel already has post-auth) -- reused as-is, not
            # reimplemented (research D4).
            "n2n/edge/ask": self._edge_on_ask,
            "n2n/tasks/status": self.invoker.handle_task_status,
            "n2n/tasks/result": self.invoker.handle_task_result,
            "n2n/tasks/cancel": self.invoker.handle_task_cancel,
            # feature 068: biometric-gated approvals + capability advertisement.
            "n2n/edge/register_capabilities": self._edge_on_register_capabilities,
            "n2n/edge/approval_resolve": self._edge_on_approval_resolve,
            # spec 111, US2: PendingApprovalsIntent's live count.
            "n2n/edge/approvals_list": self._edge_on_approvals_list,
        }
        if self.protected_enabled:
            # No legacy tasks, approval, capture, push or background capability
            # becomes reachable just because an enrolled device has a socket.
            self._edge_border_handlers = {name: handler if name in ('in2n/enroll', 'in2n/hello')
                                         else self._protected_legacy_refusal
                                         for name, handler in self._edge_border_handlers.items()}
            from .mobile_enrollment import MOBILE_METHODS
            for method in MOBILE_METHODS:
                self._edge_border_handlers[method] = self._edge_protected_handler(method.rsplit('/', 1)[1])
            # Spec 209 FR-003: a phone binds itself to a named account with a person's ticket.
            self._edge_border_handlers['n2n/edge/operations/bind'] = self._edge_bind_handler
            self._edge_border_handlers['n2n/edge/operations/unbind'] = self._edge_unbind_handler
            for name in ('handle_tools_call', 'handle_task_submit', 'handle_knowledge_query',
                         'handle_replicate_manifest', 'handle_replicate_batch'):
                setattr(self.invoker, name, self._protected_legacy_refusal)

    def notify_approval(self, invocation_id, peer, target_type, target_name):
        """Push an approval prompt to the operator's channels (FR-013). Best-effort."""
        logger.info("APPROVAL NEEDED: %s wants to run %s '%s' (invocation %s)",
                    peer, target_type, target_name, invocation_id)
        if self.approval_notifier:
            try:
                self.approval_notifier(invocation_id, peer, target_type, target_name)
            except Exception as e:
                logger.warning("approval notifier failed: %s", e)
        # feature 068 (US1/FR-001): the first real delivery mechanism behind
        # this hook — push to every connected edge node via the EXISTING
        # push_to_edge() (066/US2), including its existing disconnected-
        # device FCM/APNs fallback (066/US3). No "reason" field exists in
        # the current approval_request/remote_invocation_record schema (this
        # hook has only ever carried invocation_id/peer/target_type/
        # target_name, confirmed by grepping every call site) -- not
        # fabricated here.
        if not self.edge_channels:
            return
        row = self.manager._conn.execute(
            "SELECT id FROM approval_request WHERE invocation_id=? AND status='pending' "
            "ORDER BY id DESC LIMIT 1", (invocation_id,)).fetchone()
        if not row:
            return
        approval_id = row["id"]
        risk_name = (self.risk.get_risk() or {}).get("risk_name")
        payload = {
            "content_type": "approval",
            "approval_id": approval_id,
            "target_type": target_type,
            "target_name": target_name,
            "requesting_agent": peer,
            "risk_name": risk_name,
            "pushed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        }
        for member_id in list(self.edge_channels.keys()):
            asyncio.create_task(self._push_approval_best_effort(member_id, payload))

    async def _push_approval_best_effort(self, member_id, payload):
        try:
            await self.push_to_edge(member_id, payload)
        except Exception as e:
            logger.warning("approval push to edge %s failed: %s", member_id, e)

    def notify_key_change(self, ident):
        """Surface an NCFED key change for a federated peer (possible
        impersonation) to the operator via the same approval_notifier hook the
        iN2N quarantine path uses. Best-effort; the new key is never auto-trusted."""
        logger.warning("eN2N ALERT: pinned key changed for federated peer %s — rejected", ident)
        if self.approval_notifier:
            try:
                self.approval_notifier(None, ident, "key_change", ident)
            except Exception:
                pass

    async def _on_hello(self, channel, params):
        strict_peer = getattr(channel, 'strict_peer', None)
        if strict_peer and (channel.authenticated or params.get('identity') != channel.peer_identity):
            channel._auth_failed = True
            raise RpcError(ERR_NOT_FEDERATED, 'strict peer identity or repeated authentication refused')
        # eN2N possession auth (baseline — reconciled from Josh/TunnelMind's report,
        # closing CWE-290 by default; reuses risk.py possession primitives). Only
        # the ACCEPTOR issued a nonce, so only it challenges.
        #   cert present ⇒ tier-1 "possession": must prove possession + match the
        #     TOFU pin, else hard-reject + close (active forgery / key change).
        #   cert absent  ⇒ tier-0 "self-asserted": admitted (federated for presence
        #     + inventory) but execution/impersonation surfaces stay default-denied
        #     (negotiate.allows) — UNLESS cert_enforce, which requires possession.
        # Strangers are already closed in accept_channel (FR-003).
        if not channel.is_initiator and not channel.authenticated:
            cert_pem = params.get("cert_pem", "")
            signature = bytes.fromhex(params.get("signature", "") or "")
            if cert_pem:
                # On a TLS channel, bind the proof to this session via the
                # tls-server-end-point value (hash of OUR certificate, which the
                # dialer also signed over); empty on cleartext (RFC 5929).
                if strict_peer:
                    from .tls import binding_from_own_cert
                    binding = binding_from_own_cert(channel.strict_local_cert)
                else:
                    binding = self._channel_binding_own()
                if not self.risk.verify_possession(cert_pem, channel.nonce, signature, binding):
                    logger.warning("n2n.auth.failed: possession proof failed for claimed %s",
                                   channel.peer_identity)
                    channel._auth_failed = True
                    raise RpcError(ERR_NOT_FEDERATED, "possession proof failed")
                # TOFU pin: bind this identity to its cert on first contact; a later
                # key change is possible impersonation — reject + alert, NEVER
                # silently re-pin.
                from . import certs
                pin_mismatch = (certs.key_fingerprint(cert_pem) != strict_peer['application_trust']
                                if strict_peer else self.risk.check_peer_pin(channel.peer_identity, cert_pem) == 'mismatch')
                if pin_mismatch:
                    logger.warning("NCFED key changed for %s", channel.peer_identity)
                    self.notify_key_change(channel.peer_identity)
                    channel._auth_failed = True
                    raise RpcError(ERR_NOT_FEDERATED, "pinned key mismatch")
                channel.attestation = "possession"
                channel.cert_pem = cert_pem
                # Record the pin in the peer row too (HUD/posture visibility);
                # check_peer_pin above holds the authoritative file pin.
                from . import certs
                self.manager.set_peer_pin(channel.peer_identity,
                                          certs.key_fingerprint(cert_pem))
                self.manager.set_peer_trust(channel.peer_identity, "pinned",
                                            verify_state="verified")
            elif self.cert_enforce or strict_peer:
                # Mandatory certs: a keyless peer cannot federate in enforce mode.
                logger.warning("cert enforce: refusing keyless (tier-0) hello from %s",
                               channel.peer_identity)
                channel._auth_failed = True
                raise RpcError(ERR_NOT_FEDERATED,
                               "peer requires certificate-secured federation — run "
                               "scripts/patch-claw-certs.sh")
            channel.authenticated = True
            if strict_peer:
                self.observe_transport(channel.registry_id, channel.registry_revision, 'admitted')
            if not self._register_channel(channel.peer_identity, channel):
                channel._auth_failed = True
                raise RpcError(ERR_NOT_FEDERATED,
                               "identity already held by a possession-proven peer")
        channel.display_name = params.get("display_name")
        # US4: store the peer's capability descriptor (or 052 baseline if absent)
        from .negotiate import normalize, local_descriptor
        self.peer_caps[channel.peer_identity] = normalize(params.get("capabilities"))
        # Peer presence on the channel implies they consented to us.
        self.manager.remote_consent(channel.peer_as, channel.peer_router_id)
        if strict_peer:
            # The acceptor also knows the explicitly registered transport. Do not
            # leave its authenticated direct peer with the legacy ngrok default.
            from .endpoint_registry import transport_kind
            self.manager.upsert_peer(channel.peer_as, channel.peer_router_id,
                transport='ngrok' if transport_kind(strict_peer) == 'ngrok_tcp' else 'other')
        state = self.manager._recompute_state(channel.peer_identity)
        if state == PeerState.FEDERATED:
            asyncio.create_task(self._advertise_to(channel))
        return {"identity": self.local_identity, "display_name": self.display_name,
                "version": "1.0", "capabilities": local_descriptor()}

    def _limit_teardown(self, ident: str, reason: str):
        """Spec 189: a peer exceeded a limit under the `teardown` action. Close its
        channel shortly after the refusal is flushed. Consent is NOT revoked (unlike
        sever_local): the peer may re-establish once the persisted hold-down expires."""
        ch = self.channels.get(ident)
        if ch is None:
            return
        logger.warning("Limit teardown of %s (%s)", ident, reason)

        async def _close_later():
            await asyncio.sleep(0.25)   # let the RpcError response reach the peer
            if self.channels.get(ident) is ch:
                self.channels.pop(ident, None)
            await ch.close()
        try:
            asyncio.get_running_loop().create_task(_close_later())
        except RuntimeError:
            pass  # no loop (sync unit-test context): hold-down alone enforces

    def _register_channel(self, ident, ch):
        """Track a channel and set its on_close hook so a dead channel
        deregisters itself (US2) — no zombie channels lingering in the registry.

        Eviction guard: refuse (return False) when a possession-proven channel
        already holds this identity and the incoming one is an inbound, tier-0
        (self-asserted) session — a keyless peer must not knock the pinned peer
        offline. Our own outbound re-dials (is_initiator) always replace."""
        if not ch.is_initiator and self.authz.hold_down_remaining(ident) > 0:
            logger.warning("Refusing inbound channel for %s — limit hold-down active", ident)
            return False
        existing = self.channels.get(ident)
        if (existing is not None and getattr(existing, "attestation", "") == "possession"
                and not ch.is_initiator and getattr(ch, "attestation", "") != "possession"):
            logger.warning("Refusing tier-0 inbound channel for %s — possession-proven peer holds it", ident)
            return False
        def _deregister(closed_ch):
            if self.channels.get(ident) is closed_ch:
                self.channels.pop(ident, None)
                logger.info("Channel to %s closed — deregistered", ident)
        ch.on_close = _deregister
        self.channels[ident] = ch
        return True

    async def _on_endpoint_update(self, channel, params):
        """US3: a federated peer announced a new public endpoint over its
        authenticated channel. Trust it only for THIS channel's identity
        (FR-012), update the record, and let the supervisor re-dial (FR-011)."""
        from .negotiate import allows
        endpoint = params.get("endpoint", "")
        ident = channel.peer_identity  # bound to the authenticated session, not attacker-supplied
        registry = self.transport_registry()
        if registry and any(e['application_identity'] == ident and e['service'] == 'en2n'
                            for e in registry.load()['entries']):
            return {'accepted': False, 'reason': 'operator-owned registration requires explicit revision update'}
        if not allows(getattr(channel, "attestation", "self-asserted"), "endpoint_update"):
            logger.info("tier-0 peer %s denied endpoint_update — possession proof required", ident)
            return {"accepted": False}
        if not self.manager.is_federated(ident) or ":" not in endpoint:
            return {"accepted": False}
        host, _, port = endpoint.rpartition(":")
        try:
            port = int(port)
        except ValueError:
            return {"accepted": False}
        # upsert_peer bumps endpoint_updated_at whenever an endpoint is written
        # (feature 063), so a single call persists both the address and freshness.
        self.manager.upsert_peer(channel.peer_as, channel.peer_router_id,
                                 endpoint_host=host, endpoint_port=port)
        # Reset backoff so the supervisor re-dials the new endpoint promptly.
        self.health.pop(ident, None)
        logger.info("Peer %s announced new endpoint %s — will re-dial", ident, endpoint)
        return {"accepted": True}

    async def reannounce_endpoint(self, new_endpoint: str):
        """US3: tell every federated peer with a live channel our new public
        endpoint so they re-dial without a manual host:port swap (FR-010)."""
        for ident, ch in list(self.channels.items()):
            if self.manager.is_federated(ident):
                try:
                    await ch.call("n2n/endpoint_update",
                                  {"identity": self.local_identity, "endpoint": new_endpoint},
                                  timeout=15.0)
                except Exception as e:
                    logger.debug("endpoint reannounce to %s failed: %s", ident, e)

    async def _on_consent_state(self, channel, params):
        return {"state": self.manager.get_peer(channel.peer_identity)["state"]}

    async def _on_inventory(self, channel, params):
        self.inventory.cache_remote(channel.peer_identity, params)
        if (watch := getattr(self, "_nexus_watch", None)) is not None:
            try:
                watch.receive(channel, params)
            except Exception:
                logger.warning("Nexus peer summary unavailable")
        logger.info("Cached inventory v%s from %s", params.get("version"), channel.peer_identity)
        return {"accepted": True, "version": params.get("version")}

    def _inventory_for(self, channel):
        inv = self.inventory.build(channel.peer_identity, posture=getattr(self, 'posture_cache', None))
        watch = getattr(self, "_nexus_watch", None)
        return watch.extend(channel, inv) if watch is not None else inv

    async def _on_inventory_get(self, channel, params):
        return self._inventory_for(channel)

    async def refresh_from(self, ident: str) -> dict:
        """Actively PULL a federated peer's inventory over the open channel
        (n2n/inventory_get) and cache it. Recovers from a missed push — e.g.
        when the peer consented after the channel opened."""
        ch = self.channels.get(ident)
        if not ch:
            return {"error": "no channel to peer"}
        if not self.manager.is_federated(ident):
            return {"error": "peer not federated"}
        try:
            inv = await ch.call("n2n/inventory_get", {}, timeout=15.0)
            self.inventory.cache_remote(ident, inv)
            logger.info("Pulled inventory v%s from %s", inv.get("version"), ident)
            return {"pulled": True, "version": inv.get("version")}
        except Exception as e:
            return {"error": str(e)}

    async def ensure_advertised(self, ident: str):
        """If a channel exists and the peer is federated, (re)advertise to it.
        Called when local consent completes federation after the channel opened."""
        ch = self.channels.get(ident)
        if ch and self.manager.is_federated(ident):
            await self._advertise_to(ch)

    async def _advertise_to(self, channel):
        """Push our inventory to the peer. Retries briefly because the peer may
        finish its own consent→federated transition a beat after we do (both
        sides advertise on federate, which can race)."""
        watch = getattr(self, "_nexus_watch", None)
        if watch is None:
            inv = self._inventory_for(channel)
        for attempt in range(4):
            if watch is not None:
                if (self.channels.get(channel.peer_identity) is not channel or
                        not self.manager.is_federated(channel.peer_identity)):
                    return
                # Recheck scope and channel before every attempt, including retries.
                inv = self._inventory_for(channel)
                watch.before(channel, inv)
            try:
                ack = await channel.call("n2n/inventory", inv, timeout=10.0 if watch is not None else 30.0)
            except Exception as e:
                if attempt == 3 or (watch is not None and "nexusclaw" in inv):
                    if watch is not None:
                        watch.after(channel, inv, None)
                    logger.warning("Advertise to %s failed: %s", channel.peer_identity, e)
                    return
                await asyncio.sleep(0.2)
            else:
                if watch is not None:
                    watch.after(channel, inv, ack)
                return

    # ---- feature 060: secured-channel credential + upgrade ------------

    async def _on_heartbeat(self, channel, params):
        """FR-024: record the peer's reported credential health so the HUD/posture
        never show it staler than one heartbeat interval (SC-011)."""
        cred = params.get("cred") or {}
        fp = cred.get("fp")
        if fp:
            self.manager.set_peer_cred_health(
                channel.peer_identity, fp, cred.get("not_after"), cred.get("renew_state"))
        return None  # notification — no reply

    def _channel_binding(self, writer) -> bytes:
        """Dialer side: the tls-server-end-point binding (SHA-256 of the peer's
        server certificate) for the current channel, or b"" on cleartext. The
        dialer includes this in its possession signature (RFC 5929)."""
        if not self.cert_mode:
            return b""
        from . import tls
        sslobj = writer.get_extra_info("ssl_object")
        return (tls.binding_from_peer(sslobj) or b"") if sslobj else b""

    def _channel_binding_own(self) -> bytes:
        """Acceptor side: the same binding computed from OUR presented certificate
        (equals the dialer's _channel_binding for the same session), or b"" on
        cleartext."""
        if not self.cert_mode:
            return b""
        from . import tls
        try:
            return tls.binding_from_own_cert(self.host_credential()[0])
        except Exception:
            return b""

    def _cred_status(self) -> Optional[dict]:
        """This claw's credential health to advertise on heartbeats (FR-024)."""
        if not self.cert_mode:
            return None
        from . import certs
        cert_pem, _ = self.host_credential()
        import datetime
        fp = certs.key_fingerprint(cert_pem)
        state = "unknown"
        for credential in self.manager.list_credentials():
            if credential["fingerprint"] == fp:
                state = "ok" if credential["state"] == "active" else credential["state"]
                break
        try:
            expiry = certs.cert_not_after(cert_pem)
            na = expiry.isoformat()
            if expiry <= datetime.datetime.now(datetime.timezone.utc):
                state = "expired"
        except Exception:
            na = None
            state = "unknown"
        return {"fp": fp, "not_after": na, "renew_state": state}

    def host_credential(self) -> tuple:
        """The credential this claw presents on secured channels. If a domain is
        configured and an ACME certificate exists, present that (domain-verified
        peers validate its WebPKI chain; pinned peers pin its key). Otherwise the
        pinned-model self-signed credential under keys/host/, created once."""
        from . import certs
        # Prefer the domain-verified (ACME) credential when present.
        domain = os.environ.get("N2N_CLAW_DOMAIN")
        if domain:
            kd = certs.keys_dir(str(self.manager.base_dir))
            acme_crt = kd / "acme" / "certificates" / f"{domain}.crt"
            acme_key = kd / "acme" / "certificates" / f"{domain}.key"
            if acme_crt.exists() and acme_key.exists():
                return acme_crt.read_text(), acme_key.read_text()
        if self._host_cred is None:
            kd = certs.keys_dir(str(self.manager.base_dir))
            crt, key = kd / "host" / "host.crt", kd / "host" / "host.key"
            if crt.exists() and key.exists():
                self._host_cred = (crt.read_text(), key.read_text())
            else:
                cert_pem, key_pem = certs.create_self_signed(self.local_identity)
                crt.write_text(cert_pem)
                certs._write_secret(key, key_pem)
                self._host_cred = (cert_pem, key_pem)
        return self._host_cred

    async def _secure_dial(self, reader, writer, ident: str, registration=None):
        """Dialer side, cert_mode ENCRYPTION layer (feature 060): upgrade the
        connection to TLS and verify the LISTENER (domain-verified WebPKI chain +
        SAN, or pinned fingerprint / TOFU). The dialer authenticates ITSELF to the
        listener separately, over n2n/hello (baseline possession proof). Returns
        the upgraded (reader, writer) or None on refusal."""
        from . import tls, certs
        if registration:
            context, name = tls.client_context('domain-verified', claw_domain=registration['tls_server_name'],
                                               cafile=registration['ca_file'])
            reader, writer = await tls.upgrade_to_tls(reader, writer, context, server_side=False, server_hostname=name)
            sslobj = writer.get_extra_info('ssl_object')
            if (sslobj is None or sslobj.version() != 'TLSv1.3'
                    or tls.leaf_key_fingerprint(sslobj) != registration['application_trust']
                    or not self._pq_ok(sslobj, ident)):
                self._cert_refuse(ident, 'strict peer key or TLS profile refused')
                return None
            return reader, writer
        peer = self.manager.get_peer(ident) or {}
        trust = peer.get("trust_model") or "pinned"
        if trust == "legacy":
            trust = "pinned"  # first secured contact with a known peer → pin it
        claw_domain = peer.get("claw_domain")
        cctx, server_hostname = tls.client_context(trust, claw_domain=claw_domain)
        reader, writer = await tls.upgrade_to_tls(
            reader, writer, cctx, server_side=False, server_hostname=server_hostname)
        sslobj = writer.get_extra_info("ssl_object")
        if trust == "domain-verified":
            names = certs.san_names(tls.peer_leaf_pem(sslobj) or "")
            if claw_domain and claw_domain not in names:
                logger.warning("Refusing %s: cert SAN %s != claw_domain %s",
                               ident, names, claw_domain)
                self._cert_refuse(ident, f"SAN {names} != {claw_domain}")
                return None
        else:  # pinned — TOFU on first contact, else the listener key must match
            pin = tls.leaf_key_fingerprint(sslobj)
            stored = peer.get("pinned_fp")
            if stored and pin not in (stored, peer.get("pinned_fp_next")):
                logger.warning("Refusing %s: listener pinned key changed", ident)
                self._cert_refuse(ident, "listener pinned key changed — re-verify out of band")
                return None
            if not stored:
                self.manager.set_peer_pin(ident, pin)  # TOFU-pin the listener
        if not self._pq_ok(sslobj, ident):
            return None
        self.manager.set_peer_trust(ident, trust, verify_state="verified")
        return reader, writer

    async def _secure_accept(self, reader, writer, ident: str, registration=None):
        """Listener side, cert_mode ENCRYPTION layer: present our credential and
        upgrade to TLS. The dialer verifies OUR cert during its handshake; we
        authenticate the DIALER separately via its n2n/hello possession proof.
        Returns upgraded (reader, writer) or None on failure."""
        from . import tls
        cert_pem, key_pem = self.registered_credential(registration) if registration else self.host_credential()
        reader, writer = await tls.upgrade_to_tls(
            reader, writer, tls.server_context(cert_pem, key_pem), server_side=True)
        sslobj = writer.get_extra_info("ssl_object")
        if not self._pq_ok(sslobj, ident):
            return None
        return reader, writer

    def _pq_ok(self, sslobj, ident: str) -> bool:
        """Feature 063 (P4/FR-011): in 'require' mode on a PQ-capable stack, refuse
        a channel that negotiated a classical (non-PQ) group. On a stack that can't
        do PQ, 'require' already failed fast at startup, so this is a no-op there and
        opportunistic mode always accepts. None (unreadable group) is not PQ."""
        if self.pq_mode != "require" or not self.pq_available:
            return True
        from . import tls
        group = tls.channel_kex(sslobj).get("kex_group")
        if tls.is_pq_group(group):
            return True
        logger.warning("Refusing %s: N2N_PQ_MODE=require but negotiated classical group %r",
                       ident, group)
        self._cert_refuse(ident, f"PQ required but negotiated classical group {group!r}")
        return False

    def _cert_refuse(self, ident: str, reason: str):
        self.manager.set_peer_trust(ident, (self.manager.get_peer(ident) or {}).get(
            "trust_model") or "pinned", verify_state="refused-pending-patch")
        try:
            self.audit.record_cert_event(kind="verify-refused", subject_identity=ident,
                                          detail=reason)
        except Exception:
            pass

    # ---- inbound channel (called from agent discrimination) -----------

    def _en2n_allowed(self) -> bool:
        """FR-014: only a Border (or a standalone claw) runs the external eN2N
        stack. A Member never federates externally — it talks only to its Border."""
        try:
            return self.risk.role() in ("standalone", "border")
        except Exception:
            logger.warning("External federation refused: role state unavailable")
            return False

    async def accept_channel(self, peer_as: int, router_id: str, reader, writer, *,
                             registration=None, peer_registration=None, registry_revision=None):
        if registration is None and self.transport_registry() is not None:
            # Explicit strict deployment cannot bypass its public contract through
            # the legacy shared-port dispatcher, even on an apparently local hop.
            writer.close()
            return
        if not self._en2n_allowed():
            logger.info("iN2N Member role — refusing inbound eN2N channel (FR-014)")
            try:
                writer.close()
            except Exception:
                pass
            return
        ident = peer_identity(peer_as, router_id)
        # FR-003 (reconciled): admit only a peer we have locally consented to
        # (every federated / consent-pending-local peer has). A true stranger — no
        # local_grant — is closed WITHOUT a nonce/hello: no channel, not even
        # tier-0. This keeps an un-consented forger off the wire entirely.
        # H20: check consent BEFORE persisting anything. The identity here is
        # unauthenticated, so a stranger must not create a federation_peer row;
        # local_consent() creates the row when the operator consents.
        if not self.manager._has_consent(ident, "local_grant"):
            logger.info("NCFED from %s but no local consent — closing (FR-003)", ident)
            try:
                writer.close()
            except Exception:
                pass
            return
        self.manager.upsert_peer(peer_as, router_id)
        if self.authz.hold_down_remaining(ident) > 0:
            logger.info("NCFED from %s refused — limit hold-down active (spec 189)", ident)
            try:
                writer.close()
            except Exception:
                pass
            return
        # Send our handshake reply.
        writer.write(build_handshake(self.local_as, self.router_id))
        await writer.drain()
        # cert_mode ENCRYPTION layer (feature 060): upgrade to TLS before anything
        # sensitive (the possession nonce + hello then ride inside TLS).
        if self.cert_mode or registration:
            try:
                upgraded = await self._secure_accept(reader, writer, ident, registration)
            except Exception as e:
                logger.warning("Secure accept from %s failed: %s", ident, e)
                upgraded = None
            if upgraded is None:
                try:
                    writer.close()
                except Exception:
                    pass
                return
            reader, writer = upgraded
        # Possession challenge (baseline auth): the dialer must sign this nonce
        # with the key for the cert it presents in n2n/hello (reuses risk.py).
        nonce = secrets.token_bytes(IN2N_NONCE_SIZE)
        writer.write(nonce)
        await writer.drain()
        ch = FederationChannel(reader, writer, local_identity=self.local_identity,
                               peer_as=peer_as, peer_router_id=router_id,
                               manager=self.manager, is_initiator=False, handlers=self.handlers)
        ch.nonce = nonce
        if registration:
            ch.strict_peer = peer_registration
            ch.strict_local_cert = self.registered_credential(registration)[0]
            ch.registry_id, ch.registry_revision = registration['id'], registry_revision
            self.observe_transport(ch.registry_id, registry_revision, 'tls_verified')
            async def expire():
                await asyncio.sleep(15)
                if not ch.authenticated:
                    self.observe_transport(ch.registry_id, registry_revision, 'refused')
                    await ch.close()
            expiry = asyncio.create_task(expire())
            ch._read_task_expiry = expiry
        ch.cred_status = self._cred_status()
        await ch.start()
        # The initiator sends n2n/hello carrying the possession proof; _on_hello
        # verifies it, registers the channel (tier gate), and advertises.
        logger.info("Accepted NCFED channel from %s (awaiting possession proof)", ident)
        return ch

    def transport_registry(self):
        from .endpoint_registry import configured
        return configured(runtime=getattr(self, 'runtime', None))

    def registered_credential(self, entry):
        from .endpoint_registry import validate_entry, _read
        from .certs import key_fingerprint
        validate_entry(entry)
        if entry['service'] != 'en2n' or entry['direction'] != 'listen' or entry['application_identity'] != self.local_identity:
            raise ValueError('external listener application identity mismatch')
        cert, key = _read(entry['cert_file']).decode(), _read(entry['key_file']).decode()
        if key_fingerprint(cert) != entry['application_trust']:
            raise ValueError('external listener key does not match approved application key')
        return cert, key

    async def accept_public_ncfed(self, reader, writer, registration, registry_revision):
        """Dedicated public ingress. Never dispatches BGP or NCTUN bytes."""
        try:
            if not self.risk.is_border():
                raise ValueError('only a Border may expose NCFED')
            self.registered_credential(registration)
            self.observe_transport(registration['id'], registry_revision, 'tcp_connected')
            async with asyncio.timeout(15):
                if await reader.readexactly(len(NCFED_MAGIC)) != NCFED_MAGIC:
                    raise ValueError('public ingress permits NCFED identification only')
                handshake = await read_handshake(reader)
                if not handshake:
                    raise ValueError('invalid NCFED identification')
                ident = peer_identity(*handshake)
                registry = self.transport_registry()
                peers = [e for e in registry.load()['entries'] if e['direction'] == 'dial'
                         and e['service'] == 'en2n' and e['application_identity'] == ident]
                if len(peers) != 1 or not self.manager._has_consent(ident, 'local_grant'):
                    raise ValueError('approved external peer and local consent required')
                await self.accept_channel(*handshake, reader, writer, registration=registration,
                                          peer_registration=peers[0], registry_revision=registry_revision)
        except (Exception, asyncio.CancelledError):
            self.observe_transport(registration['id'], registry_revision, 'refused')
            writer.close()

    # ---- outbound channel (lower-AS initiates) ------------------------

    async def open_channel(self, peer_as: int, router_id: str, host: str, port: int,
                           transport: "Optional[str]" = None):
        if not self._en2n_allowed():
            logger.info("iN2N Member role — not opening outbound eN2N channel (FR-014)")
            return
        ident = peer_identity(peer_as, router_id)
        registry = self.transport_registry()
        registration, local_registration, revision = None, None, None
        if registry:
            document = registry.load()
            matches = [e for e in document['entries'] if e['direction'] == 'dial'
                       and e['service'] == 'en2n' and e['application_identity'] == ident]
            if len(matches) != 1:
                raise ValueError('strict external peer registration required; no discovery fallback')
            registration, revision = matches[0], document['revision']
            local = [e for e in document['entries'] if e['direction'] == 'listen' and e['service'] == 'en2n']
            if len(local) != 1 or not self.risk.is_border() or not self.manager._has_consent(ident, 'local_grant'):
                raise ValueError('strict external Border registration and consent required')
            local_registration = local[0]
            self.registered_credential(local_registration)
            from .endpoint_registry import route, transport_kind
            host, port = route(registration)
            transport = 'ngrok' if transport_kind(registration) == 'ngrok_tcp' else 'other'
            self.observe_transport(registration['id'], revision, 'connecting')
        from ..constants import ncfed_initiates
        if not ncfed_initiates(self.local_as, self.router_id, peer_as, router_id):
            logger.debug("Not initiating to %s — higher (AS, router-id) tuple waits", ident)
            return
        # An explicit (re)dial always replaces any existing channel. A channel
        # can silently die (ngrok resets the long-lived TCP) without being
        # removed from the registry, leaving a zombie that makes chat/open time
        # out forever. Tear it down and build fresh so re-dial actually recovers.
        old = self.channels.pop(ident, None)
        if old is not None:
            logger.info("Replacing existing channel to %s (re-dial)", ident)
            try:
                await old.close()
            except Exception:
                pass
        try:
            # Spec 211: the shared port of a TCP-MD5 BGP peer drops unsigned SYNs from
            # our address, so sign this dial when (host, port) is such a peer; with no
            # MD5 peers configured this is exactly asyncio.open_connection.
            # Spec 291: a ziti://<service> host is dialed over OpenZiti by the same call.
            from ..transport_security import open_connection as _ts_open_connection
            reader, writer = await asyncio.wait_for(_ts_open_connection(host, port), timeout=30.0)
            writer.write(build_handshake(self.local_as, self.router_id))
            await writer.drain()
            # Acceptor replies with a full handshake (magic + AS + router-id);
            # consume the 5-byte magic before reading AS + router-id.
            reply_magic = await asyncio.wait_for(reader.readexactly(5), timeout=10.0)
            if reply_magic != NCFED_MAGIC:
                logger.warning("Bad reply magic from %s: %r", ident, reply_magic)
                writer.close()
                return
            hs = await read_handshake(reader)
            if not hs or peer_identity(hs[0], hs[1]) != ident:
                logger.warning("Handshake mismatch opening channel to %s", ident)
                writer.close()
                return
            # cert_mode ENCRYPTION layer (feature 060): upgrade to TLS + verify
            # the listener (domain/pin) before anything sensitive.
            if self.cert_mode or registration:
                upgraded = await self._secure_dial(reader, writer, ident, registration)
                if upgraded is None:
                    writer.close()
                    return
                reader, writer = upgraded
            # Read the acceptor's possession-challenge nonce (baseline auth).
            nonce = await asyncio.wait_for(reader.readexactly(IN2N_NONCE_SIZE), timeout=10.0)
            ch = FederationChannel(reader, writer, local_identity=self.local_identity,
                                   peer_as=peer_as, peer_router_id=router_id,
                                   manager=self.manager, is_initiator=True, handlers=self.handlers)
            ch.cred_status = self._cred_status()
            sslobj = writer.get_extra_info("ssl_object")
            if (self.cert_mode or registration) and sslobj is not None:
                # Dialer-side tier: the TLS handshake proved the LISTENER possesses
                # the key for the certificate _secure_dial just verified (pin /
                # domain SAN), which is the same possession property _on_hello
                # establishes for a dialer. Without this, attestation is only ever
                # set on the acceptor side, so a listener's endpoint_update /
                # execution surface is tier-0 forever on every channel it did not
                # itself dial (observed live 2026-07-18 against both mesh peers,
                # which silently disabled endpoint_reannounce on dialed channels).
                from . import tls as _tls
                ch.attestation = "possession"
                ch.cert_pem = _tls.peer_leaf_pem(sslobj)
            if registration:
                ch.registry_id, ch.registry_revision = registration['id'], revision
                self.observe_transport(ch.registry_id, revision, 'tls_verified')
            self._register_channel(ident, ch)
            await ch.start()
            from .negotiate import local_descriptor, normalize
            # Prove possession of our key over the acceptor's nonce (reuses risk.py),
            # bound to this TLS session by the tls-server-end-point value (the hash
            # of the listener's certificate we just verified) when encrypted — so
            # the proof cannot be relayed to a different session (RFC 5929).
            if registration:
                from .tls import binding_from_peer
                binding = binding_from_peer(writer.get_extra_info('ssl_object'))
                certificate, private_key = self.registered_credential(local_registration)
                signature = self.risk.sign_challenge(private_key, nonce + binding).hex()
            else:
                binding = self._channel_binding(writer)
                certificate, signature = self.risk.self_cert_pem(), self.risk.self_sign(nonce, binding).hex()
            resp = await ch.call("n2n/hello", {"identity": self.local_identity,
                                               "display_name": self.display_name,
                                               "versions": ["1.0"],
                                               "cert_pem": certificate,
                                               "signature": signature,
                                               "capabilities": local_descriptor()})
            # A well-behaved peer returns a dict; guard against a peer that returns
            # a bare string or other shape so one odd hello reply can't abort the
            # whole dial (normalize() already tolerates a non-dict descriptor).
            if not isinstance(resp, dict):
                logger.warning("Peer %s returned non-dict n2n/hello result (%s) — "
                               "treating as empty", ident, type(resp).__name__)
                resp = {}
            ch.display_name = resp.get("display_name")
            if registration:
                if resp.get('identity') != ident:
                    await ch.close()
                    raise ValueError('strict external application identity mismatch')
                ch.authenticated = True
                self.observe_transport(ch.registry_id, revision, 'admitted')
            self.peer_caps[ident] = normalize(resp.get("capabilities"))  # US4
            self.manager.remote_consent(peer_as, router_id)
            if self.manager._recompute_state(ident) == PeerState.FEDERATED:
                await self._advertise_to(ch)
            # Feature 063 (P1/FR-001): persist the endpoint we just reached ONLY on
            # a successful, authenticated dial — never on the failure path below —
            # so the reconnect supervisor re-dials this current address instead of a
            # stale one (the live bug the packet capture surfaced). A bad dial that
            # raises before here leaves the prior good address intact.
            # Feature 108 (T008): persist transport alongside endpoint on successful dial.
            self.manager.upsert_peer(peer_as, router_id,
                                     endpoint_host=host, endpoint_port=port,
                                     transport=transport)
            logger.info("Opened NCFED channel to %s", ident)
            # Feature 100 (FR-031): connecting is NOT the same as staying up.
            #
            # This used to overwrite health wholesale with attempts=0, which meant a
            # peer that connected and immediately dropped never accumulated enough
            # failures to be dampened — flapping defeated dampening completely. So the
            # dial history (attempts/suppressed/dampened) deliberately SURVIVES a
            # successful connect and is cleared only by the supervisor once the channel
            # has stayed up for _stable_after seconds.
            h = self._health_for(ident)
            h["state"] = "up"
            h["next_retry_at"] = 0
            h["last_seen"] = time.time()
            h["connected_since"] = time.time()
        except Exception as e:
            if registration:
                self.observe_transport(registration['id'], revision, 'refused')
                if 'writer' in locals(): writer.close()
                failed = self.channels.pop(ident, None)
                if failed: await failed.close()
            self._note_dial_failure(ident, e)

    # ---- US2: auto-reconnect supervisor + health ----------------------

    # Feature 100: the per-peer dial-health record. `state`, `attempts`,
    # `next_retry_at` and `last_seen` keep their pre-100 names and meanings because the
    # HUD and /n2n/health read them (FR-014/027); the rest is additive.
    _HEALTH_DEFAULTS = {
        "state": "reconnecting", "attempts": 0, "next_retry_at": 0.0, "last_seen": 0.0,
        # FR-031: when the current channel came up, or None while down. Distinguishes
        # "connected" from "connected and stayed up".
        "connected_since": None,
        "cause_sig": None,      # FR-015: normalized last-failure signature
        "suppressed": 0,        # FR-009: failures collapsed into the pending summary
        "summary_at": 0.0,      # FR-009: when the last summary was emitted
        "dampened": False,      # FR-014: on the escalated ceiling right now
        "endpoint_seen": None,  # FR-013: endpoint_updated_at as of the last iteration
    }

    def _health_for(self, ident: str) -> dict:
        """Fetch a peer's health record, creating it with every 100-era key present.

        Centralized so no call site can create a partial record — a missing key would
        surface as a KeyError inside the supervisor loop, whose broad `except` logs at
        debug and would hide it (that loop's error handling is pre-existing).
        """
        h = self.health.get(ident)
        if h is None:
            h = dict(self._HEALTH_DEFAULTS)
            self.health[ident] = h
        else:
            for key, default in self._HEALTH_DEFAULTS.items():
                h.setdefault(key, default)
        return h

    def _note_dial_failure(self, ident: str, exc: BaseException) -> None:
        """Record a failed dial, collapsing repeats into a periodic summary.

        Feature 100 (FR-008/009/015/016). Replaces one WARNING per attempt — the
        behavior that produced 23,366 log lines in 7 days and buried the inbound calls
        this feature exists to surface (baseline.md).

        Suppression happens at the CALL SITE rather than in a logging.Filter because the
        decision is per-peer and depends on state the supervisor already owns; a filter
        would have to re-derive it from message text (research R4).
        """
        h = self._health_for(ident)
        sig = _cause_sig(exc)
        now = time.time()

        if not self._dampen:
            # FR-028/SC-010: verbatim pre-100 behavior for an operator diagnosing.
            h["cause_sig"] = sig
            logger.warning("open_channel to %s failed: %s", ident, exc)
            return

        # FR-015: a materially different cause is news, not a repeat. Log it at once and
        # restart the summary window. The signature is normalized precisely so that the
        # variably-ordered multi-address cause strings don't trigger this every attempt.
        if sig != h["cause_sig"]:
            h["cause_sig"] = sig
            h["suppressed"] = 0
            h["summary_at"] = now
            logger.warning("open_channel to %s failed: %s", ident, exc)
            return

        h["suppressed"] += 1
        elapsed = now - h["summary_at"]
        if elapsed >= self._summary_interval:
            span = int(elapsed)
            # FR-009: never hide the scale — state the count and the period covered.
            # FR-016: one line per peer per interval, so volume is linear in peers
            # rather than in attempts, and each line still names its own peer.
            logger.warning(
                "%s unreachable: %d failures in %dm%02ds (%s), attempts=%d, "
                "retry in %ds%s",
                ident, h["suppressed"], span // 60, span % 60, sig, h["attempts"],
                max(0, int(h["next_retry_at"] - now)),
                " [dampened]" if h["dampened"] else "")
            h["suppressed"] = 0
            h["summary_at"] = now

    def _next_backoff(self, attempts: int, peer: dict, now: float) -> tuple:
        """Decide the retry interval after a failed dial. Returns (seconds, dampened).

        Feature 100 (FR-010/011/012). This is the two-signal test that resolves the
        spec's primary implementation risk: FR-010 wants a long-dead peer backed off to
        ~15 minutes, FR-012 forbids penalizing a transient blip. Escalation therefore
        requires BOTH many consecutive failures AND a stale endpoint — either alone
        keeps the pre-100 60-second ceiling.

        Extracted from the supervisor loop so it is directly testable: a test that
        reimplemented this arithmetic would pass while the daemon did something else.
        """
        durably_dead = (self._dampen
                        and attempts >= self._dead_after
                        and self._is_endpoint_stale(peer, now))
        if durably_dead:
            # The escalated interval is used DIRECTLY, not as a cap on the exponential.
            # The exponential saturates at _backoff_min * 2**6 = 320s, which is below
            # the 900s ceiling, so min(exponential, 900) would never exceed 320 and
            # FR-010's 15-minute interval would silently never be reached.
            return self._dead_ceiling, True
        return min(self._backoff_min * (2 ** min(attempts, 6)), self._backoff_max), False

    def _is_endpoint_stale(self, peer: dict, now: float) -> bool:
        """FR-011: is this peer's endpoint old enough to count as durably dead?

        A peer with an endpoint but no freshness marker (rows predating feature 063) is
        treated as STALE — the absence of a marker cannot demonstrate freshness
        (data-model §2).
        """
        raw = peer.get("endpoint_updated_at")
        if not raw:
            return True
        try:
            stamp = time.mktime(time.strptime(raw, "%Y-%m-%dT%H:%M:%SZ"))
            stamp -= time.timezone if not time.daylight else time.altzone
        except (TypeError, ValueError):
            return True
        return (now - stamp) > self._endpoint_stale_s

    def start_supervisor(self):
        """Launch the background reconnect supervisor (call once, from an event
        loop — e.g. the daemon main after the speaker starts)."""
        if self._supervisor_task is None:
            self._supervisor_task = asyncio.create_task(self._reconnect_supervisor())
            if os.environ.get("NETCLAW_NXOS_INCIDENTS") == "1" and os.environ.get("NETCLAW_NXOS_DEVICE"):
                from nxos.advertise import Publisher
                self._nexus_watch = Publisher(self, os.environ)
                self._nexus_task = asyncio.create_task(self._nexus_watch.run())
                self._supervisor_task.add_done_callback(lambda _: self._nexus_task.cancel())
            logger.info("N2N reconnect supervisor started")
        if self._member_reconcile_task is None and self._member_reconcile_s > 0:
            self._member_reconcile_task = asyncio.create_task(self._member_reconcile_loop())
        if self._readvertise_task is None and self._readvertise_s > 0:
            self._readvertise_task = asyncio.create_task(self._readvertise_loop())

    async def _readvertise_loop(self):
        """Re-push our inventory to every federated peer with a live channel. Before this, the inventory (and the CatClaw health
        card inside it) was pushed only at connect, so a peer's copy kept its first timestamp and went stale while the Border was fine."""
        while True:
            await asyncio.sleep(self._readvertise_s)
            try:
                # A Nexus parent publisher (nxos.advertise.Publisher) already refreshes its own targets on its
                # own timer; skip them here so they are not sent duplicate inventory.
                covered = set((getattr(getattr(self, '_nexus_watch', None), 'targets', None) or {}).values())
                for ident, ch in list(self.channels.items()):
                    try:
                        if ident not in covered and self.manager.is_federated(ident):
                            await self._advertise_to(ch)
                    except asyncio.CancelledError:
                        raise
                    except Exception:
                        logger.debug("re-advertise to %s failed", ident, exc_info=True)
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("inventory re-advertise pass failed")

    async def _reconnect_supervisor(self):
        """For each federated peer with no live channel, re-dial with bounded
        backoff (FR-007/008). Consent persists, so no re-consent is needed."""
        while True:
            try:
                await asyncio.sleep(2)
                now = time.time()
                registry = self.transport_registry()
                document = registry.load() if registry else None
                for peer in self.manager.list_peers():
                    ident = peer["identity"]
                    if peer["state"] != PeerState.FEDERATED.value:
                        continue

                    h = self._health_for(ident)
                    if document:
                        approved = [e for e in document['entries'] if e['service'] == 'en2n'
                                    and e['direction'] == 'dial' and e['application_identity'] == ident]
                        if len(approved) != 1:
                            h['state'] = 'unavailable'
                            continue
                        from .endpoint_registry import route
                        approved_host, approved_port = route(approved[0])
                        peer = dict(peer, endpoint_host=approved_host, endpoint_port=approved_port,
                                    endpoint_updated_at='registry:' + str(document['revision']))

                    # FR-013: an endpoint change means the peer re-registered. Reset the
                    # backoff immediately so it reconnects within seconds no matter how
                    # long it was dampened — this is what bounds the worst case of the
                    # 15-minute ceiling. Checked before the live-channel skip so a peer
                    # that re-registers while up still has its history cleared.
                    seen = peer.get("endpoint_updated_at")
                    if h["endpoint_seen"] is not None and seen != h["endpoint_seen"]:
                        h["attempts"] = 0
                        h["dampened"] = False
                        h["next_retry_at"] = 0
                        h["suppressed"] = 0
                        h["cause_sig"] = None
                        logger.info("%s endpoint changed — backoff reset", ident)
                    h["endpoint_seen"] = seen

                    if ident in self.channels:
                        # FR-031: dampening clears only after the channel has STAYED up,
                        # never on the mere fact of connecting. A peer that reconnects
                        # and drops every few seconds therefore keeps its history and
                        # stays summarized instead of resetting on each brief success.
                        since = h.get("connected_since")
                        if since and (now - since) >= self._stable_after:
                            if h["attempts"] or h["dampened"]:
                                logger.info("%s stable for %ds — dampening cleared",
                                            ident, int(now - since))
                            h["attempts"] = 0
                            h["suppressed"] = 0
                            h["dampened"] = False
                            h["cause_sig"] = None
                        continue  # live
                    # Only the lower-AS side dials; higher-AS waits for inbound.
                    from ..constants import ncfed_initiates
                    if not ncfed_initiates(self.local_as, self.router_id, peer['peer_as'], peer['router_id']):
                        continue
                    # Spec 291: a ziti://<service> endpoint has no port.
                    if not peer.get("endpoint_host") or not (peer.get("endpoint_port")
                                                             or str(peer["endpoint_host"]).startswith("ziti://")):
                        # FR-023: no endpoint → never dialled. This pre-existing skip is
                        # what makes forget_peer_endpoint (US4) take effect with no
                        # restart, since list_peers() is re-read every iteration.
                        #
                        # State MUST NOT be left as "reconnecting" here. Feature 100
                        # moved _health_for() above this check, which had the side
                        # effect of initialising every endpoint-less peer to
                        # "reconnecting" — a claim that we are trying to reach it. We
                        # are not: it is skipped entirely. The HUD surfaces
                        # channel_state directly, so five endpoint-less peers were
                        # rendering as actively failing when nothing is wrong with them
                        # beyond having no address on file. "unknown" is the honest
                        # value and restores the pre-100 reading.
                        h["state"] = "unknown"
                        h["connected_since"] = None
                        continue
                    if now < h["next_retry_at"]:
                        continue
                    h["state"] = "reconnecting"
                    h["connected_since"] = None
                    await self.open_channel(peer["peer_as"], peer["router_id"],
                                            peer["endpoint_host"], peer["endpoint_port"])
                    if ident not in self.channels:  # dial failed → back off
                        h["attempts"] += 1
                        # FR-010/011: escalate to the 15-minute ceiling only when BOTH
                        # signals agree — many consecutive failures AND a stale endpoint.
                        # Either alone keeps today's 60s ceiling, which is what stops a
                        # transient blip being penalized (FR-012). These two requirements
                        # pull in opposite directions and this is where they are resolved.
                        backoff, dampened = self._next_backoff(h["attempts"], peer, now)
                        h["dampened"] = dampened
                        h["next_retry_at"] = now + backoff
                        if h["attempts"] >= self._unreachable_after:
                            h["state"] = "unreachable"  # keep retrying, but flag for display
            except asyncio.CancelledError:
                return
            except Exception as e:
                logger.debug("reconnect supervisor loop error: %s", e)

    async def ensure_channel(self, ident: str):
        """On-demand reconnect: if no live channel, dial now (FR-009). Returns
        the channel or raises so the caller fails fast rather than hanging."""
        ch = self.channels.get(ident)
        if ch:
            return ch
        peer = self.manager.get_peer(ident)
        if not peer or peer["state"] != PeerState.FEDERATED.value:
            raise RuntimeError("peer_unreachable: not federated")
        if self.local_as >= peer["peer_as"]:
            raise RuntimeError("peer_unreachable: awaiting inbound (higher AS)")
        if not peer.get("endpoint_host"):
            raise RuntimeError("peer_unreachable: no endpoint")
        await self.open_channel(peer["peer_as"], peer["router_id"],
                                peer["endpoint_host"], peer["endpoint_port"])
        ch = self.channels.get(ident)
        if not ch:
            raise RuntimeError("peer_unreachable: reconnect failed")
        return ch

    def health_of(self, ident: str) -> dict:
        h = self.health.get(ident, {"state": "unknown", "attempts": 0, "last_seen": 0})
        # Feature 100 (FR-014): a dampened peer must remain fully observable — its
        # unreachable status and consecutive-failure count stay visible, so suppression
        # never hides the state from an operator, only from the log.
        #
        # `dampened`, `next_retry_at` and `last_cause` are ADDITIVE. Every pre-100 key
        # keeps its name and type so the HUD and any existing consumer are untouched
        # (FR-027, contracts §6).
        return {"channel_state": ("up" if ident in self.channels else h.get("state", "down")),
                "attempts": h.get("attempts", 0), "last_seen": h.get("last_seen", 0),
                "dampened": bool(h.get("dampened", False)),
                "next_retry_at": h.get("next_retry_at", 0),
                "suppressed": h.get("suppressed", 0),
                "last_cause": h.get("cause_sig")}

    def health_report(self) -> dict:
        """iN2N truthful fault isolation (feature 057, US6/FR-017/018).

        Distinguishes three causes so the operator heartbeat gives an accurate
        diagnosis instead of the 056 misdiagnosis (a poll bug read as a member
        flap). Precedence: daemon > member > backend > none — a daemon-down masks
        member reports (you can't know member state if the daemon is down), and a
        backend fault is only reported when the daemon AND the member are up.

          * daemon-down       — the iN2N listener isn't bound (federation layer fault)
          * member-down       — daemon up, but a member has no live channel
          * backend-unreachable — member up, but its last task reported its backend
                                  (device/API) unreachable — NOT a federation fault
        """
        daemon_up = self.risk.is_border() and getattr(self, "_in2n_server", None) is not None
        members, backends = {}, {}
        member_fault = backend_fault = False
        for m in self.risk.list_members():
            mid = m["member_id"]
            # Shared definition -- see member_liveness(). Computing this
            # inline is what let three call sites drift into reporting every
            # connected phone as down.
            live = self.member_liveness(m)["live"]
            will_cold = (not live) and bool(m.get("launch_cmd")) and (
                bool(m.get("on_demand")) or self.risk.managed_by(mid) == "service")
            members[mid] = {"state": "up" if live else "down", "will_cold_start": will_cold}
            if not live and m.get("state") == "active":
                member_fault = True
            # backend reachability is reported by the member in its health JSON
            # (set from a task result); absence = unknown, not a fault.
            backend = "unknown"
            try:
                h = json.loads(m["health"]) if m.get("health") else {}
                backend = h.get("backend", "unknown")
            except (ValueError, TypeError):
                backend = "unknown"
            backends[mid] = backend
            if live and backend == "unreachable":
                backend_fault = True

        if not daemon_up:
            fault_class = "daemon"
        elif member_fault:
            fault_class = "member"
        elif backend_fault:
            fault_class = "backend"
        else:
            fault_class = "none"
        return {"daemon": "up" if daemon_up else "down", "members": members,
                "backends": backends, "fault_class": fault_class}

    def endpoint_status(self):
        try:
            registry = self.transport_registry()
            if registry is None:
                return None
            document = registry.load()
            status = registry.status(document)
            registrations = {e['id']: e for e in document['entries']}
        except (ValueError, OSError):
            return {'state': 'invalid', 'services': [], 'error': 'selected registry unavailable or invalid'}
        channels = list(self.channels.values()) + list(self.member_channels.values())
        if self.border_channel:
            channels.append(self.border_channel)
        for entry in status['services']:
            if entry['direction'] == 'listen':
                active = getattr(self, '_registered_listeners', {}).get(entry['id'])
                current = registrations[entry['id']]
                # spec 291: for ziti, address_ref names the bound service, so a change needs a rebind.
                stable = lambda value: {k:v for k,v in value.items() if k not in ('routing_host','routing_port','reservation_id')
                                        and (k != 'address_ref' or value.get('transport') == 'ziti')}
                listener = getattr(self, '_in2n_server' if entry['service'] == 'in2n' else '_public_ncfed_server', None)
                entry['listener_ready'] = bool(active and stable(active) == stable(current)
                                              and listener and listener.is_serving())
            observation = self.transport_observations.get(entry['id'], {})
            if observation.get('revision') == status['revision']:
                entry.update({k:v for k,v in observation.items() if k != 'revision'})
            entry['authenticated'] = any(
                getattr(ch, 'registry_id', None) == entry['id']
                and getattr(ch, 'registry_revision', None) == status['revision']
                and not ch._closed and (getattr(ch, 'trusted', False) or ch.authenticated)
                for ch in channels)
        return status

    def observe_transport(self, entry_id, revision, stage, *, failure_reason=None):
        if stage not in ('connecting', 'tcp_connected', 'tls_verified', 'admitted', 'refused', 'closed'):
            raise ValueError('invalid transport observation')
        if failure_reason not in (None, 'connection_unavailable', 'tls_identity_refused',
                                  'admission_refused', 'connection_cancelled'):
            raise ValueError('invalid transport failure reason')
        previous = self.transport_observations.get(entry_id, {})
        if previous.get('revision') != revision or stage == 'connecting':
            previous = {'tcp_reachable': None, 'tls_verified': False}
        value = dict(previous, revision=revision, observation=stage, observed_at=time.time())
        if stage != 'refused':
            value.pop('failure_reason', None)
        elif failure_reason:
            value['failure_reason'] = failure_reason
        if stage in ('tcp_connected', 'tls_verified', 'admitted'):
            value['tcp_reachable'] = True
        if stage in ('tls_verified', 'admitted'):
            value['tls_verified'] = True
        self.transport_observations[entry_id] = value
        if stage in ('refused', 'closed'):
            self.audit.record(direction='internal', peer_identity=entry_id, target_type='transport',
                              target_name=entry_id, decision=stage, outcome=stage)

    async def sever_local(self, ident: str) -> bool:
        # Severing is a local operator action (kill switch): revoke our grant and
        # drop the channel. There is deliberately NO peer-to-peer sever message
        # (NCFED -00 §13) — a remote sever notification would let a peer that
        # reached federated state revoke our grant, so the peer learns of the
        # sever only by the channel closing and being refused on re-dial.
        ok = self.manager.sever(ident)
        ch = self.channels.pop(ident, None)
        if ch:
            await ch.close()
        return ok

    # ================================================================
    # iN2N — internal federation within one risk (feature 056)
    # Hub-and-spoke: members dial the Border outbound; the Border routes and
    # delegates to them. Trust is a pinned self-signed key (TOFU), not consent.
    # ================================================================

    # ---- Border side: accept a member dial-in + authenticate ----------

    async def accept_internal(self, reader, writer, *, registration=None, registry_revision=None):
        """Border side: a member dialed our iN2N listener. Send the challenge
        preamble, then run an InternalChannel; the member authenticates via
        in2n/enroll (first time) or in2n/hello (pinned-key proof)."""
        if self.ha_runtime is not None:
            return await self.ha_runtime.accept_internal(reader, writer)
        from .internal_channel import InternalChannel, send_border_preamble
        from .internal_security import channel_binding
        try:
            strict = registration is not None
            if not self.risk.is_border():
                raise ValueError('members cannot accept iN2N peers')
            if strict:
                from .endpoint_registry import validate_entry
                validate_entry(registration)
                expected = (self.risk.get_risk().get('risk_name') or '') + '/border'
                if (registration['direction'] != 'listen' or registration['service'] != 'in2n'
                        or registration['application_identity'] != expected
                        or registration['application_trust'] != self.risk.risk_ca_pem()):
                    raise ValueError('listener does not match enrolled Border identity')
            elif writer.get_extra_info('tls_profile') == 'in2n-tls-exporter-v1':
                raise ValueError('strict iN2N listener registration required')
            binding = channel_binding(writer, strict=strict)
        except ValueError:
            writer.close()
            raise
        nonce = await send_border_preamble(writer)
        ch = InternalChannel(reader, writer, local_identity=self.local_identity,
                             member_id=None, is_border_side=True,
                             handlers=self._in2n_border_handlers, nonce=nonce)
        ch.auth_binding = binding
        ch.strict = strict
        if strict:
            ch.registry_id, ch.registry_revision = registration['id'], registry_revision
            self.observe_transport(ch.registry_id, registry_revision, 'tls_verified')
            def refused(reason):
                # Only trusted registry metadata and a fixed reason enter audit;
                # never serialize the caller's identity, token, proof or params.
                self.audit.record(direction='inbound', peer_identity=ch.registry_id,
                                  target_type='transport', target_name=ch.registry_id,
                                  decision=reason, outcome='denied', channel_kind='in2n',
                                  event='transport-refusal')
                observation = self.transport_observations.get(ch.registry_id, {})
                if observation.get('revision') == registry_revision:
                    observation.update(observation='refused', failure_reason=reason, observed_at=time.time())
            ch.on_security_refusal = refused
            async def expire():
                await asyncio.sleep(15)
                if not ch.trusted:
                    await ch.refuse('admission_timeout')
            ch.admission_deadline = asyncio.create_task(expire())
        await ch.start()
        logger.info("Accepted iN2N dial-in (awaiting member auth)")
        return ch

    async def _in2n_on_attest(self, channel, params):
        from .channel import RpcError
        if not channel.strict or not self.risk.is_border() or set(params) != {'member_nonce','binding_profile'}:
            raise RpcError(-32023, 'strict Border attestation required')
        if params['binding_profile'] != 'in2n-tls-exporter-v1':
            raise RpcError(-32023, 'binding profile refused')
        try:
            nonce = bytes.fromhex(params['member_nonce'])
        except (ValueError, TypeError):
            raise RpcError(-32023, 'invalid attestation challenge') from None
        if len(nonce) != 32:
            raise RpcError(-32023, 'invalid attestation challenge')
        result = self.risk.attest_hub(nonce + channel.auth_binding)
        if not result:
            raise RpcError(-32023, 'Border attestation unavailable')
        channel.member_challenge = nonce
        return {'hub_attestation': result}

    def _register_member_channel(self, member_id, ch):
        """Track a member's channel; deregister + mark unreachable on close."""
        def _deregister(closed_ch):
            if self.member_channels.get(member_id) is closed_ch:
                self.member_channels.pop(member_id, None)
                self.risk.mark_unreachable(member_id)
                logger.info("iN2N member %s channel closed — deregistered", member_id)
        ch.on_close = _deregister
        if ch.strict:
            from .certs import time_valid
            initial = self.risk.get_member(member_id) or {}
            fingerprint = initial.get('key_fingerprint')
            generation = initial.get('enrollment_generation')
            ch.enrollment_generation = generation
            ch.attestation = 'possession'
            def current():
                member = self.risk.get_member(member_id) or {}
                return (member.get('state') in ('enrolled','active','unreachable')
                        and member.get('key_fingerprint') == fingerprint and bool(fingerprint)
                        and member.get('enrollment_generation') == generation
                        and time_valid(member.get('pinned_key')))
            ch.authority_current = current
            self.observe_transport(ch.registry_id, ch.registry_revision, 'admitted')
        self.member_channels[member_id] = ch
        # H23: task status is pull-only, so a (re)connected member may hold
        # results the Border never fetched. Reconcile them now.
        try:
            t = asyncio.get_running_loop().create_task(self.reconcile_member_tasks(member_id))
            self._reconcile_once.add(t)            # keep a strong ref until done
            t.add_done_callback(self._reconcile_once.discard)
        except RuntimeError:
            pass   # no running loop (sync caller) — the periodic loop covers it

    async def _in2n_on_enroll(self, channel, params):
        """First-time enrollment: verify token + proof-of-possession, pin key."""
        from .internal_channel import _ERR_NOT_TRUSTED, _ERR_NOT_A_BORDER
        from .channel import RpcError
        if not self.risk.is_border():
            raise RpcError(_ERR_NOT_A_BORDER, "this claw is not a Border")
        token = params.get("token", "")
        member_id = params.get("member_id", "")
        cert_pem = params.get("cert_pem", "")
        if getattr(channel, 'strict', False):
            from .certs import time_valid
            if not time_valid(cert_pem):
                raise RpcError(_ERR_NOT_TRUSTED, 'member certificate not time-valid')
        signature = bytes.fromhex(params.get("signature", "") or "")
        # Proof the dialer holds the private key for the cert it presents (FR-013).
        if not self.risk.verify_possession(cert_pem, channel.nonce, signature, getattr(channel, "auth_binding", b"")):
            raise RpcError(_ERR_NOT_TRUSTED, "key possession proof failed")
        try:
            res = self.risk.consume_token(
                token, member_id, cert_pem,
                scope=params.get("scope"),
                runtime_kind=params.get("runtime_kind", "process"),
                display_name=params.get("display_name"),
                transport_binding=params.get("transport_binding", "distributed"),
                installation_id=params.get("installation_id"))
        except ValueError as e:
            # Map the risk-layer sentinel to its wire code: a member_id already
            # pinned to a different key is MEMBER_ID_TAKEN (-32022), distinct
            # from a spent/expired token (-32021). (NCFED -00 §9.3)
            from ..constants import (IN2N_ERR_ENROLL_TOKEN_INVALID,
                                     IN2N_ERR_MEMBER_ID_TAKEN)
            msg = str(e)
            if "TRUSTED" in msg:
                code = _ERR_NOT_TRUSTED
            elif "MEMBER_ID_TAKEN" in msg:
                code = IN2N_ERR_MEMBER_ID_TAKEN
            else:
                code = IN2N_ERR_ENROLL_TOKEN_INVALID
            raise RpcError(code, msg)
        channel.member_id = member_id
        channel.peer_identity = member_id
        channel.trusted = True
        self.risk.verify_member(member_id, self.risk.fingerprint_of(cert_pem))
        self._register_member_channel(member_id, channel)
        self.audit.record(direction="inbound", peer_identity=member_id,
                          target_type="enroll", target_name=member_id,
                          decision="enrolled", outcome="success", channel_kind="in2n")
        logger.info("iN2N member %s enrolled + active", member_id)
        # US2: bootstrap the risk CA trust anchor to the member at enrollment, and
        # (if it challenged us) attest we are the legitimate hub.
        anchor = self.risk.risk_ca_pem() or (self.risk.ensure_risk_ca()[0])
        res = dict(res)
        res["risk_ca"] = anchor
        mnonce = params.get("member_nonce")
        if mnonce:
            attest = self.risk.attest_hub(bytes.fromhex(mnonce) + getattr(channel, "auth_binding", b""))
            if attest:
                res["hub_attestation"] = attest
        return res

    async def _in2n_on_hello(self, channel, params):
        """Reconnect: authenticate against the pinned key (FR-013a)."""
        from .internal_channel import _ERR_NOT_TRUSTED
        from .channel import RpcError
        member_id = params.get("member_id", "")
        fingerprint = params.get("key_fingerprint", "")
        signature = bytes.fromhex(params.get("signature", "") or "")
        mem = self.risk.get_member(member_id)
        if not mem or not mem.get("pinned_key"):
            raise RpcError(_ERR_NOT_TRUSTED, "unknown or unpinned member")
        if getattr(channel, 'strict', False):
            from .certs import time_valid
            if not time_valid(mem['pinned_key']):
                raise RpcError(_ERR_NOT_TRUSTED, 'member certificate not time-valid')
        ok = (mem["key_fingerprint"] == fingerprint
              and self.risk.verify_possession(mem["pinned_key"], channel.nonce, signature, getattr(channel, "auth_binding", b""))
              and self.risk.verify_member(member_id, fingerprint))
        if not ok:
            # FR-022: attribute the failure to its source so a foreign host cannot
            # unpin a healthy member by spraying failing auths.
            src = self._channel_source(channel)
            est = (self.member_channels.get(member_id) and
                   self._channel_source(self.member_channels[member_id]))
            quarantined = self.risk.record_auth_failure(
                member_id, source=src, established_source=est)
            if quarantined:
                self.notify_member_quarantine(member_id)
            raise RpcError(_ERR_NOT_TRUSTED, "pinned-key auth failed")
        channel.member_id = member_id
        channel.peer_identity = member_id
        channel.trusted = True
        self._register_member_channel(member_id, channel)
        result = {"risk": self.risk.get_risk().get("risk_name"), "trusted": True,
                  "member_state": "active"}
        # US2 hub attestation: if the member challenged us with a nonce, prove we
        # are the legitimate hub (CA-signed hub cert + signature over the nonce).
        mnonce = params.get("member_nonce")
        if mnonce:
            attest = self.risk.attest_hub(bytes.fromhex(mnonce) + getattr(channel, "auth_binding", b""))
            if attest:
                result["hub_attestation"] = attest
        return result

    @staticmethod
    def _channel_source(channel) -> Optional[str]:
        """Best-effort remote address of an internal channel, for per-source
        auth-failure accounting (FR-022)."""
        try:
            peer = channel.writer.get_extra_info("peername")
            return f"{peer[0]}:{peer[1]}" if peer else None
        except Exception:
            return None

    async def _in2n_on_member_inventory(self, channel, params):
        """A member advertises its (scoped) capabilities. We already know its
        scope from enrollment; record freshness and ack (no secrets, reused guard)."""
        if channel.member_id:
            from .member_inventory import project_inventory
            inventory = project_inventory(params)
            self.risk.update_health(channel.member_id, inventory_at=time.time(),
                                    inventory=inventory)
            for skill in inventory.get("unavailable_skills") or []:
                logger.warning("iN2N: member %s cannot load scoped skill %s (%s%s); not routing it there",
                               channel.member_id, skill["name"], skill["reason"],
                               "".join(f"; missing {k}: {', '.join(v)}" for k, v in skill["missing"].items()))
        return {"accepted": True}

    # ---- feature 066: edge (phone) connections -------------------------
    # WebSocket transport instead of raw TCP (research D2); same trust model
    # (pinned-key possession over a Border-issued nonce) and same wire method
    # names (in2n/enroll, in2n/hello) as agent-member iN2N enrollment (contract
    # §2) — only consume_token()'s new node_type="edge" argument (T006) and a
    # separate registry (self.edge_channels, T008) distinguish it.

    # ---- member liveness (one definition, used everywhere) --------------

    def member_liveness(self, m) -> dict:
        """The single source of truth for "is this member reachable right now".

        Every caller that reported liveness used to compute it inline, and they
        drifted: three separate call sites checked only `member_channels` and so
        reported every connected PHONE as down (an edge member's channel lives
        in `edge_channels`). Two were fixed in ec7acdd and a third in the
        health_report() fix; this exists so there is no fourth.

        `heartbeat_age_s` is included because `state` alone is genuinely
        misleading on a phone. `state` is written on connect/disconnect, and a
        phone reconnects constantly (82 deregistrations and 94 dial-ins in one
        day on this Border), so two reads seconds apart can honestly disagree —
        which reads to an operator as endpoints contradicting each other. The
        heartbeat age is what actually distinguishes "briefly between sockets"
        from "gone", and without it `state: active` next to a stale heartbeat,
        or `state: unreachable` next to a 20s-old one, both look like lies.
        """
        mid = m["member_id"]
        live = mid in self.member_channels or mid in self.edge_channels
        age = None
        try:
            hb = (json.loads(m["health"]) if m["health"] else {}).get("last_heartbeat")
            if hb:
                age = round(max(0.0, time.time() - float(hb)), 1)
        except (ValueError, TypeError, KeyError):
            age = None
        # Agent members send empty iN2N frames. They do not use the phone's
        # stored health record. Only report an age for the current trusted
        # channel and keep the existing live and routing decisions independent.
        ch = self.member_channels.get(mid)
        stamp = getattr(ch, "last_member_heartbeat_monotonic", None)
        if (isinstance(stamp, (int, float)) and ch.member_id == mid
                and ch.is_border_side and ch.trusted and not ch._closed):
            age = round(max(0.0, time.monotonic() - stamp), 1)
        # A down on-demand (or service-owned) local member is still routable: a
        # route starts it. Without this a caller reads `live: false` as "cannot
        # delegate" (spec 167 live run). Same rule as health_report's will_cold_start.
        start = (not live) and bool(m.get("launch_cmd")) and (
            bool(m.get("on_demand")) or m.get("managed_by") == "service")
        return {"live": live, "heartbeat_age_s": age, "starts_on_route": start}

    # ---- edge (phone) agent-turn budget --------------------------------

    def _edge_ask_timeout(self) -> int:
        """Wall-clock budget for one phone request's agent turn.

        MUST be >= the member `skill_timeout` this turn may delegate into,
        otherwise the parent dies while its own child is still running (see
        _edge_on_ask). Defaults to the member budget plus headroom for the
        Border's own reasoning either side of the delegation.
        """
        override = os.environ.get("N2N_EDGE_ASK_TIMEOUT_S")
        if override:
            try:
                return max(60, int(override))
            except ValueError:
                logger.warning("N2N_EDGE_ASK_TIMEOUT_S=%r is not an int — ignoring", override)
        member_budget = getattr(self.invoker, "skill_timeout", 600)
        return int(member_budget) + self._edge_ask_stall_extension()

    def _edge_ask_stall_extension(self) -> int:
        """Extra seconds granted when a turn is still alive at the stall
        checkpoint. Also the headroom added on top of the member budget."""
        try:
            return max(30, int(os.environ.get("N2N_EDGE_ASK_STALL_EXTENSION_S", "180")))
        except ValueError:
            return 180

    async def _edge_notify_progress(self, member_id: str, task_id: str, text: str):
        """Best-effort progress ping to a phone mid-turn. Never raises: a
        disconnected phone just doesn't get it, and the turn continues."""
        ch = self.edge_channels.get(member_id)
        if not ch:
            return
        try:
            await ch.notify("n2n/edge/task_progress",
                            {"task_id": task_id, "detail": text})
        except Exception as e:
            logger.debug("edge progress notify to %s failed: %s", member_id, e)

    @staticmethod
    def _edge_replay_settle_s() -> float:
        """How long to let a freshly-connected phone settle before dispatching
        queued content to it, and how long to wait before the single retry."""
        try:
            return max(0.0, float(os.environ.get("N2N_EDGE_REPLAY_SETTLE_S", "3.0")))
        except ValueError:
            return 3.0

    def _register_edge_channel(self, member_id, ch):
        """Track an edge node's channel; deregister on close and start its
        Border-driven heartbeat loop (T011) — the BASE_FLOOR-equivalent
        health-monitoring guarantee for a member that never runs a skill
        (D5/T010)."""
        member=self.risk.get_member(member_id)
        if member:
            ch.owner_generation = member['key_fingerprint']
            ch.enrollment_generation = member['enrollment_generation']
            from .certs import time_valid
            fingerprint, generation = member['key_fingerprint'], member['enrollment_generation']
            def current():
                active = self.risk.get_member(member_id) or {}
                return (active.get('state') in ('enrolled', 'active', 'unreachable')
                        and active.get('node_type') == 'edge' and bool(fingerprint)
                        and active.get('key_fingerprint') == fingerprint
                        and active.get('enrollment_generation') == generation
                        and time_valid(active.get('pinned_key')))
            ch.authority_current = current
        def _deregister(closed_ch):
            if self.edge_channels.get(member_id) is closed_ch:
                self.edge_channels.pop(member_id, None)
                self.risk.mark_unreachable(member_id)
                logger.info("Edge node %s channel closed — deregistered", member_id)
        ch.on_close = _deregister
        self.edge_channels[member_id] = ch
        asyncio.create_task(self._edge_heartbeat_loop(member_id, ch))
        if not self.protected_enabled:
            asyncio.create_task(self._flush_edge_queue(member_id, ch))

    async def _flush_edge_queue(self, member_id: str, ch):
        """Replay anything that piled up while this device was unreachable.

        Oldest-first, and only while this same channel is still the live one —
        a phone that drops mid-replay keeps the rest of its backlog for the
        next connect rather than losing it. Delivery failures deliberately do
        NOT delete the row; they bump `attempts` and stop, because the common
        cause is the socket dying again (iOS backgrounding), which is exactly
        the case the queue exists to survive.
        """
        pending = self.edge_queue.pending(member_id)
        if not pending:
            return
        # Let the client finish wiring its handlers before dispatching. Measured
        # 2026-08-10: the Border accepted at 13:57:10.566 and dispatched the
        # replay 86ms later, and that call timed out after the full 30s — while
        # ordinary n2n/edge/message pushes on the SAME connection succeeded at
        # 14:26 and 14:44, and n2n/edge/heartbeat was answered throughout the
        # 59-minute session. The app was alive; the replay simply arrived before
        # it was listening. Firing immediately on channel registration was the
        # bug, not the device.
        await asyncio.sleep(self._edge_replay_settle_s())
        if self.edge_channels.get(member_id) is not ch or ch._closed:
            return
        logger.info("Replaying %d queued message(s) to edge node %s",
                    len(pending), member_id)
        for item in pending:
            if self.edge_channels.get(member_id) is not ch or ch._closed:
                logger.info("Edge node %s went away mid-replay — %d message(s) "
                            "stay queued", member_id, self.edge_queue.depth(member_id))
                return
            payload = dict(item["payload"])
            # Mark the replay so the phone can render it as history rather than
            # as something that just happened.
            payload["replayed"] = True
            payload["queued_at"] = item["enqueued_at"]
            try:
                await ch.call("n2n/edge/message", payload, timeout=30.0)
                self.edge_queue.mark_delivered(item["queue_id"])
                continue
            except Exception as e:
                first_error = e
            # One retry before giving up on this connection. A single timeout is
            # usually the client not being ready yet, not a dead device — and
            # abandoning the whole backlog on one miss meant a phone that stayed
            # connected for an hour still never received its queued content.
            self.edge_queue.bump_attempt(item["queue_id"])
            if self.edge_channels.get(member_id) is not ch or ch._closed:
                logger.info("Edge node %s went away after a failed replay — "
                            "%d message(s) stay queued", member_id,
                            self.edge_queue.depth(member_id))
                return
            logger.info("Replay to %s failed (%s) — retrying once",
                        member_id, first_error)
            await asyncio.sleep(self._edge_replay_settle_s())
            if self.edge_channels.get(member_id) is not ch or ch._closed:
                return
            try:
                await ch.call("n2n/edge/message", payload, timeout=30.0)
                self.edge_queue.mark_delivered(item["queue_id"])
            except Exception as e:
                self.edge_queue.bump_attempt(item["queue_id"])
                logger.warning("Queued replay to %s failed twice (%s) — %d "
                               "message(s) stay queued for the next connect",
                               member_id, e, self.edge_queue.depth(member_id))
                return
        self.audit.record(direction="outbound", peer_identity=member_id,
                          target_type="edge_push", target_name="queue_replay",
                          decision="pushed", outcome="success", channel_kind="in2n")

    async def _edge_heartbeat_once(self, member_id: str, ch) -> bool:
        """One heartbeat check (contract §4): call n2n/edge/heartbeat on the
        connected phone and record liveness in member.health, exactly as
        member_heartbeat does for agent members. This is the entire
        BASE_FLOOR-equivalent guarantee (D5/T010) for a node_type='edge'
        member with zero skills delivered — extracted from the loop below so
        it's directly callable/testable without waiting on real timers."""
        try:
            await ch.call("n2n/edge/heartbeat", {})
            if not getattr(self, 'ha_runtime', None):
                self.risk.update_health(member_id, last_heartbeat=time.time())
            return True
        except Exception as e:
            logger.warning("Edge node %s: heartbeat failed (%s)", member_id, e)
            return False

    async def _edge_heartbeat_loop(self, member_id, ch):
        """Border-initiated heartbeat (contract §4): periodically run
        _edge_heartbeat_once; after NCFED_HEARTBEAT_MISS_LIMIT consecutive
        misses, closes the channel (which deregisters it and marks the
        member unreachable, US3/SC-006). Reuses the same interval/miss-limit
        as eN2N/iN2N channel liveness (NCFED_HEARTBEAT_INTERVAL/_MISS_LIMIT)
        so there is one heartbeat-miss window across the whole daemon, not a
        second constant to keep in sync."""
        from ..constants import NCFED_HEARTBEAT_INTERVAL, NCFED_HEARTBEAT_MISS_LIMIT
        misses = 0
        while self.edge_channels.get(member_id) is ch and not ch._closed:
            await asyncio.sleep(NCFED_HEARTBEAT_INTERVAL)
            if self.edge_channels.get(member_id) is not ch or ch._closed:
                break
            if await self._edge_heartbeat_once(member_id, ch):
                misses = 0
            else:
                misses += 1
                if misses >= NCFED_HEARTBEAT_MISS_LIMIT:
                    await ch.close()
                    break

    async def push_to_edge(self, member_id: str, content: dict, timeout: float = 30.0) -> dict:
        """Explicitly push content to a connected edge node (US2/FR-008),
        mirroring delegate_to_member()'s existing call-out shape (D8). Called
        ONLY from an explicit operator/agent action (n2n_notify_phone → the
        daemon's POST /n2n/edge/push route) — there is no other code path
        that calls this, so no ordinary channel traffic is ever mirrored to
        a phone. Raises ValueError if the edge node is not currently
        connected; the caller (the HTTP route) is responsible for the
        platform push-notification fallback (FR-011, US3)."""
        ch = self.edge_channels.get(member_id)
        if not ch:
            raise ValueError(f"edge node {member_id} not connected")
        result = await ch.call("n2n/edge/message", content, timeout=timeout)
        # Audit every explicit push (Constitution IV) so the HUD/operator can
        # see recent phone deliveries via the existing /n2n/audit query,
        # exactly like every other iN2N action.
        self.audit.record(direction="outbound", peer_identity=member_id,
                          target_type="edge_push", target_name=content.get("content_type"),
                          decision="pushed", outcome="success", channel_kind="in2n")
        return result

    async def edge_self_status(self, member_id: str, timeout: float = 30.0) -> dict:
        """On-demand self-status (contract §4) — the edge-node analogue of
        member_report_audit, scoped to what's meaningful for a device rather
        than a process."""
        ch = self.edge_channels.get(member_id)
        if not ch:
            raise ValueError(f"edge node {member_id} not connected")
        status = await ch.call("n2n/edge/self_status", {}, timeout=timeout)
        self.risk.update_health(member_id, self_status=status, self_status_at=time.time())
        return status

    async def accept_edge_ws(self, ws):
        """Border side: a phone dialed our edge WS listener. Challenge it with
        a nonce (the WS-transport equivalent of send_border_preamble's raw
        IN2N_MAGIC+nonce for agent members — WS has no bytes-before-the-
        protocol channel, so the challenge is the first JSON-RPC notification),
        then run an EdgeChannel; it authenticates via in2n/enroll (first time)
        or in2n/hello (pinned-key proof)."""
        from .edge import EdgeChannel
        nonce = secrets.token_bytes(IN2N_NONCE_SIZE)
        ch = EdgeChannel(ws, local_identity=self.local_identity,
                         handlers=self._edge_border_handlers, strict_messages=self.protected_enabled)
        ch.nonce = nonce
        if getattr(self, 'ha_runtime', None):
            from .ha.edge_service import challenge
            challenge_value = await challenge(self, ch)
        else:
            challenge_value = {"nonce": nonce.hex()}
        await ch.notify("n2n/edge/challenge", challenge_value)
        await ch.start()
        logger.info("Accepted edge WS dial-in (awaiting device auth)")
        if ch._read_task:
            await ch._read_task

    async def _edge_on_enroll(self, channel, params):
        """First-time edge enrollment: verify possession + consume the token
        with node_type='edge' (T006/D9) so the resulting member row carries no
        BASE_FLOOR skill names (D5/T010) — the edge node satisfies that
        guarantee via n2n/edge/heartbeat + n2n/edge/self_status instead."""
        # Edge Border: the host parent device's login travels only in this request; strip it before anything else sees params.
        params = dict(params)
        supplied_host_login = params.pop('host_login', None)
        if getattr(self, 'ha_runtime', None):
            if self._host_login_policy().required:     # never fail open: the HA enrollment path has no host-login step
                from .edge import RpcError
                raise RpcError(-32023, "host-login enrollment is not available on an HA cluster Border",
                               {'admission': 'not_enrolled', 'host_login_code': 'host_login_unavailable'})
            from .ha.edge_service import authenticate
            return await authenticate(self, channel, params, enroll=True)
        from .internal_channel import _ERR_NOT_TRUSTED, _ERR_NOT_A_BORDER
        from .edge import RpcError
        if not self.risk.is_border():
            raise RpcError(_ERR_NOT_A_BORDER, "this claw is not a Border")
        if channel.trusted:
            raise RpcError(_ERR_NOT_TRUSTED, "edge channel already authenticated")
        expected_installation = params.get('installation_id')
        if ((self.protected_enabled or expected_installation is not None)
                and expected_installation != self.runtime.installation):
            raise RpcError(_ERR_NOT_TRUSTED, 'installation changed')
        token = params.get("token", "")
        import hashlib
        from .mobile_enrollment import endpoint
        from .protected_contract import ProtectedError
        offer = self.manager._conn.execute(
            'SELECT * FROM mobile_enrollment_offer WHERE token_hash=?',
            (hashlib.sha256(token.encode()).hexdigest(),)).fetchone() if isinstance(token, str) else None
        if self.protected_enabled and offer is None:
            raise RpcError(_ERR_NOT_TRUSTED, 'scoped device offer required')
        if offer is not None:
            try:
                if json.loads(offer['endpoint_json']) != endpoint(self):
                    raise RpcError(_ERR_NOT_TRUSTED, 'device endpoint changed')
            except ProtectedError:
                raise RpcError(_ERR_NOT_TRUSTED, 'device endpoint unavailable') from None
        member_id = params.get("member_id", "")
        cert_pem = params.get("cert_pem", "")
        signature = bytes.fromhex(params.get("signature", "") or "")
        from .certs import time_valid
        if not time_valid(cert_pem) or not self.risk.verify_possession(cert_pem, channel.nonce, signature):
            raise RpcError(_ERR_NOT_TRUSTED, "key possession proof failed")
        host_login = await self._edge_check_host_login(channel, token, supplied_host_login)
        try:
            res = self.risk.consume_token(
                token, member_id, cert_pem,
                scope=[],
                runtime_kind=params.get("runtime_kind", "mobile"),
                display_name=params.get("display_name"),
                transport_binding="edge-ws",
                node_type="edge", installation_id=expected_installation, host_login=host_login)
        except ValueError as e:
            from ..constants import IN2N_ERR_ENROLL_TOKEN_INVALID, IN2N_ERR_MEMBER_ID_TAKEN
            msg = str(e)
            if "TRUSTED" in msg:
                code = _ERR_NOT_TRUSTED
            elif "MEMBER_ID_TAKEN" in msg:
                code = IN2N_ERR_MEMBER_ID_TAKEN
            else:
                code = IN2N_ERR_ENROLL_TOKEN_INVALID
            # consume_token has rolled back. Only absence of this exact member
            # proves no enrollment; a retained row (even removed) remains unknown.
            data = None
            if self.risk.get_member(member_id) is None:
                data = {'admission': 'not_enrolled', 'code': 'enrollment_refused', 'status': 400,
                        'member_id': member_id, 'key_fingerprint': self.risk.fingerprint_of(cert_pem)}
            raise RpcError(code, msg, data)
        channel.member_id = member_id
        channel.peer_identity = member_id
        channel.trusted = True
        self.risk.verify_member(member_id, self.risk.fingerprint_of(cert_pem))
        self._register_edge_channel(member_id, channel)
        self.audit.record(direction="inbound", peer_identity=member_id,
                          target_type="enroll", target_name=member_id,
                          decision="enrolled", outcome="success", channel_kind="in2n")
        logger.info("Edge node %s enrolled + active — confirm fingerprint out of band: %s",
                   member_id, res.get("enroll_fingerprint"))
        return {**res,'border':self._edge_border_capabilities(channel)}

    def _host_login_policy(self):
        """Edge Border host-parent-device sign-in policy (host_login.py). Built once from the environment; tests inject their own."""
        policy = getattr(self, 'host_login_policy', None)
        if policy is None:
            from .host_login import HostLogin
            policy = self.host_login_policy = HostLogin.from_env()
        return policy

    async def _edge_check_host_login(self, channel, token, supplied):
        """Return (username, privilege) when the phone's host login verified, None when the policy is off. Raises RpcError with
        data.host_login_code when required and missing/wrong/locked. The switch is only contacted for a still-usable token (so
        the Border is no password oracle without a live token) and never for a locked-out source. The password is not logged."""
        policy = self._host_login_policy()
        if not policy.required:
            return None
        from .edge import RpcError
        from .internal_channel import _ERR_NOT_TRUSTED
        from .host_login import HostLoginError
        if not self.risk.token_usable(token):
            return None     # consume_token refuses it with the usual token error; the switch is not touched
        address = getattr(channel.ws, 'remote_address', None)
        source = str(address[0]) if address else '?'
        import hashlib
        token_key = hashlib.sha256(token.encode()).hexdigest()
        try:
            user, privilege = await asyncio.to_thread(policy.check, supplied, source=source, token_key=token_key)
        except HostLoginError as exc:
            self.audit.record(direction="inbound", peer_identity=source, target_type="enroll_host_login",
                              target_name="edge", decision=exc.code, outcome="refused", channel_kind="in2n")
            raise RpcError(_ERR_NOT_TRUSTED, exc.message, {'admission': 'not_enrolled', 'host_login_code': exc.code}) from None
        self.audit.record(direction="inbound", peer_identity=source, target_type="enroll_host_login",
                          target_name=user, decision=f"host_login_ok_priv{privilege}", outcome="success", channel_kind="in2n")
        return user, privilege

    def push_signer(self):
        """Spec 211 F-022: this Border's push-signing key (created once under
        keys/push/). Its public half reaches the phone only inside the
        authenticated edge-WS reply, as `border.push_signing`."""
        signer = getattr(self, '_push_signer', None)
        if signer is None:
            from . import certs
            from .push_notify import PushSigner
            signer = PushSigner.load_or_create(certs.keys_dir(str(self.manager.base_dir)))
            self._push_signer = signer
        return signer

    def _edge_border_capabilities(self, channel=None):
        # Called unbound on stand-in services by HA tests; resolve via the class.
        result = FederationService._edge_border_capabilities_core(self, channel)
        try:
            result['push_signing'] = FederationService.push_signer(self).descriptor()
        except Exception as exc:
            # Pushes are then refused at send time; the live channel and replay
            # still deliver everything (spec 106).
            logger.warning("push-signing key unavailable: %s", exc)
        return result

    def _edge_border_capabilities_core(self, channel=None):
        if getattr(self, 'ha_runtime', None):
            from .ha.edge_service import capabilities
            return capabilities(self, channel)
        if self.protected_enabled:
            # Edge enrollment never grants the separate HTTPS owner authority.
            # The protected profile refuses legacy Ask; do not advertise it.
            capabilities = {'text': False, 'voice_text': False, 'attachments': False,
                            'task_outcomes_v1': False, 'request_recovery': False}
            if channel is not None:
                from .protected_device import DeviceAuthority
                from .mobile_enrollment import endpoint, https_origin, MOBILE_METHODS
                capabilities['protected_operations'] = {
                    'schema': 1, 'installation_id': self.runtime.installation,
                    'origin': https_origin(endpoint(self)), 'methods': list(MOBILE_METHODS),
                    'principal': DeviceAuthority(self, channel).principal()}
            return {'installation_id': self.runtime.installation,
                    'harness': self.inventory._harness_card(), 'model': None,
                    'capabilities': capabilities,
                    'qualified_targets': [], 'minimum_mobile_version': None}
        from .member_inventory import _name
        return {'installation_id': self.runtime.installation, 'harness':self.inventory._harness_card(),'model':_name(self.inventory._local_primary_model()),
                'capabilities':{'text':True,'voice_text':True,'attachments':self.runtime.kind!='hermes',
                    'task_outcomes_v1':True,'request_recovery':True},
                'qualified_targets':['subnet-calculator'] if self.runtime.kind=='hermes' else None,
                'minimum_mobile_version':'1.0.3+6' if self.runtime.kind=='hermes' else None}

    async def _edge_on_hello(self, channel, params):
        """Reconnect: authenticate against the pinned key, mirroring
        _in2n_on_hello, but additionally refuses a non-edge member_id
        (defense in depth — an agent member's credentials must never grant
        access to the phone-facing listener, even though EdgeChannel's own
        handler map already excludes every method an agent identity could
        otherwise reach, FR-012)."""
        if getattr(self, 'ha_runtime', None):
            from .ha.edge_service import authenticate
            return await authenticate(self, channel, params, enroll=False)
        from .internal_channel import _ERR_NOT_TRUSTED
        from .edge import RpcError
        if channel.trusted:
            raise RpcError(_ERR_NOT_TRUSTED, "edge channel already authenticated")
        expected_installation = params.get('installation_id')
        if ((self.protected_enabled or expected_installation is not None)
                and expected_installation != self.runtime.installation):
            raise RpcError(_ERR_NOT_TRUSTED, 'installation changed')
        member_id = params.get("member_id", "")
        fingerprint = params.get("key_fingerprint", "")
        signature = bytes.fromhex(params.get("signature", "") or "")
        mem = self.risk.get_member(member_id)
        if self.protected_enabled and mem and mem.get('installation_id') != self.runtime.installation:
            raise RpcError(_ERR_NOT_TRUSTED, 'device installation changed')
        if not mem or not mem.get("pinned_key") or mem.get("node_type") != "edge":
            raise RpcError(_ERR_NOT_TRUSTED, "unknown or unpinned edge node")
        from .certs import time_valid
        ok = (time_valid(mem['pinned_key']) and mem["key_fingerprint"] == fingerprint
              and self.risk.verify_possession(mem["pinned_key"], channel.nonce, signature)
              and self.risk.verify_member(member_id, fingerprint))
        if not ok:
            src = self._edge_channel_source(channel)
            est = (self.edge_channels.get(member_id) and
                   self._edge_channel_source(self.edge_channels[member_id]))
            quarantined = self.risk.record_auth_failure(
                member_id, source=src, established_source=est)
            if quarantined:
                self.notify_member_quarantine(member_id)
            raise RpcError(_ERR_NOT_TRUSTED, "pinned-key auth failed")
        channel.member_id = member_id
        channel.peer_identity = member_id
        channel.trusted = True
        self._register_edge_channel(member_id, channel)
        # Spec 106: a successful reconnect used to log NOTHING, so the journal
        # showed "Accepted edge WS dial-in (awaiting device auth)" followed by a
        # channel close with nothing in between — indistinguishable from an auth
        # that never completed. A phone that authenticates and drops seconds
        # later (iOS suspending a backgrounded socket) is a real, recurring
        # state, and diagnosing it needs both ends of the channel's life
        # recorded. The queue depth is here because it decides whether the
        # replay that follows has anything to send.
        logger.info("Edge node %s authenticated (source=%s, %d queued)",
                    member_id, self._edge_channel_source(channel),
                    self.edge_queue.depth(member_id))
        return {"risk": self.risk.get_risk().get("risk_name"), "trusted": True,
               "member_state": "active",'border':self._edge_border_capabilities(channel)}

    async def _edge_bind_handler(self, channel, params):
        """Spec 209 FR-003 / A-05: bind this pinned phone to the ticket's named account."""
        from .protected_contract import ProtectedError, exact, require
        from .edge import RpcError as EdgeRpcError
        try:
            exact(params, 'installation_id ticket')
            require(params['installation_id'] == self.runtime.installation, 'installation_changed', 409)
            if getattr(self, 'ha_runtime', None):
                from .ha.edge_service import bind_request
                return await bind_request(self, channel, params['ticket'])
            from .protected_device import DeviceAuthority
            authority = DeviceAuthority(self, channel)   # the live, pinned, current-generation channel
            _, member_id, fingerprint, generation = authority._binding
            ops = self.protected_operations
            local = getattr(getattr(ops, 'owner', None), 'local', None)
            require(not getattr(ops, 'open_lab', False) and hasattr(local, 'bind_device'),
                    'device_binding_unavailable', 404)
            result = await asyncio.to_thread(local.bind_device, params['ticket'], member_id, fingerprint, generation)
            require(authority._current() == authority._binding, 'device_authority_changed', 403)
            return result
        except ProtectedError as exc:
            raise EdgeRpcError(-32000, 'Protected device request refused',
                               {'code': exc.code, 'status': exc.status}) from None

    async def _edge_unbind_handler(self, channel, params):
        """Spec 209 CLI-04: this pinned phone ends its own binding (Remove this device)."""
        from .protected_contract import ProtectedError, exact, require
        from .edge import RpcError as EdgeRpcError
        try:
            exact(params, 'installation_id')
            require(params['installation_id'] == self.runtime.installation, 'installation_changed', 409)
            if getattr(self, 'ha_runtime', None):
                from .ha.edge_service import unbind_request
                return await unbind_request(self, channel)
            from .protected_device import DeviceAuthority
            authority = DeviceAuthority(self, channel)
            _, member_id, fingerprint, generation = authority._binding
            ops = self.protected_operations
            local = getattr(getattr(ops, 'owner', None), 'local', None)
            require(not getattr(ops, 'open_lab', False) and hasattr(local, 'unbind_device'),
                    'device_binding_unavailable', 404)
            return await asyncio.to_thread(local.unbind_device, member_id, fingerprint, generation)
        except ProtectedError as exc:
            raise EdgeRpcError(-32000, 'Protected device request refused',
                               {'code': exc.code, 'status': exc.status}) from None

    def _edge_protected_handler(self, action):
        async def handle(channel, params):
            from .protected_contract import ProtectedError, exact, require
            from .protected_device import DeviceAuthority
            from .edge import RpcError as EdgeRpcError
            forwarded = False
            try:
                if getattr(self, 'ha_runtime', None):
                    from .ha.edge_service import protected_request
                    forwarded = True
                    return await protected_request(self, action, channel, params)
                fields = {'combined_prepare': 'client_nonce children', 'combined_cancel': 'parent_id',
                          'combined_status': 'parent_id' if isinstance(params, dict) and 'parent_id' in params else 'client_nonce',
                          'catalog': '', 'prepare': 'client_nonce catalog_revision member_id model_profile_id tool arguments',
                          # Spec 209 FR-034: an optional client-asserted confirmation method, validated by `decision`.
                          'decision': 'operation_id revision review_digest decision' + (' confirmation_method' if isinstance(params, dict) and 'confirmation_method' in params else ''), 'reconcile': 'operation_id',
                          'status': 'operation_id' if isinstance(params, dict) and 'operation_id' in params else 'client_nonce'}
                exact(params, 'installation_id' + (' ' + fields[action] if fields[action] else ''))
                require(params['installation_id'] == self.runtime.installation, 'installation_changed', 409)
                authority = DeviceAuthority(self, channel)
                args = {key: value for key, value in params.items() if key != 'installation_id'}
                # A caller cannot forge the native authority through JSON. The
                # existing service rechecks this same channel after every await.
                forwarded = True
                result = await getattr(self.protected_operations, action)(dict(args, auth_context=authority))
                if isinstance(result, dict) and 'allowed_actions' in result:
                    result = dict(result, allowed_actions=[a for a in result['allowed_actions'] if a != 'revoke'])
                if action.startswith('combined_') and isinstance(result, dict) and isinstance(result.get('children'), list):
                    result = dict(result, children=[dict(child, allowed_actions=[a for a in child['allowed_actions'] if a != 'revoke'])
                        for child in result['children']])
                return result
            except ProtectedError as exc:
                data = {'code': exc.code, 'status': exc.status}
                if action in ('prepare', 'combined_prepare') and not forwarded:
                    data['admission'] = 'not_submitted'
                raise EdgeRpcError(-32000, 'Protected device request refused', data) from None
        return handle

    @staticmethod
    def _edge_channel_source(channel) -> Optional[str]:
        """Best-effort remote address of an edge (WebSocket) channel."""
        try:
            addr = channel.ws.remote_address
            return f"{addr[0]}:{addr[1]}" if addr else None
        except Exception:
            return None

    async def _edge_on_register_push(self, channel, params):
        """An enrolled, connected edge node registers its platform push
        token (US3/T031) so push_to_edge's fallback can reach it while
        disconnected — called once after the app obtains an FCM/APNs token,
        and again whenever the platform rotates it."""
        from .edge import RpcError
        if not channel.trusted or not channel.member_id:
            raise RpcError(-32023, "edge node not authenticated")
        platform = params.get("platform", "")
        token = params.get("token", "")
        if not token:
            raise RpcError(-32602, "token required")
        try:
            self.risk.register_push(channel.member_id, platform, token)
        except ValueError as e:
            raise RpcError(-32602, str(e))
        return {"registered": True}

    async def _edge_on_register_capabilities(self, channel, params):
        """An enrolled, connected edge node declares which capture types it
        currently allows (feature 068, US3/FR-007a) — written into the SAME
        member.scope column RiskRouter already reads (research D1); a type
        omitted here is invisible to routing entirely, not merely refused."""
        from .edge import RpcError
        if not channel.trusted or not channel.member_id:
            raise RpcError(-32023, "edge node not authenticated")
        capabilities = params.get("capabilities", [])
        try:
            self.risk.set_capture_capabilities(channel.member_id, capabilities)
        except ValueError as e:
            raise RpcError(-32602, str(e))
        return {"registered": True}

    async def _edge_on_approval_resolve(self, channel, params):
        """The phone (or an Apple Watch relaying through it, feature 072)
        resolves a pushed approval. Calls the EXISTING
        Authorizer.resolve_approval() unchanged (research D6) -- no
        biometric/passcode proof travels over the wire; the Border trusts
        the phone's report the same way it trusts any other edge-node action
        (research D7). The existing 'first resolution wins' behavior
        (resolve_approval's WHERE status='pending' clause) applies unmodified
        if the CLI/HTTP path resolved it first.

        `confirmation_method` (feature 072, research D4) is optional and
        defaults to "biometric" -- the phone's own approvals_screen.dart
        never sends this field, so that default preserves today's exact
        behavior byte-for-byte. A watch-relayed resolution sends
        "watch_passcode" explicitly, since no biometric sensor exists there;
        recording that accurately (never as "biometric") is the whole point
        of this field existing."""
        from .edge import RpcError
        if not channel.trusted or not channel.member_id:
            raise RpcError(-32023, "edge node not authenticated")
        approval_id = params.get("approval_id")
        action = params.get("action")
        if approval_id is None or action not in ("approve", "deny"):
            raise RpcError(-32602, "approval_id and action ('approve'|'deny') required")
        member = self.risk.get_member(channel.member_id)
        privilege = member.get('host_login_privilege') if member else None
        if privilege is not None and privilege < 15:
            # Enrolled with a host-parent-device account below privilege 15: ask-only, may not resolve approvals.
            raise RpcError(-32023, "this phone was enrolled with a switch account below privilege 15; approvals need privilege 15")
        confirmation_method = params.get("confirmation_method", "biometric")
        # Spec 209 CLI-03: client-asserted and recorded as such; only known methods are accepted.
        if confirmation_method not in ("biometric", "passcode", "watch_passcode"):
            raise RpcError(-32602, "confirmation_method must be biometric, passcode or watch_passcode")
        result = self.authz.resolve_approval(int(approval_id), action, via=confirmation_method)
        if not result["resolved"]:
            raise RpcError(-32602, "approval expired or unknown; start a new invocation")
        # already_resolved (073/FR-005, research D6): additive field -- a
        # caller that only checks "resolved" sees identical behavior to
        # before this existed.
        return {
            "approval_id": approval_id,
            "resolved": True,
            "already_resolved": result["already_resolved"],
        }

    async def _edge_on_approvals_list(self, channel, params):
        """Live count of currently-pending approvals for `PendingApprovalsIntent`
        (spec 111, US2, research.md R3). Calls the EXISTING
        `Authorizer.pending_approvals()` unchanged — risk-wide, not filtered by
        `channel.member_id`, matching this system's existing single-approver-
        per-risk model (the same assumption `push_to_edge` already makes for
        approval delivery). Deliberately NOT served from `EdgeQueue` replay or
        any push-accumulated cache: an approval already delivered once to an
        earlier connection but still unresolved would silently be missed by
        either, which would violate FR-006's "live... not a stale/cached
        value" requirement (research.md R3)."""
        from .edge import RpcError
        if not channel.trusted or not channel.member_id:
            raise RpcError(-32023, "edge node not authenticated")
        return {"count": len(self.authz.pending_approvals())}

    async def _edge_on_ask(self, channel, params):
        from .channel import RpcError
        if getattr(self, 'protected_enabled', False):
            raise RpcError(-32023, 'protected operation approval required')
        """Phone asks the Border something (feature 067, US1/US2/US3): create
        a delegated_task (feature 053, TaskManager) and run a real agent turn
        in the background via gateway.run_agent_turn(), mirroring
        _in2n_member_submit's task-creation shape (not its embedded-mode
        execution — this runs in gateway mode, like chat.py's peer-chat path).

        untrusted=False (the default): a phone request is the OPERATOR'S OWN
        device (FR-002's operator-extension trust model — the same unchecked
        local access Slack/CLI/TUI already have), NOT external eN2N peer
        input. Do not copy chat.py's untrusted=True unconditionally here.

        The agent's own existing tool-using behavior (n2n_route/n2n_delegate/
        n2n_invoke) decides whether to answer directly, delegate to an
        in-risk member, or route over eN2N -- no branching logic exists here
        for that (research D3); this handler's only job is getting the
        phone's text into an agent turn and the answer back out."""
        from .edge import RpcError
        if not channel.trusted or not channel.member_id:
            raise RpcError(-32023, "edge node not authenticated")
        text = params.get("text", "")
        # feature 068 (US2/research D3): a capture may stand alone with no
        # accompanying text (FR-005) -- text is required only in the
        # ABSENCE of an attachment.
        attachment = params.get("attachment")
        # spec 117 (Pass 3, FR-003): an optional marker, currently only ever
        # sent as "voice" by the phone's Siri headless path. Forwarded
        # as-is to run_agent_turn() below -- no validation needed here,
        # since run_agent_turn's own _normalize_origin() (spec 116) already
        # treats anything it doesn't recognize as None.
        origin = params.get("origin")
        if not isinstance(text,str) or len(text.encode())>65536:raise RpcError(-32602,'text exceeds the supported limit')
        if self.runtime.kind=='hermes' and attachment is not None:
            raise RpcError(-32602,'capability_unsupported: photo/video attachments are unavailable on this Hermes Border. Send text or a voice transcription.')
        if not text and not attachment:
            raise RpcError(-32602, "text or attachment required")
        member_id = channel.member_id
        generation=getattr(channel,'owner_generation',None)
        member=self.risk.get_member(member_id)
        if self.runtime.kind=='hermes' and (not member or member['node_type']!='edge' or not generation or member['key_fingerprint']!=generation or member['state'] in ('removed','quarantined')):
            raise RpcError(-32023,'current enrolled device ownership required')
        conversation=params.get('conversation_id','mobile')
        if not isinstance(conversation,str) or not 1<=len(conversation)<=128:raise RpcError(-32602,'invalid conversation id')
        features=params.get('client_capabilities',[])
        features=['task_outcomes_v1'] if isinstance(features,list) and 'task_outcomes_v1' in features else []
        task_id = self.tasks.create(direction="inbound", peer_identity=member_id,
                                    target_type="edge_ask", target_name="ask",
                                    input_text=text,client_request=params.get('request_id'),owner_generation=generation,client_features=features,
                                    request_payload={'origin':'voice' if origin=='voice' else None,'attachment':attachment,'conversation':conversation})
        if task_id in self.tasks._workers or self.tasks.status(task_id)['state']!='submitted':return {'task_id':task_id}

        async def worker(progress):
            from .gateway import run_agent_turn
            progress("asking the agent")
            prompt = text
            message_file = None
            if attachment:
                content_type = attachment.get("content_type", "image")
                content = attachment.get("content", "")
                if not prompt:
                    prompt = f"[Operator sent a {content_type} capture with no additional text]"
                # A capture can be large enough (up to NCFED's 16 MiB
                # aggregate bound, FR-005a) to exceed a safe CLI-argument
                # length -- fold it into a file and use --message-file
                # (research D3/gateway.py), never a raw CLI argument.
                import tempfile
                fd, message_file = tempfile.mkstemp(suffix=".txt", prefix="netclaw-capture-")
                with os.fdopen(fd, "w") as f:
                    f.write(f"{prompt}\n\n[Attached {content_type}, base64-encoded]\n{content}\n")
            try:
                # openclaw agent's --session-id/--session-key rejects a
                # value containing "/" ("Invalid session ID") -- every
                # edge member_id is risk-scoped ("risk/<label>") and always
                # contains one, so it must be sanitized here, unlike peer/
                # skill identifiers elsewhere in this file which never do.
                session_key = "n2n-edge-" + member_id.replace("/", "_")

                # A phone request routinely delegates to an in-risk member,
                # and that member's own agent turn gets `skill_timeout`
                # (default 600s). Passing no timeout here inherited
                # run_agent_turn's 300s default, so the INNER budget was twice
                # the OUTER one: a delegating request was allowed to outlive
                # the request that started it, and the phone's turn was killed
                # while its own delegation was still legitimately running.
                #
                # Observed twice on a real device (2026-07-26): identical CML
                # questions failed at exactly 300s while their `cml-node-
                # operations` delegation completed *afterwards* — the work
                # succeeded and the answer had nowhere to land. A third,
                # warm-cache run finished in 114s and looked fine, which is the
                # worst failure profile: it passes on a retry and fails cold.
                #
                # The phone's budget must therefore always be >= the member
                # budget it may have to wait on.
                timeout_s = self._edge_ask_timeout()
                execution=None
                if self.runtime.kind=='hermes':
                    from .execution import conversation_id
                    session_key=conversation_id(self.runtime.installation,member_id+':'+generation,conversation)
                    def current(_):
                        current_member=self.risk.get_member(member_id)
                        task=self.tasks.status(task_id)
                        return bool(current_member and current_member['key_fingerprint']==generation and current_member['node_type']=='edge'
                            and current_member['state'] not in ('removed','quarantined') and task['state'] in ('submitted','working') and not task.get('cancel_requested'))
                    execution=self.execution_context(requester='edge:'+member_id+':'+generation,origin='operator',request=task_id,conversation=session_key,
                        target_type='edge_ask',target='ask',prompt=prompt,profile='operator',authorize=current,task_id=task_id,
                        timeout_s=timeout_s,presentation_origin=origin)
                    execution['progress']=lambda detail: asyncio.create_task(self._edge_notify_progress(member_id,task_id,detail))

                def on_stall(waited_s):
                    # The turn is alive but slow. Tell the phone rather than
                    # leaving it on a silent spinner, and extend instead of
                    # dying on a blind deadline. Scheduled, not awaited:
                    # run_agent_turn calls on_stall synchronously.
                    self.tasks._set(task_id, progress="still working…")
                    asyncio.create_task(self._edge_notify_progress(
                        member_id, task_id,
                        f"Still working on this — {int(waited_s)}s so far."))
                    return self._edge_ask_stall_extension()

                output, tokens = await run_agent_turn(
                    prompt, session_key=session_key, untrusted=False,
                    message_file=message_file,
                    timeout_s=timeout_s, on_stall=on_stall,
                    on_wake=lambda: (self.tasks._set(task_id, progress="I was asleep - waking up now, I will respond shortly."),
                                     asyncio.create_task(self._edge_notify_progress(
                                         member_id, task_id, "I was asleep. I'm waking up and will respond shortly."))),
                    origin=origin,**({'execution':execution} if execution else {}))
            finally:
                if message_file:
                    try:
                        os.remove(message_file)
                    except OSError:
                        pass
            return output, tokens
        worker_task = self.tasks.run(task_id, worker)

        async def _push_result_when_done():
            # Best-effort: only reaches the phone if it's connected when the
            # task finishes (contract §2) -- otherwise it recovers via
            # n2n/tasks/status|result on reconnect.
            #
            # This deliberately targets the member's CURRENT channel rather
            # than the object that submitted the request. It used to require
            # `ch is channel`, so any reconnect during the turn meant the
            # answer was never pushed at all -- not attempted, not logged.
            # Phones reconnect constantly (a real iPhone reconnected 4x during
            # one 2-minute turn), so on a long request that was the common
            # case, not the edge case: the work completed, the answer existed,
            # and the phone sat on "Working" forever.
            #
            # Object identity was never the security property; the member
            # identity and the channel's trusted flag are. Both are checked.
            try:
                await worker_task
            except asyncio.CancelledError:
                pass
            result = self.tasks.result(task_id)
            result=self.tasks.project_edge(task_id,result)
            ch = self.edge_channels.get(member_id)
            if ch is None:
                logger.info(
                    "edge ask_result for %s not pushed — no live channel; the "
                    "phone recovers this via n2n/tasks/result on reconnect", member_id)
                return
            if not getattr(ch, "trusted", False):
                logger.warning(
                    "edge ask_result for %s not pushed — channel is not trusted", member_id)
                return
            if not self.tasks.generation_matches(task_id,member_id,getattr(ch,'owner_generation',None)):return
            if ch is not channel:
                # Normal after a reconnect. Worth recording, because a silent
                # skip here is exactly what hid this bug.
                logger.info("edge ask_result for %s pushing to a reconnected channel",
                            member_id)
            try:
                await ch.notify("n2n/edge/ask_result", {
                    "task_id": task_id, "state": result.get("state"),
                    "output_text": result.get("output_text"),
                    # A failed task carries its reason under `error`, not
                    # `output_text` -- forward it so the phone can say why
                    # instead of showing a bare "failed" with no text.
                    "error": result.get("error"),
                    "tokens_used": result.get("tokens_used"),
                    "external_sources": result.get("external_sources", []),
                    'outcome_state':result.get('outcome_state'),'cancel_requested':result.get('cancel_requested'),
                    'cancellation_confirmed':result.get('cancellation_confirmed'),'may_have_executed':result.get('may_have_executed'),
                })
            except Exception as e:
                logger.warning("edge ask_result push to %s failed: %s", member_id, e)
        asyncio.create_task(_push_result_when_done())
        return {"task_id": task_id}

    def notify_member_quarantine(self, member_id):
        """Surface an auto-quarantine to the operator (in-band; FR-013d). Uses the
        same approval_notifier hook the daemon wires to the gateway if present."""
        logger.warning("iN2N ALERT: member %s auto-quarantined (repeated auth/health failure)",
                       member_id)
        if self.approval_notifier:
            try:
                self.approval_notifier(None, member_id, "quarantine", member_id)
            except Exception:
                pass

    # ---- Border side: route + delegate to a member --------------------

    def _audit_actor(self) -> str:
        """Attributable actor for the GAIT trail (FR-012): '<risk>/border' when
        this claw is a Border, else its federation identity."""
        try:
            risk = self.risk.get_risk()
            if risk.get("role") == "border" and risk.get("risk_name"):
                return f"{risk['risk_name']}/border"
        except Exception:
            pass
        return self.local_identity

    async def _component_scan_member(self, member_id: str):
        """US3/FR-008: DefenseClaw component scan of a member's scoped skills,
        cached in the member row. Returns (ok, verdict). 'pass' is cached and
        short-circuits re-scan; a flag blocks the member until re-provisioned."""
        from . import controls
        cached = self.risk.component_scan(member_id)
        if cached == "pass":
            return True, "pass"
        if cached and cached.startswith("flagged:"):
            return False, cached
        mem = self.risk.get_member(member_id)
        skills = []
        for e in self.risk._scope_list(mem.get("scope") if mem else None):
            if isinstance(e, dict) and e.get("tier") == "specialty":
                skills.append(e.get("name"))
            elif isinstance(e, str) and e not in self.risk._BASE_NAMES:
                skills.append(e)
        ok, verdict = await controls.component_scan(skills)
        # Cache only definitive verdicts (pass/flagged); transient errors re-scan.
        if verdict == "pass" or verdict.startswith("flagged:"):
            self.risk.set_component_scan(member_id, verdict)
        return ok, verdict

    async def route_and_delegate(self, capability: str, input_text: str, *, execution_scope=None) -> dict:
        """Select the owning member (deterministic) and delegate the work as an
        async task over its channel. Returns {task_id, member_id} or an error.

        feature 068 (US3/research D1/D2): a capability may resolve to an edge
        node (a phone advertising a capture capability via its scope, exactly
        like any agent member) — RiskRouter.select_member() already handles
        this with zero changes. What differs is HOW the selected target is
        invoked: an edge node has no skill to run via n2n/tasks/submit, so it
        branches to delegate_to_edge() (n2n/edge/capture) instead of
        delegate_to_member() (n2n/tasks/submit)."""
        from .router import NoCapableMember
        try:
            member_id = self.router.select_member(capability)["member_id"]
        except NoCapableMember as e:
            return {"error": "IN2N_ERR_NO_CAPABLE_MEMBER", "message": str(e)}
        member = self.risk.get_member(member_id)
        if member and member.get("node_type") == "edge":
            return await self.delegate_to_edge(member_id, capability)
        return await self.delegate_to_member(member_id, capability, input_text, **({"execution_scope":execution_scope} if execution_scope else {}))

    async def delegate_to_edge(self, member_id: str, capability: str) -> dict:
        """Border-requested capture (feature 068, US3): mirrors
        delegate_to_member()'s call-out shape for an edge node. No production
        posture/component-scan preflight applies — there is no skill to scan,
        only a device-native capability. Tracked via the SAME self.tasks
        pattern _edge_on_ask (067) already established, so
        n2n_task_status/result/cancel work unchanged regardless of whether
        the target was an agent member or an edge node (research D2)."""
        ch = self.edge_channels.get(member_id)
        if ch is None:
            return {"error": "member_unreachable", "member_id": member_id,
                    "message": f"edge node {member_id} is not connected"}
        task_id = self.tasks.create(direction="outbound", peer_identity=member_id,
                                    target_type="capture", target_name=capability)

        async def worker(progress):
            progress("requesting capture")
            result = await ch.call("n2n/edge/capture", {"capability": capability},
                                   timeout=120.0)
            if result.get("decision") != "captured":
                raise RuntimeError(result.get("reason", "capture declined"))
            return result, 0
        self.tasks.run(task_id, worker)
        self.audit.record(direction="outbound", peer_identity=member_id,
                          target_type="capture", target_name=capability,
                          request_id=task_id, decision="requested",
                          outcome="submitted", channel_kind="in2n",
                          event="delegation", actor=self._audit_actor())
        return {"member_id": member_id, "task_id": task_id, "state": "submitted"}

    async def ensure_member_up(self, member_id: str, wait_s: float = 30.0):
        """Cold/on-demand: if a member has no live channel, bring it up and wait
        for it to dial in and authenticate. Returns the channel, or None if it
        can't be brought up (e.g. a remote member the Border can't spawn).

        Feature 057:
          * single-owner (US5/FR-014): a member managed by its own durable service
            is NOT shell-spawned — the cold-start path ensures its unit is active
            instead (no double-launch).
          * fail-closed sandbox (US2/FR-005): in production a member that cannot be
            sandboxed is NOT cold-started; the cold-start wait is widened to absorb
            OpenShell spin-up so a sandboxed cold member isn't falsely unreachable."""
        from . import controls
        ch = self.member_channels.get(member_id)
        if ch is not None:
            return ch

        # US5 single-owner: a service-managed member is owned by its systemd unit.
        if self.risk.managed_by(member_id) == "service":
            unit = self.risk.service_unit(member_id) or f"netclaw-member-{member_id.replace('/', '-')}.service"
            await self._ensure_unit_active(unit)
            return await self._wait_for_dial(member_id, wait_s)

        launch_cmd, on_demand = self.risk.launch_spec(member_id)
        if not launch_cmd or not on_demand:
            return None   # remote member (or no spawn spec) — can't cold-start here

        # US2 fail-closed: in production a member must run CONFINED. Refuse to
        # cold-start if the confinement mechanism is unavailable; otherwise launch
        # the on-demand member inside a transient confined systemd unit.
        confined = system = False
        if controls.is_production():
            # Spec 165: naming this member fails fast where user-scope cold-start
            # confinement cannot run OpenClaw, instead of launching and waiting.
            # Spec 166: on such a host it passes only when the confined system
            # cold-start template is installed and authorized — then use it.
            ok, detail = await controls.sandbox_available(on_demand_members=[member_id])
            if ok and not await controls.openclaw_user_scope_ok():
                system = await controls.system_coldstart_available()
                if not system:
                    ok, detail = False, "system cold-start template not installed or not authorized"
            if not ok:
                logger.warning("iN2N production: refusing cold-start of %s — "
                               "confinement unavailable (%s)", member_id, detail)
                return None
            confined = True
            wait_s = max(wait_s, 90.0)   # absorb confined-launch overhead
        if member_id in self._spawning:
            # another route is already cold-starting it; just wait
            pass
        else:
            self._spawning.add(member_id)
            try:
                if confined:
                    argv = controls.confined_cold_start(launch_cmd, member_id, system=system)
                    logger.info("iN2N cold-start (confined%s): %s",
                                ", system instance" if system else "", member_id)
                    proc = await asyncio.create_subprocess_exec(
                        *argv, stdout=asyncio.subprocess.DEVNULL,
                        stderr=asyncio.subprocess.DEVNULL)
                    # `systemctl start --no-block` returns at once: a refusal
                    # (rule removed since the probe) fails fast, not after 90s.
                    if system:
                        try:
                            rc = await asyncio.wait_for(proc.wait(), timeout=30)
                        except asyncio.TimeoutError:
                            try:
                                proc.kill()
                            except ProcessLookupError:
                                pass   # reaped at the deadline; still treated as failed
                            await proc.wait()
                            rc = None
                        if rc != 0:
                            controls.forget_system_coldstart()
                            raise RuntimeError("systemctl start of the cold-start instance "
                                               + ("timed out" if rc is None else "failed"))
                else:
                    logger.info("iN2N cold-start: spawning on-demand member %s", member_id)
                    await asyncio.create_subprocess_shell(
                        launch_cmd, stdout=asyncio.subprocess.DEVNULL,
                        stderr=asyncio.subprocess.DEVNULL)
            except Exception as e:
                logger.warning("cold-start spawn of %s failed: %s", member_id, e)
                self._spawning.discard(member_id)
                return None
        # Wait for the member to dial in + authenticate (channel registered).
        ch = await self._wait_for_dial(member_id, wait_s)
        self._spawning.discard(member_id)
        if ch is None:
            logger.warning("iN2N cold-start: %s did not come up within %ss", member_id, wait_s)
        return ch

    async def _wait_for_dial(self, member_id: str, wait_s: float = 30.0):
        """Wait until a member's channel is registered (it dialed in + authed)."""
        deadline = time.time() + wait_s
        while time.time() < deadline:
            ch = self.member_channels.get(member_id)
            if ch is not None:
                return ch
            await asyncio.sleep(0.5)
        return None

    async def _ensure_unit_active(self, unit: str) -> bool:
        """US5 single-owner: start a member's durable systemd --user unit if it
        isn't already active (never shell-spawn a service-managed member).
        Best-effort; returns True if the unit is (now) active."""
        from . import controls
        try:
            if os.path.exists(os.path.join(controls.SYSTEM_UNIT_DIR, unit)):
                # Spec 165 system-scope member: query unprivileged; starting needs
                # root, and the unit's Restart=always owns recovery.
                proc = await asyncio.create_subprocess_exec(
                    "systemctl", "is-active", "--quiet", unit)
                if await proc.wait() == 0:
                    return True
                logger.warning("iN2N: system member unit %s is not active; "
                               "start it with sudo systemctl start %s", unit, unit)
                return False
            proc = await asyncio.create_subprocess_exec(
                "systemctl", "--user", "is-active", "--quiet", unit)
            if await proc.wait() == 0:
                return True
            logger.info("iN2N: starting durable member unit %s", unit)
            proc = await asyncio.create_subprocess_exec(
                "systemctl", "--user", "start", unit,
                stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL)
            return await proc.wait() == 0
        except FileNotFoundError:
            logger.warning("systemctl --user not available; cannot manage unit %s", unit)
            return False
        except Exception as e:
            logger.warning("could not ensure unit %s active: %s", unit, e)
            return False

    async def delegate_to_member(self, member_id: str, capability: str,
                                 input_text: str, *, execution_scope=None) -> dict:
        from .channel import RpcError
        if getattr(self, 'protected_enabled', False):
            raise RpcError(-32023, 'protected operation approval required')
        from . import controls, posture

        # US1/FR-003a: synchronous production preflight — the authoritative
        # fail-closed check. Skipped entirely in testing mode (guards off), which
        # also keeps this off the hot path / out of the frozen regression suite.
        enforcement = "testing"
        if controls.is_production():
            p = await posture.compute_posture(self)
            decision = posture.posture_ok_for_delegation(p)
            if not decision["allow"]:
                logger.warning("iN2N production preflight REFUSED delegation to %s: %s",
                               member_id, decision["reason"])
                return {"error": "production_degraded", "member_id": member_id,
                        "enforcement": decision["enforcement"],
                        "refused_control": decision["refused_control"],
                        "message": decision["reason"]}
            enforcement = decision["enforcement"]
            # US3/FR-008: component scan the member's scoped skills before it runs
            # (cached per member; a flagged component blocks that member).
            scan_ok, verdict = await self._component_scan_member(member_id)
            if not scan_ok:
                logger.warning("iN2N production: member %s blocked by component scan (%s)",
                               member_id, verdict)
                return {"error": "component_flagged", "member_id": member_id,
                        "enforcement": "refused:model-guard", "refused_control": "model-guard",
                        "message": f"DefenseClaw component scan blocked {member_id}: {verdict}"}

        ch = self.member_channels.get(member_id)
        if ch is None:
            ch = await self.ensure_member_up(member_id)   # cold-start on-demand members
        if ch is None:
            return {"error": "member_unreachable", "enforcement": enforcement,
                    "message": f"member {member_id} has no live channel "
                               f"(and could not be cold-started)"}
        import uuid
        request_id=str(uuid.uuid4())
        body={"skill":capability,"input_text":input_text,"request_id":request_id}
        if execution_scope:
            body['deadline']=execution_scope.deadline
            body['origin']='external' if execution_scope.origin=='external' else 'internal'
        self.tasks.outbound_intent(member_id,'n2n/tasks/submit',body,request=request_id)
        try:
            resp = await ch.call("n2n/tasks/submit",body,timeout=min(30.0,max(.001,execution_scope.deadline-time.time())) if execution_scope else 30.0)
            self.tasks.settle_intent(request_id,'acknowledged',resp.get('task_id'))
        except RpcError as e:
            self.tasks.settle_intent(request_id,'refused')
            return {"error": "out_of_scope" if e.code == -32031 else "delegation_failed",
                    "code": e.code, "message": e.message, "member_id": member_id,
                    "enforcement": enforcement}
        except BaseException:
            self.tasks.settle_intent(request_id,'outcome_unknown');raise
        task_id = resp.get("task_id")
        if task_id:
            self.tasks.record_outbound(task_id, member_id, "skill", capability)
            # FR-020/C2: attribute the audit + GAIT event to the Border, tag the
            # channel, and flag audit-degraded runs.
            self.audit.record(direction="outbound", peer_identity=member_id,
                              target_type="skill", target_name=capability,
                              request_id=task_id, decision="requested",
                              outcome="submitted", channel_kind="in2n",
                              event="delegation", actor=self._audit_actor())
        return {"member_id": member_id, "enforcement": enforcement, **resp}

    async def poll_member_task(self, member_id: str, task_id: str, kind: str = "status") -> dict:
        """Border side: fetch an iN2N delegated task's status/result from the
        MEMBER over its internal channel (NOT the eN2N path). On a terminal
        result, cache it locally so it survives a member flap/restart."""
        ch = self.member_channels.get(member_id)
        if ch is None:
            # member not connected — try to (cold-)start it, else fall back local
            ch = await self.ensure_member_up(member_id, wait_s=15)
        if ch is None:
            return (self.tasks.result(task_id) if kind == "result"
                    else self.tasks.status(task_id))
        method = "n2n/tasks/result" if kind == "result" else "n2n/tasks/status"
        try:
            resp = await ch.call(method, {"task_id": task_id}, timeout=30.0)
        except Exception:
            return (self.tasks.result(task_id) if kind == "result"
                    else self.tasks.status(task_id))
        if kind == "result" and resp.get("state") in ("completed", "failed", "cancelled"):
            ref = self.audit.store_result(task_id, resp)
            self.tasks._set(task_id, state=resp["state"], result_ref=ref,
                            completed_at=_member_completed_at(resp))
        return {"member_id": member_id, **resp}

    # Member states that end a task. outcome_unknown / interrupted are what a
    # member reports for work cut off by its own restart.
    _MEMBER_TERMINAL = ("completed", "failed", "cancelled", "outcome_unknown", "interrupted")

    async def reconcile_member_tasks(self, member_id: str = None) -> dict:
        """Border side (H23): close out outbound iN2N tasks still recorded as
        submitted/working by asking each CONNECTED member for the result.

        iN2N task status is pull-only — a member never announces completion —
        so without this the Border row stays 'submitted' unless someone polls.
        Never cold-starts a member; unreachable members are left for the next
        pass. Returns {"checked": n, "reconciled": [task_id, ...]}."""
        rows = self.manager._conn.execute(
            "SELECT task_id, peer_identity FROM delegated_task WHERE direction='outbound' "
            "AND state IN ('submitted','working')").fetchall()
        checked, done = 0, []
        for task_id, peer in rows:
            if member_id is not None and peer != member_id:
                continue
            ch = self.member_channels.get(peer)
            if ch is None or not self.is_member_task(peer):
                continue
            checked += 1
            try:
                resp = await ch.call("n2n/tasks/result", {"task_id": task_id}, timeout=30.0)
            except Exception as e:
                logger.debug("iN2N reconcile %s on %s: %s", task_id, peer, e)
                continue
            state = (resp or {}).get("state")
            if state in self._MEMBER_TERMINAL:
                ref = self.audit.store_result(task_id, resp)
                self.tasks._set(task_id, state=state, result_ref=ref,
                                completed_at=_member_completed_at(resp))
                done.append(task_id)
            elif state == "working":
                self.tasks._set(task_id, state="working")
        if done:
            logger.info("iN2N reconcile: closed %d member task(s): %s", len(done), ", ".join(done))
        return {"checked": checked, "reconciled": done}

    async def _member_reconcile_loop(self):
        while True:
            await asyncio.sleep(self._member_reconcile_s)
            try:
                await self.reconcile_member_tasks()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("iN2N member task reconcile pass failed")

    def is_member_task(self, peer_identity: str) -> bool:
        """True if a delegated_task's peer_identity is one of our risk members
        (iN2N) rather than an eN2N BGP peer."""
        return bool(self.risk.get_member(peer_identity))

    # ---- Member side: dial the Border + run delegated work ------------

    async def enroll_protected_member(self, *, registration, registry_revision,
                                      border_binding, enrollment_token):
        """One-use trusted-native onboarding; never a peer/HUD/executor route.

        No runtime is started and legacy handlers already refuse. A durable
        unknown-outcome claim precedes even opening the transport. If the Border
        consumes a token but its reply is lost, inspect both retained authorities;
        neither this API nor the native CLI retries or reenrolls that home.
        """
        import hashlib
        import re
        import stat
        import time
        import uuid
        from .endpoint_registry import validate_entry
        from .protected_contract import decode, encode, key_id, require, validate_binding
        from .protected_owner import private_directory, private_file, write_private
        from pathlib import Path
        registration = decode(encode(registration))
        border_binding = decode(encode(border_binding))
        validate_entry(registration, 2)
        validate_binding(border_binding, 'border')
        require(self.protected_enabled and self._protected_from_construction and self.risk.role() == 'member'
                and self.runtime.installation and self.runtime.kind in ('openclaw', 'hermes'),
                'protected_fresh_member_required', 403)
        self.runtime.fence()
        require(Path(self.manager.base_dir).resolve() == self.runtime.base,
                'enrollment_installation_state_mismatch', 403)
        require(not self.protected_operations and not self.execution_broker
                and not self.hermes_runtime and not self.border_channel
                and not self.member_channels and not self.channels
                and not self.tasks._workers
                and not getattr(self, '_in2n_server', None)
                and not getattr(self, '_public_ncfed_server', None)
                and not getattr(self, '_protected_enrollment_attempt', None),
                'enrollment_runtime_active', 403)
        profile = self.runtime.state / 'protected-profile.json'
        require(not profile.exists() and not profile.is_symlink()
                and self.risk.protected_enrollment() is None
                and not self.risk.risk_anchor(), 'fresh_enrollment_only', 409)
        member_id = self.risk.self_member_id()
        require(isinstance(member_id, str)
                and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*/[A-Za-z0-9][A-Za-z0-9._-]{0,127}', member_id)
                and member_id.split('/', 1)[0] == self.risk.get_risk().get('risk_name')
                and registration['direction'] == 'dial' and registration['service'] == 'in2n'
                and registration['transport'] == 'direct_tcp'
                and registration['application_identity'] == border_binding['identity']
                == member_id.split('/', 1)[0] + '/border', 'enrollment_binding_mismatch', 403)
        require(type(registry_revision) is int and 0 < registry_revision <= 2**53 - 1,
                'enrollment_registry_revision_required')
        require(isinstance(enrollment_token, str)
                and re.fullmatch(r'in2n_[A-Za-z0-9_-]{32}', enrollment_token) is not None,
                'enrollment_token_required')
        # Validate the approved local transport trust before committing an attempt.
        ca = Path(registration['ca_file'])
        require(ca.absolute() == ca.resolve(), 'unsafe_enrollment_ca', 403)
        ca_sha256 = hashlib.sha256(private_file(ca, 65536)).hexdigest()
        cert = self.risk.self_cert_pem()
        attempt = {'schemaVersion': 1, 'attempt_id': str(uuid.uuid4()),
                   'state': 'outcome_unknown', 'started_at_ms': int(time.time() * 1000),
                   'installation_id': self.runtime.installation, 'member_id': member_id,
                   'member_key_id': key_id(cert), 'border': border_binding,
                   'registration_sha256': hashlib.sha256(encode(registration)).hexdigest(),
                   'registry_revision': registry_revision, 'transport_ca_sha256': ca_sha256,
                   'enrollment_generation': None}
        path = self.runtime.state / 'protected-enrollment-attempt.json'
        private_directory(path.parent)
        try:
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        except FileExistsError:
            require(False, 'enrollment_attempt_already_spent', 409)
        # A failed/partial write still reserves this home. No network before both
        # file and directory fsync, and no external wait while holding a DB lock.
        with os.fdopen(fd, 'wb') as stream:
            require(stat.S_ISREG(os.fstat(stream.fileno()).st_mode), 'unsafe_enrollment_attempt')
            stream.write(encode(attempt)); stream.flush(); os.fsync(stream.fileno())
        directory = os.open(path.parent, os.O_RDONLY)
        try: os.fsync(directory)
        finally: os.close(directory)
        self._protected_enrollment_attempt = attempt
        try:
            await self.dial_border(registration['routing_host'], registration['routing_port'],
                enrollment_token=enrollment_token, registration=registration,
                registry_revision=registry_revision, _enrollment_only=attempt)
            enrolled = self.risk.protected_enrollment()
            require(enrolled is not None, 'enrollment_generation_unavailable', 503)
            # Never upgrade a different/tampered attempt to a successful receipt.
            require(decode(private_file(path)) == attempt, 'enrollment_attempt_changed', 409)
            completed = dict(attempt, state='enrolled', finished_at_ms=int(time.time() * 1000),
                             enrollment_generation=enrolled['enrollment_generation'])
            write_private(path, completed)
            return completed
        finally:
            self._protected_enrollment_attempt = None

    async def dial_border(self, host: str, port: int, enrollment_token: str = "",
                          ssl_context=None, *, server_hostname=None, registration=None,
                          registry_revision=None, _enrollment_only=None):
        """Member side: connect outbound to the Border, complete the handshake
        (enroll if we have a token, else hello with pinned-key proof), and stay
        available for delegated tasks. No inbound port is opened (FR-006/SC-011)."""
        if self.ha_runtime is not None:
            raise ValueError('HA members use their enrolled node-keyed attachment supervisor')
        from .internal_channel import InternalChannel, read_border_preamble
        strict = registration is not None
        if self.protected_enabled and enrollment_token and _enrollment_only is None:
            from .protected_contract import require
            require(False, 'protected_native_enrollment_required', 403)
        if _enrollment_only is not None:
            import hashlib
            from .protected_contract import encode, require
            require(_enrollment_only is getattr(self, '_protected_enrollment_attempt', None)
                    and self.protected_enabled and self.protected_operations is None
                    and strict and enrollment_token
                    and _enrollment_only['registration_sha256'] == hashlib.sha256(encode(registration)).hexdigest()
                    and _enrollment_only['registry_revision'] == registry_revision,
                    'native_enrollment_claim_required', 403)
        if strict:
            from .endpoint_registry import validate_entry
            from .exporter_tls import open_connection
            validate_entry(registration)
            member_id = self.risk.self_member_id() or ''
            if (registration['direction'] != 'dial' or registration['service'] != 'in2n'
                    or not member_id or registration['application_identity'] != member_id.split('/', 1)[0] + '/border'):
                raise ValueError('member requires its enrolled Border registration')
            from .endpoint_registry import route, transport_kind
            host, port = route(registration)
            self.observe_transport(registration['id'], registry_revision, 'connecting')
            try:
                sock = writer = None
                if transport_kind(registration) == 'ziti':
                    from . import ziti_transport
                    sock = await ziti_transport.connect_socket(registration['address_ref'])
                reader, writer = await open_connection(host, port, ca_file=registration['ca_file'],
                                                       server_hostname=registration['tls_server_name'],
                                                       sock=sock)
                self.observe_transport(registration['id'], registry_revision, 'tls_verified')
            except BaseException as error:
                if sock is not None and writer is None:
                    sock.close()  # open_connection may fail before it owns the socket (a bad ca_file)
                import ssl
                reason = ('connection_cancelled' if isinstance(error, asyncio.CancelledError) else
                          'tls_identity_refused' if isinstance(error, (ssl.SSLError, ValueError)) else
                          'connection_unavailable')
                self.observe_transport(registration['id'], registry_revision, 'refused', failure_reason=reason)
                raise
        else:
            options = {'ssl': ssl_context}
            if ssl_context and server_hostname:
                options['server_hostname'] = server_hostname
            from . import ziti_transport
            ziti_service = ziti_transport.service_name(host)
            if ziti_service:
                # Spec 291: the classic member dials the Border's OpenZiti service; NetClaw TLS runs inside it.
                if not ssl_context or not server_hostname:
                    raise ValueError('a ziti:// Border endpoint requires TLS and N2N_IN2N_TLS_NAME')
                reader, writer = await ziti_transport.open_connection(ziti_service, **options)
            else:
                reader, writer = await asyncio.wait_for(asyncio.open_connection(host, port, **options), timeout=30.0)
        from .internal_security import channel_binding
        try:
            binding = channel_binding(writer, strict=strict)
            nonce = await read_border_preamble(reader)
            if nonce is None:
                raise RuntimeError("bad iN2N preamble from Border")
        except BaseException:
            if strict:
                self.observe_transport(registration['id'], registry_revision, 'refused', failure_reason='admission_refused')
            writer.close()
            raise
        ch = InternalChannel(reader, writer, local_identity=self.local_identity,
                             member_id=self.risk.self_member_id(), is_border_side=False,
                             handlers=self._in2n_member_handlers, nonce=nonce)
        ch.strict = strict
        deadline = asyncio.get_running_loop().time() + 15
        async def admission_call(method, params):
            timeout = max(.001, deadline - asyncio.get_running_loop().time()) if strict else 30.0
            return await ch.call(method, params, timeout=timeout)
        try:
            await ch.start()
            cert_pem = self.risk.self_cert_pem()
            if strict:
                from .certs import time_valid
                if not time_valid(cert_pem):
                    raise ValueError('member certificate not time-valid')
            signature = self.risk.self_sign(nonce, binding).hex()
            member_id = self.risk.self_member_id()
            # US2: challenge the Border to attest it is our legitimate hub.
            member_nonce = os.urandom(32)
            profile = {}
            if strict:
                ch.registry_id, ch.registry_revision = registration['id'], registry_revision
                profile = {'binding_profile': 'in2n-tls-exporter-v1'}
                anchor = registration['application_trust']
                existing = self.risk.risk_anchor()
                if existing and existing != anchor:
                    raise ValueError('provisioned Border anchor changed; explicit trust migration required')
                attested = await admission_call('in2n/attest', dict(profile, member_nonce=member_nonce.hex()))
                if not self.risk.verify_hub_attestation(attested.get('hub_attestation') or {}, anchor,
                                                       member_nonce + binding,
                                                       registration['application_identity'].removesuffix('/border')):
                    raise RuntimeError('strict Border application identity refused before enrollment')
                if _enrollment_only is not None:
                    from .protected_contract import key_id, require
                    hub = (attested.get('hub_attestation') or {}).get('hub_cert')
                    require(hub and key_id(hub) == _enrollment_only['border']['key_id'],
                            'protected_border_binding_refused', 403)
            if enrollment_token:
                resp = await admission_call("in2n/enroll", {**profile,
                    "token": enrollment_token, "member_id": member_id,
                    "installation_id": self.runtime.installation,
                    "cert_pem": cert_pem, "signature": signature,
                    "member_nonce": member_nonce.hex(),
                    "scope": list(self.member_scope) or None,
                    "runtime_kind": os.environ.get("N2N_MEMBER_RUNTIME", "process"),
                    "transport_binding": "distributed"})
            else:
                resp = await admission_call("in2n/hello", {**profile,
                    "member_id": member_id,
                    "key_fingerprint": self.risk.fingerprint_of(cert_pem),
                    "member_nonce": member_nonce.hex(),
                    "signature": signature})
            # US2 hub attestation: if we hold an anchor, the Border MUST prove it is
            # the legitimate hub for our risk; a missing/invalid attestation aborts.
            anchor = registration['application_trust'] if strict else self.risk.risk_anchor() or resp.get("risk_ca")
            if anchor:
                risk_name = (member_id.split("/", 1)[0] if member_id else
                             (self.risk.get_risk() or {}).get("risk_name") or "risk")
                attest = resp.get("hub_attestation")
                if not attest or not self.risk.verify_hub_attestation(
                        attest, anchor, member_nonce + binding, risk_name):
                    writer.close()
                    raise RuntimeError("iN2N hub attestation failed — refusing to trust Border")
                logger.info("iN2N: verified hub attestation for %s", risk_name)
            if _enrollment_only is not None:
                from .protected_contract import key_id, require, validate_binding
                hub = (resp.get('hub_attestation') or {}).get('hub_cert')
                require(hub and key_id(hub) == _enrollment_only['border']['key_id'],
                        'protected_border_binding_refused', 403)
                validate_binding({'installation_id': self.runtime.installation,
                    'member_id': member_id, 'key_id': _enrollment_only['member_key_id'],
                    'enrollment_generation': resp.get('enrollment_generation')}, 'member')
            if enrollment_token and anchor and not self.risk.risk_anchor():
                self.risk.store_risk_anchor(anchor)
            if enrollment_token and resp.get('enrollment_generation'):
                self.risk.store_protected_enrollment({'member_id': member_id,
                    'installation_id': self.runtime.installation,
                    'enrollment_generation': resp['enrollment_generation']})
            if _enrollment_only is not None:
                # Do not publish inventory or leave an executable member channel.
                # Full protected profile construction is a later native step.
                await ch.close()
                self.observe_transport(registration['id'], registry_revision, 'closed')
                return resp
            if strict:
                from .certs import time_valid
                hub_certificate = (resp.get('hub_attestation') or {}).get('hub_cert')
                def current_transport_authority():
                    return (time_valid(cert_pem) and time_valid(hub_certificate)
                            and time_valid(anchor) and self.risk.risk_anchor() == anchor)
                ch.authority_current = current_transport_authority
            if self.protected_enabled:
                from .protected_contract import require, key_id
                from .protected_owner import private_file
                from .protected_contract import decode
                configuration = decode(private_file(self.runtime.state / 'protected-profile.json'))
                border_binding = configuration.get('border')
                hub_cert = (resp.get('hub_attestation') or {}).get('hub_cert')
                require(strict and isinstance(border_binding, dict) and hub_cert and key_id(hub_cert) == border_binding['key_id'], 'protected_border_binding_refused', 403)
                ch.protected_peer_binding = border_binding
                ch.protected_peer_certificate = hub_cert
                own_enrollment = self.risk.protected_enrollment()
                def current_border_authority():
                    try:
                        current_config = decode(private_file(self.runtime.state / 'protected-profile.json'))
                        return (current_transport_authority() and current_config.get('border') == border_binding and
                                self.risk.protected_enrollment() == own_enrollment)
                    except Exception:
                        return False
                ch.authority_current = current_border_authority
            ch.trusted = True   # we pinned the Border endpoint at provisioning
            # spec 121: by this point we've proven possession of our own pinned key
            # (self.risk.self_sign(nonce) above) and, if we hold an anchor, verified
            # Border's hub attestation too — a genuine possession proof, just via
            # iN2N's pinned-key/signed-nonce mechanism rather than eN2N's TLS
            # cert-binding one. Without this, channel.attestation stays at
            # FederationChannel's "self-asserted" default forever, and
            # negotiate.allows() tier-0-denies n2n/tools/call unconditionally on
            # every internal channel regardless of how well authenticated it is.
            ch.attestation = "possession"
            self.border_channel = ch
            if strict:
                self.observe_transport(ch.registry_id, registry_revision, 'admitted')
            # Optional content-free configuration observation; never changes scope.
            from .member_inventory import local_inventory
            try:
                await ch.call("n2n/inventory", local_inventory(), timeout=3.0)
            except Exception:
                logger.info("iN2N: member configuration inventory unavailable")
            # The legacy member runs its skills in the host OpenClaw runtime.
            # A protected member instead uses its frozen execution profile; an
            # ambient host CLI cannot describe that runtime or run on its behalf.
            if not self.protected_enabled:
                self._skill_report_task = asyncio.create_task(self._report_skill_status(ch))
            logger.info("iN2N: dialed Border %s as %s (%s)", host if port == 0 else "%s:%s" % (host, port), member_id,
                        {k: v for k, v in resp.items() if k not in ("risk_ca", "hub_attestation")})
            return resp
        except BaseException:
            if strict:
                self.observe_transport(registration['id'], registry_revision, 'refused', failure_reason='admission_refused')
            await ch.close()
            raise

    async def _report_skill_status(self, ch):
        """Tell the Border which scoped skills this member's runtime will not load,
        so it stops routing them here. Nothing is sent when that is unknown."""
        if self.protected_enabled:
            return
        from .member_inventory import check_skills, local_inventory
        report = await check_skills(self.member_scope)
        if report is None or self.border_channel is not ch:
            return
        try:
            await ch.call("n2n/inventory", {**local_inventory(), "unavailable_skills": report}, timeout=3.0)
        except Exception:
            logger.info("iN2N: member skill status report unavailable")

    async def _in2n_self_status(self, channel, params):
        """Content-free local readiness, only for our authenticated Border."""
        if channel is not self.border_channel or not channel.trusted or getattr(channel,'attestation',None)!='possession' or params != {}:
            raise RpcError(ERR_NOT_FEDERATED, 'authenticated Border required')
        runtime=getattr(self,'runtime',None)
        return {'memberId':self.risk.self_member_id(),
                'installationId':runtime.installation if runtime else None,
                'kind':runtime.kind if runtime else None,
                'ready':bool(runtime and (runtime.kind!='hermes' or getattr(self.hermes_runtime,'ready',False)))}

    async def member_self_status(self, member_id):
        """Observe an already-connected member; never wake or invoke a model."""
        channel=self.member_channels.get(member_id)
        if not self.risk.is_border() or channel is None or not channel.trusted:
            raise ValueError('member is not authenticated and connected')
        return await channel.call('in2n/self-status',{},timeout=10.0)

    async def _protected_legacy_refusal(self, channel, params):
        raise RpcError(-32023, 'protected operation approval required')

    def _protected_handler(self, action):
        async def handler(channel, params):
            from .protected_contract import ProtectedError
            if not self.protected_operations:
                raise RpcError(-32023, 'protected operations unavailable')
            try:
                return await getattr(self.protected_operations, action)(channel, params)
            except ProtectedError as exc:
                raise RpcError(-32023, exc.code) from None
        return handler

    async def start_runtime(self):
        """Explicit owned daemon/member lifecycle, never a descriptor probe."""
        from .runtime import selected
        from .execution import ExecutionBroker
        from .hermes_runtime import HermesRuntime, ACTIVE
        self.runtime=selected(initialize=True)
        self.tasks.recover()
        if self.protected_enabled:
            from .protected_service import from_service
            self.protected_operations = from_service(self)
            if self.ha_runtime is not None:
                await self.ha_runtime.start()
            else:
                await self.protected_operations.start()
            if self.protected_operations.bridge:
                await self.protected_operations.bridge.start()
            return
        if self.runtime.kind!='hermes':return
        role = self.risk.role()
        if role not in ('standalone','border','member'):
            raise ValueError('unknown federation role')
        self.execution_broker=ExecutionBroker(self.manager,self.runtime,receiver_only=(role == 'member'))
        if role != 'member':
            from .operator import OperatorBridge
            self.execution_broker.operator=OperatorBridge(self,self.execution_broker)
        await self.execution_broker.start()
        try:
            self.hermes_runtime=HermesRuntime(self.runtime,self.execution_broker)
            await self.hermes_runtime.start()
            ACTIVE[self.runtime.installation]=self.hermes_runtime
        except BaseException:
            await self.execution_broker.close();raise

    async def stop_runtime(self):
        if self.ha_runtime is not None:
            await self.ha_runtime.close()
        elif self.protected_operations:
            await self.protected_operations.close()
        from .hermes_runtime import ACTIVE
        if self.hermes_runtime:
            ACTIVE.pop(self.runtime.installation,None)
            await self.hermes_runtime.close()
        if self.execution_broker:await self.execution_broker.close()

    async def reconcile_hermes_task(self,task_id):
        """Read an existing owned run; never recreate permits or submit work."""
        row=self.manager._conn.execute('SELECT * FROM delegated_task WHERE task_id=?',(task_id,)).fetchone()
        if not row or row['state']!='outcome_unknown' or row['runtime_kind']!='hermes' or row['installation_id']!=self.runtime.installation or not self.hermes_runtime:return
        try:
            context=json.loads(row['execution_context'])
            result=await self.hermes_runtime.call('request_status',conversationId=context['conversation'],requestId=context['request'])
            state=result.get('state')
            if state not in ('completed','failed','cancelled','interrupted'):return
            payload={'output_text':result.get('output','')}
            if state!='completed':payload['error']='Hermes run '+state
            reference=self.audit.store_result(task_id,payload)
            usage=(result.get('usage') or {}).get('total_tokens')
            self.tasks._set(task_id,state=state,result_ref=reference,tokens_used=usage or 0,usage_available=int(isinstance(usage,int)))
        except Exception:
            return # preserved uncertainty, never an implied failure/cancellation

    def execution_context(self, *, requester, origin, request, conversation, target_type, target, prompt, profile, authorize, task_id=None, grant=None, approval=None,timeout_s=None,presentation_origin=None):
        from .execution import ExecutionScope, digest, Refused
        if self.runtime.kind!='hermes':return None
        if not self.execution_broker or not self.hermes_runtime:raise Refused('selected Hermes federation runtime is not ready')
        scope=ExecutionScope(installation=self.runtime.installation,requester=requester,origin=origin,request=request,
                             conversation=conversation,target_type=target_type,target=target,body_digest=digest(prompt),
                             deadline=time.time()+min(3600,timeout_s or self.invoker.skill_timeout),profile=profile,grant=str(grant) if grant else None,approval=approval,
                             presentation_origin='voice' if presentation_origin=='voice' else None)
        permit=self.execution_broker.issue(scope,authorize)
        callback=(lambda:self.tasks.mark_dispatch(task_id,scope.as_dict(),self.runtime,scope.request)) if task_id else None
        return {'scope':scope,'permit':permit,'on_dispatch':callback}

    async def _in2n_member_submit(self, channel, params):
        from .channel import RpcError
        if getattr(self, 'protected_enabled', False):
            raise RpcError(-32023, "protected operation approval required")
        """Member side: the Border delegates a task. Enforce scope (FR-023),
        then run it as a background task reusing the 053 TaskManager + gateway
        executor. Auth is implicit within the risk (no grants), but scope is not."""
        from .internal_channel import _ERR_NOT_TRUSTED
        from .channel import RpcError
        from ..constants import IN2N_ERR_OUT_OF_SCOPE
        skill = params.get("skill", "")
        input_text = params.get("input_text", "")
        # Record the task's owner as the channel's peer_identity (== member_id
        # once authenticated) so it always matches the identity the retrieval
        # handlers authorize against (owner-bound tasks, NCFED -00 §14.6).
        border = (getattr(channel, "peer_identity", None)
                  or getattr(channel, "member_id", None) or "border")
        self.member_last_activity = time.time()   # reset idle-exit timer (cold/on-demand)
        if skill not in self.member_scope:
            self.audit.record(direction="inbound", peer_identity=border,
                              target_type="skill", target_name=skill,
                              decision="out_of_scope", outcome="denied", channel_kind="in2n")
            raise RpcError(IN2N_ERR_OUT_OF_SCOPE,
                           f"'{skill}' is outside this member's scope")
        deadline=params.get('deadline')
        import math
        if deadline is not None and (not isinstance(deadline,(int,float)) or isinstance(deadline,bool) or not math.isfinite(deadline) or deadline<=time.time()):
            raise RpcError(-32602,'invalid or expired parent deadline')
        timeout_s=min(self.invoker.skill_timeout,max(.001,deadline-time.time())) if deadline else self.invoker.skill_timeout
        tm = self.tasks
        task_id = tm.create(direction="inbound", peer_identity=border,
                            target_type="skill", target_name=skill, input_text=input_text,client_request=params.get('request_id'),request_payload={'origin':params.get('origin','internal'),'deadline':deadline})

        async def worker(progress):
            progress("running skill")
            # A MEMBER executes in OpenClaw EMBEDDED mode with its OWN provider/
            # model (N2N_MEMBER_MODEL) over only its scoped MCPs — no gateway
            # (feature 056). Falls back to the gateway path if not a member.
            from .gateway import run_agent_turn, SKILL_FAILURE_RULE
            member_model = os.environ.get("N2N_MEMBER_MODEL")
            # A machine-only member can bind a fixed, deterministic check in its
            # own process. No request, environment variable or peer selects code.
            # The normal scope, task owner, admission and audit boundaries apply.
            checker = getattr(self, "local_member_check", None)
            if checker is not None:
                if (self.risk.role() != "member" or channel is not self.border_channel
                        or not channel.trusted or channel.attestation != "possession"
                        or params.get("origin", "internal") != "internal"):
                    raise RpcError(-32023, "authenticated internal member check required")
                output = await asyncio.wait_for(checker(skill, input_text), timeout=timeout_s)
                tokens = 0
            elif self.risk.role() == "member":
                prompt = (f"Execute the '{skill}' skill for the following request "
                          f"and return only the result. {SKILL_FAILURE_RULE}\n\n{input_text}")
                from .execution import conversation_id
                inherited='external' if params.get('origin')=='external' else 'internal'
                execution=self.execution_context(requester=border,origin=inherited,request=task_id,
                    conversation=conversation_id(self.runtime.installation or str(self.manager.base_dir),border,task_id),
                    target_type='skill',target=skill,prompt=prompt,profile='subnet',task_id=task_id,timeout_s=timeout_s,
                    authorize=lambda _:self.border_channel is channel and not getattr(channel,'_closed',True) and skill in self.member_scope)
                # Session key is per TASK, not per skill. Keying on the skill name
                # alone (`in2n-{skill}`) had two faults, found while testing
                # spec 080's Fortinet skills:
                #
                #   1. Concurrent delegations of the SAME skill contended on one
                #      session JSONL and deadlocked — three parallel
                #      `fortigate-ops` calls hung; serial re-runs were clean.
                #   2. Worse: two UNRELATED Border requests to the same skill
                #      shared a conversation, so one requester's context could
                #      bleed into another's answer.
                #
                # A delegated skill invocation is a discrete request/response —
                # there is no multi-turn conversation with a member — so per-task
                # isolation costs nothing and removes both faults. Trade-off: one
                # session file per delegation rather than per skill.
                output, tokens = await run_agent_turn(
                    prompt, session_key=f"in2n-{skill}-{task_id}",
                    timeout_s=timeout_s, local=True, model=member_model,
                    **({'untrusted':True} if inherited=='external' else {}),**({'execution':execution} if execution else {}))
            else:
                output, tokens = await self.invoker._exec_skill_gateway(skill, input_text)
            self.audit.record(direction="inbound", peer_identity=border,
                              target_type="skill", target_name=skill, request_id=task_id,
                              decision="in_scope", outcome="success", channel_kind="in2n")
            return output, tokens

        tm.run(task_id, worker)
        return {"task_id": task_id, "state": "submitted"}
