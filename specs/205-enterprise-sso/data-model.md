# R16 identity and transaction data
| Record | Authority and lifecycle |
| --- | --- |
| Provider | Customer-private config binds a unique display ID to an HTTPS issuer and policy. Secrets are file references. |
| External identity | Within one R15 namespace the (issuer, subject) pair resolves to one named account. Account disable, link changes and policy mutations use the R15 authority and audit. |
| Session | The opaque session is resolved by the issuing authority. Membership validity and absolute expiry cap every privileged read. Public projection preserves the named reference subject. |
| Login transaction | Hash-indexed, five-minute, one-use record scoped to an installation or group generation. Stores the selected ingress, client, verifier challenge and browser bindings. Sealed transient state carries the verified identity until consumption. Never retain upstream access tokens. |
| Device approval | Random short human code identifies a pending approval. The separately generated device secret and verifier are required to collect the completed grant. |

Signed provider logout records include the client audience, event identifier, provider issue time and the applicable upstream subject or session ID. The identity authority keeps the cutoff needed to refuse an older, delayed grant. The raw signed token stays out of the account store. A bounded provider logout continuation can survive the local session's revocation long enough for the user to explicitly end their IdP session.
