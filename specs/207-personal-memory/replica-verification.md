# Nine-Border personal memory qualification

On December 4, 2026, nine separately running Node 24.19.0 Border HTTP processes served ordinary named workspace requests against three independent signed HA groups. Each group had three etcd 3.6.16 identity voters and three rqlite data voters with mutually authenticated TLS. The subjects, installation IDs, enrollment anchors, group generations, credentials and databases were fresh. All processes ran on one Mac. The tested production revision was `8bf4b71eb1255ce3e3a74503662075b9e394268f`.

Each HTTP process ran the protected server, workspace service and pinned cohort adapter. A loopback test bridge forwarded identity calls to the production enrollment, discovery, named-account and placement code. An administrator and ordinary engineer signed in separately at each installation. The accounts had identical display names. A synthetic worker acknowledged chat messages. The test clock applied only to personal memory and workspace data. Identity leases, voter elections, HTTP sessions and the idle-sweep interval ran on real time.

| Exercise | Observed outcome |
| --- | --- |
| Creation and retrieval | Capture on one Border per group produced the original message ID and a private text and vector row on all three data voters. All nine ingresses found their own group's capture. Each ranked a two-term match above a second same-owner record matching one term through the production SQL query. |
| Owner and group isolation | Each of the nine ingresses refused the two other groups' cookies. All 18 foreign-group canary searches returned empty. All 18 administrator attempts to correct or erase the engineer's record returned 404. After each administrator captured a separate finding, all three engineers' searches for that private canary returned empty. The three administrator records survived the engineers' independent corrections and erasures. |
| Concurrent correction and erasure | Two installations corrected the same observed revision concurrently. One succeeded and one received 409. All three same-group ingresses lost the original search term. A separate erase-versus-correct race produced one success. The final explicit erasure and independent local reads confirmed row disappearance. |
| Loss, rejoin and replay | The first group's data leader went offline with the memory present. An elected majority erased it. A stale correction got 404. With a second voter down, export returned 503 and exposed no memory. After majority recovery and former-leader rejoin, all nine data voters matched their expected independent state. Replaying the original chat command kept its original ID and produced zero replacement memories. |
| Revocation | A named administrator revoked the engineer. All three previously issued sessions in that group failed their first export. Fresh logins recovered the same subject's original memory. |
| Retention | The last group could retrieve its engineer's memory one millisecond before the configured 30-day deadline. At the deadline, the first two groups' administrator export and search returned empty. The third group received no memory request while the production idle sweeper ran. Its three data voters independently showed the row absent. At the end, every private collection on all nine data voters contained zero rows and zero retrieval vectors, and all nine engineer exports were empty. |

Direct checks sent `/db/query?level=none` to each named TLS voter, including followers. The restricted log contains 45 per-voter observations over five checkpoints. It records the voter, record ID, row count, revision and content and vector digests when present. An independent scan also checked every physical R18 collection on every data voter at the end. Original chat records and explicit downloads have separate retention. The measured erasure boundary is current queryable memory and its colocated index. Raft history, backups and physical block sanitization have separate lifecycles.

## Reproduce

From a checkout with the HUD dependencies installed, use the repository's isolated federation Python, a supported Node runtime, a native etcd 3.6.16 executable and the qualified rqlite executable. Pick an existing owner-private directory for new evidence.

```sh
"$R18_PYTHON" -B labs/ha/personal_memory/qualify.py \
  --etcd "$R18_ETCD" --rqlited "$R18_RQLITED" --node "$R18_NODE" \
  --evidence-parent "$R18_EVIDENCE_PARENT"
```

The [driver](../../labs/ha/personal_memory/qualify.py) creates all private state under a unique new directory. The [voter fixtures](../../labs/ha/personal_memory/cluster.py) start the two replication systems and retain their private certificates, signed manifests, receipts and logs. The [HTTP ingress fixture](../../labs/ha/personal_memory/borders.mjs) starts one production HTTP server per process. The driver retires all campaign processes, checks their listener ports, and archives the stopped data directories with a digest comparison for every file.

An earlier same-source trial stopped at an HTTP 403 during the named capability check. Its intake and retirement evidence is separate under `r18-nine-2tkuim7b`. No private output was returned by that request. The fixture now renews its test identity authorities during idle periods and records typed identity errors. The qualifying run below exercised every ingress independently.

## Private receipts and retirement

The final run is in `~/.local/share/netclaw/spec207-personal-memory-20261204/r18-nine-axajeksa/`. All nine HTTP ingresses, the test identity bridge and the 36 API and replication ports of the 18 native voters closed. The 18 stopped data directories were archived privately, each of the 105 archived files matched the frozen originals by SHA-256, and the expanded directories were removed.

| Private artifact | SHA-256 |
| --- | --- |
| `source.json` | `b129e4fbd837a7e7c30c6c05d9cd6e7b2969c3ca100f7696d34d4846eda83d39` |
| `observations.json` | `dfd798f50678d14876b2d8144755f970c97516dc422ccd54693660186d33a30e` |
| `direct-voter-reads.jsonl` | `77b46044188c4bd750f1a27a39be36641ba78b36551af2cb58bc650eae7b8e31` |
| `retired.json` | `c9f9b6ef904c1b695046fe247d6002864755496e510e241eb1c2037e8d79cfb6` |
| `retired-voter-archive.json` | `60a27590936079d8221292d79ad437f84be1b57320fa45e0a7388c231ef83098` |
| `retired-voters.zip` | `5c0d5e10e34683b237dde38c4abb97f48d9024e14475d48704990df92217fb03` |
