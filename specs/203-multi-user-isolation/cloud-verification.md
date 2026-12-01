# Named workspace failover across GCP, Azure and on-prem

On November 29, 2026, a named user created a private conversation on a GCP Border, then opened the same records through an Azure Border. After the GCP virtual machine stopped, the user could still sign in to Azure, open the original records and create new ones. An independent sign-in on the on-prem Border recovered the same original and new file contents.

| Stage | Observed result |
| --- | --- |
| Deployment | One fresh GCP VM in `us-central1-a`, one fresh Azure VM in `eastus` and a Mac-hosted on-prem participant each ran a signed R15a Border, one etcd identity voter and one rqlite content voter. Read-only provider metadata identified each VM. The two cloud guests returned matching SHA-256 hashes for eight deployed protected-server, workspace and identity modules. |
| Identity | Three separately enrolled installations shared one signed identity group and generation. The client verified the TLS identity, accepted signing anchor, signed manifest and installation at each independent login. Two accounts shared a display name and had distinct immutable subjects. |
| GCP home | The original account created a conversation, a file and a Canvas through protected HTTPS. Azure returned the same subject and resource IDs after a fresh login. SHA-256 matched for both the original file and Canvas. Repeating the original file creation with its original nonce returned the original resource ID. |
| Isolation | Before and after the outage, the second named account signed in to Azure. Its list omitted the original resources and a direct request for the original file returned HTTP 404. |
| Whole VM outage | The provider reported the exact GCP instance `TERMINATED`. Its Border, identity voter and former content leader went offline together. Azure became content leader. Azure and on-prem each obtained a linearizable identity read from the surviving etcd majority, whose leader was on-prem. |
| New work | With GCP still offline, the same subject signed in on Azure, recovered the original IDs and hashes, and committed a distinct conversation with a new child file. The independently authenticated on-prem Border read back the original and new file hashes and confirmed the new parent reference. |
| Audit | The surviving content quorum retained 31 committed audit events. After starting the protected server's audit projection on both surviving installations, Azure and on-prem independently produced 31 distinct GAIT commits each. The test matched the delivery counts to each actual Git log. |

The signed group approved all three locations for this subject. Test traffic traversed coordinator-owned SSH forwards between private loopback services. GCP accepted IAP SSH, and Azure accepted SSH from the campaign's single management address. The exercise covered loss of the GCP VM. Failure of the on-prem coordinator and its tunnel transport was outside this test. The cloud applications performed data operations with empty worker selections. The separate runtime evidence covers execution, and the [storage qualification](contracts/storage.md) covers refusal by an isolated former leader and unexpected store membership.

## Retirement and cost

Retirement was verified at 22:35:04 UTC. GCP returned zero campaign instances, disks, addresses, forwarding rules, routers, routes, firewall rules, subnets and networks. The Azure campaign group and its seven contained resources were retired. Azure had also created a regional Network Watcher and resource group during allocation. The campaign verified both creation events, checked for child flow logs, packet captures, connection monitors and unrelated regional networks, then retired the watcher and its empty group. A subsequent regional watcher inventory matched the initial empty inventory.

The campaign SSH key was absent from the GCP OS Login profile, its nested SSH-key inventory, project metadata and Azure's registered SSH keys. The surviving participants stopped their eight campaign processes. All 30 local campaign ports and both SSH control sockets were closed. The finite campaign guard exited.

GCP's creation and stop times spanned 576 seconds. Azure's VM creation through independent deletion verification spanned at most 799 seconds. At the campaign's hourly rate bounds, the compute portion was USD 0.042633. Keeping the full USD 1.70 disk, IP and network allowance yielded a conservative allocation of **USD 1.74264** against the original USD 2.50 reservation and USD 5 campaign target. Open reservations are zero. Provider billing is pending.

The [sanitized acceptance index](cloud-acceptance-20261129.json) contains SHA-256 hashes of the original identity, data, audit, fault, cleanup and accounting receipts. The private originals are under `~/.local/share/netclaw/spec203-isolation-YPXjmkso/cloud/`. The acceptance index SHA-256 is `6d1db1e3389726849f66c452f0ff7a73531fc63e723818c360156ac535c4746d`.
