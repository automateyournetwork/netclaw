# Named workspace contract

The runtime descriptor advertises `privateWorkspace: {"schema":1}` only on an opted-in protected Border with named identity authority. All clients use the ordinary R15a verified HTTPS origin, installation, session and CSRF headers. HA also requires its verified cluster and generation. Scope comes solely from the validated session and configuration. Workspace responses carry no user-supplied ownership, store address, machine credential or execution approval.

| Request | Result |
| --- | --- |
| GET /api/hud/workspace | {"items":[{"id","kind","title","parent","state"}]} for the current user. The root parent is null. |
| POST /api/hud/workspace {"action":"read","id"} | {"item":{"id","kind","title","parent","state","content"}}. Missing and cross-user resources produce identical 404 responses. |
| POST /api/hud/workspace {"action":"create","nonce","kind","title","parent","content"} | {"id"} after commit. Opaque IDs and nonces are canonical lowercase UUIDs. A root conversation has null parent. Other resources require an owned conversation. |
| POST /api/hud/workspace {"action":"cancel","nonce","id"} | {"id"} after a cancellable job has been marked. Running work must confirm its outcome before a terminal state. |

Kinds are conversation, message, file, canvas, terminal and job. Text uses UTF-8 and binary files use the bounded base64 encoding below. Clients create user messages. Workers commit assistant responses. The server derives the actor, role, status, storage and worker selection. Workers have separate credentials. Mutations use fresh UUID nonces retained across a retry of the same intent. An ambiguous response is reconciled against the same nonce. Per-account hard caps apply independently. Reads check the current session again before delivery, and mutations check current authority before dispatch. The authenticated account may see only its own jobs and committed outputs.

Raw WebSocket upgrades on the new protected surface remain refused. Named data uses bounded authenticated HTTP reads and polling with a fresh authority check on each delivery. Provider and terminal tools remain private to the qualified worker. Kernel logs, host terminals, arbitrary upstream URLs and local platform inventories are outside this API.

Every workspace GET and POST requires the active session's CSRF token. This prevents a stale tab from displaying a newly signed-in user's directory. POST with `{"action":"lookup","nonce":"<UUID>"}` returns the current user's committed `{"id":"<UUID>"}` or 404. Missing evidence after an ambiguous write does not establish that nothing happened. A retry uses its original nonce. A resource's title is bounded to 160 Unicode code points and content to 32 KiB of UTF-8.

An owned terminal accepts `{"action":"input","id":"<terminal>","nonce":"<fresh UUID>","content":"<command>"}`. The server retains the original subject, conversation and approved worker route, and creates a `terminal_input` child. Result rows have kind `result` and point at the originating command. Reading an unresolved request asks the original worker for its status. When the original route is unavailable the committed record remains unresolved. Eligible new requests may start at a different approved location. A completed terminal command represents one bounded operation; no raw terminal socket is published.

For binary files, supply `encoding:"base64"` on create. Only canonical base64 up to 24 KiB decoded is accepted. Reads return the same encoding marker. Terminal text-file views never admit binary files. A model or terminal input has a 16 KiB UTF-8 limit. Allocation currently permits 256 items, 2 MiB content including reserved responses, four active requests and 64 model requests per UTC day, independently per subject.

File and Canvas reads include an opaque revision UUID. Submit a `revise` action with the resource ID, its last verified revision, a fresh nonce and the full replacement content. Optional binary encoding applies only to a file. The transaction checks ownership, available capacity and the original revision. A stale edit returns 409 and preserves the current version. Confirming a retry with the same nonce returns the original ID.
