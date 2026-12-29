# Qualify a protected Microsoft Foundry member

Use this procedure for a **new standalone pilot** alongside an existing installation. The first part checks one Foundry deployment with a fixed public calculator example. The second part runs a control-only Border, member and HUD as separate processes. The member enrolls over iN2N with verified TLS on the same machine. There is no simulated transport in this service path.

[Build without credentials](#build-without-credentials) · [Test a deployment](#test-a-deployment) · [Start services](#start-services) · [Grant and verify](#grant-and-verify) · [Rollback](#rollback) · [Image and source pins](#image-and-source-pins)

## Scope and prerequisites

- Use an isolated **Ubuntu 24.04 amd64** host with CPython 3.12, `python3.12-venv`, `uv`, curl, tar, Git, a local rootful Docker Engine with the containerd image store, and Buildx. The reference used Engine 29.1.3 and Buildx 0.30.1. For the HUD add Node 24.19 and npm. Confirm `/usr/bin/python3.12`, `/usr/bin/docker` and `/run/docker.sock`. Use a local filesystem with Unix permissions, free ports 48179–48184 and 48207, and no routing conflict with the isolated benchmark pool `198.18.0.0/15`.
- **Docker privileges matter.** The executing account can control the local Docker daemon, which grants root-equivalent power on a rootful host. Use a dedicated disposable VM and a trusted service account. Keep other tenants, production credentials and interactive workspaces off that VM. Do not give web users Docker access or expose the socket over TCP. This procedure neither grants group membership nor qualifies rootless or remote Docker. Containers do not receive the host socket. The agent talks to a relay. The guard alone gets the provider file as a read-only bind. The processes share a host trust boundary.
- Allow the build host to reach the public archives listed below, the Python package index, Docker Hub and GHCR. Limit runtime egress to the reviewed deployment, approved read-only endpoints and the identity provider. Review what device evidence the model may receive **before** enabling a device. No device, tenant, user grant or production change is needed for the calculator probe.
- Keep the original interactive installation and its previous image references intact. Use a trusted release on a new account-owned checkout. A group-maintained checkout is a distribution source only. Export the reviewed tag into a private directory. Never copy a working directory, ignored files, Git worktrees, home directories, environment files or testbeds. Do not turn off `unsafe_pinned_source`. Every signed source must be a regular, canonical file owned by root or the service user, without group or world write access. Keep state outside the checkout and avoid whitespace, commas and symlinks in paths.

## Build without credentials

Run from a trusted clone containing the reviewed release tag. Confirm the tag's commit against the published release. The export includes only the tracked paths below.

```bash
set -euo pipefail
umask 077
tag=v2.1.58
git rev-parse "$tag^{commit}"
src=$(mktemp -d "$HOME/netclaw-source.XXXXXXXX")
git archive "$tag" VERSION scripts config labs/ha labs/ollama labs/foundry \
  mcp-servers/protocol-mcp mcp-servers/reachability-mcp workspace/skills/subnet-calculator \
  ui/netclaw-visual docs/reference specs/072-hud-2-org-chart/fixtures | tar -x -C "$src"
cd "$src"
export R=$(mktemp -d "$HOME/foundry-run.XXXXXXXX")
/usr/bin/python3.12 -I -B scripts/enterprise/foundry-services.py --root "$R" build
export PY="$R/roles/frozen/venv/bin/python"
service_phase() { "$PY" -I -B scripts/enterprise/foundry-services.py --root "$R" "$@"; }
service_phase images
service_phase calculator
cat "$R/images.json"
```

`build` makes a dedicated interpreter and a frozen Python manifest. `images` downloads and verifies the three public inputs, extracts exactly one gateway and the approved policy files, builds the two isolated images without build-time networking and checks all three image IDs. The builder uses disposable contexts. `calculator` applies the exact reviewed summary patch, installs an isolated hash-locked environment, asks the MCP server for its actual tool schema, freezes the Python and source manifests and writes `mcp-profile.json`. The selected input is `192.0.2.0/26`. Neither the R04A home nor a separately installed DefenseClaw is consulted.

Run one deployment per fresh `R`. To test a second deployment, stay in the exported source and repeat from `export R=…`. Do not reuse a probe directory. The preparatory steps do not invoke a model.

## Test a deployment

Use the deployment name, including a router deployment's own name, and the bare Azure resource hostname. The guard sends Responses API requests. Do not pass a URL, path, query, API key or model response as either argument. Verify the chosen endpoint and any provider-side costs before proceeding.

Choose **one** secret source.

1. Point `GUARD_FILE` at an existing absolute, service-owned, single-link 0600 regular file containing exactly two unquoted lines, `FOUNDRY_API_KEY` and `DEFENSECLAW_GATEWAY_TOKEN` in `NAME=value` form. The second value must be an independent, randomly generated 43-character base64url capability. Do not point this at your general environment file.
2. For a secret manager that mounts only a raw key, use the following command. The source must be a private file, with at most one final newline. This creates a short-lived two-field file in tmpfs, without another persistent copy of the provider key. Protect swap and host access. Keep this mount available while the member runs.

```bash
export SECRET_DIR=$(mktemp -d /dev/shm/netclaw.XXXXXXXX)
service_phase stage-key --key-file "$MANAGED_KEY_FILE" --secret-dir "$SECRET_DIR"
export GUARD_FILE="$SECRET_DIR/guard.env"
```

Use paths and nonsecret deployment metadata only. Keep shell tracing off. `profile` generates the three model entries from the reviewed template and binds image, guard, policy, profile and tool digests. Provider keys are absent from the runtime JSON and launch arguments. Default per-call output and timeout are 1,024 tokens and 90 seconds. `--output-tokens` accepts 1–4,096 and `--call-seconds` accepts 1–120. `--task-seconds` accepts 1–180 for the single-tool profile. The fixed probe additionally caps its expiry at 170 seconds. The v3 HUD uses a 90-second inference timeout, so keep at least 90 seconds for that workflow. v3 wall time comes from the review and grant.

```bash
service_phase profile --host "$FOUNDRY_HOST" --deployment "$DEPLOYMENT" --guard-env "$GUARD_FILE"
# Billable. At most two model calls plus one native subnet calculation.
service_phase probe --confirm two-model-calls-one-calculator
```

The probe exercises the real OpenClaw container, relay, DefenseClaw, provider fence and isolated calculator. It uses a local executor with a fixed request. It supplies no user grant or signed Border receipt. A pass requires exactly two successful upstream attempts, one verified calculator call and the expected range from 192.0.2.0 through 192.0.2.63. Review `probe-report.json`. The private receipt is under `execution/<operation>/guard/provider-receipt.json`.

**For independent validation**, run once per deployment and label each result as standard or Model Router. Share only that label, the release, the reviewed `probe-report.json` and any redacted refusal code or timing. Withhold hostnames, identities, full logs, credentials, prompts, network outputs, runtime files and raw receipts. A successful standard deployment does not qualify a Model Router. A refusal, timeout, missing receipt or incomplete report is unresolved. Never repeat a spent probe or enrollment. Stop, reconcile the original attempt and budget against the provider and operation ledger, and only then consider a new authorized run.

## Optional IOS XE read

Use a separate fresh `R` after the build and calculator steps, **before** generating its profile. A combined runtime is v3-only, so skip the standalone `probe` in that directory. This path is limited to the reviewed IOS XE plugin and existing fixed show commands. The owner must authorize the endpoint. Use its literal IPv4 address and exact CLI hostname. An inventory alias differing from the prompt can prevent capture. Never guess the hostname, accept a scan as identity proof or include a production write.

The following optional environment uses the three upstream files and package versions from the read-only run. Five dependencies use source distributions. Build in isolation. The reassembled lock was checked with the Linux resolver, separately from live execution with the earlier staged environment.

```bash
D="$R/device-runtime"
uv venv --python /usr/bin/python3.12 "$D"
uv pip install --python "$D/bin/python" --link-mode=copy --require-hashes \
  -r labs/foundry/device-linux-amd64.txt
mkdir -m 700 "$D/upstream"
rev=259920de21f29fee4e7664687e330336ff6b1686
for file in pyats_mcp_server.py pyats_tasks.py pyats_testbed_builder.py; do
  curl -q -fsSL --proto '=https' --proto-redir '=https' \
    "https://raw.githubusercontent.com/automateyournetwork/pyATS_MCP/$rev/$file" \
    -o "$D/upstream/$file"
done
(cd "$D/upstream" && sha256sum -c "$src/labs/foundry/verified-device-source.sha256")
device_tmp=$(mktemp -d /dev/shm/netclaw-device.XXXXXXXX)
"$PY" -I -B labs/foundry/prepare_device.py "$device_tmp/read" --device "$CLI_HOSTNAME" \
  --host "$DEVICE_IPV4" --port 22 --known-hosts "$TRUSTED_ENDPOINT_KEYS" --runtime "$D" \
  < "$MANAGED_DEVICE_JSON"
service_phase profile --host "$FOUNDRY_HOST" --deployment "$DEPLOYMENT" --guard-env "$GUARD_FILE" \
  --device-config "$device_tmp/read/pyats-config.json"
```

Supply a trusted OpenSSH known-hosts file just for the literal IP, or `[IP]:port` for a nonstandard port. Get the keys through an independently trusted channel. The protected device JSON is a private secret-manager file with `username` and `password` strings, for an account with read-only access and the same enable password. The helper opens no network connection. It places the minimal testbed, credential file and host pins in the fresh private directory. Keep them mounted during execution. No existing testbed is imported.

## Start services

Use the exported source and same `R` and `PY` from above. Keep each foreground service in a separate terminal or supervised process with that working directory and the same absolute paths. Keep logs private. Only use a fresh pilot home. Supply an owner-chosen password from a 0600 private file. Keep a working local owner for recovery.

```bash
service_phase border --origin https://localhost:48205 --password-file "$OWNER_PASSWORD_FILE"
service_phase validate border
"$PY" -I -B scripts/enterprise/foundry-services.py --root "$R" run border
```

Wait for the Border listener on loopback 48183 and its operator bridge. In the control shell, enroll once. The Border issues a five-minute one-use token. The launcher retains a durable attempt record, consumes the token through `protected-enroll.py`, removes the transient token file and records the enrolled generation. The reviewed model is advertised for v3 grants only.

```bash
service_phase enroll --runtime "$R/runtime.json"
service_phase validate member
"$PY" -I -B scripts/enterprise/foundry-services.py --root "$R" run member
```

Check for verified hub attestation and the expected enrollment generation. The Border and member each use their own signing identity and state. If the response is lost, preserve both homes and inspect the enrollment attempt. Never remove an attempt marker or reissue a token to get around an uncertain outcome. For the HUD, in a third terminal run the following.

```bash
(cd ui/netclaw-visual && npm ci && npm run build)
"$PY" -I -B scripts/enterprise-setup.py hud-config --home "$R/border" --dist "$src/ui/netclaw-visual/dist"
node ui/netclaw-visual/protected-server.mjs --config "$R/border/netclaw-hud/protected-hud.json"
```

Expose the loopback HUD through a trusted TLS reverse proxy preserving Host and Origin. For a remote pilot, forward workstation loopback 48206 to the host's loopback 48207 using a host-key-verified SSH tunnel. Terminate TLS on workstation loopback 48205 with a localhost certificate you trust, proxy to 48206 and open `https://localhost:48205`. Example for a locally managed Caddy installation and a pre-provisioned certificate, with local file paths substituted below.

```text
https://localhost:48205 {
    bind 127.0.0.1
    tls /private/localhost.crt /private/localhost.key
    reverse_proxy 127.0.0.1:48206
}
```

Keep direct HTTP off public interfaces. Do not disable TLS verification. The high port exception requires literal `localhost`, loopback listeners and no mobile edge. Use an exact HTTPS host without an explicit port for a regular site. Anonymous HUD API requests can intentionally return `404 route_unavailable`. Check the named owner session and installation binding before diagnosing a missing endpoint.

## Grant and verify

1. Sign in as local `owner`. Open **Administration → Single sign-on**. Follow the [Entra wizard](ADMIN-GUIDE.md#guided-microsoft-entra-id-setup-in-the-hud). After enabling routes, rerun `hud-config` and restart only the HUD. Use the exact Web redirect URI shown by the wizard, including port and provider ID. Keep the generated private key on the Border. Upload the public certificate to the app.
2. Assign one test engineer to a security group and app role. Require mapped group admission, map the app role to the reviewed entitlement and keep an unassigned comparison account. Use approved, least-privilege consent. Validate, test, confirm both claims and activate that same revision. The test creates no session.
3. In separate browser profiles, verify actual admission of the engineer and refusal of the unassigned user. The linked local operator should see no analysis grant yet. Identity admission does not confer owner rights.
4. As owner in **Analyses**, choose the named user, enter `foundry/analysis`, select **Read member tools**, review the returned tools and resources and select **Issue grant**. Use a short lifetime, no private memory and no delegation for the first run. Review the applicable ceilings and local cost budget.
5. As engineer choose the grant and model, request one calculation for `192.0.2.0/26`, choose **Prepare review**, check the exact principal, member, model, task, scope and limits, then choose **Run once**. For the optional device path request one `show ip interface brief` and a hypothetical /24 calculation using an observed address. Explicitly label the mask as assumed.
6. Check the signed result, verified evidence, durable acknowledgment and actual tool/model counts. Compare the approval and receipt digests and attempt ID at both services. Preserve the private audit chain and provider receipt. A failed step with unknown effect stays unknown even when the failure receipt is signed. Never resubmit an unconfirmed action.

## Adoption and existing integrations

Start with `python3 scripts/enterprise/enterprise-compat.py preview` against the existing interactive home and review every dependency with its owner. Preserve local/remote MCP endpoints, service credentials, source authorization, per-user records, agent workspaces and discovery provenance separately. A skill pin supplies reviewed instructions only. It grants no tool authority. This pilot qualifies the calculator and the optional IOS XE binding. Keep unsupported agents, tools, custom integrations and their memory or discovery dependencies on their existing path until separately qualified. Do not copy the interactive home, flatten individual memory into shared state, or treat missing coverage as a pass.

Use a separate pilot home. The [adoption ledger](ENTERPRISE-COMPATIBILITY.md) records a decision independently of live access. Preview promotion, attach the actual private evidence and promote only an accepted stage. Higher stages require a signed registry and operator public key. Use the same home, audit database and GAIT history for rollback.

```bash
"$PY" -I -B scripts/enterprise/enterprise-adopt.py preview --home "$R/border" --to 1
"$PY" -I -B scripts/enterprise/enterprise-adopt.py promote --home "$R/border" --to 1 --evidence "$EVIDENCE_FILE"
"$PY" -I -B scripts/enterprise/enterprise-adopt.py status --home "$R/border"
```

## Rollback

1. Revoke the pilot grants and check for unfinished or uncertain work. Retain original outcomes, evidence, signed receipts, audit and GAIT records.
2. Use the wizard's rollback. Verify the provider disappears and a fresh sign-in returns `provider_unavailable`. Explicitly revoke or sign out old sessions. Removing a provider does not by itself end an existing session.
3. If promoted, run `enterprise-adopt.py preview --home "$R/border" --rollback` followed by `enterprise-adopt.py rollback --home "$R/border"` using the same Python and scripts directory. This restores configuration only. Recheck the previous interactive service and users.
4. Stop only the pilot HUD, member, Border, local proxy and tunnel. Revoke pilot-only identity grants, remove disposable directory objects, release tmpfs mounts and remove temporary credential files. Keep original managed secrets and owner services intact. To restore a temporary provider mount at the same path after a restart, run `stage-key` with the existing `--capability-file "$R/member/netclaw-federation/guard-capability"`. Revalidate before starting.
5. Retire the isolated host and cloud resources when finished. Check actual inventory and provider usage. Stop on an unconfirmed effect, changed source pin, incorrect image ID or failed rollback. Preserve the evidence for reconciliation.

## Image and source pins

The qualified build uses immutable Linux amd64 IDs. The builder normalizes timestamps, disables provenance for this local export and loads the exported Docker archives. If a different engine or exporter produces another digest, stop and review the build environment. Never replace a pin with a tag or edit the expected digest just to pass.

| Artifact | SHA-256 |
|---|---|
| OpenClaw 2026.12.16 at `ghcr.io/openclaw/openclaw` | `2a724937cb3e54e6b7e2d29d071e50a8a0fe85ca27d1ccb04d3021cee7d89962` |
| `python:3.12-slim-bookworm` base | `632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2` |
| Relay | `aef361705afca19f9ec4626204db22138dc3c01c4bc6d2e23a6d769596da9f1b` |
| Guard | `283361e91cbc54f3ef87937eba8064b95f7590750d1b4138d6925489a306e119` |
| [DefenseClaw Linux archive](https://github.com/cisco-ai-defense/defenseclaw/releases/download/1.0.4/defenseclaw-1.0.4-linux-amd64.tar.gz) | `e303e1b1f1fa926fd905bff6414b46e47e0d8433fca2365603c3607cc1eab0b3` |
| Extracted `defenseclaw-gateway` | `52e4b659963bb7dfe7b7aef66ef1b31f9f4258d9983b8ebc0a60f58c597b4ef7` |
| [DefenseClaw 1.0.4 wheel](https://github.com/cisco-ai-defense/defenseclaw/releases/download/1.0.4/defenseclaw-1.0.4-py3-none-any.whl) | `afe978ced14375f52e88453eef43ec94b92a0400d4148ac622b1ff55c02c3fbb` |
| Manifest for all 59 approved policies | `855b71de25f66ef072f6a3ac7b61b176c765b1327e17098520ede4741573e8fb` |
| [Guard template](../labs/foundry/guard-template.yaml) | `ec491e2b45413a7d1d3c808aafad43976af41b02a441c8e1099b801d7a7dd6ab` |
| [Calculator upstream](https://github.com/automateyournetwork/GeminiCLI_SubnetCalculator_Extension/blob/5178da6f83ebd894fa7331a62e1087ec9550751b/servers/subnetcalculator_mcp.py) | `bfb8bb548aa7096c0b2324a3798c581ce917a26388aa6193ae66eb0708e7dd45` |
| Patched calculator | `582f3203269612fcf949c5875e41ac557bb096d6476c846e1ac921ba559a6364` |

The [builder](../scripts/lib/foundry_build.py) checks each file before using it. Policy paths are relative to `defenseclaw/_data/` inside the wheel. The manifest contains path and SHA-256 pairs in sorted path order using compact JSON with sorted keys. The upstream software remains subject to its own licensing. No gateway binary, policy archive, generated environment, private manifest or image is distributed here.

[Qualification evidence and limitations](../specs/281-foundry-protected-services/verification.md)
