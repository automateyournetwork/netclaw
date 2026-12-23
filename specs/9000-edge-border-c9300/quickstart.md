# Quickstart: NetClaw Edge Border on the Catalyst 9300

Preconditions: `.env` has `C9K_HOST/USERNAME/PASSWORD` (0600); you are on the lab VPN; no other NetClaw session is changing the switch (see below).

1. **Preflight (read-only)**: `scripts/catalyst-edge-install.sh preflight` reads IOS-XE version, IOx and app state, free SSD/DRAM, management addressing, AAA, who else is logged in, and recent config events. It prints what it would change and stops.
2. **Coordinate**: if another session is working on the switch, agree on a window. The installer refuses to proceed while an exclusive lock is held.
3. **Build**: `scripts/catalyst-edge-install.sh build` produces `netclaw-edge.tar` (linux/amd64) and checks size and hygiene (no secrets).
4. **Install**: `scripts/catalyst-edge-install.sh install` snapshots config, applies the manifest (enable IOx if needed, attach to the management network, set the resource profile), copies the tarball to `usbflash1:`, runs `app-hosting install/activate/start`, then applies the feeder settings and prints the manifest.
5. **Certificate**: issue on your workstation, deliver to the container; create the DNS A record for `netclawoncatalyst.automateyournetwork.com` → the container address (asks first).
6. **Use it**: over the VPN open `https://netclawoncatalyst.automateyournetwork.com:8443`, sign in with a device account; create a harmless VLAN, approve, verify, delete it.
7. **Remove**: `scripts/catalyst-edge-install.sh remove` undoes the manifest in reverse and verifies a clean comparison.

**Validation scenarios** map to the spec: S1 install/health/restart; S2 generate a log and see it ≤ 10 s; S3 good, bad and blocked sign-ins; S4 create → verify → delete, plus a deliberately bad change that rolls back; S5 Guest Shell read and write; S6 pyATS before/after capture; S7 later, federation.
NetClaw never issues `reload`; to test reload survival, reload the switch yourself and watch the Border return.
