"""Identity keys and membership deadlines accepted from the private Border verifier."""
import hashlib

from .protected_contract import encode, ident, require

FRESH_MS = 5 * 60_000
HARD_MS = 8 * 60 * 60_000
MAX_LINKS = 4096
CLOCK_SKEW_MS = 60_000


def bounded_text(value, maximum_bytes):
    return (isinstance(value, str) and bool(value) and value.isprintable()
            and len(value.encode('utf-8')) <= maximum_bytes)


def link_digest(issuer, subject):
    # Preserve the provider's exact issuer and opaque, case-sensitive subject.
    # A JSON array avoids ambiguity when either field contains punctuation.
    for value, limit in ((issuer, 2048), (subject, 255)):
        require(bounded_text(value, limit), 'invalid_external_identity')
    return hashlib.sha256(encode([issuer, subject])).hexdigest()


def validate_admission(display, jit, fresh_until_ms, now):
    ident(display)
    require(type(jit) is bool, 'invalid_sso_policy')
    require(type(fresh_until_ms) is int and now < fresh_until_ms <= now + FRESH_MS,
            'stale_sso_membership', 401)


def validate_proof_bound(fresh_until_ms, proof_issued_at_ms):
    """BDR-20: freshness never outlives the provider proof it came from (after `validate_proof_time`)."""
    require(fresh_until_ms <= proof_issued_at_ms + FRESH_MS + CLOCK_SKEW_MS, 'stale_sso_membership', 401)


# Spec 209 FR-006/FR-007 (D-9): the lifecycle of an account linked to a provider.
FALLBACK_MS = HARD_MS
LINKED_ISSUERS = 'linked_issuers'   # reserved evidence entry: providers whose membership is unknown


def admitted_recently(last_admitted_ms, refused_ms, now):
    """A linked account's provider admitted it within 8 h and has not refused it since."""
    return (type(last_admitted_ms) is int and now - FALLBACK_MS < last_admitted_ms <= now
            and (refused_ms is None or refused_ms < last_admitted_ms))


def fallback_expiry(last_admitted_ms, normal_expiry):
    return min(normal_expiry, last_admitted_ms + FALLBACK_MS)


def denied_detail(issuer, client_id, subject):
    require(bounded_text(issuer, 2048) and bounded_text(client_id, 255) and bounded_text(subject, 255),
            'invalid_provider_session')
    return link_digest(issuer, subject)


def validate_link(actor, target, action, protected):
    require(actor['roles'] == ['owner'], 'administrator_required', 403)
    require(action in ('link', 'unlink'), 'invalid_sso_link')
    require(not protected or actor['subject'] == target['subject'],
            'credential_self_service_required', 403)


def scope_key(issuer, client_id, kind, value):
    return hashlib.sha256(encode([issuer, client_id, kind, value])).hexdigest()


def provider_scope(issuer, subject, client_id, sid):
    if client_id is None:
        require(sid is None, 'invalid_provider_session')
        return {}
    for value in (client_id, sid):
        if value is not None:
            require(bounded_text(value, 255), 'invalid_provider_session')
    return {'issuer': issuer, 'client': client_id,
            'subject': scope_key(issuer, client_id, 'subject', subject),
            'sid': scope_key(issuer, client_id, 'sid', sid) if sid is not None else None}


def logout_event(issuer, client_id, sid, subject, jti, issued_at_ms, now):
    require(client_id is not None and (subject is not None or sid is not None), 'invalid_logout_event')
    link_digest(issuer, subject if subject is not None else '-')
    proof = provider_scope(issuer, subject, client_id, sid)
    require(bounded_text(jti, 255), 'invalid_logout_event')
    require(type(issued_at_ms) is int and now - FRESH_MS <= issued_at_ms <= now + CLOCK_SKEW_MS,
            'stale_logout_event', 401)
    # OIDC iat is second-resolution. Avoid treating an ambiguous
    # same-second proof as newer. Keep the marker through the proof admission window.
    return {'scope': proof['sid'] or proof['subject'], 'subject': proof['subject'] if subject is not None else None,
            'jti': scope_key(issuer, client_id, 'jti', jti), 'cutoff': issued_at_ms + 999,
            'until': max(now, issued_at_ms) + FRESH_MS + CLOCK_SKEW_MS + 1000}


def device_event(issuer, client_id, outcome, kind, started_at_ms, source_address):
    """Spec 209 FR-028: the audit name and detail for a device sign-in approval or denial."""
    require(outcome in ('completed', 'denied') and kind in ('cli', 'editor')
            and type(started_at_ms) is int and 0 < started_at_ms < 2**53
            and isinstance(source_address, str) and 0 < len(source_address) <= 64
            and all(32 < ord(c) < 127 for c in source_address), 'invalid_device_event')
    return 'sso_device_' + outcome, f'{kind}|{started_at_ms}|{source_address}|{refusal_detail(issuer, client_id)}'


def refusal_detail(issuer, client_id):
    """Audit detail for a refused provider callback. The caller has no verified subject to record."""
    require(bounded_text(issuer, 2048) and bounded_text(client_id, 255), 'invalid_provider_session')
    return encode([issuer, client_id]).decode()


def registration_fields(proof):
    return {'sso_issuer': proof['issuer'], 'sso_client_id': proof['client']} if proof else {}


def validate_proof_time(issued_at, now):
    require(type(issued_at) is int and now - FRESH_MS - CLOCK_SKEW_MS <= issued_at <= now + CLOCK_SKEW_MS,
            'stale_provider_proof', 401)


def verified_memberships(issuer, client, rows):
    """Compact digests bind each checked value to its verified registration."""
    require(isinstance(rows, list) and len(rows) <= 32 and client is not None, 'invalid_resource_evidence')
    evidence = {}
    for row in rows:
        require(isinstance(row, dict) and set(row) == {'kind','id','present'} and
                row['kind'] in ('group','role') and bounded_text(row['id'],255) and type(row['present']) is bool,
                'invalid_resource_evidence')
        key = scope_key(issuer, client, row['kind'], row['id'])
        require(key not in evidence, 'invalid_resource_evidence')
        evidence[key] = row['present']
    return evidence
