# Consistency review

FR01–FR08 map to T002–T009. The API contract covers current-time expiry, revision conflict, original IDs, session fencing and all three client families. The worker path remains distinct from shared retrieval. A successful majority read alone cannot close T008, and an injected worker alone cannot close T007. No source or release claims precede verification. T004, T005 and T006 use the common contract and separate client code.

## Bounded review

The initial integration review traced a captured message through both private worker adapters and a protected HTTPS session. It found that ranking all vectors in the HUD could exceed the cohort response bound for a large collection. Ranking now executes in one owner-specific SQL snapshot and returns at most 32 search results or three recall results. A 256-record regression caps the data transferred during search. A second deadline test advances the clock during final authorization and checks the actual dispatch buffer. Native review also covered stale revisions, expiry while editing and switching accounts during export. The final topology run exercised the SQL on all nine real rqlite voters.
