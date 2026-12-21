# Installer trust and upgrades

Start from a trusted checkout owned by the installing user. Run the installer as
that user. The checkout, its manifests, the local OS account, Git, Python, PATH,
configured package sources and installed tools are trust boundaries.

## What changed

- Node.js upgrades use the configured OS package manager after confirmation.
  If it cannot provide a supported version, use your approved Node distribution
  and rerun preflight. No NodeSource setup script runs as root.
- A new legacy Hermes installation uses uv with the exact commit from
  [the Hermes compatibility policy](../config/hermes-hud-compatibility.json)
  and requests MCP support. Hermes requires an editable installation. Keep its
  verified source under ~/.local/share/netclaw/hermes-<revision> in place and
  protect it from changes. An existing incompatible installation stops for
  explicit repair. The installer no longer force-reinstalls it.
- The legacy uv bootstrap and gtrace installer verify release archives from
  [the source manifest](../config/installer-sources.json) before selecting
  regular binary members. Supported targets are x86-64 and arm64 on macOS
  and glibc Linux. Keep ~/.local/bin on PATH. A different existing binary is
  preserved and blocks installation. Review and relocate it before retrying.
  The scoped gtrace adapter retains its versioned Go build.
- External component checkouts use exact HTTPS origins and commit IDs. Most
  reuse [the compatibility manifest](../config/fastmcp-external-patches.json).
  A mismatched origin, revision, staged changes, unrecognized tracked changes
  or nonignored untracked files stop that component. The installer leaves the
  checkout in place. Back up local edits and inventory before moving it aside.
  Reinstall from a fresh directory. Never overwrite operator data to fix a pin.
- Check Point, Sketchfab, ComfyUI and Markmap use npm ci with lifecycle scripts
  disabled during acquisition. Their explicit builds still run project code.
  Markmap lacks an upstream npm lock, so this repository supplies one. A
  different local lock requires manual reconciliation. GitHub MCP and Batfish
  pulls use OCI digests. The obsolete-pip upgrade accepts only a pinned wheel.
- Install Chrome or Chromium yourself for Chrome DevTools. The component uses
  chrome-devtools-mcp 1.17.0. Install nmap and tshark before selecting nmap or
  Packet Buddy. The installer does not grant raw-socket capabilities or expand
  the nmap address scope. Restricted operations may need administrator review.
- Computer Use requires a separately reviewed desktop installation. Provision
  the actions under the selected runtime home's skills/computer-use/scripts
  directory. Bind VNC and noVNC to loopback on 5900 and 6080. The component
  checks executable actions and listening addresses with ss. It never installs
  mutable skill scripts, runs service provisioning or restarts system services.

## Reviewing pins and failures

Archive checks use precommitted SHA-256 values, not checksums fetched alongside
the download. The initial values come from the official uv 0.13.13 and gtrace
v0.15.1 GitHub release asset metadata. For upgrades, verify the publisher and
release, compare every platform digest with freshly downloaded bytes, review
the change, and update the manifest and tests together. For Git updates review
the source diff, lockfiles and compatibility patches before advancing a pin.
Run the installer tests and catalog checks in the [verification record](../specs/288-installer-supply-chain/verification.md).

Verification logs identify successful source commits or artifact digests.
Failures deliberately omit child command output for Git and binary downloads.
The legacy installer may continue other selected components and report a
nonzero result. Do not treat a partial installation as successful.

These pins detect changes after selection. They do not prove publisher identity,
replace dependency review or verify independent signatures. The package-build
environment filter reduces inherited provider secrets. It retains the user's
home, package settings and PATH. It is not a sandbox. Use an isolated account
for builds, especially when private package sources are configured. Existing
runtime tools, ignored build products, transitive packages, optional external
installers and first-use MCP downloads are not comprehensively attested.
