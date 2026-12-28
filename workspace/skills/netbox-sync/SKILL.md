---
name: netbox-sync
description: "Apply an EXACT, hash-checked plan of NetBox updates for one Catalyst switch (interface enabled/description, interface and IP create, IP status), a FIRST-TIME onboarding plan (create manufacturer, device type, site, device role and device) and its rollback, or read a structured NetBox snapshot of that switch. Use only when the Border/Edge hands you a plan or asks for a snapshot. Never deletes, never touches another device."
license: Apache-2.0
user-invocable: false
metadata:
  { "openclaw": { "requires": { "bins": ["python3"], "env": ["MCP_CALL", "NETBOX_CRUD_MCP_SCRIPT", "NETBOX_URL", "NETBOX_TOKEN"] } } }
---

# NetBox sync (NetBox member only)

The switch is the authority: the Edge app compares the LIVE switch with NetBox and, after a human approves, asks you to make
NetBox match. You are the only process that holds the NetBox token. Do exactly what is below; do not improvise.

## Snapshot (read-only)

```bash
python3 workspace/skills/netbox-sync/netbox_sync_member.py snapshot --device <name>
```

Return the script's single `NETBOX_SYNC_JSON: {...}` line UNCHANGED, then `VERDICT: pass` (or `VERDICT: fail` if `ok` is false).

## Apply a plan

The request contains a plan as base64 and the dashboard's signed approval for exactly that plan (APPROVAL_B64). The script refuses without a valid, unexpired, unused approval; you cannot make one, so never try to run `apply` without the request's approval. Run exactly:

```bash
python3 workspace/skills/netbox-sync/netbox_sync_member.py apply --plan-b64 '<the base64 from the request, copied exactly>' --approval-b64 '<the APPROVAL_B64 from the request, copied exactly>'
```

Return the script's `NETBOX_SYNC_JSON: {...}` line UNCHANGED, then `VERDICT: pass` if every item is `ok`, `VERDICT: warn` if any
item failed or was skipped, `VERDICT: fail` if `ok` is false.

## Hard rules

- Use ONLY this script. Do not call the NetBox CRUD tools yourself, and never use any delete or bulk tool (they are not exposed).
- The script verifies the plan hash, refuses anything outside the plan or the allow-list, checks every `old` value against NetBox
  immediately before writing (a mismatch aborts that item and changes nothing in it), and works only on the plan's device.
- Never print, request or place `NETBOX_TOKEN` in a prompt, argument or log. If the script says the plan was refused, report that;
  do not edit the plan to make it pass.
- Allowed writes: interface `enabled`/`description`, creating an interface or IP, IP `status`. Onboarding plans (`kind: onboard`) may
  additionally CREATE exactly: manufacturer, device type, site, device role, device (get-or-create by name: an existing object is reused
  and never modified, so re-running creates nothing twice). The ONLY delete is a `kind: rollback` plan removing an object by the id
  this member recorded when it created it, after checking it still has the recorded name. Nothing else, ever.
- Snapshot failures are classified (`token_missing`, `token_invalid`, `netbox_unreachable`) so the card can say what to fix; never
  include the token in any message.
