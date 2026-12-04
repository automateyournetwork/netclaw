# Team publication authority

`owner.team_knowledge` is a private, bearer-authenticated operator-bridge method. Each call requires a valid named Border session and its CSRF token. The public client uses the existing named workspace transport. Neither open-lab nor Risk members have a team authority route.

## Deployment and policy

Each participating Border installs a private `team-knowledge.json` in its federation `named_state_dir` alongside its resource configuration. Use a directory owned by the Border process with mode 0700 and a regular file owned by it with mode 0600. Its fields are `schema` (integer 1), `collection` (the literal `knowledge:team`) and `placement` (the team store's lowercase 64-character SHA-256 placement digest). Derive the digest using the installed team cohort's `readWorkspaceCohort(...).placementDigest`. It binds the installation or signed group generation, cohort, approved locations and pinned voter roster. Provision the same team placement on every ingress sharing a group. The first confirmed publication also commits this binding in the local or quorum authority. Changing only the request or the file cannot expose the previous team's pointers.

Resource grants use R17 actions and effects with the current Border installation, `integration=knowledge:team` and `tool=team-knowledge`. Linked devices also carry their trusted inventory ID, site, device role, tags, device groups and member. A group-wide integration grant can span its Borders. State, audit and subjects are namespaced by signed group generation or standalone installation. Every linked device must pass. Each publishing, reviewing or reading subject must pass both the original and current classifications. Fresh verification additionally requires `diagnose` on all actual diagnostic effects. Explicit card export requires both `read` and `administer` over the approved entry.

Author confirmation requires scoped `prepare` and an independently attested human. A local password confirmation can be reviewed after ordinary logout. The authority checks the active account, attestation, direct current grant and original resource scope again. Federated consent is session-bound. A new directory-authenticated confirmation can renew the exact pending revision. A password login cannot substitute for expired directory evidence.

An independently attested, distinct human with an applicable `Approver` role and `approve` grant on every effect can review. All applicable R17 denies remain effective. The same person using an alias, an administrator with an Administrator-only grant, the other party's attestor and an ordinary identity administrator cannot approve on those grounds. Opening a pending entry records the current session, digest, consent revision, resource scope and policy revision for up to five minutes. Decisions compare them again along with current authority. Accepted approval and supersession commit together. A conflicting second successor cannot displace the first. Only digests, authorization metadata and audit receipts enter the identity store.

Search filters candidates against the requesting subject before reading projected content or vectors. An authorized candidate receives a new inventory classification. Search compares the current trusted NetBox revision to the original even when site and tags are identical. An explicit verification that observes platform or policy drift retains its stale flag until a later successful fresh check. Historical-only entries have no linked observations and cannot authorize a recommendation.

## Qualification

The Python suite exercises standalone SQLite and the three-ingress HA authority state machine. It covers approver-role specificity, attested aliases, direct and directory consent lifetimes, scope changes, stale facts, conditional export, quorum refusal and racing supersessions. The signed-group process matrix uses the real production authority, HUD HTTP handlers, pinned CPU text encoder and separate TLS rqlite cohorts for personal and team data. It uses fresh synthetic accounts and an acknowledgement fixture for private chat dispatch. Runtime-specific inference and live diagnostic evidence are recorded separately.

Run the real process matrix with the repository federation Python, supported Node, etcd, rqlited, the installed Chroma MiniLM model directory and an existing private evidence parent.

```sh
"$FEDERATION_PYTHON" labs/ha/team_knowledge/qualify.py \
  --etcd "$R19_ETCD" --rqlited "$R19_RQLITED" --node "$R19_NODE" \
  --model "$R19_MINILM_DIR" --evidence-parent "$R19_EVIDENCE_PARENT"
```

On December 4, 2026, 39/39 focused authority and R17 regression tests passed. The standalone and signed HA variants both exercised directory consent renewal, with the previous review receipt invalidated. A separate coverage case revoked a viewer's grant during the inventory read and withheld the full response.

| Final local process matrix | Observed result |
|---|---|
| Topology | Nine protected Node 24.19.0 HTTP Border processes, three independent signed HA groups, nine real etcd identity voters, nine real personal rqlite voters and nine separate team rqlite voters. Four named logins per ingress yielded 36 sessions. |
| Author, reviewer and reader | Three fresh author-confirmed entries. Three different, attested, scoped Approvers on sibling Borders reviewed and approved them. Pending material remained absent from reader search. |
| Scope and isolation | All nine allowed ingresses found the expected group digest by semantic search. All nine denied scopes returned empty. Nine foreign-group cookies were refused. No private source remark appeared in the team article. |
| Placement | Direct `level=none` reads at all nine team SQL voters returned exactly the one digest belonging to that voter’s group, with a stored vector. Each group ingress also read the approved metadata pointer from the quorum identity authority. |
| Recovery | One group's team data leader stopped. A surviving majority served the approved entry. A single remaining voter yielded HTTP 503 without entry data. After both rejoined, the former leader’s Border returned HTTP 200 and the original digest. |
| Retirement | All 64 owned listener ports were closed. The final archive preserved all 180 voter files from the 27 data directories. Each archived file was read back and its SHA-256 verified. |

The owner-private final receipt is `~/.local/share/netclaw/spec208-shared-knowledge-20261204/r19-nine-dm9753ee/`. Its `source.json` records individual production file hashes, `observations.json` records the nine per-voter reads, and `retired-voter-archive.json` records archive SHA-256 `f1db4b5113ef041cb58030c82707b686524af76c3f19cbd2b9ba0fca2456de00`. The authority module SHA-256 is `844fa32747cad0dc3297c48a3cf3121faee0e6db78deb4765de17daa7ca3bda0`. This matrix used historical-only entries. See [runtime verification](runtime-verification.md) for linked-profile observations.

An earlier run preserved the successful majority check and minority refusal but checked the recovered Border before Raft had converged. A separate run stopped during initial SQL election. Both retired their owned processes and retained private archives. The final harness waits up to 50 seconds for read-only recovery. The final run's first post-rejoin query returned HTTP 200. Another completed run observed three HTTP 503 responses followed by HTTP 200.
