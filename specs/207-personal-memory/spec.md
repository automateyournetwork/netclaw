# R18 · Personal memory

**Feature branch** `207-personal-memory` from R17 `02405814`. The owner authorized R18 on December 4, 2026 while R16 and R17 await Entra qualification and final review. Coordinated release remains held.

## User scenarios and testing

1. **Resume an investigation (P1).** An engineer describes a finding, preference or ongoing incident in named chat. In a new conversation, a related question automatically receives relevant personal context. The engineer can see what was captured and when.
2. **Control personal records (P1).** The owner inspects, searches, corrects, exports or erases their memories from HUD, VS Code and Mobile. Opening another account clears the first account's data. Concurrent edits cannot restore an erased record.
3. **Enforce ownership and retention (P1).** Another named user, including an administrator, receives only their own memories through search, chat and tools. Expired records are inaccessible at the retention deadline and are purged. Failover or a rejoining replica cannot reintroduce erased content.

## Requirements

| ID | Required behavior |
| --- | --- |
| FR01 | The protected Border resolves the authenticated subject, installation or signed group generation, and approved residency cohort for every operation. There is no administrator or legal-hold override. |
| FR02 | Capture eligible user-authored chat findings automatically. Link each capture to its source and initial capture time. Replaying a request, reading history or recalling a memory must never capture it again. |
| FR03 | Both OpenClaw and Hermes receive bounded relevant context on a fresh named chat turn. Treat recalled text as untrusted user data. Keep file, terminal, job, shared knowledge and Risk projections outside personal memory. |
| FR04 | Provide an owner-visible log, search, revision-checked correction and erasure, plus an explicit export of current personal records. Every response must still belong to the active session at delivery. |
| FR05 | Default retention is 30 days from capture, configurable per deployment. Correction preserves the original expiry. Enforce expiry on every read, search, write and export, and purge idle expired content and its search index. |
| FR06 | Erasure removes memory text and its searchable representation across approved replicas. Exercise nine Border placements, including loss and rejoin. Preserve original chat and explicit user exports as distinct records. |
| FR07 | Provide functional controls in HUD, VS Code and Mobile. Old servers remain usable. Clear sensitive UI state after account change, expiry or revocation. |
| FR08 | Preserve private routing, redacted audit, existing quotas and uncertain operation behavior. Fixtures and live components must be identified in the evidence. |

## Key entities and success criteria

A memory has an opaque ID, current revision, source conversation, capture time, expiry and owner-controlled text. Ownership is assigned by the verified named session. Capture comes exclusively from newly admitted messages. Permission to administer accounts grants zero access to another user's memory.

Success requires actual fresh-conversation retrieval, successful controls on each client, denied cross-account access including after a switch, exact-boundary expiry, and independent reads of the replica and index after erasure and rejoin. The R18 human review precedes R19. [Roadmap brief](../../docs/roadmap/issue-310/briefs/R18-personal-memory.md)
