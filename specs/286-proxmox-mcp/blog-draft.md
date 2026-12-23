# Draft: NetClaw meets Proxmox VE

_Status: draft for owner review (Principle XVII). The WordPress MCP server was not available in the implementation session, so this has not been posted._

Most network labs live on a hypervisor. Until now NetClaw could configure the vSRX or the router inside a lab but could not see the box it ran on. NetClaw 2.5.0 adds Proxmox VE through the external rust-proxmoxmcp server, pinned to a signed release.

**Read-only by default.** Ask "is the cluster healthy?", "which guests are running on pve?" or "show the firewall rules for guest 600". NetClaw answers from 36 read tools: cluster, nodes, guests, storage, tasks, snapshots and firewall. Its token has no write tier, so a stop request is refused before it reaches Proxmox.

**Governed lab changes.** Lab mode turns on change sets for snapshot rollback, guest restore and removal, firewall rules and HA rules. Every change follows the NetClaw pattern: observe, record a GAIT baseline, plan, show the server's preview, apply, then verify the result against what was expected. Lab mode waives the second approver and nothing else. A guest tagged `protected`, or pinned in the server's inventory, is still refused.

**Two people for production.** In two-person mode the server runs as a system service under its own account. The agent can plan and apply but cannot approve, read the approver's token or swap the binary. A second person reads the stored preview and approves it with `proxmox-approve.sh`. `diagnose` refuses the setup if the agent's account has passwordless sudo, because sudo would undo the separation.

**One switch for one-step tools.** `PROXMOX_ALLOW_DIRECT_COMMIT=true` adds start, stop, clone, create, resize and backup tools that take effect in one call. They still need a change request and a GAIT record, and protected guests still refuse anything that would interrupt them.

**Signed installs.** The server binary is checked against the pinned sha256 and the published checksum, and its cosign signature must come from the release workflow. Before shipping, we fed the installer a modified tarball, a rewritten checksum, a corrupted signature and a genuine signature from another release. It refused all four and installed nothing.

**Found along the way.** Live testing turned up two upstream bugs, both fixed and released before this one. Firewall fingerprints depended on JSON key order (rust-proxmoxmcp 1.1.1). A configuration reload did not apply newly protected guests until a restart (1.1.2).

Setup: `scripts/install.sh --add proxmox`, a least-privilege API token in `.env`, then `scripts/proxmox-enable.sh enable`. See `docs/PROXMOX.md`.
