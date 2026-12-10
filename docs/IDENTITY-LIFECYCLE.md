# Identity lifecycle and revocation bounds

This page is for administrators of a named or SSO-protected NetClaw installation. It says how quickly access ends when someone leaves, and what NetClaw does not do.

## SCIM is out of scope for 2.0

NetClaw 2.0 does not accept SCIM provisioning or deprovisioning. Nothing pushes a user removal into NetClaw. Access ends because NetClaw asks the identity provider again: on a regular re-check, when a session is renewed, and when the provider sends a back-channel logout. The bounds below follow from that design.

## Revocation bounds

These bounds apply after you remove a person, or the group that grants their role, at the identity provider.

| Session type | Access ends | How |
|---|---|---|
| SSO session in any client (HUD, VS Code device flow, CLI, Mobile SSO) | within **5 minutes + 30 seconds** | The provider is re-checked every 5 minutes, and renewal is a full provider round trip that re-evaluates groups and app roles. The extra 30 seconds is clock tolerance. |
| Provider back-channel logout (for example Keycloak) | at the next request, on **every Border in an HA group** | Back-channel logout ends the person's sessions on every Border in the group, not only the one the provider called. |
| An explicit provider refusal at sign-in or renewal | **immediately**, for every session type, phones and fallback passwords included | |
| Opt-in fallback password, or a bound phone's device-key authority, for an SSO-linked account | within **8 hours** of the last successful provider admission | Both are off by default. An administrator enables a fallback per account, and the change is audited. |
| Local-only account | **immediately** when an administrator disables it | |

SSO sessions also have an absolute limit of 8 hours. While a provider still admits a person, a local password linked to that SSO account is refused, unless an audited fallback is on. When the provider stops admitting the person, the linked password is suspended too.

## What was measured (R20A, spec 209)

| Removal path | Topology | Measured |
|---|---|---|
| Keycloak back-channel logout | 3-node local group; 3 GCP zones; 3 AWS zones; 3 Azure regions; Azure + GCP + AWS | about 0.2 s to 1.8 s on every node |
| Microsoft Entra group removal (Entra sends no back-channel logout to NetClaw) | 3-node local group; 3 Azure regions; Azure + GCP + AWS | about 298 s to 302 s, inside the 330 s bound |

For providers without a back-channel logout (Entra, Google, GitHub, Apple), plan on the full 5 minutes 30 seconds. If you need someone out sooner, also disable their NetClaw account; that takes effect immediately.

## Related

- [HUD access](HUD-ACCESS.md)
- [Local access keys](LOCAL-ACCESS-KEYS.md)
- [Retention](RETENTION.md)
- [Integration credentials](INTEGRATION-CREDENTIALS.md)
