# Verification
`pytest tests/enterprise-compat`: 18 passed (budget breaches, latching, device scope, time with an injected clock, parent-capped delegation, no replay after an unknown outcome, sign/verify round trip, edited registry, wrong key, forged signature, CLI sign then require-signed). Not verified: any use of the tracker or signature by a running Border, member or HUD.
