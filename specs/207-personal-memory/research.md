# Design decisions

- R15b already selects a residency cohort using the authenticated subject and has verified mTLS, roster checks and linearizable SQL reads. A server-derived physical collection per owner keeps content and its search vector in one transaction. A separate persistent Chroma directory would introduce an independently stale copy and a second deletion protocol. Bounded local text vectors need no downloadable model, external embedding provider or shared RAG index.
- Both native workers accept a strictly bounded list of user/assistant turns. Add a user-level contextual record only to a message dispatch. Exclude the current conversation from cross-conversation recall. Existing file, terminal and job contracts take no personal context.
- All three native surfaces already have session-bound workspace APIs. Negotiate memory in the workspace response and reuse their invalidation checks. Save/share only on explicit export.
- R16 and R17 acceptance and coordinated publication stay separate. Use three independent groups of three for the nine-placement witness, and check each local replica separately from a linearizable cluster read.
