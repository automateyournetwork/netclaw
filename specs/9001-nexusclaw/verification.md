# Spec 9001 verification

Results below distinguish the two-leaf virtual deployment, isolated container tests, and local fixtures. Device names, original captures, probe addresses, receipts, exact configuration and session state stay in the private lab archive. [Parity and limits](parity.md) tracks the wider CatClaw inventory.

## Builder tests

The builder exercised two actual NexusClaw processes on an internal Docker network with separate private state and a reciprocal read grant. Only the two fixture observations changed. Each observation used a bounded capture derived from the virtual fabric. The first qualification used the 2.2.8 development image r5.

| Stimulus | Observed |
|---|---|
| Before grant | Health withheld |
| Both grants and fresh reports | Pin verified on each channel. Both sides acknowledged inventory version 2. All 40 checks aligned. |
| One adjacency changed from FULL to INIT in one input | The other agent received the red summary. Each agent independently read the peer. OSPF and ECMP were affected, 38 checks remained aligned. |
| OSPF input timed out | The original local observation became unknown. The peer held both prior findings open and returned 34 aligned, six unknown. |
| One clean sample on each switch | Both agents reported recovery in progress. Re-reading the same samples did not resolve anything. |
| Second distinct clean sample on each switch | Both had 40 aligned and zero open. Both had matching receipts at inventory version 8. |
| Internal test link disconnected for 95 seconds | Missing acknowledgements became unconfirmed. The existing six-missed-heartbeat rule closed the channels. Both reported an agent-channel issue and withdrew current remote evidence. |
| Internal link restored | The existing supervisor reconnected after about 15 seconds without new credentials or approval. Two successful status observations resolved the channel issue. Current version 14 and 13 inventory receipts, zero open on both. |

The test does not establish automatic network repair. The peer's notice can prioritize a new read. It cannot replace an independent observation. The isolated exercise required no dedicated incident receiver and no production device writes.

Six initial ledger failures covered entity identity, partial reads, optional checks, follow-up loops, clock handling and capacity. The corrected tests pass. Thirty delivery cases cover scope changes, missing credentials, certificate changes, changed channels, stale health, content limits and mismatched or delayed receipts. One recorded question initially ranked parallel link speeds above LLDP. After protocol weighting, all 40 questions selected the expected check and showed the evidence and next read.

## Change control

The approved DC1 loopback exercise predates this revision. All three operations recorded separate proposed, approved and verified states. The unused interface was absent before and after. The only differences in the independent interface-configuration captures were the two NX-OS time headers. The 2.2.8 suite rechecks the typed change contracts, drift, policy, approval, audit and unknown-result handling. No additional live change is counted for those fixtures.
