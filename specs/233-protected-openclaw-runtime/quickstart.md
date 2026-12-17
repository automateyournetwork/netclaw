# Qualifying a protected OpenClaw member

Read the [operator procedure](../../docs/PROTECTED-OPENCLAW.md) for prerequisites, packet staging, review, authentication, refusal handling and rollback. The path uses an isolated Docker host and separate 0700 homes. Keep existing custom installations and prior claims intact. Use synthetic documentation prefixes only for these checks.

## Offline checks

From a checkout with the isolated federation dependencies, set `FED_PYTHON` to that interpreter. The native selections use local fixtures and require no installed global OpenClaw.

```sh
"$FED_PYTHON" -I -B scripts/protected-openclaw.py --family 4
"$FED_PYTHON" -I -B scripts/protected-openclaw.py --family 6
"$FED_PYTHON" -I -B -m pytest -q tests/n2n/test_protected_openclaw_233.py tests/n2n/test_protected_role_173.py
node --test ui/netclaw-visual/src/dashboard/protected-operations.test.js
```

The HUD test needs its local npm dependencies. For the full offline pipeline, stage the reviewed NetBox upstream package as described in [verification](verification.md). Never use a live NetBox credential to satisfy a fixture.

## Authenticated read

1. Compare the immutable agent manifest and Docker image ID with [research](research.md). Check the [CPU bundle, model, guard and confinement](../../labs/ollama/README.md) on the target architecture. Retain pre-change checksums for a customized interactive home.
2. Start a separate control-only protected Border behind TLS. Use its fresh, one-use enrollment packet to enroll the machine-only member. Verify both identities and the generation. Stage the complete profile and local launch contract in their private locations.
3. Preview the image and revision, recheck the staged profile and validate the frozen role contract using the [operator commands](../../docs/PROTECTED-OPENCLAW.md#preview-a-migration-and-verify-the-staged-packet). Confirm no changes to the existing interactive tree.
4. Check anonymous refusal and deny a prepared review. Confirm zero attempts. On the standalone owner route prepare a separate exact review for the selected member. Verify the operator, profile, input and budget. Approve once. Keep the operation ID and trusted HUD **Result digest**.
5. The actual method must return exactly two guarded inference calls and one independently verified native tool call. Validate the displayed arithmetic and durable ACK. Refresh to retrieve the same operation. Do not retry an unknown.
6. Check the signed evidence below. For named accounts, run the [separate scoped diagnostic](../../docs/PROTECTED-OPENCLAW.md#if-named-accounts-or-sso-are-already-enabled) only after the owner run or on a separate lab. Prove the denial without each grant and after withdrawal.
7. Stop only test-owned roles and verified owned resources. Retain the private receipts and original authority. Compare the custom installation with the baseline again.

## Check a completed read

Take a consistent SQLite backup of `n2n/federation.db` locally on each host with the SQLite backup API or an equivalent installation-approved method. Use an owner-only regular file at an absolute path, isolated from any journals. Never remove live database sidecars or transfer a full ledger between hosts. The verifier refuses sidecars and opens the snapshot read-only. Supply the operation ID and result digest independently from the authenticated HUD.

```sh
"$FED_PYTHON" -I -B labs/ollama/verify_read.py --database "$BORDER_BACKUP" \
  --side border --operation-id "$OPERATION_ID" --result-digest "$RESULT_DIGEST"
"$FED_PYTHON" -I -B labs/ollama/verify_read.py --database "$MEMBER_BACKUP" \
  --side member --operation-id "$OPERATION_ID" --result-digest "$RESULT_DIGEST"
```

Compare the returned approval, receipt and ACK digests. Both sides must agree. The check verifies the recorded signer keys, bindings, local owner, completed state, model, tool evidence, usage and independent arithmetic. Retain trusted enrollment records for the key comparison. The check cannot establish that a compromised database and an untrusted digest are genuine. Inspect guard health, containment and audit history independently. This verifier is specific to successful standalone 2026.10.35 CPU reads. It cannot approve, reconcile or repeat any operation.
