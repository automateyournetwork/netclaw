# NetClaw addition (spec 237), Apache-2.0. Companion to the VAID example adapted from
# https://github.com/solara-associates/vaid (examples/netclaw-vaid), Apache-2.0.
"""The server-side decision for a presented VAID chain. It fails closed.

- The whole presented chain is verified, not just the leaf.
- Revocation is checked for the leaf and for every ancestor, so a revoked middle or
  root link stops all of its descendants even if the issuer does not cascade.
- Any status other than NOT_REVOKED (including UNAVAILABLE), any verdict other than
  ATTENUATED, and any exception are a denial.
"""

from __future__ import annotations

from typing import Callable

from vaid_mint import (
    ChainVerification,
    PresentedBundle,
    RevocationStatus,
    has_capability,
    is_in_scope,
    verify_chain,
)


def authorize(
    kernel_key: bytes,
    leaf: dict,
    ancestors: list[dict],
    revocation_status: Callable[[dict], RevocationStatus],
    *,
    capability: str,
    resource: str,
) -> tuple[bool, str]:
    try:
        verdict = verify_chain(kernel_key, leaf, PresentedBundle(list(ancestors)))
        if verdict is not ChainVerification.ATTENUATED:
            return False, f"chain verdict {verdict.value}"
        if not has_capability(leaf, capability):
            return False, f"missing capability {capability!r}"
        if not is_in_scope(leaf, resource):
            return False, f"resource {resource!r} not in scope"
        for link in (leaf, *ancestors):
            status = revocation_status(link)
            if status is not RevocationStatus.NOT_REVOKED:
                return False, f"revocation status {getattr(status, 'value', status)} for {link.get('vaid_id', '?')}"
        return True, "allowed"
    except Exception as exc:  # fail closed on anything unexpected
        return False, f"error: {type(exc).__name__}"
