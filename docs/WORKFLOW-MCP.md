# Run NetClaw workflows through CML MCP and pyATS MCP

Ask for **the MCP source** when you want live controller inventory and direct SSH to approved management interfaces. The same saved graph runs under either engine. [Composer](WORKFLOW-COMPOSER.md) also supports synthetic workflows and a separate CML console path. Saving a draft or changing engines never creates a timer.

## Try it in private chat

Use separate messages and substitute the exact aliases in your local inventory.

1. “Draft maple-fabric with the MCP source for SPINE1, SPINE2, LEAF1, LEAF2, LEAF3 and LEAF4. Check CML readiness and use direct pyATS SSH for management interface status and IPv4 BGP. Join all three checks, keep a private report and explain only alerts. Use native by default. Show the draft.”
2. Check the aliases, source, engine, steps, private destination and Review code. “Save the reviewed maple-fabric draft as version 1.”
3. “Run maple-fabric v1 once on the live MCP source with native. Wait for completion and copy the receipt.”
4. “Rerun maple-fabric v1 once with Swamp for every step using the same MCP source.”
5. “Show maple-fabric history and the original receipt for each run. Which steps ran and which were skipped?”

If the agent sees an in-progress shell session, it must collect the rest of that session's output. A timed-out or empty reply is an unknown outcome. Check `compose history` and `compose receipt` before deciding whether to issue another run. The operator's usage importer requires a single completed trace containing the full tool receipt. A transcript reconstructed later cannot substitute for that trace.

## What each job does

| Job | Operation | Read and evidence |
| --- | --- | --- |
| ready | `cml-node-operations.booted` | CML MCP `get_nodes_for_cml_lab` verifies each bound node ID, label, lab, IOL XE type and boot state |
| mgmt | `pyats-network.management` | pyATS MCP checks the testbed, then runs `show ip interface brief` on each router and verifies its approved management address and up/up state |
| peers | `pyats-routing.bgp` | pyATS MCP checks the testbed, then runs `show ip bgp summary` and validates the Genie output before comparison |
| check | `studio.assess` | Join the three inputs, check alerts and gaps, and select the verdict |
| brief | `studio.report` | Keep the result private and bind the evidence to a GAIT evaluation |
| why | `pyats-troubleshoot.explain` | Return deterministic advice when an alert exists. Otherwise the guard skips this step |

There is one logical job per row. The three reads are independent inputs to the join. Both engines serialize dispatch. The six-router example makes one CML MCP call, two pyATS inventory calls and twelve pyATS show calls. Both sides of eight links yield sixteen peer observations. No per-step model is required. The first complete result establishes the baseline for the next run of that exact version. Inspect the expected neighbors independently on a new fabric.

A failed connection, unparsed CLI, refused tool, missing provider or changed binding stops the run. Use the audit trail to identify attempted steps. A failed read is not a clean bill of health. No fallback engine, fixture or console command is substituted. Deployment is restricted to one trusted local operator.

## Add read-only checks

Keep the required CML readiness and BGP steps. Add any of these steps before the assessment and include their IDs in its dependency list. Each extra read makes one inventory call followed by one structured pyATS show call per alias.

| Example step | Approved command | Assessment input |
| --- | --- | --- |
| `cpu:pyats-health-check.cpu` | `show processes cpu` | Highest five-minute CPU percentage |
| `mem:pyats-health-check.memory` | `show processes memory` | Highest processor pool usage, rounded up to the next whole percent |
| `release:pyats-health-check.version` | `show version` | Distinct IOS release count |
| `links:pyats-topology.cdp` | `show cdp neighbors` | Directed neighbor entries and devices reporting no neighbors |

Use `check:studio.assess:ready,mgmt,peers,cpu,mem,release,links:75` when including all seven reads. Only CPU and memory use the threshold. They alert strictly above it. CDP and release diversity are informational. An entry at both ends of one link counts twice. A release count of one says nothing about whether that release is approved.

Allow enough time for serial collection. Each provider exchange has a 75-second budget. Swamp checks an overall budget of 45 seconds plus 80 seconds per live read at dispatch boundaries. A chat client can time out first. Wait for the existing process and verify its receipt before considering another run.

## Install the optional MCP profile

Start with the matching NetClaw checkout, its workflow-studio skill, a working Linux OpenClaw installation, Git, uv, OpenSSH and a configured GAIT workspace. Use a dedicated private path without spaces. From the checkout on Linux run:

```sh
umask 077
base="$HOME/.local/share/netclaw"
mkdir -p "$base"
bash scripts/workflow-mcp-setup.sh "$base/studio-mcp"
```

The script creates a new directory, checks out the two reviewed upstream revisions and installs them into distinct Python 3.12 environments. It never replaces an existing installation. The providers use different SDK versions. NetClaw exposes only the selected upstream functions on short-lived stdio MCP servers. It checks initialization, the exact exposed tool set and the tool response in each session. This path uses the upstream server implementations behind dedicated adapters. It does not connect to an existing HTTP daemon or an arbitrary MCP URL.

- CML MCP uses the controller's private bearer session through a restricted GET client with a pinned leaf certificate. It strips operational data including serial console details before upstream validation. Capacity and identity preflights use direct, pinned CML API GETs separately from the MCP job.
- pyATS MCP receives an ephemeral private testbed. Each approved alias has a host-key pin, SSH-only connection and non-admin local login. Unicon initial configuration commands, interactive escalation and command retries must remain disabled. Only structured Genie results are accepted. Studio discards raw CLI and retains normalized evidence in the private library.
- Optional Swamp requires the local CLI and a configured account on the gateway PATH. See [setup and authentication](WORKFLOW-COMPOSER.md#optional-swamp-setup). Native has no Swamp dependency.

### Bind the inventory on the operator host

Use the operator-owned `workflow-studio` directory under the selected runtime home, normally `~/.openclaw/workflow-studio`. Use mode 0700 for private directories and 0600 for files. Keep all four files outside Git and out of chat. Avoid changing a working pilot's console inventory.

| File | Contents |
| --- | --- |
| `mcp-root` | One canonical absolute path to the private provider directory prepared above |
| `cml-session` | Existing operator session from the [pinned CML setup](WORKFLOW-STUDIO.md#cisco-modeling-labs-211--optional-read-only-source) |
| `mcp-devices.json` | Controller IPv4, approved certificate digest, lab UUID, node UUIDs, management ports, verified RSA host public keys and private IPv4 addresses |
| `mcp-login.json` | Map each exact alias to a private object with `username` and `password`. Use a dedicated non-admin account. The lab profile accepts 16–64 password characters from letters, digits, dot, underscore and hyphen. Respect the image's own length limits. |

Illustrative shape for the mapping, with placeholders that must be replaced before use:

```json
{
  "host": "CONTROLLER_IPV4",
  "certificate_sha256": "VERIFIED_LOWERCASE_HEX",
  "lab": "LAB_UUID",
  "nodes": {"R1": "NODE_UUID"},
  "management": {
    "R1": {
      "ip": "PRIVATE_IPV4",
      "interface": "Ethernet1/0",
      "host_key": "ssh-rsa VERIFIED_PUBLIC_KEY_BASE64"
    }
  }
}
```

Choose one to six approved aliases. Verify the node IDs, DHCP leases and device host keys via a trusted console before connecting. Management uses private IPv4 addresses. Restrict VTY and interface ingress to the lab VM, allow DHCP replies, keep management out of the BGP routing table, and disable unrelated management services. Do not bridge a lab into a LAN without operator approval. Verify the same host keys and addresses after a restart. A changed mapping requires a new reviewed draft. Login secrets stay outside the saved definition.

The capacity gate expects a single healthy compute with more than 6 GiB free RAM, sampled CPU below 60% and one-minute load below 3.5. These are conservative qualification limits for the lab. Studio never creates, starts, stops or configures nodes. The managed copy was provisioned separately.

### Equivalent CLI for operators

```sh
python3 -I scripts/workflow-studio.py compose draft-mcp maple-fabric new native SPINE1,SPINE2,LEAF1,LEAF2,LEAF3,LEAF4 ready:cml-node-operations.booted mgmt:pyats-network.management peers:pyats-routing.bgp check:studio.assess:ready,mgmt,peers:75 brief:studio.report:check why:pyats-troubleshoot.explain:brief
python3 -I scripts/workflow-studio.py compose save maple-fabric REVIEW
python3 -I scripts/workflow-studio.py compose run maple-fabric v1 native mcp
python3 -I scripts/workflow-studio.py compose run maple-fabric v1 swamp mcp
python3 -I scripts/workflow-studio.py compose history maple-fabric
python3 -I scripts/workflow-studio.py compose receipt maple-fabric
python3 -I scripts/workflow-studio.py compose usage maple-fabric
```

Substitute the current 16-character review code. Direct CLI calls create workflow Git receipts. Use the skill's `--chat` invocation from the active GAIT workspace for a linked session turn. The agent's [post-run usage import](WORKFLOW-STUDIO.md#usage-evidence-and-engine-checks) is a separate operator action. The CLI history and usage summaries show the latest 20 runs. Use a larger private snapshot for a longer experiment.

### Swamp integration

- [Discovery and planning](../extensions/swamp/netclaw/CATALOG.md) provides coverage, search, description and comparison of selected skills across sources. The `plan` method turns an explicit operation list into a proposed step list or reports blockers.
- [Execution](../extensions/swamp/netclaw/README.md) dispatches one admitted operation per job and checks Swamp history. Studio retains authority over the version, provider, operation arguments, step order and evidence.
- [Evidence](../extensions/swamp/netclaw/EVIDENCE.md) shows history, results and paired usage from a private verified snapshot even when the lab is off. For a larger comparison, select chronological pairs explicitly with `benchmark`. Use snapshot-local indices and keep a separate log of exclusions and retries.

The local extension trusts the operating system account, checkout, CLI and dependency environments. Running code under that same identity is not a security boundary. Keep the account private. Never distribute a staged evidence repository. Neither a catalog entry nor a Swamp approval grants permission to configure a device or deliver a message.

## Recheck the installation

```sh
bash tests/workflow-studio/run-tests.sh
python3.12 -I tests/workflow-studio/test_swamp_catalog.py --swamp
python3.12 -I tests/workflow-studio/test_swamp_evidence.py --swamp
```

These checks exercise offline controls and the real CLI with separate fixture records. Run the reviewed live workflow explicitly to verify actual management connectivity. See [qualification](../specs/319-workflow-mcp/verification.md) for the separate live evidence.
