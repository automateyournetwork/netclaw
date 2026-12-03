# Two-child named diagnostic workflow

The protected standalone Border accepts one read-only workflow, `paired-ipv4-subnets-v1`. An authenticated client sends `POST /api/hud/operator/access` using its current authenticated Border session, Origin, CSRF token and installation binding. The ordinary `capabilities` response advertises `workflow` and `workflow_status` when standalone named diagnostics are enabled and that session has a diagnostic grant. The server resolves and authorizes both declared targets for each request. Each participating Risk member needs a negotiated named workflow catalog, its own read-only subnet tool classification and peer grant, and an exact pinned runtime profile for its requested CIDR.

```json
{
  "action": "workflow",
  "workflow": "paired-ipv4-subnets-v1",
  "client_nonce": "example-operator-reference",
  "steps": [
    {"member_id": "member-a", "cidr": "192.0.2.0/28"},
    {"member_id": "member-b", "cidr": "198.51.100.0/28"}
  ]
}
```

The same member can host both pinned profiles. Only the two distinct declared IPv4 effects are accepted. Each direct effect needs a `diagnose` grant for the Border, member, MCP and tool. Each effect also needs a matching grant for those dimensions plus the workflow name. A matching deny blocks admission. A named agent client can submit this typed request with its originating user session. Free-form prompts, new tools and arbitrary steps have no entry point in this handler.

Before the first effect, the Border resolves both members’ authenticated catalog responses and checks all direct and workflow permissions. Both child references exist before dispatch. Each signed assertion carries the original parent ID, child ordinal, workflow, plan and catalog digests and the parent expiry. The member checks the signed reference, exact local catalog and its own live peer grant. The Border binds the child to its stored parent and evaluates the full plan in the identity transaction that spends the one-use child claim. The authorization and deadline cover the native tool handoff.

After a lost reply, submit `{"action":"workflow_status","client_nonce":"example-operator-reference"}` through the same bound session. Recovery checks current access, follows only already-claimed children, and verifies original signed results. A child that was never started stays unspent. The parent status can report a stopped partial workflow when the first child’s original result is recovered and its sibling never started. A repeated original request cannot dispatch another child.

The scoped audit view returns redacted parent and child IDs, state, normalized action, targets and evidence hashes. Full native output remains available through authorized original status. An unavailable final audit append can be delivered on status lookup without repeating any effect.

## Verification

Source regressions cover mixed resource scopes, absent workflow permission, missing second-member profiles, changed frozen profiles, concurrent duplicate submissions, mid-workflow grant withdrawal, withdrawal at the member claim, lost replies, final-audit delivery and scoped parent/child correlation. The tests use the actual Border, independently configured member, policy transaction, signed protocol handlers and a counted synthetic handoff. The separate native exercise used the installation-pinned subnet MCP subprocess, private isolated member state and two real /28 calculations. The Border/member channel in that exercise connected the real signed handlers within the test process.

IPv6 execution, HA workflow orchestration, external workflow parents and open-ended model-directed planning remain outside this witness. The single-effect HA and external diagnostic paths have separate qualification.

The final run exercised the authenticated named access handler with an actual named account and fresh CSRF. A substituted CSRF and a request containing a free-form prompt both produced zero native effects. The typed request completed both declared effects. The private native archive is `~/.local/share/netclaw/spec206-clients-uKBpraPS/native-workflow-signed/`. Its two independently verified assertions carry the same original parent and different ordinals. Separate signed results, ACKs and confirmations bind each child. The parent and children retained their IDs across status and repeated submission, with exactly two calls recorded by the pinned MCP. Handoff-level tests and native receipts are distinct.

| Final verification | Private file relative to the campaign | SHA-256 |
| --- | --- | --- |
| Signed native two-child outcome | `native-workflow-signed/outcome.json` | `3a2e1624a8d5779459ef91c15b7d3f8d93b4346fe9272b863ac9c18c6c84771a` |
| Workflow, direct and external diagnostic tests, 39 passed | `workflow-and-ingress-tests.log` | `e151753e5a4851910c2a09a44d86e849515cffa13be2cfd39bb3895e5dbb75b9` |
