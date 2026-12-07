"""Trusted, read-only inputs to independent named change admission.

Only owned adapters can call these Python functions. A review or change number
is never a device writer. A future writable transport must claim and fence its
exact send and separately record verification or an unknown outcome.
"""
import time

from . import protected_contract as c
from .named_reviews import frozen


def _observed_plan(authority, review_id, member, read_change, observe_artifacts, now):
    ref = authority.named_catalog_ref(review_id)
    candidate, intent = authority.catalog_plan_hash(ref['session_hash'], ref['plan_id'], ref['client_nonce'], include_intent=True)
    plan = frozen(candidate)
    c.require(plan['member'] == member and plan['operation_id'] == review_id and plan['expires_ms'] > now(),
              'named_change_scope_changed', 403)
    change = plan['change_ref']
    current = read_change(change)
    artifacts = observe_artifacts(plan)
    c.require(all(artifacts.get(k) == plan[k] for k in ('baseline_sha256','rollback_sha256')),
              'named_change_artifact_changed', 403)
    deadline = plan['expires_ms']
    if change['mode'] == 'production':
        c.require(current.get('mode') == 'production' and current.get('approval') == 'approved'
                  and current.get('state') in ('implement','-1') and current.get('number') == change['number']
                  and current.get('change_type') == change['change_type']
                  and sorted(current['ci_ids']) == sorted(change['ci_ids'])
                  and type(current['from_ms']) is int and type(current['until_ms']) is int
                  and current['from_ms'] <= now() < current['until_ms'], 'named_change_unapproved', 403)
        deadline = min(deadline, current['until_ms'])
    else:
        c.require(current.get('mode') == 'local-lab' and current.get('id') == change['id']
                  and current.get('phase') == 'apply' and sorted(current['endpoint_ids']) == sorted(change['endpoint_ids'])
                  and current.get('request_hash') == artifacts['request_hash'] == intent
                  and all(current.get(k) == plan[k] for k in ('baseline_sha256','rollback_sha256')),
                  'local_change_inactive', 403)
        c.digest_field(artifacts['request_hash'])
    return plan, deadline


def claim_change(authority, review_id, digest, member, *, read_change, observe_artifacts, clock_ms=None, executing_session=None):
    """Consume an exact four-eyes approval after fresh inventory, artifacts and change authority."""
    now = clock_ms or (lambda: int(time.time() * 1000))
    plan, deadline = _observed_plan(authority, review_id, member, read_change, observe_artifacts, now)
    session = {'executing_session':executing_session} if executing_session is not None else {}
    claim = authority.named_claim(review_id, digest, review_id, 0, member, current_plan=plan, **session)
    # If a window expires while the quorum commit is outstanding the claim is
    # irrevocably spent. A later caller must not use it to start an effect.
    c.require(now() < deadline, 'named_change_expired', 403)
    return {'claim':claim, 'expires_ms':deadline}


def mark_change_send(authority, review_id, digest, member, evidence_sha256, *, read_change, observe_artifacts, clock_ms=None, executing_session=None):
    """Spend the confirmed admission immediately before the same member's single native handoff."""
    now = clock_ms or (lambda: int(time.time() * 1000))
    plan, deadline = _observed_plan(authority, review_id, member, read_change, observe_artifacts, now)
    session = {'executing_session':executing_session} if executing_session is not None else {}
    authority.named_effect_state(review_id, digest, member, 'possibly_sent', evidence_sha256, current_plan=plan, **session)
    # The irreversible marker survives a lost reply or window expiry during the CAS.
    c.require(now() < deadline, 'named_change_expired', 403)
    return deadline
