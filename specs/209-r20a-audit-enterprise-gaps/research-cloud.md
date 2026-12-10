# R20A design: live identity × topology × authorization campaign

This is the design input for task group TG6 in [tasks.md](tasks.md). The owner decisions are recorded in [spec.md](spec.md) under Clarifications.

## Findings about existing tooling

- **Every scripted cloud Border is hardcoded to open-lab.** `labs/ha/hud_ingress_r09.mjs:179` and `labs/ha/r09_prepare.py:265` both write `access:{mode:'open-lab'}`, and `protected-server.js` refuses SSO in open-lab (`invalid_sso_profile`). The R09A sandbox egress policy (`labs/ha/r09a_policy.py`) allows only cluster hosts and `api.anthropic.com`, so no IdP is reachable from it.
- **No deployment puts an L4 load balancer in front of a Border HUD.** The GCP guide records load balancers as rejected or deferred. Azure and AWS use a public IP per node plus a GoDaddy A record.
- **Spec 203 is the only named-local cloud group so far.** It spanned GCP, Azure and the Mac with one etcd voter and one rqlite voter per site, took about 13 minutes and cost $1.74. Its scripts are private (`~/.local/share/netclaw/spec203-isolation-*/cloud/`) and are productized into the repo here.
- **Reusable as they stand:**
  - `labs/ha/r10_ledger.py --file <per-cloud ledger>`, which pauses at $15 and stops at $25 per file. R20A's `campaign.py` enforces its own stop at $20 projected before calling it
  - `scripts/ha-r10-acme-hook.py` with lego DNS-01 through GoDaddy
  - the GoDaddy helpers in `scripts/ha-dns-godaddy.py`
  - `labs/ha/etcd_lab.py` (certificates)
  - `labs/ha/personal_memory/cluster.py` (signing named manifests)
  - `scripts/protected-owner.py`
  - `scripts/sso-client.mjs`
  - `scripts/ha-r10-preflight.sh` (Azure quota and price)
  - the scheduler and absence-check patterns from spec 199
- **The spec 199 AWS framework doesn't fit as it stands.** It is locked to m7i, uses frozen packets and has no load balancer. Only its patterns are copied.

## Architecture of an identity-plane cloud Border

Each VM runs the following natively, as in the spec 203 cloud run:

- `bgp-daemon-v2.py` (border, named-local, protected operations)
- etcd 3.6
- rqlited 10.8.1
- the protected HUD server on loopback
- a new TLS edge on `0.0.0.0:443` that proxies to loopback and preserves Host

The edge is needed because `protected-server.js` refuses non-loopback sockets (`ingress_refused`). Its lego certificate covers the Border's own name and the cell's login name. Each cell has an L4 passthrough load balancer in front, with a TCP:443 health check that carries no identity data. Keycloak runs in a container on one small VM per window at `kc-r20a.<base>`.

**Label for every cloud cell:** "native protected Border; the TLS edge is R20A lab tooling (TLS 1.3 minimum); the sandboxed execution stack is qualified separately (specs 185, 198, 199)". The product's own ingress for cloud SSO deployments is documented in R20B.

### Load balancers (TLS stays in NetClaw, G2)

- **GCP:** a regional TCP health check, an unmanaged instance group, and a `backend-services --load-balancing-scheme=EXTERNAL --protocol=TCP --session-affinity=CLIENT_IP`, plus a regional static address and a forwarding rule on 443. The firewall allows 443 from the owner's /32, the Keycloak IP and the health-check ranges 35.191.0.0/16, 209.85.152.0/22 and 209.85.204.0/22. Because the edge binds `0.0.0.0`, it accepts packets addressed to the load balancer IP.
- **Azure:** a Standard public IP, `network lb create --sku Standard`, a TCP probe on 443, and a rule on 443 with `--load-distribution SourceIP --disable-outbound-snat` and floating IP off. The NIC goes in the backend pool. The NSG allows 443 from the owner and Keycloak.
- **AWS:** an internet-facing NLB with its own security group, and a TCP:443 target group (instance targets, `stickiness.type=source_ip`, TCP health check). The instance security group allows 443 from the NLB's security group. The hostname is a CNAME to the NLB.
- **Multi-region:** one regional load balancer per region. AWS three-AZ uses one NLB across three subnets.
- **Session affinity:** session cookies are bound to one Border installation (`__Host-nc_owner_<installationId>`), so a load balancer across several HA Borders needs client-IP affinity. Session continuity through load balancer failover is **not** claimed. The login origin is the load balancer name; the per-Border HUD names stay.

### SSO configuration on a Border

- **Protected config:** `access:{mode:'named-local'}` and `sso:{configFile}`.
- **SSO file:** `{schemaVersion:1, loginOrigin, keyFile, providers[], cohortFile (HA only)}`.
- **Providers** use `kind` oidc, entra, google, github or apple.
- **Secrets** are files in a 0700 directory.
- **Callback paths:**
  - `GET /auth/sso/callback/<id>`
  - `POST /auth/sso/backchannel/<id>`
  - `GET /auth/sso/signed-out`

### HA identity across Borders

- **Where it lives:** `GroupIdentity` (`ha/identity.py`) keeps identity under `identity/*` in the group's etcd. Its preconditions are the signed manifest `identity_policy: named-local-v1` and a matching `installation_id` on each node.
- **Multi-cloud scope:** identity is per group, so the multi-cloud cell is **one group spanning three clouds**.
- **Group shape:** each group has 3 etcd voters and 3 rqlite voters.

| Component | Ports | Settings |
|---|---|---|
| etcd | 12379 client, 12380 peer | TLS 1.3, client and peer certificate auth, RBAC, heartbeat 400 ms, election 4000 ms |
| rqlite | 4001 API, 4002 raft | mTLS |
| Border peer | 7443 | Pinned-key mTLS |

- **Network:** private addresses within one cloud. Across clouds, public /32-pinned ports (as in spec 199's `mesh.py`), US regions and chrony on every node.

## Topologies and live cells

| ID | Topology |
|---|---|
| T1 | Standalone (Mac) |
| T2 | HA, 3 Borders (Mac loopback) |
| T3a / T3b / T3c | GCP / Azure / AWS single region |
| T4a | GCP 3 regions (northamerica-northeast1, us-central1, us-east1) |
| T4b | Azure 3 regions (canadacentral, eastus2, centralus; final choice after preflight) |
| T4c | AWS 3 AZs in us-east-2 |
| T4d | AWS cross-region: **DEFERRED** (FR-014) |
| T5 | Multi-cloud: one group with one Border each in GCP, Azure and AWS (US regions) |

| Identity → R17 source | Live cells |
|---|---|
| Local accounts | All topologies (same runs), including FR-007 password suspension through a Keycloak-linked account |
| Keycloak (OIDC groups) | T1, T2, T3a, T3b, T3c, T4a, T4b, T4c, T5. Back-channel logout and revocation propagation on T2, T4a–c and T5 |
| Google (Workspace groups) | T1, T3a |
| Apple (prelinked) | T1, T3a |
| GitHub (org and team) | T1, T3c |
| Entra (groups, Graph overage, app roles) | T1, T2, T3b, T4b (revocation), T5 (revocation) |

All other cells are FIXTURE, for the reason recorded in the spec Clarifications.

**Each cell does the following:**
1. sign in;
2. read `/api/hud/owner/session`;
3. run one R17-allowed action and one R17-denied action;
4. for Keycloak and Entra, revoke the person or group and poll every Border's origin until refused, with a 330 s bound;
5. write a sanitized receipt.

Entra has no OIDC back-channel logout, so live FR-008 evidence comes from Keycloak. Entra revocation is measured and recorded honestly.

## Windows and owner sittings

| Window | Cost | Content |
|---|---|---|
| W0 local | $0 | T1 and T2, with Keycloak in Docker on the Mac. Real hostnames through LE certificates plus Chrome `--host-resolver-rules` |
| W1, about 3 h | GCP and AWS in parallel | T3a then T4a (Keycloak VM on GCP). T3c then T4c |
| W2, about 3 h + 2 h | Azure, then multi-cloud | T3b then T4b (Keycloak VM on Azure). Then T5 |

| Sitting | When | Content |
|---|---|---|
| **A**, about 60 min | During W0 and W1 | Google and Apple on T1 and T3a, GitHub on T1 and T3c |
| **B** | During W2 | Entra on T1, T2, T3b, T4b and T5, plus the physical iPhone |

All certificates are issued in advance and reused across windows, which keeps them under Let's Encrypt's limit of 5 duplicate certificates per week. Bundles are built offline, the Entra app is registered with `az`, and the Keycloak realm is prepared before the windows open.

## Resources and cost (list prices, ±20%)

| Cloud | Resources | 3 h window | Campaign | With 3× rerun allowance |
|---|---|---|---|---|
| GCP | W1: 4 × e2-medium, 20 GB pd-balanced, 7 IPv4, 3 regional forwarding rules. W2: 1 VM and 1 LB | about $1.05 | about $1.3 | about $4 |
| Azure | 4 × Standard_B2s (or B2als_v2) for about 4 h, 30 GB StandardSSD, 7 Standard IPs, 3 Standard LBs, global peering | about $1.1 | about $1.4 | about $4.2 |
| AWS | W1: 3 × t3.medium, 20 GB gp3, about 6 public IPv4, 1 NLB. W2: 1 VM and 1 NLB | about $0.7 | about $0.9 | about $3 |

**Guardrails:**
- **Ledgers:** one per cloud (`~/.local/share/netclaw/r20a-ledger-<cloud>.json`). The run stops at $20 projected per cloud and asks.
- **Budgets:** $25 per cloud with alerts at 50% and 80%.
- **Tags:** `roadmap=R20A` (GCP lowercase `roadmap=r20a`), plus `run-id` and `expiry=<UTC>`.
- **Provider-side expiry:** GCP `--max-run-duration` with DELETE, Azure `vm auto-shutdown`, and AWS shutdown-terminate plus a user-data deadline.
- **Fallback watchdog:** a launchd watchdog deletes anything tagged R20A with the run-id, including load balancers and IPs.
- **Teardown** writes a verified-zero receipt.

## Hostnames and callback URLs

The base is `lobsternet.automateyournetwork.com`. Hostnames stay fixed across windows; only their A or CNAME records change. Provider ids are `keycloak`, `entra`, `google`, `github` and `apple`.

| Hostnames | Use |
|---|---|
| `r20a-local` | Loopback, mapped in Chrome |
| `r20a-ha`, `r20a-ha1..3` | T2 |
| `r20a-gcp`, `r20a-az`, `r20a-aws` | Single-region cells |
| `r20a-gcp-mr`, `r20a-az-mr`, `r20a-aws-az`, each with `-1..3` | Multi-region |
| `r20a-mc`, `r20a-mc-gcp`, `r20a-mc-az`, `r20a-mc-aws` | Multi-cloud |
| `kc-r20a` | Keycloak |

**For the owner to register in one sitting (sitting A prep):**
- **Google** (one Web client; also add the authorized domain and test users):
  - `https://r20a-local.lobsternet.automateyournetwork.com/auth/sso/callback/google`
  - `https://r20a-gcp.lobsternet.automateyournetwork.com/auth/sso/callback/google`
- **GitHub** (an OAuth App allows one callback host, so one app per host):
  - "NetClaw R20A local": `https://r20a-local.lobsternet.automateyournetwork.com/auth/sso/callback/github`
  - "NetClaw R20A AWS": `https://r20a-aws.lobsternet.automateyournetwork.com/auth/sso/callback/github`
- **Apple** (a Services ID chosen by the owner, recorded only in private files, with domains `r20a-local.<base>` and `r20a-gcp.<base>`, plus a .p8 key):
  - `https://r20a-local.lobsternet.automateyournetwork.com/auth/sso/callback/apple`
  - `https://r20a-gcp.lobsternet.automateyournetwork.com/auth/sso/callback/apple`

**Entra** (registered by the coordinator in the dev tenant with `az`):
- **Redirect URIs:** `…/auth/sso/callback/entra` on `r20a-local`, `r20a-ha`, `r20a-az`, `r20a-az-mr` and `r20a-mc`, plus `…/auth/sso/signed-out` on the same hosts.
- **Registration settings:** certificate credential, `groupMembershipClaims=SecurityGroup`, app roles, test groups and admin consent.
- **Cleanup:** purged after the campaign.

**Keycloak** (controlled by us): one client per login origin, each with its callback, back-channel and post-logout URLs.

## New repository files

| Path | Purpose |
|---|---|
| `labs/cloud/r20a/campaign.py` | Run-id, expiry, hostname map, cells, per-cloud ledgers, `R20A_GO=<window>` gate |
| `labs/cloud/r20a/bundle.py` | Named-local signed manifest (1 or 3 nodes), etcd and rqlite PKI, cohort files, profile, SSO file and grants key, protected HUD config |
| `labs/cloud/r20a/site.py` and systemd units | On-VM start and stop for etcd, rqlited, the daemon, the HUD and the edge |
| `labs/cloud/r20a/edge.mjs` | 0.0.0.0:443 TLS edge to loopback |
| `scripts/r20a-cloud.sh` and `scripts/r20a-cloud-{gcp,azure,aws}.sh` | up, down, lb, lb-down, inventory |
| `labs/cloud/r20a/watchdog.py`, `scripts/r20a-run-init.sh`, `scripts/r20a-run-fini.sh` | Fallback watchdog and run lifecycle |
| `scripts/r20a-budget.sh` | Budgets |
| `labs/cloud/r20a/dns.py` | Stable-name DNS records |
| `labs/cloud/r20a/keycloak/` | Realm template and admin helper, shared with the every-PR Keycloak fixture |
| `labs/cloud/r20a/cell.mjs` | Playwright-core runner: headless for Keycloak, headed Chrome with an isolated profile for owner MFA |
| `labs/cloud/r20a/teardown.py` | Verified-zero teardown across all three clouds, DNS, the Entra app and local processes |
| `labs/cloud/r20a/matrix.py` | Generates `matrix.md` and a sanitized receipt index |

## Risks

1. The spec 203 private scripts must be productized and reviewed before W1.
2. Cells run on native Borders, not sandboxed ones. This must be labeled.
3. Session continuity through load balancer failover is not claimed.
4. GitHub OAuth Apps allow one host each.
5. Entra has no back-channel logout.
6. Google groups need Workspace and the Cloud Identity scope, and its consent screen in testing mode limits test users.
7. Apple's client-secret JWT expires, and its domains must be registered.
8. The owner's /32 changes with location, so it is re-checked before each window.
9. Let's Encrypt's duplicate-certificate limit means certificates are issued once.
10. GoDaddy API access policy may change.
11. Azure auto-creates a Network Watcher, a warned subscription can't create resources, and MFA sessions expire.
12. AWS NLB public IPv4 addresses are billed.
13. The Mac watchdog needs the Mac awake. Provider-side expiry covers VMs only, not load balancers.
14. Cross-cloud etcd and rqlite run over the internet, so quorum may flap.
15. Budget creation may need billing roles or an interactive login.
16. Receipts must carry no tenant, client or subject identifiers. Use placeholders.
