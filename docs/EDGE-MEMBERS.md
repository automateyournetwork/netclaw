# Edge Border members: core, remote (NCFED) and standalone

The Edge Border does its work through **members**: small agents with one job and read-only tools. The Border routes a request to
a member, the member answers, and the Border relays the answer. This page covers which members run where, how they fit the switch's
small memory, and how to add more.

## The memory budget (why members take turns)

IOx gives the whole app about 2 GB. The Border is given **1888 MB** of it. What sits in that pool, measured on a C9300 (IOS XE 26.02.01):

| Process | Resident memory |
|---|---|
| OpenClaw gateway (the Border's own agent) and its workers | 600 to 870 MB while awake |
| One member's agent turn (`openclaw agent --local`) | about 600 to 700 MB |
| Protocol speakers, Edge app, MCP server, BGP daemon | about 450 to 500 MB together |

The gateway and one member fit together. Two members at once, or the gateway plus two, do not. So:

- **One member runs at a time** (`NETCLAW_MEMBER_MAX=1`, margin `NETCLAW_MEMBER_MARGIN=0.10`). Others wait for room; they are not refused.
- **A member is admitted only if there is room.** A member needs about 600 MB free plus the margin. If there is not, the check shows
  `member could not be woken: insufficient_memory` and is retried every 5 minutes.
- **Members shrink themselves:** `MALLOC_ARENA_MAX=2` and a Node heap cap (`NETCLAW_MEMBER_NODE_HEAP_MB`, default 448).

### Modes: cold, warm, hot

Each member has a mode (set `NETCLAW_MEMBER_MODE_<NAME>`; the default is `auto`, which picks one from the container's memory and the member's measured size):

- **cold**: started for a check or a request and stopped after a short idle (`NETCLAW_MEMBER_IDLE_S`, 10 minutes). The default for the core members.
- **warm**: started on first use, kept until evicted or idle for an hour.
- **hot**: started at once and kept.

Scheduled checks (CVE every 6 hours, PSIRT every 6 hours, NetBox drift, pyATS health and security) wake the member they need, run one
turn and let it go back to sleep.

## The gateway is asleep until you need it

The gateway is the biggest single process, and only the Border's own turns need it (the Edge chat, the change workflow, an inbound
NCFED request). Members run their own agents and never use it. So the gateway is **cold by default**:

- It starts when a message arrives. **The first message after idle takes about 50 seconds longer** (measured: about 46 s to start, 49.5 s end to end).
- It stays up while a turn is running or until it has been idle for **5 minutes**. At 4 minutes the chat says
  *"I'm going to sleep in a minute if you don't need anything else"* with a **Stay awake** button.
- When it sleeps it frees about 1 GB, which is what lets the members run.
- The chat and `/edge` header show **asleep / waking up / ready** and a **Wake** button, so you can wake it before you start talking.
- While it wakes: a human in the chat sees *"I'm waking up, hang tight"*. A federated peer's task shows the progress text *"I was asleep, waking up now, I will respond shortly"* and then gets the real answer.
- A turn that is running, a change workflow in progress, or a pending approval stops it from sleeping.

Settings: `NETCLAW_GATEWAY_MODE=cold|hot` (default `cold`), `NETCLAW_GATEWAY_IDLE_S` (300), `NETCLAW_GATEWAY_WARN_S` (240),
`NETCLAW_GATEWAY_WAKE_TIMEOUT_S` (120). `hot` keeps it always on; do that only if you give the switch more memory or run no members.

## The core members

| Member | What it does | Needs |
|---|---|---|
| `cve` | looks up CVEs for the switch's IOS XE version in NVD | the egress path to `services.nvd.nist.gov`; an `NVD_API_KEY` is optional (without one NVD limits you to 5 requests per 30 s) |
| `psirt` | Cisco PSIRT advisories for the version | Cisco API credentials |
| `netbox` | reads NetBox and reports drift against the live switch | your NetBox URL and token |
| `pyats` | live read-only checks and AEtest security tests on the switch | the switch's own credentials |

Credentials live only in `<data>/secrets/<member>.env` (0600) and the member's own `.env`. If a member is not enrolled, its card shows a
calm *"Needs a member"* state, not a failure.

## Shared memory

The Border and the members share **one memory**: the NetClaw Memory MCP in SQLite-only mode (facts, decisions and entity links; no
embeddings, so no model download and no torch). Every agent starts the same server on the same `<data>/memory/memory.db`, which runs in WAL
mode so two agents can write at once. The Border is told to recall before it answers questions about history and to record findings and
decisions. Semantic search over past sessions is off in this mode. Never store secrets in it.

## Remote members: use them over NCFED

You do not have to run every capability on the switch. Another Border that is **federated** with this one (NCFED) can offer its
own members and skills, and this Border can use them when that peer grants access. Example: a Jev Science Officer member that runs on an
Itential claw on your workstation, used by the Edge for advisory change review.

1. Federate the two Borders (the owner approves each side).
2. On the peer, run the capability as a member of *its* risk (Jev: the six `jev-*` skills, decision-only, no device access).
3. On the peer, **grant** this Border the skills it may call (read class for an advisory member).
4. On the Edge: **Members** tab, **Remote members via NCFED**. Each peer shows its capabilities as **can use** or **cannot use**, with the reason
   (peer not connected, list out of date, or no grant yet).
5. Ask the chat. The Border routes to the peer's skill when it is usable.

Nothing on the switch opens a new port for this: NCFED already authenticates with certificates, grants and an audit trail.

## Standalone remote members (opt-in)

If you want a one-off member on a laptop or VM that is **not** a federated Border, the Edge can accept it. This is **off by default**,
because it opens one more TLS port on the device.

1. Turn it on: `NETCLAW_REMOTE_MEMBERS=on` in `edge.env` (and make sure the device has its certificate). The Border then also listens on
   port **5443** (`NETCLAW_IN2N_REMOTE_PORT`), TLS 1.2 only (the member channel binding needs it), alongside the loopback listener the
   on-box members use.
2. In `/edge`, **Members**, **Add a member**, press **Enroll**. It shows a single-use token and the exact command.
3. On the other machine (prerequisites: an OpenClaw install and a Python 3.12 venv with `mcp-servers/protocol-mcp/requirements.txt`):

```bash
python3 scripts/catalyst-edge/edge-remote-member.py setup --name jev --border <edge-host>:5443 --token <token>
python3 scripts/catalyst-edge/edge-remote-member.py run --name jev
```

The member enrolls once, pins its key, and re-authenticates itself after that. It uses none of the switch's memory. It reads
`ANTHROPIC_API_KEY` (and `JEV_API_KEY` for Jev) from its environment or the repo `.env` and never prints them.

## Where things are

`deploy/catalyst-edge/risk_warm.py` (the warmer: admission, modes, the gateway keeper) · `deploy/catalyst-edge/risk_init.py` (provisioning,
the supervisor) · `mcp-servers/catalyst-edge-mcp/members_api.py` (enroll and the NCFED list) · `scripts/catalyst-edge/edge-remote-member.py` ·
`mcp-servers/memory-mcp/` (shared memory).
