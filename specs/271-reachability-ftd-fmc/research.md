# Research

- **Deployed policy on the FTD:**
  - FMC deploys the access control policy to FTD as LINA access list `CSM_FW_ACL_`, applied with `access-group CSM_FW_ACL_ global`.
  - Each entry carries `rule-id N`. Remarks `rule-id N: ACCESS POLICY: ...` and `rule-id N: L4 RULE: name` or `L7 RULE: name` name the source rule.
  - Zone conditions are rendered as `ifc NAMEIF`. Trust rules are rendered with the `trust` action.
  - Rules with application, URL or user conditions are permitted in LINA and decided by Snort.
- **FMC REST API v1:**
  - A token comes from POST `/api/fmc_platform/v1/auth/generatetoken`, through the `X-auth-access-token` and `DOMAIN_UUID` headers.
  - Configuration is read from `/api/fmc_config/v1/domain/{uuid}/...`. With `expanded=true`, objects come back with their values.
  - `deployment/deployabledevices` lists devices whose configuration differs from what is deployed.
- **Rule semantics:**
  - ALLOW and TRUST permit; the BLOCK variants deny.
  - MONITOR logs and continues; disabled rules are ignored.
  - The policy default action (BLOCK, TRUST, or intrusion or discovery permit) applies last.
