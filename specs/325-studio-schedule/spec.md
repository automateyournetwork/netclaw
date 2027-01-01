# 325 · Schedule a saved workflow in OpenClaw

A single Linux operator should be able to schedule a repeatable saved composition by sending a private authenticated chat command. OpenClaw cron owns the clock. The native or Swamp engine runs the entire approved workflow. No model invocation is required to create, inspect, execute or remove a job.

1. Require administrator webchat on the main agent and both execution and scheduling opt-ins. Bind an exact saved version, source, engine, approved definition and explicit time. Keep credentials, free-form commands and device data out of cron.
2. Support a future one-time UTC instant or a daily local time with a named zone. Repeated creation of the same retained schedule returns its existing identity. Allow inspection and removal only for Studio schedules.
3. At dispatch, check the local account, active configuration, gateway job and scheduled occurrence. Refuse a stale definition, missing approval, protected role, changed binding, one-time capture or unavailable GAIT session. Preserve the live resource and scope gates.
4. A claimed occurrence survives an uncertain result. Preserve the original evaluation, workspace GAIT evidence, schedule UUID and UTC slot. Return the exact report and receipt commands after a verified run. Removal stops future claims and retains existing evaluations.
5. Exercise both engines against the same six-router CML workflow through the real gateway. Count full live collections separately from readiness-only responses. Verify chat events, cron execution records and usage provenance. Model-free requests have no measured token counters.

See the [operator guide](../../extensions/openclaw/studio-receipt/README.md#schedule-a-saved-workflow) and [product review](product-review.md).
