# Changelog

## 2.2.0 — NetClaw 2.2 (Marketplace pre-release)

Version aligned with NetClaw 2.2 (source release v2.19.0). Same CatClaw Edge mode as 2.1.0; pre-release channel only.

## 2.1.0 — CatClaw Edge mode (Marketplace pre-release)

Intended for the Marketplace **pre-release channel only** (owner-authorised 2026-12-25). Not the stable channel.

**Verified:** `tsc --noEmit` and build clean; 279 unit tests passed, 3 skipped, 0 failed; the real extension-host test (`npm run test:edge-editor`) passed in VS Code 1.151.1 against a real Edge app served over HTTPS from a test fixture (discovery, switch sign-in, status bar, Findings/Cards/Members/Timeline trees, Problems diagnostics, Simple Browser embed through the loopback proxy).
**Not verified:** a real Marketplace install on another machine, a remote extension host (SSH/WSL/Codespaces), or Windows/Linux editors; the test used a fixture app, not a live Catalyst 9300 from this build.

### Edge Border profile (details)

- A NetClaw Edge Border (Catalyst 9300) now passes discovery and signs in with the **switch** account. When its runtime carries `capabilities.edgeProfile`, the extension enters Edge mode: a **CatClaw** Activity Bar container (Findings, Timeline, Cards, Members, Routing neighbours), a CatClaw status-bar colour with its reason, Problems-panel diagnostics (source CatClaw), card pages with Why? and Ask NetClaw, the `@catclaw` chat participant, and the parent-switch reference config with a diff against the running-config. Everything outside that profile says "not available on an Edge Border".
- Discovery failure message now names the failed check (and the likely cause for an Edge without the profile). Ordinary Borders (open-lab, named, protected, cluster) are unchanged. See docs/EDGE-VSCODE.md.
- **Edge pages inside VS Code.** CatClaw: Open Dashboard / Live Telemetry / Chat / Timeline / Mobile enrollment now show the real Edge pages in VS Code's Simple Browser through a loopback-only proxy that runs in the extension host (127.0.0.1, random port, 256-bit path token, Host check, one Edge origin, sign-in cookie held in the extension host only, frame headers stripped, no WebSocket, size/time limits, nothing logged). Falls back to the system browser (one-use ticket) if the embed cannot start; setting `netclaw.edge.embedPages`.
- The Cards tree now lists the core dashboard cards too, and the Members tree shows cold / warm / hot (including on-box supervised members such as netbox and pyats).
- Real-editor test: `npm run test:edge-editor` (scripts/edge-editor.mjs) runs this extension in an installed VS Code against the real Edge app over HTTPS.

## 2.0.0 — NetClaw 2.0 multi-user (prepared, not published; release gate applies)

- **Security (spec 211):** managed GAIT setup installs and verifies fastmcp 4.1.2 (was 4.0.11) with mcp 2.3.0; an older managed runtime is detected and replaced. The lockfile takes the npm advisory update for `qs` (6.17.2).
- **Version check:** on connect, the extension compares its version with the Border's `netclaw.minimumClient`. If it is too old, it stops and offers **Update NetClaw**. A 1.x Border still connects, with an upgrade notice.
- **Personal and Shared labels** on Chat, Canvas, the Private workspace, Personal memory, Team knowledge and suggestions (spec 210 T025).
- Named sign-in (local accounts and SSO device flow), the current user and role, role-aware actions, the reviewer inbox, memory and team knowledge for 2.0 Borders (specs 202–209).
- The test driver now fails a run when the editor exits without writing a report.

- **Manage connections from the side bar.** Each saved connection row under **Connections** now shows inline **Rename** (pencil) and **Remove** (trash) icons and the same two actions on right-click. **Remove connection** asks for confirmation first, and states that it only forgets the saved connection and its local workspace binding in this editor; it never stops or changes the NetClaw, the Border or the cloud resources behind it. The palette commands accept the clicked row and still ask which connection when run from the palette. The cloud-Border connection list also gains a Remove entry.
- Documents Azure (spec 198) and the multi-cloud mesh next to GCP: one connection per Border, compare the cluster anchor fingerprint before trusting it.

## 1.6.1 — Mobile QR enrollment

- Open **Mobile & edge → Generate QR code** for the selected compatible installation, then scan in NetClaw Mobile. The editor uses the shared enrollment service without opening a terminal.
- Show QR expiry, consumed state and explicit replacement; clear transient QR material on connection changes. Retain only non-secret recovery references.
- Requires the matching enrollment backend in source 1.18.6 and Mobile 1.0.4 for the new binding/recovery flow. Existing installations are not upgraded by installing the extension.
- Actual macOS VS Code and iPhone simulator qualification covers local and retained pilot enrollment, same-key reconnect and no-repeat signed-read recovery. Physical camera/Secure Enclave, Windows/Linux editors and Android hardware are not qualified by this evidence. [Spec175 evidence](../../specs/175-cloud-mobile-enrollment/verification.md).

## 1.6.0 — Cloud Border workspace

- Connect to an existing compatible Cloud Border through **Add Connection → Cloud Border → Name → URL**. Discover and pin its installation identity over verified HTTPS; selecting the active profile keeps the connection and menus stable.
- Use the normal Overview, Chat, Canvas, RAG and advertised observation panels through the selected Border. Local filesystem, runtime lifecycle, configuration and assistant registration remain local-only.
- Use no-login access only when the Border explicitly advertises the development `open-lab` mode. This does not add users, SSO or RBAC, or authorize general cloud deployment.
- Review exact protected member operations natively, preserve unresolved references, and recover signed results and durable acknowledgements without repeating approved work.
- Requires VS Code 1.109+ and the matching R04a backend advertising `remoteHud` schema 1; source 1.18.5 alone does not establish that capability. Actual macOS/OpenClaw qualification covers the installed workspace, Chat, cited RAG/Canvas and protected NetBox read/recovery; the synthetic upload used a production-client fallback after native picker automation failed. Windows/Linux cloud editors and Mobile QR enrollment are not qualified; QR continuation is R04b. See [R04a verification](../../specs/174-cloud-client-integration/verification.md) for frozen source bindings and recovery evidence limits. Existing runtimes are not upgraded by this extension update.

## 1.5.0 — optional NetConverter setup

- Choose hosted-readonly or local-Terminal mode in the native setup picker, with preserved cancellation and independent per-claw settings.
- Reject API-key literals in non-secret plan fields; installation, account capability and per-file approval remain separate states.
- Use matching source 1.18.0. Spec162 records real account/client discovery, approved synthetic conversions, protected IOS-XE rehearsal and native Border/member delegation. The final Mac Risk installer used simulated review inputs; Windows/WSL, Hermes member and Junos appliance acceptance remain unqualified.

## 1.4.0 — dynamic pyATS testbeds

- Choose Static or Dynamic per claw, then select from 14 source routes in native installer prompts. Cancel, reload and neighboring member choices remain independent.
- Show inventory policy in exact plan review; dynamic setup creates no placeholder YAML and does not fetch, activate or connect to devices.
- Label the existing Testbed editor as static inventory, separate from process-local dynamic candidates.
- Dynamic setup requires source 1.14.0; see Spec160 verification for actual Mac and synthetic-source acceptance. Existing runtime upgrades remain explicit.

## 1.3.1 — minor setup fix

- Include the optional MCP-default catalog and resolver in exact source review inputs (Spec 156 / issue #262).
- Use source 1.13.1 for the coordinated MCP-default and Hermes recovery fixes in Specs 156–159. Existing runtime upgrades remain explicit.

## 1.3.0 — guided Comms setup

- Search all 77 documented runtime-specific Comms entries, including WhatsApp, Teams, Discord, Slack, Webex dispositions, Twilio and Zoom.
- Select multiple channels with private native settings, restrictive access and retained choices across cancellation/reload. Keep Border ingress and Focused/member tools separate.
- Add pinned acquisition, native readback/discovery, owned-service checks and explicit configuration/authentication/transport/delivery evidence.
- Require source 1.13.0+ and VS Code 1.109+. Existing runtime homes are unchanged by the extension upgrade.
- Mac installer acceptance passed within recorded fixture boundaries. WSL remains partial, with six service-manager failures and the genuine remote-editor gate open; provider readiness is unverified. See Spec155 release verification.

## 1.2.0 — reviewed new-claw setup

- Add **Set Up a New NetClaw** without an existing HUD: bootstrap a reviewed source, choose a Focused claw or mixed OpenClaw/Hermes Risk, and use new empty homes.
- Review the exact plan natively, keep per-claw credentials private, pause safely and resume explicitly. Save a connection only after authenticated installation readiness.
- Add assistant-guided drafting, deployment Spec Kit, structurally redacted reports and ownership-checked cleanup.
- Require VS Code 1.109+ and source setup engine 1.12.0+. Existing installations remain independent; extension upgrades do not upgrade runtime homes.
- Mac installer acceptance passed, including three fresh-home return scenarios. Windows/WSL qualification is partial; see Spec153 release verification for exact evidence.

## 1.1.0 — workspace files and claw controls

- Add top-panel access to six native workspace Markdown files for OpenClaw and Hermes, with read, reviewed save and exact UTF-8 upload/overwrite; no delete/rename.
- Use the native VS Code document editor for keyboard behavior, Undo and dirty-close protection. Preserve original recovery copies and reject stale revisions.
- Add installation-bound Start/Stop/Restart with durable offline recovery, exact owned-service/supervisor controls and private operation evidence. Unknown ownership disables full control.
- Add Save & Restart gated on verified saved bytes and the reviewed service scope. Keep saving, service readiness and prompt loading distinct.
- Requires source HUD/helper 1.11.0. WSL native-home resolution and systemd neighbor/environment discovery corrections are in the backing source. WSL regular-file reads and native editing/Undo are verified; symlink entries remain refused and live WSL lifecycle is unqualified. See Spec152 release verification.

## 1.0.1 — input and Testbed address hotfix

- Keep Testbed typing local to the webview, without per-keystroke host messages or persisted VS Code state. Bind Save to the reviewed draft revision and reject stale reviews.
- Exclude pyATS `connections.defaults` from endpoint choices, including responses from an already-running HUD. Edit displays the stored endpoint address; shared defaults remain preserved.
- Reject guided endpoint writes to the reserved `defaults` mapping. Advanced YAML continues to support shared settings.
- Add character-by-character editor tests across Testbed, MCP and security forms, endpoint variants, stale review rejection and saved-file readback. Windows VS Code 1.141.0 with a WSL extension host passed ten focused input workflows and all 18 experience checks / 149 layout cases. The reported one-character failure was traced to still-loaded 0.1.1 code despite 1.0.0 being installed; reload the window after installing the update.

## 1.0.0 — button hotfix

- Bring Testbed Edit/Add forms and YAML/review panels into view, then focus an enabled field. Existing-device edits no longer appear to do nothing beneath a long device list.
- Keep keyboard focus while typing, retain the selected connection in saved drafts, prevent overlapping actions, and explain when no recovery copies exist.
- Reveal security reviews, invalidate the old visible review when editing a different rule, and keep MCP Reload available after metadata errors.
- Serialize Chat and Canvas actions, recover Canvas Send after a failed admission or interrupted request, and prevent delayed responses from enabling disconnected views.
- Add existing-device edit/save/cancel/preservation and button-recovery regression coverage. No HUD upgrade is required for this hotfix beyond the existing full-editor prerequisites.

## 0.1.1 — release candidate

- Restore testbed details and MCP configuration access with older running HUDs. Safe editing uses the updated HUD; legacy environment changes retain native review.
- Show native security ACLs, tool scopes, filesystem/process permissions and redacted YAML. Support actual DefenseClaw 0.8.4 connector commands and OpenShell 0.0.32 YAML policy commands.
- Preserve policy fields, refuse stale or unknown outcomes, and qualify native changes against isolated real targets.
- Include the topology renderer and its license notice in the VSIX; packaging now checks every emitted runtime asset.


## 0.1.0 — release candidate

Initial extension client for existing NetClaw: host-bound profiles, HUD observations,
Chat/Canvas/local Avatar, integrated RAG, reviewed environment/budget settings,
existing Intent/peer chat, prepared service commands and opt-in assistant MCP.
Uses unchanged NetClaw interfaces. Publication is on hold by the owner.

WSL qualification fix: restore Chat, Canvas, RAG and observation views after
switching tabs by retaining their message sequence across webview reloads.
Installation binding and replay checks remain enforced.

Windows local hosts now show explicit WSL guidance and filter the command palette
to WSL commands before any connection can be added.

Mac qualification fix: RAG controls show an operation in progress and prevent
overlapping submissions while collections refresh, retrieval runs or native
review is open. Controls recover on completion/cancellation/error and remain
disabled after disconnection. No operation is automatically replayed.
