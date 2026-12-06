# Personal memory on the protected workspace

The authenticated workspace GET result advertises `personalMemory: {schema: 1}` beside `items`. Clients hide R18 controls when the capability is absent. POST requests use the same origin, CSRF, verified subject, placement, last-moment authorization and cancellation fences as the existing workspace. Every body has exactly the documented fields.

| Action | Additional fields | Response |
| --- | --- | --- |
| memory_list | none | `{memories: [record]}` |
| memory_search | query (nonblank string, up to 1 KiB) | `{memories: [record]}` ranked by relevance |
| memory_export | none | `{schemaVersion: 1, memories: [record]}` |
| memory_correct | id, revision, content (nonblank UTF-8, up to 2048 bytes) | `{id}` |
| memory_erase | id, revision | `{id}` |

A record has `id`, `revision`, `conversation` (UUID strings), `content`, `created` and `expires` (Unix milliseconds). A correction changes the revision. An expired or absent item returns workspace_not_found (404), a stale revision workspace_revision_changed (409). After an interrupted write, refresh the original collection before offering another edit. Export only from a fresh authenticated response. The server never accepts a subject or collection selector. A general tool, account administrator or shared search cannot select another owner's memory.
