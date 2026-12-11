# Cluster E — labs, scripts, installer config, captures, .specify, testbed, comfyui skill

Scope: `labs/**`, `scripts/**` (except `peering-setup.sh`, `patch-claw-certs.sh`, `lib/install-steps.sh`,
`genie-worlds/package*.json`), `config/installer-*.json`, `config/mcp-env-defaults.json`, `captures/**`, `.specify/**`,
`testbed/**`, `installer/native-comms/hermes/homeassistant/**`, `workspace/skills/comfyui-topology-viz/**`.

This ledger was written by the replacement cluster-E agent. The first cluster-E agent stopped without a ledger. Its
partial edits were reviewed line by line. They were kept where correct, F-044 was reworked, and the missing tests and items
were added.

Regression tests: `tests/unit/test_211_labs_scripts_hardening.py` (42 tests) and the F-070 assertion in
`extensions/netclaw-vscode/test/claw-hud-launch.test.mjs`. Before/after proof is in `evidence/E-before-after.txt`. Five of
the tests were run against `git show HEAD:` copies of the files: all five fail on HEAD and pass on the working tree.

| ID | Sev (report) | State | Change | Test / evidence |
|----|--------------|-------|--------|-----------------|
| F-007 | High | FIXED | `labs/ha/r09a_node_run.py` `run_ctl_script()`: CTL/run-script runs only when the process was **started** with `NETCLAW_R09A_LAB_RUN_SCRIPT=1` (set only by `scripts/ha-r09a-node-recreate.sh`); otherwise, or for a symlink/non-regular file, it is deleted unread and logged as refused | `test_f007_*` (3) |
| F-009 | High | FIXED | `ha-r09-vm-bootstrap.sh`: pinned uv 0.13.13 tarball + SHA-256 (matches GitHub release asset digest) instead of `curl \| sh`; `ha-r09a-vm-bootstrap.sh`: Docker from signed apt repo with fingerprint-pinned key (no get.docker.com), OpenShell v0.1.7 .deb + SHA-256 (same value as `labs/cloud/aws/spec199/bootstrap.sh`), no mutable `main` installer, no latest fallback | `test_f009_*` |
| F-014 | Medium | FIXED | `labs/ha/r09_member.py:289` `secrets.token_hex(16)` (128-bit suffix) | `test_f014_*`; tests/n2n/test_ha_r09_member.py pass |
| F-017 | Medium | ACCEPTED | — (shared quota is the design: one host-wide egress ceiling) | see block |
| F-018 | Medium | FALSE-POSITIVE | — | see block |
| F-023 | Medium | FIXED | gen-root/node code passed as `sys.argv` in `ha-r09-deploy-gen.sh`, `ha-r09-deploy-workspace.sh`, `ha-r10-deploy-gen.sh`; same pattern fixed in `ha-r10-members.sh`, `scan-all-mcps.sh`, `install.sh` (`import $module`) | `test_f023_*` (repo-wide scan + live quoted path) |
| F-026 | Medium | FIXED | `federated_generation.py`: `_decode_peer_png()` caps base64 length (32 MiB decoded) **before** decoding, strict base64, PNG signature+IHDR required; non-object tool results rejected; nothing is written on refusal | `test_f026_*` (8); existing routing tests pass |
| F-031 | Medium | FIXED | FRR image has no password; `start.sh` sets it from `NETOPS_PASSWORD` (≥12 chars) at run time and refuses to start without one; README generates a per-run password; integration-lab.sh reads it from env | `test_f031_*` |
| F-033 | Medium | FIXED | `config/installer-runtime.json` `openclaw@2026.7.1-2` (the qualified release, = `OPENCLAW_VERSION` in R09A bootstrap, docs/CONVERGENCE-LINUX.md, spec171 Dockerfile); `netclaw-secure-start.sh` sandbox Dockerfile pinned too. `--allow-scripts=openclaw` kept (see block) | `test_f033_*`; setup-installer suite |
| F-034 | Medium | FIXED | `config/installer-access.json` variants `@drawio/mcp@1.13.1`, `@mjpitz/mcp-rfc@0.2504.4` (= the pins in `install-steps.sh:872`); `component-launch.py` maps a skill's bare `npx -y @drawio/mcp` onto the pinned launch; a floating `@latest` is not recognised | `test_f034_*` |
| F-035 | Medium | FIXED | `labs/cloud/gcp/r06/package_source.py` `verify_subnet_patch()`: packaging fails unless the patched file's own digest equals the qualified post-patch SHA-256 (which equals the patcher's AFTER pin) | `test_f035_*`; cloud-r06 suite |
| F-044 | Low | FIXED | `labs/cloud/gcp/r05/main.tf`: relative 48h window (`timeadd(window_started_at,"48h")` and `timeadd(timestamp(),"48h")`), like R03/R04/R06; the literal 2026-12-01 is removed. The previous agent's new required `retained_until` variable was reverted. REVIEW.md updated | `test_f044_*` |
| F-049 | Low | FIXED | `config/mcp-env-defaults.json` nso-mcp `NSO_SCHEME=https`, `NSO_PORT=443` (were http/8080); `scripts/lib/mcp_environment.py` keeps the old `${NSO_SCHEME:-http}`/`${NSO_PORT:-8080}` forms migratable; `.env.example` defaults block updated | `test_f049_*`; test_mcp_env_defaults.py pass |
| F-050 | Low | FALSE-POSITIVE | — (TLS-ALPN-01 cannot work: 443 is firewalled to the operator /32) | see block |
| F-055 | Low | FIXED | `scripts/build-catalog.mjs`: temp file (`wx`, fsync) + `renameSync` | `test_f055_*`; live run in scratch copy (no temp left) |
| F-056 | Low | FIXED | `scripts/add-skill-licenses.py` `write_atomic()` (sibling temp, fsync, mode kept, `os.replace`) | `test_f056_*` |
| F-057 | Low | FIXED | `--license` must be an SPDX id/expression; name/description emitted as YAML-safe scalars (JSON-quoted) | `test_f057_*` (6) |
| F-058 | Low | FIXED | `decode_ncfed.py` `safe()` escapes non-printables in peer `src`/method before printing | `test_f058_f079_*` (fails on HEAD) |
| F-059 | Low | FIXED | `create-new-feature.sh` fallback (no jq, no `json_escape`) now escapes `\` and `"` and strips control chars | `test_f059_*` (fails on HEAD with JSONDecodeError) |
| F-062 | Low | ACCEPTED | — | see block |
| F-068 | Low | FIXED | `auto-commit.sh` refuses (exit 1, nothing staged) when untracked/modified paths look like secrets (`.env*` except `.env.example`, keys/certs stores, `id_*`, `credentials*`, `*secret*`, tfvars/tfstate) | `test_f068_*` (fails on HEAD: it committed `.env`) |
| F-070 | Low | FIXED | `scripts/hud-launch.mjs` managed mode records only explicit process values in `services/hud.json`; the owned child (`start`) re-reads the selected home's `.env` itself | `claw-hud-launch.test.mjs` asserts the sentinel is absent (needs Node 24.19+, not run locally — see notes) |
| F-071 | Low | FIXED | `comfyui_client._server_env()` allowlist: `COMFYUI_*`, OS/locale basics, CA bundle, proxy vars | `test_f071_*` (sentinel secrets not inherited) |
| F-072 | Low | FIXED | `srl-lab.clab.yml` comment: public-image default, disposable loopback lab only, never reuse | `test_f072_f080_*` |
| F-077 | Low | FIXED | `labs/ha/qualify.py` `require()` replaces every bare `assert` | `test_f077_*` runs under `python -O` (fails on HEAD) |
| F-078 | Low | FIXED | the quorum-loss row records `quorum_verified` (true only for an `HAError`); `complete.json` gains `quorum_loss_verified`. A transport drop still proves that no callback ran, but it is no longer counted as quorum evidence | `test_f078_*` |
| F-079 | Low (Info) | FIXED | `decode_ncfed.py` `isinstance(m, dict)` guard; non-object frames print as `non-object JSON <type>` | `test_f058_f079_*` (fails on HEAD with AttributeError) |
| F-080 | Low | FIXED | `testbed/testbed.yaml` credentials → `%ENV{NETCLAW_USERNAME/PASSWORD/ENABLE_PASSWORD}` (names used by dynamic testbeds); public DevNet sandbox uses `StrictHostKeyChecking=accept-new` with a persistent known_hosts. The disposable 192.168.2.x CML nodes keep an ephemeral known_hosts, with a comment saying why | `test_f072_f080_*` |
| F-081 | Info | ALREADY-FIXED | — (the NetClaw setup path requires an explicit HTTPS HASS_URL) | see block |
| C#21 | — | ALREADY-FIXED | — (`scripts/write-env.py` rejects CR/LF/NUL and systemd-quotes) | `test_c21_*` (4) |
| C#23 | — | FALSE-POSITIVE | — | see block |
| C#24 | — | FIXED | same change as F-058/F-079 (peer JSON → terminal) | `test_f058_f079_*` |
| C#28 | — | FIXED | `labs/ollama/qualify.py` `owned_subnet()`: 12 digest bits → 4096 /28 buckets inside 198.19.0.0/16 (was 8 bits/256) | `test_c28_*` |

## Evidence blocks

**F-007**. The report says the node runner runs arbitrary bash from `CTL/run-script`. At HEAD, `labs/ha/r09a_node_run.py:206-215`
ran any file found there. Decision: fix, gated by a start-time flag. A file written into CTL cannot change the process
environment, so a planted script never runs unless the lab launcher started the runner with the flag. Only
`scripts/ha-r09a-node-recreate.sh` sets `NETCLAW_R09A_LAB_RUN_SCRIPT=1`, which keeps the documented R09A lab workflow
(RESUME.md guard_up via the hook). `r10_node_run.py` never had the hook (asserted). Symlinks and non-regular files are always
refused. Proof: the three `test_f007_*` tests run the real function against a temp CTL dir.

**F-009**. The report says root bootstrap runs `curl | sh` with no verification. HEAD `ha-r09-vm-bootstrap.sh:19` piped the
astral installer into `sh`. `ha-r09a-vm-bootstrap.sh:59-82` ran get.docker.com and OpenShell `main/install.sh`, with a
"latest" fallback. Fix: every artifact is pinned and verified before it runs. The uv hash
`f5721ccf…37a9` was checked against GitHub's release-asset digest for `uv-x86_64-unknown-linux-gnu.tar.gz`
(api.github.com, 2026-12-10). The OpenShell .deb hash is the one already qualified in spec199. Docker now comes from the
signed apt repo, and the key is checked against Docker's published fingerprint `9DC8…CD88`. No cloud run was performed, so
these bootstrap scripts were not executed end to end. Owner: re-qualify on the next R09/R09A VM.

**F-014**. The 3-byte suffix is now 16 bytes. Member IDs are a prefix plus the suffix, and nothing parses the suffix length
(n2n `test_ha_r09_member.py` passes).

**F-017**. The report says one quota covers host OUTPUT and Docker FORWARD. That is true at HEAD
(`labs/cloud/gcp/r04/host_guard.py:107-120`), and it is the stated design: the code comment says "A shared named quota
counts host OUTPUT and Docker FORWARD", and `tests/test_r04_cloud_host.py:34` asserts it. The quota is a one-use, host-wide
egress ceiling that bounds cost and exfiltration for a ≤48h lab window. If a container exhausts it, all egress drops, which
fails closed: nothing leaks and the run stops. Splitting the quota would raise the total budget, which defeats its purpose.
The report also says R06 uses per-UID quotas. It does not: `r06/host_guard.py:109-121` also uses one shared quota.
Decision: ACCEPTED (lab-only, fail-closed, intentional).

**F-018**. The report says the VMs request the `cloud-platform` scope. GCP's recommended model is the `cloud-platform`
scope plus a dedicated, minimally privileged service account. The scope only caps what the SA's IAM roles allow, and
Secret Manager has no narrower OAuth scope. HEAD: every R03–R06 SA is created without project roles. Its only binding is
`roles/secretmanager.secretAccessor` on its own secret (`r03/main.tf:54-57`, `r04/main.tf:51-55`; R05's REVIEW.md says
"service account without project IAM/scopes"). A metadata token therefore grants access to one secret, not project-wide
access. Decision: FALSE-POSITIVE.

**F-023**. `"$G"` was pasted inside `python3.10 -c "...open('$G/...')"`. The fix passes it as argv. A repo-wide scan
(`test_f023_scripts_never_paste_paths_into_python_source`) found the same pattern in `ha-r10-members.sh`, `scan-all-mcps.sh`
(both already changed by the first agent; kept) and `scripts/install.sh:546` (`import $module`, fixed). The live test runs
the real `node_json` shell function with a gen-root named `gen'root;touch PWNED;'`. On HEAD it is a Python SyntaxError
(`evidence/E-before-after.txt`); now it returns the value and nothing executes.

**F-026**. HEAD `federated_generation.py:245-276` called `b64decode(...)` on the peer string and wrote the bytes as .png. The
first agent's edit was complete; I reviewed and kept it. The length is checked before any decode, `b64decode(validate=True)`
is used, the PNG signature and IHDR are required, and refusal raises `GenerationFailure` without writing. `_invoke_tool`
rejects non-object results. Design note: an invalid peer image now raises `GenerationFailure` (fail-closed) rather than
falling back, and the existing routing tests (`test_federated_generation_routing.py`, mocked writer) still pass.

**F-031**. `echo 'netops:netops123' | chpasswd` was baked into the image. Fix: the password is set at run time and is
required. The README, `tests/multivendor/integration-lab.sh` and the image no longer contain `netops123`.

**F-033**. `openclaw@latest` was the legacy package. It is now pinned to the qualified `2026.7.1-2`. `--allow-scripts=openclaw`
is kept: it already limits install scripts to the openclaw package itself, and OpenClaw's own postinstall is part of the
qualified install. With an exact pin, the only script that can run is the one from the qualified release. The README's
`npm install -g openclaw@latest` lines (README.md:313, 2933) are outside this cluster. Doc follow-up for the coordinator:
change both to `openclaw@2026.7.1-2`.

**F-034**. The variants are pinned to the exact versions `install-steps.sh` already installs. `component-launch.py` was
changed by the first agent so that skills which still name the bare package resolve to the pinned argv. That keeps the
launch working without editing skills. The change is justified and was kept, and it is now covered by a test.

**F-035**. The first agent's edit was kept. The constant `582f3203…6364` is the AFTER digest pinned inside
`scripts/apply-subnet-summary.py` (asserted by the test). Packaging now checks the actual file bytes independently, not
only the patcher's own report.

**F-044**. The first agent had replaced the literal date with a new **required** variable `retained_until` (≤30 days). That
would have broken every existing tfvars and still left a manually set ceiling. It was reverted. R05 now uses the same
relative 48h window as R03/R04/R06 (the report's suggested fix). Terraform is not installed here, so `terraform validate`
was not run. The syntax mirrors `r04/main.tf:216-220` exactly.

**F-049**. The report says the nso-mcp default is `NSO_SCHEME=http`, which sends credentials in plaintext. HEAD
`config/mcp-env-defaults.json:168-169` had http/8080, while `.env.example:105-107` and `setup.sh:531-532` already default to
https/443. The defaults are now https/443. Compatibility: an old `${NSO_SCHEME:-http}` registration still migrates (the
same pattern spec 209 used for `ITSM_LAB_MODE`). An explicit `NSO_SCHEME=http` in the operator's env is still honoured, so
a plaintext lab NSO must set it explicitly. A registration that materialized the old managed default is re-rendered with
https on upgrade. Release-note item: "NSO now defaults to HTTPS/443; set NSO_SCHEME=http and NSO_PORT=8080 for a plaintext
lab NSO."

**F-050**. `disable_tlsalpn_challenge` (`r06/render_host.py:198`). In `r06/main.tf:102-112`, 443 ingress is
`source_ranges = [var.local_public_cidr]` (the operator only), while 80 is open to the world for ACME (`main.tf:114-125`).
Let's Encrypt validators cannot reach 443, so TLS-ALPN-01 would always fail and only consume failed-validation budget.
Disabling it is correct. Decision: FALSE-POSITIVE (and certificates outlive the ≤48h window).

**F-055/F-056/F-057**. The first agent's edits were reviewed and kept: atomic writes, SPDX validation, and YAML-safe
scalars. A live run of `build-catalog.mjs` in a scratch copy wrote via rename and left no temp file. Note: `build-catalog.mjs
--check` currently reports drift in the real tree because cluster B changed `workspace/skills/rag/SKILL.md`. The coordinator
should regenerate the catalog at integration.

**F-058/F-079/C#24**. On HEAD, a peer frame with ESC/OSC bytes in `method` reached the terminal raw, and a `[1,2]` frame
crashed the summary loop (AttributeError, see evidence). Both are fixed. C#24 gives no file. The only in-scope place
where peer JSON is interpolated into output is this decoder, so C#24 is recorded here. A possible other location is the
`scripts/peering-setup.sh status` printf of peer/RIB fields (lines 84-95), which belongs to cluster A. It is noted for the
coordinator and was not changed.

**F-059**. On the fallback layout (git-common.sh only, no jq), `GIT_BRANCH_NAME='feat"x\y'` produced invalid JSON on HEAD
(JSONDecodeError in evidence). It now round-trips exactly.

**F-062**. `Storage=volatile` in R03/R04/R06. Decision: ACCEPTED. These are ≤48h disposable VMs whose boot disks are
deleted at retirement, so persistent journald would not outlive the run either. Volatile storage is deliberate, to avoid
persisting runtime output on disk. Deploy and retirement evidence is exported privately by the lab drivers, and GCP Cloud
Audit Logs record the API-side actions. Shipping logs to Cloud Logging would need a logging agent plus a new IAM role on
every SA, which widens F-018's minimal-SA posture. That is not a cheap lab fix, so it is left for a production deployment
profile.

**F-068**. All `auto_commit` keys are `false` in this repo's `.specify/extensions/git/git-config.yml`, so the hook is not
reachable here today. The hardening is cheap, so it was done. On HEAD with auto-commit enabled, an untracked `.env` was
committed (evidence). Now the hook refuses and stages nothing.

**F-070**. The first agent's edit was reviewed. The ownership record keeps keys that came from the launching process. Keys
that came only from the selected home's `.env` are dropped. The owned child is `hud-launch.mjs start --home <home>`, which
re-parses that `.env` (`hud-launch.mjs:74-76`), so the HUD still gets its keys at launch. The extension test needs Node
24.19+ (`supportsHudNode`); only Node 25.3 is installed here, so it was not run locally. It runs in hud-ci.

**F-071**. The allowlist replaces `dict(os.environ)`. Residual: the vendored comfyui-mcp build is not in this checkout (it is
fetched at install), so its env reads were not enumerated. All of its own configuration is `COMFYUI_*`, which passes
through.

**F-077/F-078**. See the table. F-078 changes only the evidence fields. The safety assertion (no callback) still fails the
run.

**F-080**. Testbed credentials were literal `C1sco12345`. HEAD `testbed/testbed.yaml:6,8`. Fixed as described. Operators
using this testbed must export `NETCLAW_USERNAME/NETCLAW_PASSWORD/NETCLAW_ENABLE_PASSWORD` (already documented in
docs/DYNAMIC-TESTBEDS.md:46-47).

**F-081**. The `http://homeassistant.local:8123` default is in the **vendored, hash-pinned upstream** plugin
(`homeassistant/source.json` pins `plugin.yaml` sha256 `7a3655ac…`). Editing it would break source verification. The
NetClaw setup path never relies on that default. `scripts/lib/setup_comms_hermes.py:79` requires `HASS_URL` ("Home
Assistant HTTPS URL", required), and `_url(..., allow_local=True)` (`:107-117`, `:226`) accepts `https`, or `http` only for a
loopback IP. `config/components/comms.json:5125-5130` labels it HTTPS. Decision: ALREADY-FIXED at the NetClaw boundary.

**C#21**. The report says `--domain`/`--dns-provider` are written unvalidated into a systemd EnvironmentFile. HEAD
`patch-claw-certs.sh:110-115` (cluster A file) writes via `scripts/write-env.py --systemd`. That code rejects CR/LF/NUL
(`write-env.py:63-64`), validates the key name, and double-quotes and escapes the value (`systemd_quote`, `:54-57`). systemd
does not expand `$` in EnvironmentFile. Proof: `test_c21_*` tries newline/CR/NUL injection (file unchanged, exit 1) and a
quote/`$(id)` value (stored literally). Decision: ALREADY-FIXED.

**C#23**. No file was recorded. The only "profile output" in scope is `scripts/protected-mcp-profile.py --output`. It is an
operator-run CLI with no remote caller. It calls `private_directory(output.parent)`, refuses an existing path or symlink
(`:24`, `:34`), and writes 0600. An operator choosing their own output path is not a containment boundary. Decision:
FALSE-POSITIVE.

**C#28**. `labs/ollama/qualify.py:214` used `hexdigest()[:2]`, which gives 256 possible /28s. A collision makes Docker refuse
the overlapping pool, which is a reliability failure, not a security one. The range now has 4096 buckets and stays inside
198.19.0.0/16, clear of the 198.18.0.0/15 sandbox pools used elsewhere. Note: 198.19.0.0/16 is inside 198.18.0.0/15. The
existing lab used 198.19.x.0/28, and that is unchanged.

## Notes for the coordinator

- Files changed by this cluster (including the first agent's edits that were kept): `labs/ha/{r09a_node_run,r09_member,qualify}.py`,
  `labs/ollama/qualify.py`, `labs/cloud/gcp/r05/{main.tf,REVIEW.md}`, `labs/cloud/gcp/r06/package_source.py`,
  `labs/multivendor-r1/{frr-ssh/Dockerfile,frr-ssh/start.sh,README.md,srl-lab.clab.yml}`,
  `scripts/{ha-r09-vm-bootstrap,ha-r09a-vm-bootstrap,ha-r09-deploy-gen,ha-r09-deploy-workspace,ha-r09a-node-recreate,ha-r10-deploy-gen,ha-r10-members,scan-all-mcps,install,netclaw-secure-start}.sh`,
  `scripts/{component-launch,add-skill-licenses}.py`, `scripts/{build-catalog,hud-launch}.mjs`, `scripts/lib/mcp_environment.py`,
  `config/{installer-access,installer-runtime,mcp-env-defaults}.json`, `.env.example` (NSO defaults comment only),
  `captures/analysis-20260714/decode_ncfed.py`, `.specify/extensions/git/scripts/bash/{create-new-feature,auto-commit}.sh`,
  `testbed/testbed.yaml`, `workspace/skills/comfyui-topology-viz/{comfyui_client,federated_generation}.py`,
  `tests/multivendor/integration-lab.sh`, new `tests/unit/test_211_labs_scripts_hardening.py`.
- `docs/reference/interfaces.json` / `CLI-REFERENCE.md` hash many changed scripts (for example `frr-ssh/start.sh`).
  Regenerate them with `scripts/build-hud-reference.py` at integration. `config/components/catalog.json` drift comes from
  cluster B's rag SKILL.md.
- README.md:313 and :2933 still say `npm install -g openclaw@latest` (doc only, not in scope).

## F-009 requalification on real Linux (owner decision 2026-12-10)

Run on local OrbStack amd64 machines matching the real VM images: Debian 12 (R09, `debian-12` family) and Ubuntu
24.04.5 (R09A, `ubuntu-2404-lts-amd64`). No cloud resources. Stubs were limited to Rosetta gaps (chrony seccomp,
Landlock syscall), a local operator user, and the cloud-only etcd/metadata inputs.

- **Positive.** R09 ran end to end (exit 0), uv checksum passed, `uv 0.13.13`. R09A: Docker key fingerprint
  passed, Docker 29.10.1 from `download.docker.com`; OpenShell `.deb` checksum passed, `openshell 0.1.7`, gateway
  Connected; defenseclaw, openclaw, metadata and check stages exit 0. No `curl | sh` remains outside comments.
- **Negative.** A tampered or one-byte-corrupted uv tarball, a tampered or corrupted OpenShell `.deb`, a wrong
  Docker key, the genuine key with a second key appended, and a garbage key file each abort with exit 1 before
  anything is installed.
- **Two real bugs found and fixed.**
  1. Root's `tar -x` kept archive ownership, so `/opt/nc182/uv/uv` and the Node tree were owned by UIDs 1001/1000,
     which on GCE are the first login users; they could have replaced binaries root runs. `--no-same-owner` on all
     three extractions; re-run shows root-only ownership.
  2. The Docker key check compared only the first fingerprint, so an appended attacker key passed and apt would
     trust both. It now requires exactly one primary key, the pinned one.
- **Residuals (supply-chain hygiene, outside F-009's claim):** Node `latest-v24.x` verified against the same
  site's SHASUMS; R09 `uv pip install` ranges without hashes; the etcd image pulled by tag; DefenseClaw checked
  against the same release's checksums. Recorded as follow-ups.

Evidence: `../evidence/E-F009-requalification.txt`.
