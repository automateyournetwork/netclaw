# 318 · Workflow Studio composer

Draft follow-on to 316. Phase 2A and 2B cover single-operator chat authoring and whole-graph execution over synthetic recorded evidence. The requested CML qualification adds an explicit read-only source reusing 316's pinned BGP collector, with a separate node readiness operation. No notification, arbitrary script, timer or device change.

## User scenarios and acceptance

1. As an operator, find any local catalog skill in chat, propose an ordered graph, see unresolved operations, revise and save a version. Reopen an older version from another conversation. A stale edit or skill digest must block publication. Drafting must make zero device calls.
2. Compose two different workflows using named reads, joins, thresholds, reports and conditional troubleshooting. Choose the native default or Swamp at publication. Override it for one run. Prove equal reports on identical inputs, both sides of a guard and a distinct Swamp job per step. Missing Swamp must fail before dispatch and leave native available.
3. Read a verified result, history and usage. Preserve 316 receipts and reject accidental cross-version lookups. Capture per-step attempt events and an independently verified chat session. Never report missing token evidence as zero.
4. Explicitly select a CML draft, name approved aliases and run with the cml source. Reject mixed synthetic and CML graphs, changed bindings and missing capacity. Verify both engines through chat on the same six approved routers. Swamp receives no lab identifiers, credentials or device evidence.

## Requirements and limits

All catalog skills are selectable. Only explicit versioned operations can execute. Explain each blocker. Reject unknown identifiers, invalid types, cycles, disconnected steps and arbitrary commands. Use isolated state per run, bounded graph size, immutable inputs, per-run authorization, one claim per step and verified external history. No engine fallback. No new remote service or automatic extension publication.

Success requires offline safety and lifecycle tests, real Swamp and native fixture comparisons, and fresh OpenClaw conversations on the Linux lab VM. Distinguish direct CLI, explicit skill invocation and automatic discovery in the evidence.
