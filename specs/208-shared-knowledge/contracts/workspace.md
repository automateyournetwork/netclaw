# Named workspace

A configured GET /api/hud/workspace advertises teamKnowledge schema 1. POST accepts knowledge_suggestions, knowledge_preview, knowledge_confirm, knowledge_inbox, knowledge_decide, knowledge_search and knowledge_verify. Existing workspace session, installation binding and CSRF are required. User input never selects a subject, cohort, network endpoint, command or read credential.

Preview takes memoryId, memoryRevision and entry. It returns id, digest, normalized entry, source, author, devices, baseline and audience. Confirm takes the same input plus id and digest. Search takes query, and inbox has no parameters. Decide takes id, digest and an approve or reject decision. Verify takes id and digest, runs current checks and returns verified, stale, checkedAt, reason and, on success, recommendation. The entry contains kind, title, summary, recommendation, technologies, profile, confidence and supersedes. Empty profile means historical evidence only.

The optional suggestionCount in the teamKnowledge capability belongs exclusively to the current user. Clients may list other private memories when an observation was not automatically suggested. A separate knowledge_card request takes id and digest and returns only approved metadata for an authorized administrator’s explicit export. A team publication creates no federation card on its own.

Results include an evidenceKind for the applicable configured source. Historical-only records never yield a recommendation. Verification distinguishes NetBox inventory classification from ISE authentication-event evidence. Content and vectors use the selected team store. Only state, scope, attribution and digests enter the named identity authority.
