# Research: spec 211 (R21 security audit remediation)

Phase 0 decisions behind `plan.md`. Facts were gathered between 2026-12-10 and 2026-12-11, from HEAD `e26176c7`
and the assessed snapshot `726038b6`. Per-item evidence is in `triage/*.md` and `evidence/`.

## R1. Triage method: verify every item before changing it

- **Fact:** the assessment has 81 scored findings, 31 Appendix C observations (reachability untraced) and Appendix
  D. Its own text says Appendix C is excluded from severity totals and several entries omit file paths.
- **Decision:** treat every item alike. Read the cited code at HEAD, reproduce when the impact is network- or
  tool-level, then record one of five states: FIXED, ALREADY-FIXED, FALSE-POSITIVE, ACCEPTED or DEFERRED.
  `check_ledger.py` enforces exactly one state per item.
- **Alternative rejected:** fixing every item as reported. Some items were not reachable (for example C#5 and
  F-018). Changing them would add risk with no security gain.

## R2. NCTUN tunnel-claim binding (F-006/F-030)

- **Fact:** a same-source-address check gives no protection behind ngrok or a relay, because every peer then shares
  one source address. An independent review confirmed this.
- **Decision:** bind the claim to the BGP session. Each side sends a 16-octet nonce in a new capability (202); the
  claim proves knowledge of both nonces with an HMAC over an acceptor challenge; an explicit ACK or NACK follows.
  Legacy peers fall back to a same-source, non-loopback check, with an opt-in to relax it.
- **Limitation (stated in the NCFED draft):** the nonces travel in cleartext OPENs, so the binding stops off-path
  attackers only.

## R3. BGP transport authentication (F-003 residual)

- **Fact:** CPython exposes `TCP_MD5SIG` only through raw `setsockopt` on Linux. macOS has no per-socket TCP-MD5.
  Linux TCP-AO needs kernel 6.7 or later and has no portable Python API. The OrbStack and Docker Desktop kernels
  lack `CONFIG_TCP_MD5SIG`.
- **Decision:** add per-peer import filters and max-prefix limits (Cease/1) on every platform, plus TCP-MD5 on
  Linux. If MD5 is configured and cannot be applied, the daemon refuses to start. The draft recommends TCP-AO
  first. The MD5 test ran on a stock Debian kernel under QEMU.
- **IANA:** codes 200-202 are in the RFC 8810 First Come First Served range. Owner decision 2026-12-11: no
  registration. The draft requests no IANA action and states the collision risk.

## R4. Push authenticity (F-022)

- **Fact:** the phone pinned no Border signing key. The TLS host credential rotates under ACME. FCM and APNs data
  payloads are limited to 4 KB.
- **Decision:** add a dedicated ECDSA P-256 push key on the Border, delivered in the authenticated enroll and hello
  replies. The signed bytes use a length-prefixed canonical encoding, not JSON, so Python and Dart cannot disagree
  on escaping. The phone checks the member id, key id, a 300-second window and a single-use nonce. Oversized
  content becomes a signed wake-up message.
- **Alternatives:** showing approvals as "pending verification" (rejected by the owner), or accepting the risk
  (the round 1 state).

## R5. Dependency residuals (F-001)

- **Fact:** Hermes v0.21.6 pins vulnerable versions exactly upstream. uv `--override` cannot beat an exact `-c`
  pin, and cannot run under `--require-hashes`.
- **Decision:** a tracked `config/security-overrides.txt`. The installer strips overridden names from the
  constraints copy it passes to uv. Hash-locked channel locks are regenerated with patched versions. Users can
  override with `NETCLAW_DEP_OVERRIDES` or opt out with `NETCLAW_SECURITY_OVERRIDES=off`.
- **Decision:** fastmcp moves to 4.1.2, the lowest release that clears both advisories, because the full contract
  run showed no regression. Dependabot runs weekly with upstream caps ignored, and `docs/DEPENDENCY-POLICY.md`
  sets the SLAs.

## R6. VM bootstrap requalification (F-009)

- **Fact:** the real VMs use the `debian-12` and `ubuntu-2404-lts-amd64` images. OrbStack can create amd64
  machines with systemd on this host, with no billable cloud.
- **Decision:** requalify there. Stubs are limited to Rosetta gaps and cloud-only inputs. The run found two defects
  that were then fixed: archive ownership under root `tar`, and an appended Docker key passing the check.
