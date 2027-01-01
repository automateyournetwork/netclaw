# 327 · Workflow Studio in the HUD and explicit saved runs

A private OpenClaw operator can select an existing Composer workflow, inspect its saved version and verified history, and compare native NetClaw with optional Swamp. Opening or refreshing the [Studio view](../../docs/WORKFLOW-HUD.md) never starts a workflow. The operator may copy an exact command to private administrator webchat. A separate deterministic chat path can recognize a narrowly defined explicit saved-run request.

## Acceptance

- Show a bounded owner-only library, selected version, saved graph structure, run status, timing, provider summaries, evidence and schedule provenance where available. Keep version, trigger, run and external Swamp identity distinct.
- Use the same verified GAIT projections as Studio. Refuse changed records. Compare adjacent pairs of the same version, definition and source. Show the denominator for each measure and preserve mismatches.
- Separate measured cached input, uncached input and output from no model turn and unavailable data. Reasoning is included in output. No implicit billing rates or savings claims.
- Keep the HUD read-only. Never accept free-form commands, filesystem paths, raw device responses or user-specified runtime roots. Restrict access to the local installation owner. No delegation to Hermes, remote HUD, named workspaces or protected profiles.
- Explicit saved-run chat requests must pass the existing private main webchat, administrator, opt-in, approval, read scope and one-run guards. Preserve native and Swamp identity, exact version, explicit source and GAIT evidence. Ambiguous requests must not start work. No automatic retry.

## Operator example

In private main webchat, inspect history first. If another run is authorized, send only the second line. Use `swamp` in place of `native` for optional Swamp execution. The existing `/studio-run birch-fabric v1 native ops` shortcut remains valid. Both forms start real work.

```text
/studio show history for birch-fabric v1
/studio run birch-fabric v1 with native on ops
```

Editing workflows, creating timers from the browser and changing device scope remain outside this release.
