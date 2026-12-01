# Private workspace data cohort

The Border reads a private JSON file named by its protected ingress configuration. The trusted operator provisions the data store, enrollment and location inventory. Its API credential has `status`, `query` and `execute` permissions. The data API and replication endpoints require mutual TLS with separate CAs. Only eligible Borders and store nodes may connect to their respective private services. User accounts, agents, browsers and mobile devices have no SQL credentials.

| Configuration field | Meaning |
| --- | --- |
| `schemaVersion`, `installationId` | Version 1 and the serving Border's installation UUID. |
| `namespace` | `installation/<uuid>` on a standalone Border, or `group/<cluster UUID>/<generation UUID>` for the same signed HA authority at every eligible Border. |
| `cohortId`, `approvedLocations` | Unique customer-provisioned store UUID and approved location identifiers. Use a dedicated cluster when residence policies differ. |
| `nodes` | The complete fixed voting membership in preferred access order. Each row carries `id`, `location`, canonical HTTPS `origin`, advertised `raftAddress` and hex SHA-256 of the node's DER public key in SPKI format. The first node identifies the preferred location. |
| `caFile`, `certFile`, `keyFile`, `username`, `passwordFile` | Private absolute paths for API trust and Border client credentials, and the restricted database username. Use owner-controlled 0700 directories and 0600 files. |

Before enabling the workspace, the operator uses authenticated provisioning to create `nc_workspace_cohort(singleton INTEGER PRIMARY KEY CHECK(singleton=1), cohort_id TEXT NOT NULL, namespace TEXT NOT NULL)` and insert exactly one row with singleton 1, the cohort UUID and authority namespace. Give the cluster an exclusive membership trust root, restrict join controls and storage administration, and locate all snapshots and copies under the same customer residency policy. A restored store must be reconciled by its operator before it serves private work.

The adapter checks all advertised voters, including nonvoters in the membership query so their presence can be refused. It requires an available majority and checks the marker with a linearizable query through the claimed leader. A reachable member must advertise its enrolled HTTPS origin. A temporarily unreachable voter stays on the approved roster with its exact Raft address. A membership mismatch or a foreign marker refuses service. Each SQL read uses linearizable consistency. Each write sends one synchronous transactional batch. A missing commit reply requires reconciliation using the original subject and nonce.

### Qualification

Set `NETCLAW_TEST_RQLITED` to a qualified native rqlited binary and run the Node test from the repository root.

```sh
node --test ui/netclaw-visual/src/hud-server/workspace-cohort.test.js
```

On November 29 the test ran three real rqlite 10.8.1 voters on an Apple silicon host, each with a separate data directory and key. It checked parameterized reads, writes and rollback, rejected changed residency, foreign identity and wrong TLS pins, stopped the leader, and admitted a new write through the surviving majority. Both a lone follower and a former leader isolated from the other voters refused service. After quorum returned, the original and newly committed rows were readable and neither refused write appeared. All owned processes exited and the six ports closed. The [upstream release](https://github.com/rqlite/rqlite/releases/tag/v10.8.1) identifies the source version.
