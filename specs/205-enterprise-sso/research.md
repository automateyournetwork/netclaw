# R16 design decisions

Use OIDC code flow for standards-based providers and an OAuth user adapter for GitHub. Provider-specific rules, membership claims, key verification and official documentation are recorded in the [provider design](provider-design.md).

The Border is the confidential client. CLI and VS Code use a device grant served by the Border. Mobile keeps its verifier inside the app and receives a separate one-use deep-link code. This allows native entry even when the configured upstream provider has no device endpoint. [Client design](client-design.md)

Identity and revocation belong to the existing R15 installation or signed HA generation. Use the named subject for R15b private content. Private credential references and sealed, short-lived authorization transactions belong on the Border. Durable account linkage belongs in the existing account authority. The membership lease is at most five minutes. [Identity design and HA qualification](identity-design.md)

Use a private HTTPS origin for the live generic provider. Vendor registration belongs to the customer. The current Azure tenant and Google project are suitable places to register the test applications. A cloud compute subscription alone does not establish directory-administrator rights or a managed test user's membership. External provider acceptance requires the customer registration, interactive sign-in, and separate enterprise policy witnesses.
