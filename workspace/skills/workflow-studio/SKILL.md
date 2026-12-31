---
name: workflow-studio
description: "Create, preview, save, list and rerun Daily BGP Health workflows in chat. Compare IPv4 BGP neighbors against the previous complete report using synthetic data or explicitly approved IOS XE lab routers. Optional Swamp policy checks."
license: Apache-2.0
user-invocable: true
metadata:
  { "openclaw": { "requires": { "bins": ["python3", "git"] } } }
---

# Workflow Studio

Use for saved reports, including “make this my daily BGP check”, “save that workflow” and “rerun my morning report”. Single local operator only. Start or resume the normal GAIT session first. Use the workspace root as the working directory. Never use this pilot to fulfill named, delegated, protected or production requests.

## Procedure

Use Hermes `terminal` or OpenClaw `exec` with the selected NetClaw installation. Resolve the installed source from `NETCLAW_DIR` or the parent of the scripts directory containing `MCP_CALL`. If neither is configured, report that setup is incomplete. Never guess the runtime home or change environment variables for a request.

Translate the intent into exactly one of these forms. Invoke Python with arguments. When using a shell, first validate every token against the rules below and use only the fixed command template. Never pass the user's message as shell text.

```sh
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat create daily-bgp demo
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat create morning on R1,R2 using swamp
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat create cml-check cml on NC-R1,NC-R2 using native
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat list
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat show morning
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat save morning
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat run morning
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat rerun morning
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat history morning
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat report morning
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat receipt morning
python3 -I "$NETCLAW_DIR/scripts/workflow-studio.py" --chat usage morning
```

- Names match `[a-z][a-z0-9-]{0,47}`. Offer `daily-bgp` when unnamed. Use `list` to resolve ambiguity across sessions. Each device must match `[A-Za-z0-9][A-Za-z0-9_.-]{0,62}`. Join 1–16 exact aliases with commas. No wildcards, paths, commands, expressions or flags.
- Ask whether to use synthetic data or which approved lab aliases to use if unclear. The engine defaults to native. Append `using swamp` only on explicit request. A draft performs no collection. Show the source, name, scope and engine. Save only at the operator's request. Choose a new name to revise a saved workflow.
- “Run it again” means `rerun` on the confirmed saved name. “Show the last report” means `report`, with no new collection. Use only the runner for device access. Static lab reads use managed pyATS. Explicit CML workflows use server-side pyATS with fixed IOL XE node IDs and an operator-managed CML session. Preserve READ-ONLY CML on those reports. Never start or stop nodes, read session tokens or change mappings through this skill. Never edit the lab allowlist, authorize devices, substitute an engine or install Swamp on a user's behalf.
- Use `--chat` on every invocation. It checks the active workspace session, records the sanitized operation through GAIT MCP and reads back the log. Do not record the same operation twice. Complete the usual session closeout. If logging fails after commit, report the partial outcome and check history. Never retry automatically or bypass the flag.
- Preserve the source label, verdict, counts, changes and any evidence gaps. Copy the run, baseline, optional Swamp run and final GAIT line verbatim as a single fenced block. Never substitute a session ID or lookup commit. For exact IDs use `receipt NAME` or `receipt NAME RUN_UUID` with a canonical lowercase UUID from history. This verifies the original evaluation against Git without router reads. The line beginning `Lookup` is a separate audit event.
- “Daily” names the report. This pilot creates no schedule. Explain that the operator can separately configure one runtime timer to invoke the saved name. Ask for time, time zone and delivery preferences only if they request a schedule.

See `docs/WORKFLOW-STUDIO.md` for operator setup, engine limits and the GAIT model.

For workflow token use, run `usage NAME`. This reads operator-reconciled Codex turn totals, including chat. Report unknown entries as unknown. Never read private traces or infer a winner from a single trial.
