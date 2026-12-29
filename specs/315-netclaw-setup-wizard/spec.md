# Feature Specification: One `netclaw setup` wizard, usable from OpenClaw

**Feature Branch**: `315-netclaw-setup-wizard`
**Created**: 2026-12-27
**Status**: Draft
**Input**: User description: "Go through all of the code and scripts under the scripts folder and see if we can consolidate those into a single setup wizard that can be used with openclaw." After a review of `scripts/` the owner approved steps 1–4 of the proposal: (1) one `netclaw setup` command over the existing Claw Plan engine, (2) integration enable/diagnose steps inside the plan, (3) `netclaw setup add` for later changes, (4) opt-in setup tools and the install skill for OpenClaw agents. The owner then added: "what about setups on a mac where openclaw was installed already via a download of the app? We need to account for this as well."

## Background

`scripts/` holds 243 files and 9 folders. Only two groups are setup: the 10 entry points and 44 per-integration enable/admin scripts. The rest are engine internals (41), migrations (11), CI and maintainer checks (38), cloud and lab campaign scripts (62) and runtime launchers (37). Those groups are out of scope.

Today a person can install NetClaw three ways:

1. The bash menu: `scripts/install.sh`, then `openclaw onboard --install-daemon`, then `scripts/setup.sh` (credential prompts). This is what README.md documents and it installs into the runtime's default home (`~/.openclaw`).
2. The Claw Plan engine: `scripts/setup-engine.py` with `scripts/lib/setup_*.py`. It plans, reviews, installs and verifies OpenClaw and Hermes claws into new, empty homes, and it configures OpenClaw without the interactive onboard (`scripts/lib/setup_harness.py:233`). It is reachable from the VS Code extension or through `install.sh --emit-plan` / `--plan`, which `install.sh --help` does not list.
3. Separate paths for enterprise setup (`setup.sh --enterprise`) and CatClaw (`scripts/catclaw-install.sh`).

About 15 integrations install their binaries but end with "run `scripts/<x>-enable.sh` later" (`scripts/lib/install-steps.sh` lines 2413, 2462, 2479, 2780, 2819, 2946, 2964, 2981, 2998, 3026, 3041, 3438, 3613, 3771, 3870). The install skill `installer/assistant-skills/netclaw-install/SKILL.md` uses setup tools that only the VS Code extension provides, so an OpenClaw agent cannot use it.

### Observed state of a Mac with the OpenClaw app (this host, 2026-12-27)

- `/Applications/OpenClaw.app`, bundle `ai.openclaw.mac`, version 2026.12.21.
- The app owns `~/.openclaw` (config with `.bak`, `.bak.1` and `.last-good` copies, a config-journal key, control sockets, a bundled runtime under `runtime/current`).
- The app's CLI is `~/.openclaw/bin/openclaw`, a wrapper that runs the app's bundled Bun runtime. It is **not on PATH**.
- Node 24.24.0 and Python 3.13 are installed by Homebrew in `/opt/homebrew/bin`, which is not on the PATH of a non-login shell. `/usr/bin/python3` is the stock macOS 3.9.6, below the engine's Python 3.10 minimum.
- Gateway: profile `default`, loopback port 18789, no `ai.openclaw.*` LaunchAgent plist. The app runs the gateway itself (`launchctl` shows only `application.ai.openclaw.mac`).
- NetClaw qualifies `openclaw@2026.7.1-2` on Node 24.16+ (`config/installer-runtime.json`). The app ships a newer, unqualified version.

Hazards in the current scripts on such a Mac:

- `install.sh` checks only `command -v openclaw`, so it sees no OpenClaw and npm-installs the pinned CLI. It then runs `openclaw onboard --install-daemon` against `~/.openclaw`, the app's home (`scripts/lib/install-steps.sh:304,378`). This rewrites the app's configuration and service with an older CLI.
- The terminal plan builder gives the first claw gateway port 18789 (`scripts/lib/setup_cli.py:135`). The engine's port check only probes whether a port is bound right now (`scripts/lib/setup_observation.py:142`). While the app's gateway is stopped, the check passes and the two gateways collide when the app starts again.

## Clarifications

### Session 2026-12-27

- Q: How should spec 315 treat existing installs that `install.sh` made in `~/.openclaw`? → A: The new wizard manages only installations it created. Existing installs keep `install.sh` and `setup.sh` for now. Adopting them is a follow-up spec.
- Q: What should `./scripts/install.sh` (no arguments) and `./scripts/setup.sh` do once `netclaw setup` exists? → A: On a host with no existing install, start `netclaw setup`. With an existing install, run the old menu with a notice. Scripted flags (`--profile`, `--components`, `--add`, `--all`) keep their current behavior.
- Q: Which OpenClaw agents get the setup tools and the install skill? → A: Any OpenClaw the user chooses, by opting in from the checkout (for example `netclaw setup assistant --openclaw`). An existing plain OpenClaw can then help install NetClaw.
- Q: What about a Mac where OpenClaw was installed by downloading the app? → A: It must be accounted for (owner request). The decisions this spec makes are recorded under User Story 2 and FR-020 to FR-028.
- Q: Which OpenClaw runs a NetClaw claw on a Mac with the app? → A: The pinned OpenClaw only (FR-025). Running a claw on the app's bundled, unqualified CLI is a possible later opt-in, not part of this spec.

### Planning corrections 2026-12-27

- The first draft said this Mac has no Node. It has Node 24.24.0 in `/opt/homebrew/bin`, outside the non-login PATH, and `/usr/bin/python3` is 3.9.6. US2 scenario 4 and FR-026 now cover interpreters found off PATH and the Python minimum.
- The tool inventory (research.md R5) found more host-dependent integrations than the first draft listed. FR-015 now names them, and FR-015a covers tools that support only OpenClaw.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Install NetClaw with one command (Priority: P1)

A network engineer on a clean macOS or WSL2 Ubuntu host runs `netclaw setup` from the checkout. The wizard observes the host and source and asks the questions in the existing order: harness, provider and model, channels, Focused or Risk, components and skills, settings, inventory, posture and retention. It saves a plan with no secret values, explains every effect, and asks for review at the terminal. After approval it asks for secrets with hidden input, installs, verifies tiers 1–3 and prints the redacted report. The engineer never runs `install.sh`, `openclaw onboard` or `setup.sh`.

**Why this priority**: This is the consolidation itself. Everything else builds on it.

**Independent Test**: On a disposable host with no NetClaw and no OpenClaw, run `netclaw setup`, choose a Focused OpenClaw claw with pyATS and NetBox, approve, and confirm the run ends `verified` with a working gateway. No other NetClaw script is invoked by hand.

**Acceptance Scenarios**:

1. **Given** a clean host, **When** the user runs `netclaw setup` and approves the review, **Then** the claw is installed in a new, empty home and tiers 1–3 pass.
2. **Given** a saved draft, **When** the user runs `netclaw setup` again with that draft, **Then** the wizard offers to continue editing, validate, explain or apply it. Saving a draft authorizes nothing.
3. **Given** a run that was interrupted, **When** the user runs `netclaw setup resume`, **Then** the engine resumes at its last safe checkpoint. An effect with an unknown outcome stays unknown until observed and is never replayed.
4. **Given** the user declines the review, **When** the wizard exits, **Then** nothing on the host has changed except the saved draft.
5. **Given** a clean host, **When** the user runs `./scripts/install.sh` with no arguments, **Then** it starts `netclaw setup`.

---

### User Story 2 - Install NetClaw on a Mac that already has the OpenClaw app (Priority: P1)

A Mac user already runs OpenClaw from the downloaded app. They run `netclaw setup`. The wizard detects the app, says what it found (app version, its home, whether its gateway is local or remote, its port) and states that NetClaw will be a separate installation next to it. NetClaw gets its own home, its own pinned OpenClaw CLI, its own OpenClaw profile and LaunchAgent label, and ports that never collide with the app's, whether or not the app's gateway is running. The app keeps working exactly as before.

**Why this priority**: The owner's Mac is in this state, and the current scripts can overwrite the app's configuration (see Background).

**Independent Test**: On a Mac with the app installed and set up, record hashes of the app-owned files, the app's LaunchAgent state and its gateway port. Run `netclaw setup` for a Focused claw and approve it. Afterwards the recorded state is unchanged, the app's gateway still starts on its port, and the NetClaw gateway runs on a different port under a different label.

**Acceptance Scenarios**:

1. **Given** the OpenClaw app is installed, **When** the wizard starts, **Then** it reports the app as an existing OpenClaw installation that it will not change, even though `openclaw` is not on PATH.
2. **Given** the app's gateway is configured for port 18789 but stopped, **When** the wizard proposes ports, **Then** it does not propose 18789 or any other port the app's configuration reserves.
3. **Given** the user chooses `~/.openclaw` (or any path inside the app's home) as the NetClaw home, **When** the plan is validated, **Then** validation fails with a reason that names the app.
4. **Given** Node or Python 3.10+ is missing, outside the supported range, or installed only outside the current PATH, **When** host observation runs, **Then** the wizard reports each prerequisite with the supported range and any absolute path where it found a candidate. The app's bundled runtime does not count as Node, and `/usr/bin/python3` 3.9 does not count as Python.
5. **Given** the app is installed, **When** the user runs `./scripts/install.sh` (menu or scripted flags) for the default OpenClaw home, **Then** the installer refuses to npm-install a CLI into, or onboard over, the app's home. It explains how to install alongside with `netclaw setup` instead.
6. **Given** a completed NetClaw install next to the app, **When** the app updates itself, **Then** the NetClaw claw keeps its own pinned CLI and keeps working.
7. **Given** a NetClaw run is cleaned up, **When** cleanup finishes, **Then** only artifacts that run created are removed. Nothing owned by the app is touched.

---

### User Story 3 - Integrations finish inside the wizard (Priority: P2)

When the user selects an integration such as Check Point, Cisco IQ, Proxmox or Elastic Agent Builder, the wizard asks for its settings with the other settings and enters its secrets at review time. After the binaries are installed, it runs the integration's own enable step and then its diagnose step during verification. The report states for each integration whether it is configured, needs configuration, or failed. Nothing tells the user to run a script later.

**Why this priority**: Without it, a "complete" install still leaves about 15 integrations half-configured.

**Independent Test**: Plan a claw with two in-scope integrations, one with valid test credentials and one deliberately left for later. Apply. The first reports configured with a diagnose result; the second reports `configuration_required` with the exact `netclaw setup add` command to finish it.

**Acceptance Scenarios**:

1. **Given** an in-scope integration is selected with its required settings, **When** the run applies, **Then** its enable step runs once with secrets passed through standard input and never as command-line arguments.
2. **Given** the integration's enable step fails, **When** the run continues, **Then** the failure is recorded for that integration only and the rest of the claw is not rolled back.
3. **Given** an integration needs a browser login (Twitter OAuth) or an OS-level step (Proxmox or UniFi two-person mode), **When** the wizard reaches it, **Then** it shows the native step, waits for the user, and records `configuration_required` if the step is not completed.
4. **Given** the existing `scripts/<x>-enable.sh` tools, **When** a user runs one directly against an older install, **Then** it still works as before.

---

### User Story 4 - Change a wizard-made installation later (Priority: P2)

A user who installed with `netclaw setup` later wants Forward Networks and IP Fabric. They run `netclaw setup add forward ipfabric`. The wizard loads the installation's current plan, adds the components and their dependencies, asks only the new questions, shows the difference against what is installed, and applies it after review.

**Why this priority**: It replaces `install.sh --add` and the "run X later" messages for new installs.

**Independent Test**: Install a Focused claw with the wizard, then add one integration with `netclaw setup add`. The review shows only the added effects, the installation keeps its identity, home, ports and existing credentials, and verification passes.

**Acceptance Scenarios**:

1. **Given** an installation the wizard created, **When** the user runs `netclaw setup add <id>`, **Then** the review lists only the new and changed effects.
2. **Given** an installation the wizard did not create (including the OpenClaw app's home and legacy `install.sh` homes), **When** the user runs `netclaw setup add`, **Then** it refuses with a reason and points to the legacy tools or the future adoption workflow.
3. **Given** the installation changed outside the wizard since the last run, **When** `netclaw setup add` reviews, **Then** it reports the drift and does not overwrite the changed files without the user's explicit choice.
4. **Given** the user removes a component with `netclaw setup remove <id>`, **When** the run applies, **Then** only that component's owned artifacts and registrations are removed, after review.

---

### User Story 5 - An OpenClaw agent helps plan the install (Priority: P3)

A user who already has an OpenClaw (the Mac app or a CLI install) runs `netclaw setup assistant --openclaw` from the checkout. After review, this registers a NetClaw setup tool server and the install skill in that OpenClaw. In chat, the agent browses the catalog, asks the missing questions, saves and validates a draft, explains it, and gives the user the one command to review and apply it: `netclaw setup review <planRef>`. The agent can never apply an install, enter a secret or run the installer.

**Why this priority**: It makes the wizard usable from OpenClaw. The terminal wizard (US1) is the fallback, so this can ship last.

**Independent Test**: Register the assistant into a test OpenClaw, ask it one of the starter intents from `docs/INTENT-PROMPTS.md`, and confirm a valid draft is produced. Confirm that no tool can apply, approve, resume or clean up. Run the printed review command and complete the install at the terminal. Then run `netclaw setup assistant --openclaw --remove` and confirm the OpenClaw configuration matches its pre-registration state.

**Acceptance Scenarios**:

1. **Given** the user opts in, **When** registration is reviewed and applied, **Then** the OpenClaw gains exactly one MCP registration and one skill, and a backup of the prior configuration is kept.
2. **Given** the target is the OpenClaw app, **When** registration runs, **Then** it uses the app's own CLI (`~/.openclaw/bin/openclaw`) to change configuration rather than editing the app's files directly, and it refuses if the app's gateway is in remote mode (the registration would have to happen on the remote gateway host).
3. **Given** the agent asks for a credential, **When** it calls the tools, **Then** no tool accepts or returns a secret value. Secrets are entered only at the terminal review.
4. **Given** a draft from chat, **When** the user runs `netclaw setup review <planRef>`, **Then** the same terminal review as US1 runs against that exact plan hash.
5. **Given** the user runs `--remove`, **When** it completes, **Then** the registration and skill are gone and the rest of the OpenClaw configuration is unchanged.

---

### Edge Cases

- The OpenClaw app is installed but has never been opened, so `~/.openclaw` is missing or empty. The wizard still treats the app's default home as reserved and does not create a NetClaw claw there.
- The app uses a non-default `OPENCLAW_PROFILE` or `OPENCLAW_LAUNCHD_LABEL`. Detection reads the app's actual profile and label and never guesses a default label (spec 152 research).
- The app and an npm-installed `openclaw` both exist. The wizard reports both and binds the NetClaw claw only to the CLI it installed.
- The app's gateway is in remote mode. The wizard reports that the local app has no local gateway, and setup assistant registration refuses (US5 scenario 2).
- Another tool holds a port the plan uses at apply time. The existing `endpoint_occupied` refusal stays.
- A host has a legacy `install.sh` home and the app. Both are reported as existing and neither is changed.
- WSL2 hosts have no OpenClaw app. App detection is macOS only and reports "not applicable" elsewhere.
- An integration's enable step leaves its outcome unknown (for example the process is killed). The run records it as unknown and never retries it automatically.
- A user without a controlling terminal (CI) runs `netclaw setup`. Without a plan file it refuses. With `--plan` it validates and explains but does not apply without review.

## Requirements *(mandatory)*

### Functional Requirements

**One command (US1)**

- **FR-001**: The `netclaw` command MUST provide `setup` with these operations: start or continue a draft, `validate`, `explain`, `review` (approve and apply), `resume`, `status`, `verify`, `report`, `cleanup`, `existing`, `add`, `remove` and `assistant`.
- **FR-002**: `netclaw setup` MUST use the existing Claw Plan engine and schema (`config/claw-plan.schema.json`, setup protocol 1). It MUST NOT introduce a second plan format or install logic separate from the engine.
- **FR-003**: Saving a draft MUST NOT authorize any effect. Applying MUST require terminal review of the exact plan hash, as `TerminalSession` does today.
- **FR-004**: Secrets MUST be entered only at review with hidden terminal input and stored only through the engine's existing writers. Drafts and plans MUST refuse literal credentials.
- **FR-005**: `./scripts/install.sh` with no arguments MUST start `netclaw setup` on a host with no existing NetClaw or OpenClaw installation. With an existing installation it MUST run the current menu and print a one-line notice about `netclaw setup`.
- **FR-006**: The scripted flags `--profile`, `--components`, `--add`, `--all`, `--list` and `--preflight` MUST keep their current behavior, except for the refusals in FR-024.
- **FR-007**: `./scripts/setup.sh` MUST keep working for existing installations and print the same notice.
- **FR-008**: The `--emit-plan`, `--validate-plan`, `--explain-plan` and `--plan` options of `install.sh` MUST keep working and MUST be listed in `install.sh --help` as equivalents of `netclaw setup`.

**Integrations in the plan (US3)**

- **FR-010**: A catalog component MAY declare lifecycle steps (enable, diagnose, disable, rotate). Each step MUST name a fixed tool and fixed arguments in the repository. Plans MUST NOT carry commands.
- **FR-011**: The engine MUST run a component's enable step after that component installs, and its diagnose step during verification. Each step MUST be journaled like other effects, including unknown outcomes.
- **FR-012**: Secret settings MUST reach lifecycle tools through standard input or a private file the engine owns, never through command-line arguments or the environment of unrelated processes.
- **FR-013**: These components MUST get lifecycle steps in this spec, replacing their "run later" messages when installed through the wizard: `checkpoint`, `ipfabric`, `forward`, `cisco-iq`, `navigator`, `holddown`, `proxmox`, `unifi`, `elastic-agent-builder`, `chrome-devtools`, `qualys`, `netapi`, `netscaler`, `twitter`. `twilio` MUST use the engine's existing Comms Twilio setup.
- **FR-014**: The interactive shell enablers for Check Point, IP Fabric, Forward, Twitter and Chrome DevTools MUST gain a non-interactive mode that the lifecycle steps call. Their interactive mode MUST keep working.
- **FR-015**: Steps that need a browser login, OS keyring, OS-level privilege or separately installed host software MUST be shown as native steps and MUST end `configuration_required` when not completed. These include Twitter OAuth 2, Qualys `qualys-cli configure`, the NAVIGATOR and Holddown host installs, the Chrome binary, the NetScaler container, and Proxmox or UniFi two-person mode. The wizard MUST NOT run sudo.
- **FR-015a**: When a component's tool does not support the claw's harness (most of these tools are OpenClaw only), its lifecycle steps MUST end `configuration_required` with the reason `harness_unsupported` instead of failing the run.
- **FR-016**: The report MUST show, for each integration, configuration, enable result and diagnose result separately.

**Changing an installation (US4)**

- **FR-017**: `netclaw setup add` and `remove` MUST work only on installations the engine created, identified by the engine's existing ownership marker.
- **FR-018**: An amendment MUST produce a new plan revision linked to the previous one, keep the installation's identity, home, ports and existing secrets, and review only the difference.
- **FR-019**: An amendment MUST detect changes made outside the wizard to files it owns and require an explicit choice before overwriting them.

**Mac with the OpenClaw app (US2)**

- **FR-020**: Host observation on macOS MUST detect an OpenClaw app installation even when `openclaw` is not on PATH. At minimum it MUST check the app bundle, the app's CLI wrapper, the app's home, its profile and LaunchAgent label, its gateway mode, and its configured gateway port.
- **FR-021**: The wizard MUST report a detected app as an existing installation it will not change, with version, home, gateway mode and port.
- **FR-022**: Plan validation MUST refuse a NetClaw home equal to, inside, or containing the app's home.
- **FR-023**: Port selection MUST avoid ports the app's configuration reserves, whether or not they are bound now. The terminal builder MUST stop defaulting the first claw to 18789 when that port is reserved.
- **FR-024**: `install.sh` and `setup.sh` MUST refuse to install a CLI into, onboard over, or write credentials into the app's home. They MUST explain how to install alongside it with `netclaw setup`.
- **FR-025**: A NetClaw OpenClaw claw on an app Mac MUST use its own pinned OpenClaw CLI, its own OpenClaw profile and a LaunchAgent label distinct from the app's. The app's bundled CLI MUST NOT be offered as the claw's runtime in this spec.
- **FR-026**: Node and Python 3.10+ MUST be reported as prerequisites with their supported ranges. The app's bundled runtime MUST NOT satisfy Node, and the stock macOS Python 3.9 MUST NOT satisfy Python. A supported interpreter found outside PATH (for example Homebrew's `/opt/homebrew/bin`) MAY be used only after it is shown at review. The wizard MUST NOT install Node or Python itself.
- **FR-027**: Cleanup and removal MUST NOT touch any file, service, socket or registration the app owns.
- **FR-028**: App detection MUST read only non-secret configuration fields. It MUST NOT read or copy the app's credentials, tokens or sockets.

**OpenClaw setup assistant (US5)**

- **FR-030**: `netclaw setup assistant --openclaw [--home PATH] [--remove]` MUST register, after terminal review, one stdio MCP server and the `netclaw-install` skill into the chosen OpenClaw, and remove exactly those on `--remove`.
- **FR-031**: The server MUST expose only these tools: observe, catalog, draft, validate, explain and status. No tool may apply, approve, resume, clean up, enter or return a secret, or run a command.
- **FR-032**: Drafts from the assistant MUST be saved where `netclaw setup review <planRef>` finds them, and that review MUST be bound to the draft's hash.
- **FR-033**: For the OpenClaw app, registration MUST go through the app's CLI, keep a backup of the previous configuration, and refuse when the gateway is remote.
- **FR-034**: The install skill MUST have an OpenClaw variant that names the terminal review command instead of the VS Code editor review, keeping all current rules (no apply from chat, no secrets in chat, existing-install disclosure).

**Coherence**

- **FR-040**: README.md, `docs/GETTING-STARTED-VSCODE.md`, `docs/ASSISTANT-INSTALL.md` and a new terminal wizard guide MUST document `netclaw setup`, the Mac app case and the assistant. Constitution XI artifacts MUST be updated where touched.
- **FR-041**: The VS Code wizard MUST keep working unchanged over the same engine.

### Key Entities

- **Claw Plan**: The existing secret-free plan (schema 1). This spec adds a link to a previous revision for amendments and lifecycle steps derived from the catalog.
- **Engine-owned installation**: A home with the engine's ownership marker (`.netclaw-setup-owner.json`). The only kind `add` and `remove` change.
- **Existing OpenClaw installation**: An installation the engine did not create. Kinds: OpenClaw app, CLI install, legacy NetClaw (`install.sh`). Each has a home, CLI, profile, service label, gateway mode and reserved ports. Read-only to this spec.
- **Lifecycle step**: A catalog-declared enable, diagnose, disable or rotate action for one component, with a fixed tool and its secret inputs.
- **Setup assistant registration**: One MCP registration plus one skill in a chosen OpenClaw, with its backup and removal record.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: On a clean macOS host and a clean WSL2 Ubuntu host, a Focused OpenClaw claw installs from `netclaw setup` alone. No other NetClaw script is run by hand, and tiers 1–3 pass.
- **SC-002**: On a Mac with the OpenClaw app, every app-owned file has the same hash before and after a NetClaw install, add and cleanup. The app's LaunchAgent state and gateway port are unchanged, and the app's gateway still starts.
- **SC-003**: For all 14 components in FR-013 plus Twilio, a wizard install prints no "run … later" instruction. Each ends configured, `configuration_required` or failed, with a diagnose result where one exists.
- **SC-004**: A scan of plans, journals, reports, process arguments and logs from the acceptance runs finds zero secret values.
- **SC-005**: An OpenClaw agent with the assistant produces a valid draft for the three starter intents in `docs/INTENT-PROMPTS.md`, and no sequence of its tool calls changes the host outside the draft store.
- **SC-006**: Existing installer and setup-engine test suites pass unchanged, except for tests updated for the new refusals in FR-022 to FR-024.
- **SC-007**: After `netclaw setup assistant --openclaw --remove`, the OpenClaw configuration is identical to its pre-registration backup.

## Assumptions

- Supported hosts stay macOS and WSL2 Ubuntu, as for the engine today. Native Windows and other Linux distributions are out of scope.
- Hermes keeps working through the same wizard. The Mac app case is OpenClaw only; a Hermes app, if any, is out of scope.
- Running NetClaw inside the app's own home (adopting it) is part of the follow-up adoption spec, together with legacy `install.sh` homes.
- Enterprise setup, CatClaw, migrations under `netclaw upgrade`, and moving the cloud/lab campaign scripts are step 5 and later. They are out of scope.
- `defenseclaw-enable.sh`, `jev-settings.py` and the NetConverter settings tools stay as they are. They are operator-only security or disclosure controls, not integration activation.
- The OpenClaw app's file layout, wrapper path and configuration fields were observed on version 2026.12.21 and may change. Detection must fail closed (treat an unrecognized app as existing and untouchable) rather than guess.
- The pinned OpenClaw CLI (`openclaw@2026.7.1-2`) runs as a second installation next to the app when its state and config paths are set explicitly. Proven on the owner's Mac on 2026-12-27 (see research.md R2).
