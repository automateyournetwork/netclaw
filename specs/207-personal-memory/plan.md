# Implementation plan · R18

**Language/Version**: Repository-supported Node 24.19 and React 18, TypeScript 5.9, existing Flutter/Dart and Python worker runtimes.
**Primary Dependencies**: Existing protected workspace SQL cohort, authenticated native clients, OpenClaw and Hermes private workspace workers.
**Storage**: The approved rqlite cohort contains owner-specific memory collections and their searchable representations. Access uses the existing linearizable read and atomic write adapters.

## Implementation

Extend the existing protected workspace API with exact, owner-only actions. Commit capture with the original chat admission. Resolve relevant entries from the authenticated owner's collection immediately before chat dispatch. Include retained text only as user-level context. Apply revision guards to edit and erase. Enforce the capture deadline on reads and purge expired records independently of user access.

Ship client controls using the existing authenticated workspace transports, scope fences and native file/share pickers. Use isolated local voters, native clients and private runtime installations for verification. Cover same-owner availability, foreign accounts and independent groups. Retire only newly created fixtures.

## Constitution review

The feature uses the named Border workspace and existing MCP-backed worker architecture. Personal memory has no general MCP tool or public RAG collection. Authority and effect checks remain server-side. Device changes, production infrastructure, provider registration and publication are outside this feature. Audit records exclude personal content.

## Integration checks

`workspace-audit.py` admits only the enumerated memory event names and structurally bounded audit fields. Explicit export returns UTF-8 JSON to the authenticated owner. UI controls clear pending content on session loss or expiry. The release hold applies to packaging and feature defaults.
