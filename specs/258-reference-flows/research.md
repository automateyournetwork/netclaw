# Research

- **Why derive references from permits.** A useful reference differs from the failing flow in as few fields as possible, so the divergence isolates the cause. The cheapest candidates already in authorized evidence are the services the path explicitly permits toward the same destination: access-list permit entries and BIG-IP port lockdown lists. They need no new device queries. Other hosts in the same network and memory reuse (AC77) are later.
- **Never trust a reference blindly.** An operator's "this works" may be stale. The reference is re-analyzed on the same evidence and used only if it works. Configuration is never copied from it (AC61): two flows can differ legitimately, and the decision belongs to the policy owner.
- **Alignment.** Paths are aligned by identifier and hop index. The comparison stops at the first routing or decision difference on a path, since later hops are not comparable. Per-position access-list results and NAT kinds are compared separately, so a security difference names both entries.
- **Live (2026-12-19), workshop CSR1000v and BIG-IP over the workshop VPN, read-only:**
  - **Derived reference:** tcp/443 to the BIG-IP self IP is BLOCKED. The derived reference tcp/161 works, and the earliest divergence (security, confirmed) is the BIG-IP port lockdown. This used 2 devices, 16 commands and 1 reference analysis.
  - **Supplied reference:** tcp/8443 also worked. It reused the cached evidence with no new commands.
