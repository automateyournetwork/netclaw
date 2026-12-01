# State and ownership

| Entity | Owned record | Invariant |
|---|---|---|
| Installation and enrollment | Installation ID, organization, member identity, approved Border identities and trust generation | An unrelated site or a replacement identity requires its own enrollment. |
| Member connection observation | Local observation time, expected and currently authenticated attachments, last verified contact and bounded connection-attempt counts | Cold and partial connectivity remain distinguishable when every remote UI is unavailable. Use monotonic elapsed time within a process. Expose unavailable or stale observation explicitly after restart. |
| Operation | Original operation ID, requesting binding, authority, approval, admission, start, result or unknown, durable acknowledgment | Each effect start needs an unspent admission. Results and acknowledgments retain the original ID across restarts and partitions. |
| Recovery observation | First successful authenticated contact, quorum disposition when checked, original operation readback and fresh operation result | A heartbeat establishes reachability. An actual authorized request and its admission establish service for that operation. |

The on-prem member starts disconnected, authenticates individual enrolled Borders and may lose some or all attachments. With zero eligible contacts it remains cold while reconnect attempts continue. An authenticated but quorumless peer leaves protected work unavailable. After authority returns, a read-only lookup may recover a prior result. The prior operation never transitions from uncertain to newly queued because a Border reappeared. Normal requests use their own fresh approval and operation ID.
