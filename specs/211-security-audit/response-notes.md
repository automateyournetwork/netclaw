## 8. Additional hardening beyond the report

These changes go further than the findings required. They came from product-owner decisions taken during remediation.

- **BGP transport authentication (F-003 residual).**
  - The NCFED protocol draft now specifies the tunnel-claim authentication (capability 202, NCTUN v2
    challenge/HMAC/ACK-NACK).
  - It also states that AS-number matching is not authentication. It recommends TCP-AO, falling back to TCP-MD5,
    and GTSM for adjacent peers, and requires per-peer import filters and max-prefix limits.
  - The daemon adds opt-in per-peer import prefix filters, max-prefix limits (NOTIFICATION Cease/1) and TCP-MD5 on
    Linux. If MD5 is configured but cannot be applied, the daemon refuses to start.
  - Tested between two unmodified daemons on a stock Debian kernel. Matching keys establish a session; a wrong or
    missing key never does, and the kernel's MD5 failure counters increase.
  - TCP-AO and GTSM are not implemented yet.
- **Signed push (F-022).**
  - The Border signs every push payload with a dedicated ECDSA P-256 key, delivered to the phone over the
    authenticated enrollment channel.
  - The phone checks the member id, key id, a ±300 s timestamp window, the signature and a single-use nonce before
    any content is used.
- **Dependency management (F-001).**
  - Security-floor overrides patch the Hermes companion's exact upstream pins. Advisories on those manifests fell
    from 72 to 1.
  - fastmcp moved to 4.1.2, which clears both advisories.
  - Dependabot runs weekly, a weekly OSV scan reports results, and `docs/DEPENDENCY-POLICY.md` sets remediation
    targets: Critical 7 days, High 30, Medium 90, Low the next release.
- **VM bootstrap (F-009).**
  - The fix was requalified on local Debian 12 and Ubuntu 24.04 amd64 machines that match the production images.
    Every tampered download or key aborts the run before anything is installed.
  - The requalification found two further defects, both now fixed:
    - root extracted archives with their stored owners, so binaries run as root were owned by login UIDs;
    - the Docker key check accepted an extra appended key.
