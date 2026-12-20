# Running a protected OpenClaw member beside an existing installation

For Microsoft Foundry on Linux amd64 use [the supported deployment and qualification procedure](FOUNDRY-QUALIFICATION.md). It has its own images, enrollment and credential bindings.

An operator with OpenClaw 2026.10.35 installed globally can leave that program, its agents, workspace, credentials, plugins and channels in place. A protected member runs a separately reviewed container. Its version comes from its member packet. There is no global OpenClaw downgrade step.

[Issue #466](https://github.com/automateyournetwork/netclaw/issues/466) reported a potential blocker during an enterprise migration. The exact failure stage on that site is unknown. Enrollment proves identity and establishes trust. The **member profile** determines which runtime can execute. Entra setup on a Border neither selects the worker image nor grants model access.

## Choose a supported combination

| Use | Version and constraints |
|---|---|
| Interactive install | The default for a new OpenClaw installation remains `2026.7.1-2`. A protected member never calls the interactive executable. Check customized integrations independently. |
| Existing protected profiles | Retain the previously reviewed `2026.7.1-2` image and matching packet for their existing providers and tools. A version string cannot qualify another build. |
| New protected IPv4 calculation | OpenClaw `2026.10.35` build `eff307f`, Linux ARM64, `ollama-cpu-ipv4`, `subnet_calculator`. |
| New protected IPv6 calculation | Same release, Linux AMD64, `ollama-cpu-ipv6`, `subnet_calculator_v6`. Local acceptance used AMD64 emulation. |
| Named Viewer diagnostic | A separate signed native IPv4 tool request with a scoped grant and a member read grant. No model invocation. |

The two new combinations use Ollama 0.40.11 on CPU, Qwen3 0.6B, DefenseClaw 1.0.4 in action mode and the existing native summary calculator. Each approval permits two model calls and one tool call. A single member publishes one calculator family. Run separate members for the two families. Hosted models, other tools, other builds including `2026.10.9`, and untested architecture pairings have no new qualification here. Hermes policy is unchanged.

## Preserve the current installation

1. Record the installation and member identities, active role contracts, image IDs, source and environment manifests, approvals and pending operations. Keep consistent private backups of the runtime homes, configuration and ledgers. Use the [admin upgrade guidance](ADMIN-GUIDE.md#12-upgrade-and-rollback). Keep any live or uncertain claims attached to their original state.
2. Retain the current interactive home and binary. Use separate, operator-owned directories for the control-only Border, the machine-only member and the frozen source. Keep directories at `0700` and private packet and credential files at `0600`. Do not run an install over the custom workspace or import its environment into a member.
3. For a brand-new member, stage the [existing CPU model and guard prerequisites](../labs/ollama/README.md) and prepare the member's reviewed tool binding with `scripts/protected-mcp-profile.py`. The guard, relay, native Python environment, source, selected arguments, model artifacts and confinement receipt retain their own pins. A package version cannot replace them.
4. For a working protected member, keep the old packet intact. Plan a separate staged packet. A runtime change alone does not require another enrollment. A new member identity requires a fresh one-use enrollment. Do not copy another member's keys or start two instances with one identity.

## Inspect and acquire the image

Run the commands from the reviewed NetClaw source tree. Set `FED_PYTHON` to the absolute path of its isolated federation interpreter. Set `DOCKER` and `DOCKER_HOST` to the same local Docker CLI and Unix socket that the packet binds. The non-mutating plan prints the immutable registry reference, required platform and local Docker ID.

```sh
"$FED_PYTHON" -I -B scripts/protected-openclaw.py --family 4
"$FED_PYTHON" -I -B scripts/protected-openclaw.py --family 6
```

Select just the target family. Set `REFERENCE` and `PLATFORM` to the printed `reference` and `platform`. After reviewing the acquisition, fetch the pinned platform manifest on the member host and compare the returned ID, OS and architecture with the plan.

```sh
"$DOCKER" --host "$DOCKER_HOST" pull --platform "$PLATFORM" "$REFERENCE"
"$DOCKER" --host "$DOCKER_HOST" image inspect --format '{{.Id}} {{.Os}}/{{.Architecture}}' "$REFERENCE"
```

The manifest selects the download. The Docker **configuration ID** goes in `agent_image`. Copying the manifest digest into that field fails. See the [published digest pairs](../specs/233-protected-openclaw-runtime/research.md) and [installer metadata](../config/installer-runtime.json). The worker checks local availability before launching its guard. It cannot pull an agent at execution time. The container runs only the reviewed local agent CLI. It exposes no Gateway.

## Preview a migration and verify the staged packet

For an existing calculator member, set `PROFILE` to the canonical absolute path of its private `netclaw-federation/protected-profile.json`. The read-only preview supports a single runtime and the existing bounded profile wrapper. It assumes the current source tree and the member's local executable, socket, tool and guard bindings are available.

```sh
"$FED_PYTHON" -I -B scripts/protected-openclaw.py --profile "$PROFILE" --preview-upgrade
```

An `unsigned_preview` is a proposed image and revision. It grants no authority and does not certify a historical source tree. Compare the original against the trusted prior deployment record first. The preview will not convert a hosted member into a CPU member.

In the **staged copy only**, put the reviewed `image.image_id` in `runtime.agent_image`. Set `runtime.model_profile.runtime_version` to `image.version` and `runtime.model_profile.profile_revision` to the proposed `profile_revision`. Use the same model record in `catalog.model_profiles`. For a wrapper, update the corresponding `runtime.profiles[].runtime` records. Keep the original model placement, guard, tool and exact arguments. If any of those inputs change, materialize and review their new pins separately using `protected_docker.revision_bindings`. Never relabel a different image.

The signed revision includes adapter source hashes. Even a legacy worker moving to this source requires a new review. After any change, regenerate the closed source manifest, role contract and profile hash under the installation's trusted provisioning process. Preserve the original signed records. Set `STAGED_PROFILE` and `ROLE` to their new absolute paths.

```sh
"$FED_PYTHON" -I -B scripts/protected-openclaw.py --profile "$STAGED_PROFILE"
"$FED_PYTHON" -I -S -B scripts/protected-role.py --contract "$ROLE" validate
```

For the CPU calculator, the first check validates local model, tool, image and revision bindings without executing Docker or reading the guard token. The second checks the selected installation, immutable launch materials, registry, enrollment and launch compatibility. Neither is proof of a running guard, an authorization decision or a completed read.

## Enroll and verify an authorized read

Use this section for **new members only** where it concerns enrollment. The [guided setup](ADMIN-GUIDE.md#2-install-with-the-guided-setup) prepares a separate protected Border. On trusted management, issue a one-use enrollment token and a packet bound to that Border and the new member ID. Keep the token in a private file. `MEMBER_HOME` must be a fresh absolute path under a private parent.

```sh
"$FED_PYTHON" -I -B scripts/protected-enroll.py --home "$MEMBER_HOME" enroll \
  --packet "$ENROLLMENT_PACKET" --token-file "$TOKEN_FILE"
"$FED_PYTHON" -I -B scripts/protected-enroll.py --home "$MEMBER_HOME" status
```

Verify the fingerprint independently and match the installation, key and enrollment generation to the member identity in the profile. An interrupted enrollment requires status inspection of the same home. Never repeat enrollment to resolve an unknown. Finish the packet, validate both checks above, and use the verified frozen role launcher for the selected member.

```sh
"$FED_PYTHON" -I -S -B scripts/protected-role.py --contract "$ROLE" run
```

On a standalone Border with an authenticated owner and no named-account cutover, follow the full protected path.

1. Open the protected HUD over HTTPS. On trusted Border management, obtain a single-use owner ticket with `"$FED_PYTHON" -I -B scripts/protected-owner.py --home "$BORDER_HOME" ticket`. Keep the ticket private. Choose **Legacy owner ticket** and sign in. Verify the displayed operator.
2. Under **Prepare an exact operation**, select the enrolled member. Confirm the displayed OpenClaw version and model, then choose the offered read. The qualification used `192.0.2.0/26` and `2001:db8:1234::/48` in distinct reviews.
3. Choose **Prepare review**. Inspect the operator, member identity, revision, tool, arguments, expiry and limits. Deny anything unexpected. Choose **Approve once** for a matching read. Save the operation ID. Use **Check status** or **Reconcile existing operation** for the same ID if a response is delayed.
4. Require the verified signed result, durable Border acknowledgement and no delivery pending. Compare the structured tool facts. The IPv4 example has 64 total addresses and 62 usable hosts. The IPv6 example has 1208925819614629174706176 addresses. Treat model commentary as unverified.
5. Compare the operation's approval, dispatch and result-acceptance audit entries at the Border with the executor, effect and result entries on the member. Verify the same principal, exact model profile, operation and single attempt. Use the [independent receipt check](../specs/233-protected-openclaw-runtime/quickstart.md#check-a-completed-read) on local backups.

### If named accounts or SSO are already enabled

Keep them enabled. The owner-only approval route is disabled after the named cutover. Use [resource roles and grants](ADMIN-GUIDE.md#5-resource-roles-and-grants) and [named execution](ADMIN-GUIDE.md#7-named-member-execution). Grant the individual Viewer `diagnose` for the specific Border, member, `subnet-calculator` MCP and `subnet_calculator` tool. The member must independently classify and grant `subnet-calc-mcp/subnet_calculator` as read-only. A matching signed-in subject can request the exact advertised IPv4 diagnostic. Withdrawal of either grant blocks further reads. A successful named diagnostic establishes the named authorization path only. Test owner model execution on a separate isolated installation if necessary.

## Troubleshooting and rollback

| Observation | Action |
|---|---|
| Enrollment is pending or unknown | Inspect the original enrollment status, Border trust and generation. Changing the global version cannot repair an enrollment. |
| `unsupported_openclaw_version` or `unqualified_execution_profile` | Check `detected_version` and `supported_versions` for the selected provider. Select a qualified combination and review a separate packet. Malformed versions display as `unknown`. |
| `protected_image_version_mismatch` or `protected_openclaw_image_unavailable` | Check the local socket, exact platform and Docker configuration ID. Acquire the pinned image on that host before a new approval. |
| `signed_execution_revision_changed` or `protected_openclaw_catalog_mismatch` | Compare reviewed source, image, model revision, guard and tool bindings across the full catalog. Review and freeze a fresh packet. |
| `protected_role_refused` | Confirm canonical private paths, file modes, installation identity, enrollment, source and environment manifests. Failure before validation intentionally discloses no packet contents. |
| `guard_not_ready`, an unexpected tool or altered history | Stop and check guard credentials, guard health and the selected CLI and tool configuration. Keep the guard mandatory. |
| `named_review_required`, a refused scope or an unavailable named diagnostic | Verify the current named subject, both grants, member connectivity and the exact published arguments. Preserve the named boundary. |

To back out before cutover, discard only the new staged copy. After cutover, stop new submissions and reconcile existing work by original ID. Retain evidence, approval history, acknowledgements, keys and all uncertain outcomes. Return service to the previous reviewed source, configuration and matching image only after checking current identity, model confinement and claim state. A restarted model may need [fresh confinement evidence](../labs/ollama/README.md#selected-execution-and-capacity). Never restore an older authority database over newer claims, reset a runner fence, or turn off named authentication to recover a legacy path.

[Qualification receipts and limitations](../specs/233-protected-openclaw-runtime/verification.md)
