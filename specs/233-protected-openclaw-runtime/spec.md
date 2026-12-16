# Protected OpenClaw runtime compatibility

Branch `233-protected-openclaw-runtime` · 2026-12-16 · [Issue #466](https://github.com/automateyournetwork/netclaw/issues/466)

An operator preparing a customized installation for enterprise access needs an independently qualified protected worker. Qualify OpenClaw 2026.10.35 on a real authorized read path, keep existing protections and explain how it coexists with the interactive installation.

## User scenarios and testing

### US1 · Select a qualified member (P1)

An operator selects a protected runtime, checks its identity and enrolls a member. Test the selection before any provider or device work.

1. Given a reviewed 2026.10.35 image and matching profile, enrollment and a bounded read can complete.
2. Given a mismatched version, unsupported variant, mutable image or changed policy, the member refuses before dispatch. Diagnostics identify the affected component, the detected version when safe, supported choices and the next action.
3. Existing approved OpenClaw and Hermes installations remain usable under their own qualification rules. Replacing software cannot silently change an existing grant.

### US2 · Preserve a customized installation (P1)

An administrator can introduce protected execution on a separate member without downgrading the interactive installation. Test both a preview and reversal against a customized home.

1. Keep the operator's existing binary, channels, integrations, workspaces and agent policies unchanged.
2. Distinguish the installed interactive version, the clean-install default and the protected image. Do not infer worker support from a version on the administrator's path.
3. Document migration, any needed re-signing, re-enrollment, rollback and treatment of pending work. Do not reuse uncertain operations.

### US3 · Execute an attributable read (P1)

An authenticated local owner enters through the HUD and explicitly approves one reviewed operation. A Border authorizes the requested read, delegates to the enrolled member and returns the verified result. Test the full path and negative cases with synthetic inputs.

1. A signed request reaches the chosen worker, traverses the guard, runs only the approved read and returns evidence attributable to the initiating user.
2. Missing authentication, missing authorization, changed bindings or an unavailable guard block work. The worker exposes no human sign-in or general execution endpoint.
3. After a separate transition to named accounts, preserve their existing resource grants and machine boundary. An authorized named diagnostic can exercise the same native read. It cannot inherit the owner’s model permission.
4. The operator can distinguish actual runtime evidence from offline checks, including which provider, platform and tool were exercised.

### Edge cases

Reject an unsupported patch, a plausible version string attached to the wrong image, an unavailable image, a conflicting profile, a stale signed revision, unknown future versions and malformed diagnostics. A blocked or ambiguous prior attempt cannot be reissued automatically. A newer global binary or no global binary leaves approved protected choices unchanged.

## Requirements

- **FR-001** Extend exact qualification to 2026.10.35 for the exercised protected profile. Preserve all previously reviewed combinations. A supported version alone grants no new provider, model or tool.
- **FR-002** Bind the immutable image, runtime identity, guard, relay and tool constraints to the reviewed execution revision. Revalidate the authoritative bindings before use. No tag, inferred alias or relaxed version range is sufficient.
- **FR-003** Keep supported versions, diagnostics, installation metadata, calculator decisions and signed profile checks consistent. Show a safe, actionable mismatch without exposing private paths, prompts, keys or tenant data.
- **FR-004** Document and test adoption alongside an existing customized installation. Require no global downgrade, automatic rewrite or replacement of prior authority.
- **FR-005** Require a personally attributable, authenticated HUD session, explicit authorization, member enrollment, isolated execution, DefenseClaw and attributable result verification. The new path retains the existing guard, budget and fail-closed behavior.
- **FR-006** Provide repeatable local tests and a sanitized live qualification record for the supported route. Explicitly mark any simulated inputs or untested combinations and finish owned cleanup.

### Key entities

A host installation contains personal configuration and interactive agents. A member runtime binds a particular immutable image to a harness, provider, model and policy. An enrolled identity and a delegation grant identify the destination and allowed work. A signed operation and its receipts link the initiating principal to the result.

## Success criteria

- **SC-001** A fresh authenticated HUD session with an identified subject can complete at least one authorized read through a freshly enrolled protected member running 2026.10.35. The result matches an independent expectation and carries verifiable attribution.
- **SC-002** Every tested unsupported pairing and every failed authorization is refused. No out-of-scope tool operation or guard bypass occurs.
- **SC-003** A before and after comparison finds zero changes to pre-existing interactive files, policies or agent workspaces during side-by-side adoption.
- **SC-004** All existing qualified families retain their prior admission behavior. Negative diagnostics name both the observed and supported versions when the observed value is safe.
- **SC-005** Each acceptance claim has a reproduction command or sanitized receipt. All owned transient workers and listeners are retired. Original installations, prior evidence and unresolved work remain intact.

## Assumptions

The reported deployment uses a newer interactive program. The exact original failure stage remains unknown. The qualification campaign uses an isolated local laboratory, test identities and non-sensitive read inputs. It needs no tenant modification, external messaging, production device, new cloud allocation or billable inference. Enterprise single sign-on administration and an unbounded host installer upgrade are outside this compatibility fix.

The existing named diagnostic contract permits a native tool only. Its separate enrollment and grant checks cannot stand in for the owner-approved model run. This compatibility patch grants no new model authority to a named viewer or an identity provider.
