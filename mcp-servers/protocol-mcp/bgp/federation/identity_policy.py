"""One secret screen for free text that reaches audit (spec 209 T043, A-13, FR-021).

The standalone and HA recovery paths, administrator-entered display names, and (in the HUD,
through `secret-screen.js` with the same rules) memory and team-knowledge text all use it.
Both languages are checked against `tests/fixtures/secret-screen-209.json`.

Refused text is never echoed: callers record `invalid_input` instead.
"""
from __future__ import annotations

import re

from .protected_contract import require

RULES = (
    ('token_shape', re.compile(r'[A-Za-z0-9_-]{43,}')),
    ('pem_block', re.compile(r'-----BEGIN ')),
    ('bearer', re.compile(r'\bBearer\s+\S+', re.IGNORECASE)),
    ('labelled_secret', re.compile(r'\b(password|token|api[ _-]?key|secret)\s*[:=]', re.IGNORECASE)),
)
REASON = re.compile(r'[A-Za-z0-9][A-Za-z0-9 ._/#-]{2,119}')


def screen(text, *, known=()):
    """The name of the first rule `text` breaks, or None when it is acceptable."""
    if not isinstance(text, str):
        return 'not_text'
    for secret in known:
        if isinstance(secret, str) and secret and secret in text:
            return 'known_secret'
    for name, pattern in RULES:
        if pattern.search(text):
            return name
    return None


def screen_free_text(text, *, known=(), code='secret_in_text'):
    require(screen(text, known=known) is None, code, 400)
    return text


def recovery_reason(reason, factor):
    """The recovery reason format, plus the secret screen with the supplied factor as known."""
    require(isinstance(reason, str) and REASON.fullmatch(reason), 'recovery_reason_required')
    return screen_free_text(reason, known=(factor,) if isinstance(factor, str) else (), code='recovery_reason_required')


def display_name(value):
    """Administrator-entered display names must not carry a secret (they reach audit)."""
    return screen_free_text(value, code='invalid_display_name')


MAX_SCAN_PAGES = 1000
MAX_FINDINGS = 200


def audit_secrets(accounts, cookie):
    """Read-only administrator report: identity audit rows whose free text breaks the screen.

    Rows are never rewritten. The text is not echoed; the report names the sequence, the
    event and the rule, and points to `rotate-custodian` for any custodian factor that may
    have been exposed in a pre-209 recovery reason.
    """
    findings, scanned, after = [], 0, 0
    for _ in range(MAX_SCAN_PAGES):
        rows = accounts.events(cookie, after, 100)
        if not rows:
            break
        for row in rows:
            scanned += 1
            rule = screen(f"{row.get('target') or ''} {row.get('detail') or ''}")
            if rule and len(findings) < MAX_FINDINGS:
                findings.append({'seq': row['seq'], 'event': row['event'], 'rule': rule})
        after = rows[-1]['seq']
    recovery = any(f['event'].startswith('recovery_') for f in findings)
    return {'scanned': scanned, 'findings': findings, 'truncated': len(findings) >= MAX_FINDINGS,
            'action': 'rotate-custodian' if recovery else ('review' if findings else None)}
