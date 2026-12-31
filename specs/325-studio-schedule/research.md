# Runtime decisions

Inspection of the installed OpenClaw 2026.7.1-2 CLI and gateway confirmed a command payload that accepts an argument array and runs a process directly. The plugin gateway hook type exposes only a subset of the cron payload fields. Studio uses the authenticated local CLI for the gateway's cron RPCs. The only cron executable is the isolated Python entry point with a fixed action and a Studio UUID. The gateway stores an opaque binding digest and a compact result reference. Delivery and failure announcements are disabled.

The native and optional Swamp paths share the saved workflow and approval checks. Creation cannot promise future device availability. At execution the same operations perform their normal live readiness checks. A successful cron process can produce a warning, incomplete or critical workflow result. Read the verified report before drawing an operational conclusion.

A ten-minute admission window limits late work. A repeated local time has one claim per calendar day. A skipped local time has no valid slot. Claims are persisted before provider work, so interruption can leave a slot without a linked run. A daily schedule can still run on a later day. Inspect history and GAIT before attempting recovery. A local file lock and owner-only records assume one trusted account, one gateway and intact state. Reconcile the store, cron and GAIT after backup restoration.

The existing direct origin keeps the usage importer from attributing a model turn to a scheduled run. A separate schedule marker binds the UTC slot and schedule UUID to the evaluated result. Missing token fields are expected. The available evidence can establish a direct execution path but cannot measure a token discount or a model reply score.
