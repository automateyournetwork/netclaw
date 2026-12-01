# Implementation plan

Use the existing protected session endpoint, native secret stores, private SQLite authority and installation-bound profiles. Preserve original issuer and subject for owner history. Check the persisted Risk role before exposing human services, including upgrades. Use the selected Border's current authority for each request. Keep recovery off HTTP.

1. Reconcile installed role sources before starting member services or initializing credentials.
2. Extend the existing authority transactionally with named principals, per-account session revocation, private recovery grants and a durable audit outbox.
3. Extend the existing login contract across all three clients and key recovery references by principal.
4. Exercise normal entry points, legacy migration, outages, late responses, cold-member behavior and qualification on each claimed placement.

On November 29 the owner selected one identity per HA group. Use the signed group
manifest to select named access. Each Border reads current identity authority
from quorum. Existing standalone credentials belong to their original installation.
Keep a node's native cookies and CSRF values on their issuing origin. After a
verified move, the same group account can establish a fresh session. Use a fresh
local three-voter group for fault qualification.

Constitution review: reuse the protected bridge and the installer. Preserve local audit, ownership checks, installation boundaries and original operation proofs. Source integration and publication retain their independent lifecycle.
