# Contract: identity lifecycle bounds (FR-006 to FR-010)

| Event | Effect | Bound |
|---|---|---|
| The IdP removes a person, or the group that grants access, during an SSO session | The next re-check refuses; the session ends | At most 5 min (re-check) + 30 s (token tolerance) |
| The IdP explicitly refuses a verified subject at login or renewal | Linked account `refused`; all its sessions and device bindings revoked; JIT account disabled; audited `sso_suspended` | Immediate |
| Password login on an SSO-linked account | Refused (`sso_password_disabled`), unless the account has the opt-in fallback | Immediate |
| Phone bound to an SSO-linked account (device-key authority) | Valid only while the account's `last_admitted_ms ≥ now−8 h` and the account has not been refused since. Otherwise the phone is refused `device_reauth_required` until the next SSO sign-in | At most 8 h; immediate on refusal |
| Opt-in fallback password session | Allowed only if `last_admitted_ms ≥ now−8 h` and the account has not been refused since; the session expires at `min(normal, last_admitted_ms+8 h)` | At most 8 h |
| Group-based deny on a linked account's password session | Applies (group evidence treated as unknown; group allows don't apply) | Immediate |
| Back-channel logout (OIDC providers that support it) | Every session for that subject ends on every Border in the group | Standalone immediate; HA at most the session re-check, with the logout marker kept for longer than the 5 min bound |
| Client sign-out while the Border is reachable | Server session revoked | Immediate |
| Client sign-out while the Border is unreachable | Revocation retried on next activation; the user is told "server session remains until HH:MM" | Absolute session expiry, at most 8 h |
| Admin disables or revokes an account | Sessions and devices revoked | Immediate |

SCIM is out of scope for 2.0.
