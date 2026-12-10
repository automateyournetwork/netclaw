"""Risk posture — the Border's truthful production/degraded/testing self-report (057).

US1 / FR-001..003a, FR-019/020. The single most important property: the risk
NEVER claims full production while a control is missing. Posture aggregates the
three enforcement controls (controls.py) and drives the per-delegation preflight
decision (fail-closed on containment, warn on audit-only).

`compute_posture` is async (it awaits the control probes). `posture_ok_for_delegation`
is pure logic over an already-computed posture, so the delegation path computes
posture once then decides synchronously.
"""

import logging
import time
from typing import Optional

from . import controls

logger = logging.getLogger("n2n.posture")

# Control definitions: name → kind (containment blocks fail-closed; audit warns).
_CONTROL_KIND = {"sandbox": "containment", "model-guard": "containment", "audit": "audit"}


def _on_demand_members(service) -> list:
    """Spawnable on-demand members the Border would cold-start (spec 165): routable,
    local launch_cmd, on_demand, not owned by a durable service unit."""
    from .router import _ROUTABLE_STATES
    try:
        return [m["member_id"] for m in service.risk.list_members()
                if m.get("state") in _ROUTABLE_STATES and m.get("launch_cmd")
                and m.get("on_demand") and m.get("managed_by") != "service"]
    except Exception:   # no service / risk (tests, non-Border callers)
        return []


async def _probe_controls(service=None) -> list:
    """Probe all three controls; return the list of control dicts (data-model §2)."""
    if protected_control_only(service):
        return _protected_controls(service)
    sandbox_ok, sandbox_detail = await controls.sandbox_available(
        on_demand_members=_on_demand_members(service))
    guard_ok, guard_detail = await controls.defenseclaw_available()
    audit_ok, audit_detail = controls.gait_recording()
    now = time.time()
    return [
        {"name": "sandbox", "kind": "containment", "available": sandbox_ok,
         "detail": sandbox_detail, "probed_at": now},
        {"name": "model-guard", "kind": "containment", "available": guard_ok,
         "detail": guard_detail, "probed_at": now},
        {"name": "audit", "kind": "audit", "available": audit_ok,
         "detail": audit_detail, "probed_at": now},
    ]


def protected_control_only(service) -> bool:
    """Select the explicit protected Border path; this alone is not a pass."""
    return bool(service is not None and getattr(service, 'protected_enabled', False)
                and getattr(service, 'risk', None) and service.risk.is_border())


def _protected_controls(service) -> list:
    """Verify local authority/absence of execution, never probe a dummy guard.

    This is process/role posture, not a claim of externally verified VM/IAM or
    firewall confinement. The cloud qualification records those separately.
    """
    from .protected_contract import decode
    from .protected_owner import private_file
    from .protected_service import validate_profile
    from .protected_access import OpenLabAccess, lab_principal
    import ipaddress
    now = time.time()
    boundary, owner_ok, transport_ok, audit_ok = False, False, False, False
    lab = False
    try:
        op = service.protected_operations
        current = validate_profile(decode(private_file(service.runtime.state / 'protected-profile.json')),
                                   role='border', identity=op.identity)
        boundary = bool(op.role == 'border' and op.executor is None and current == op.config
                        and service.execution_broker is None and service.hermes_runtime is None
                        and not any(m.get('launch_cmd') for m in service.risk.list_members()))
        lab = (current.get('access') or {}).get('mode') == 'open-lab'
        if lab:
            owner_ok = (isinstance(op.owner, OpenLabAccess)
                        and op.owner.principal == lab_principal(op.identity['installation_id']))
        else:
            with op.owner.locked() as connection:
                op.owner._meta(connection)
                owner_ok = True
        owner_ok = owner_ok and bool(op.bridge and op.bridge.server and op.bridge.server.is_serving())
        registry = service.transport_registry()
        entries = registry.load()['entries']
        transport_ok = bool(service.cert_enforce and len(entries) == 2
                            and {e['service'] for e in entries} == {'in2n', 'en2n'}
                            and all(e['direction'] == 'listen' for e in entries)
                            and all(ipaddress.ip_address(e['bind_host']).is_loopback
                                    for e in entries if e['service'] == 'en2n'))
        status = service.endpoint_status()
        transport_ok = transport_ok and len(status['services']) == 2 and all(
            e.get('listener_ready') is True for e in status['services'])
        from . import gait
        audit_ok, _ = gait.ensure_repo(service.manager.base_dir / 'gait')
    except Exception:
        # A changed/missing profile, owner, listener or audit remains degraded.
        pass
    rows = [
        ('sandbox', 'containment', boundary, 'not applicable: verified no local executor', 'not-applicable'),
        ('model-guard', 'containment', boundary, 'not applicable: verified no local inference', 'not-applicable'),
        ('lab-attribution' if lab else 'owner-authority', 'containment', owner_ok,
         'explicit unauthenticated lab attribution and private bridge' if lab else 'configured owner and private bridge', 'required'),
        ('strict-transport', 'containment', transport_ok, 'strict iN2N and dormant external listener', 'required'),
        ('audit', 'audit', audit_ok, 'selected installation GAIT', 'required'),
    ]
    if lab:
        # Spec 209 FR-005: an open-lab Border is a persistent, visible degradation.
        rows.append(('authenticated-access', 'identity', False, 'unauthenticated open-lab deployment', 'required'))
    return [{'name': name, 'kind': kind, 'available': bool(ok),
             'applicability': applicability if ok else 'required',
             'detail': detail if ok or kind == 'identity' else 'protected control unavailable', 'probed_at': now}
            for name, kind, ok, detail, applicability in rows]


async def compute_posture(service=None) -> dict:
    """Return the current RiskPosture (data-model §1), derived from N2N_RISK_MODE +
    the control probes. `service` (optional) supplies the channel-security block and
    the on-demand members the sandbox probe must account for (spec 165)."""
    production = controls.is_production()
    strict = controls.strict_all()
    ctrls = await _probe_controls(service)
    missing = [c["name"] for c in ctrls if not c["available"]]

    if not production:
        # testing: guards intentionally off — never a false production claim (FR-006).
        state = "testing"
        summary = "testing"
    elif not missing:
        state = "enforced"
        summary = "production — enforced"
    else:
        state = "degraded"
        summary = f"production — DEGRADED ({', '.join(missing)} missing)"

    return {
        "mode": "production" if production else "testing",
        "state": state,
        "controls": ctrls,
        "missing": missing,
        "strict_all": strict,
        "model": ({'primary': None, 'guarded': False, 'execution': 'control-only'}
                  if protected_control_only(service) else _local_model()),
        "channel_security": _channel_security(service),
        "computed_at": time.time(),
        "summary": summary,
    }


def _channel_security(service) -> dict:
    """Feature 060 (FR-019): summarize channel trust — peers by trust model, any
    degraded (legacy/refused) channels, and credentials aging into amber/red."""
    if service is None:
        return {}
    import datetime as _dt
    try:
        peers = service.manager.list_peers()
        by_model, degraded = {}, 0
        # Feature 108 (T013): transport aggregation alongside trust-model counts.
        by_transport, edge_gated = {}, 0
        for p in peers:
            tm = p.get("trust_model") or "legacy"
            by_model[tm] = by_model.get(tm, 0) + 1
            # Feature 108 (T013): count peers by transport type and edge-gate presence.
            tr = p.get("transport") or "ngrok"
            by_transport[tr] = by_transport.get(tr, 0) + 1
            if (p.get("edge_gate") or "none") != "none":
                edge_gated += 1
            if tm == "legacy" or p.get("verify_state") == "refused-pending-patch":
                degraded += 1
        amber = red = failing = 0
        now = _dt.datetime.now(_dt.timezone.utc)
        for c in service.manager.list_credentials():
            if c.get("state") == "failed":
                failing += 1
            na = c.get("not_after")
            if na:
                try:
                    d = (_dt.datetime.fromisoformat(na) - now).days
                    if d < 14:
                        red += 1
                    elif d < 30:
                        amber += 1
                except Exception:
                    pass
        # Feature 063 (P4/FR-012): PQ posture + honest per-channel KEX visibility.
        from . import tls as _tls
        channels_kex = []
        for ident, ch in (getattr(service, "channels", {}) or {}).items():
            try:
                sslobj = ch.writer.get_extra_info("ssl_object")
            except Exception:
                sslobj = None
            if sslobj is None:
                continue
            k = _tls.channel_kex(sslobj)
            k["identity"] = ident
            k["pq"] = "available" if _tls.is_pq_group(k.get("kex_group")) else "unavailable"
            # Feature 108 (T013): per-channel transport/edge_gate from peer row.
            peer_row = next((p for p in peers if p.get("identity") == ident), None)
            if peer_row:
                k["transport"] = peer_row.get("transport") or "ngrok"
                k["edge_gate"] = peer_row.get("edge_gate") or "none"
            channels_kex.append(k)
        return {"mode": ("enforce" if getattr(service, "cert_enforce", False) else
                         ("on" if getattr(service, "cert_mode", False) else "off")),
                "by_trust_model": by_model, "degraded": degraded,
                "by_transport": by_transport, "edge_gated": edge_gated,
                "amber": amber, "red": red, "renewals_failing": failing,
                "pq_mode": getattr(service, "pq_mode", "opportunistic"),
                "pq_available": getattr(service, "pq_available", False),
                "ech_available": _tls.ech_available(),
                "channels_kex": channels_kex,
                "endpoint_registry": service.endpoint_status() if hasattr(service, 'endpoint_status') else None}
    except Exception:
        return {}


def _local_model() -> dict:
    """This claw's primary model + whether it's routed through the DefenseClaw
    guardrail — surfaced in posture (HUD/heartbeat) and mirrored in the A2A card."""
    import json as _json
    import os as _os
    try:
        from .runtime import selected
        runtime=selected()
        if runtime.kind=='hermes':
            import yaml
            cfg=yaml.safe_load(runtime.config.read_text()) or {}
            model=cfg.get('model') or {}
            return {'primary':model.get('default') if isinstance(model,dict) else model,'guarded':False}
        cfg = _json.loads(runtime.config.read_text())
        ag = (cfg.get("agents") or {}).get("defaults") or {}
        m = ag.get("model")
        primary = m.get("primary") if isinstance(m, dict) else m
        primary = primary or ""
        guarded = primary.startswith("defenseclaw/")
        return {"primary": primary.split("/", 1)[1] if guarded and "/" in primary else primary,
                "guarded": guarded}
    except Exception:
        return {"primary": None, "guarded": False}


def posture_ok_for_delegation(posture: dict, *, strict_all: Optional[bool] = None) -> dict:
    """Preflight decision for a delegation (FR-003a/019/020).

    Returns {allow, enforcement, refused_control, reason}:
      * testing mode                         → allow, enforcement='testing'
      * production, all controls up          → allow, enforcement='enforced'
      * production, a CONTAINMENT gap        → refuse (fail-closed)
      * production, AUDIT-only gap           → allow, enforcement='audit-degraded'
      * strict_all + ANY gap                 → refuse
    """
    if strict_all is None:
        strict_all = bool(posture.get("strict_all"))

    if posture.get("mode") != "production":
        return {"allow": True, "enforcement": "testing", "refused_control": None,
                "reason": "testing mode — guards intentionally off"}

    missing = posture.get("missing") or []
    if not missing:
        return {"allow": True, "enforcement": "enforced", "refused_control": None,
                "reason": ""}

    # Classify the gaps.
    kinds = {c["name"]: c["kind"] for c in posture.get("controls", [])}
    containment_gaps = [m for m in missing if kinds.get(m, "containment") == "containment"]
    audit_gaps = [m for m in missing if kinds.get(m) == "audit"]
    identity_gaps = [m for m in missing if kinds.get(m) == "identity"]

    if containment_gaps:
        ctrl = containment_gaps[0]
        return {"allow": False, "enforcement": f"refused:{ctrl}", "refused_control": ctrl,
                "reason": f"production containment control unavailable: {ctrl} — "
                          f"delegation refused (fail-closed)"}

    # Only audit and identity gaps remain (identity: an explicit open-lab
    # deployment, spec 209 FR-005 -- visible, not fail-closed, unless strict-all).
    if strict_all:
        ctrl = (audit_gaps + identity_gaps)[0]
        return {"allow": False, "enforcement": f"refused:{ctrl}", "refused_control": ctrl,
                "reason": f"strict-all: audit control unavailable ({ctrl}) — refused"}

    if not audit_gaps:
        return {"allow": True, "enforcement": "unauthenticated-lab", "refused_control": None,
                "reason": "unauthenticated open-lab deployment — running but flagged degraded"}
    return {"allow": True, "enforcement": "audit-degraded", "refused_control": None,
            "reason": f"audit control unavailable ({', '.join(audit_gaps)}) — "
                      f"running but flagged audit-degraded"}
