# Named workspace

A configured GET /api/hud/workspace advertises teamKnowledge schema 1. POST accepts knowledge_suggestions, knowledge_preview, knowledge_confirm, knowledge_inbox, knowledge_decide, knowledge_search and knowledge_verify. Existing workspace session, installation binding and CSRF are required. User input never selects a subject, cohort, network endpoint, command or read credential.

Preview takes memoryId, memoryRevision and entry. It returns id, digest, normalized entry, source, author, devices, baseline and audience. Confirm takes the same input plus id and digest. Search takes query, and inbox has no parameters. Decide takes id, digest and an approve or reject decision. Verify takes id and digest, runs current checks and returns verified, stale, checkedAt, reason and, on success, recommendation. The entry contains kind, title, summary, recommendation, technologies, profile, confidence and supersedes. Empty profile means historical evidence only.
