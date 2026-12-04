# Consistency review

FR01–FR08 map to T002–T009. The API contract covers current-time expiry, revision conflict, original IDs, session fencing and all three client families. The worker path remains distinct from shared retrieval. A successful majority read alone cannot close T008, and an injected worker alone cannot close T007. No source or release claims precede verification. T004, T005 and T006 use the common contract and separate client code.
