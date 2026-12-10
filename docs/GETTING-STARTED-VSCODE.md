# Set up a separate NetClaw from VS Code

This workflow is included in **extension 1.3.0**, using **NetClaw source 1.13.0 or later** for Comms setup. See [Comms setup](COMMS-SETUP.md), [current release qualification](../specs/155-border-channel-setup/release-verification.md) and [underlying installer qualification](../specs/153-ide-installer/verification.md). It requires VS Code 1.109 or later; upgrading the extension does not upgrade an existing claw.

```mermaid
flowchart LR
  Wizard[VS Code wizard] --> Plan[Claw Plan]
  CLI[CLI tree] --> Plan
  Assistant[Assistant or deployment Spec Kit] --> Plan
  Plan --> Review[Native human review]
  Review --> Engine[Shared setup engine]
  Engine --> One[Independent claw A]
  Engine --> Two[Independent claw B]
  One --> Report[Verified connection and Claw Report]
  Two --> Report
```

1. Open **NetClaw: Set Up a New NetClaw** in a trusted local macOS window or supported WSL2 Ubuntu window. No existing HUD connection is needed. Native Windows first shows the [WSL gate](WINDOWS-WSL-PREREQUISITES.md).
2. Run prerequisite checks, then select a published release, main/ref, or an explicitly reviewed checkout. Checks disclose contacts with GitHub, npm and PyPI. An older checkout without the setup protocol cannot run this workflow. Dirty source needs explicit as-is review.
3. Choose OpenClaw or Hermes, a provider, an exact model/API mode, then select one or more channels in **Comms**, or explicitly None. Comms also shows Twilio tools/voice and Zoom meeting integration with their eligible owners and prerequisites. See [Comms setup](COMMS-SETUP.md) for account preparation, WhatsApp's distinct paths and per-channel readiness. Installed local-model discovery does not run inference. When transfer size is unknown, download through the model manager after reviewing it there, then refresh.
4. Choose **Focused** for one claw, or **Risk** for a routing Border and separate members. Each member has its own harness, profile, provider and credentials. Members inherit the Border harness unless explicitly overridden; unsupported profiles stay unavailable. Shape Advisor asks about tool domains, credential separation, production, cost and growth, then shows estimates without changing the plan. On-demand members keep their local management services available while their routed worker sleeps.
5. Name each claw and select a new, empty absolute home. Review capabilities, settings, inventory, identity files, ports and service names. Enter secrets only in native password prompts. Choose testing or production explicitly.
6. Validate, then use **Review installation**. Native review shows the exact plan, homes, source, downloads and owned services. A saved plan, assistant draft or validation success authorizes nothing by itself.
7. Read the Claw Report. Files, tool discovery, runtime readiness and optional external checks are separate outcomes. Use **Save verified connection** only after authenticated runtime/HUD verification succeeds; review its name, harness, home and installation identity.

When the banner says **“Existing NetClaw detected. This setup creates a separate installation.”**, the existing claw remains independently manageable in Connections. The new setup cannot adopt its home, borrow its credentials or change its service. Detection covers saved bindings, known default homes and locations you select; it is not a disk-wide scan.

Closing or reloading the owning editor requests a pause at the next safe checkpoint. Installed services remain independent. Reopen setup, inspect the saved run and choose **Resume explicitly**. Unknown outcomes and surviving writers prevent automatic replay. An independently started CLI run is not owned by the editor.

Live model turns can incur provider charges. Every channel test separately reviews its exact destination and fixed message. Device verification selects one inventory device and reviews `show version`; setup never configures network devices. Default report export removes private identifiers structurally. Detailed local export needs its own review and still excludes secrets.

Production currently remains blocked without qualified installation-bound evidence for every mandatory control. Two legacy native components (`in2n-production`, `computer-use`), compatible Webex onboarding, complete on-demand service qualification and some safe-canary profiles remain open; see the evidence document before attempting a real installation. The scoped certificate adapter creates a private pinned-trust keypair; it does not register an ACME account or prove peer trust. Cleanup separately reviews owned services and files. It stops verified services before removing their journaled definitions and enable links, then removes unchanged run-created files. Uncertain service ownership retains the installation; shared or changed files, directories and audit evidence are retained.

## Optional Genie Network Worlds setup

With source1.26.0, choose **Genie Network Worlds** in the reviewed component catalog for a focused claw or its eligible OpenClaw Risk member. Setup installs the isolated six-tool MCP and Node backend and derives private binding paths inside the selected home. It starts no Google session and does not copy the Google key into the member or editor. Actual navigation uses the local backend viewer. Border-owned member execution is qualified on Mac in testing posture; live WSL generation and production confinement remain unqualified. See [setup, recording and cost boundaries](GENIE-WORLDS.md).

## Static or dynamic pyATS inventory (Spec160)

Select pyATS, then choose **Testbed mode & sources** in the VS Code setup wizard
or static/dynamic in the terminal plan. Existing-runtime `scripts/setup.sh --testbed-only`
configures the selected home. Dynamic mode stores selected sources privately and
creates no dummy YAML; setup performs no inventory fetch or device operation.
Source service credentials and device login references remain separate.

The managed MCP requires scoped, complete, fresh records, then actual schema and
credential validation before explicit activation. Inventory belongs to one MCP
process; separate one-shot calls do not share it. Use a persistent client or the
bounded session helper. The HUD static editor and collector grants are separate.
Readiness reports source access, candidate, activation and execution independently.
See [Dynamic testbeds](DYNAMIC-TESTBEDS.md) for all source contracts, unavailable
reader gaps, restart behavior and feasible qualification. Existing runtimes require
an explicit reviewed component upgrade; source selection alone does not install it.

## Set up people on a protected enterprise Border

On the enterprise feature branch, start at the trusted management console of the selected protected Border. Use the installation's federation Python and `scripts/protected-owner.py --home <border-home> bootstrap-local --name <admin-name> --display-name "<display name>"`. The command prompts privately for a password. On an upgrade it also requires the original owner's one-use claim ticket. A signed HA group shares one initial administrator across eligible Borders. Risk members accept machine traffic only. [First administrator and recovery](../specs/202-border-local-login/quickstart.md)

In VS Code, select the verified Border and **NetClaw: Sign in to Cloud Border**. Sign in as the named administrator and choose **NetClaw: Manage Border Accounts** to add ordinary users or another administrator. On an administrator-managed SSO deployment, preprovision the account and link its verified provider identity. Each person then uses their own local credentials or a configured sign-in provider, subject to the Border's login policy. [SSO setup](../specs/205-enterprise-sso/quickstart.md)

On the R17 feature branch, the setup wizard identifies the selected protected Border and opens its trusted first-administrator instructions. After sign-in, use **NetClaw: Manage Border Accounts** to add people. Use **NetClaw: Resource Access** for scoped operator actions and independent reviews. An administrator seeds resource policy from trusted Border management, then assigns explicit permissions. The coordinated 2.0 release remains held. [R17 operator journey](../specs/206-rbac-delegation-audit/quickstart.md)

On the R18 feature branch, open your named private workspace and select **Personal memory** to inspect a saved finding, search, correct, erase or export. The picker appears when the Border advertises personal memory. [Operator guide](../specs/207-personal-memory/quickstart.md)

On an R19-enabled named Border, open **Team knowledge** to draft a finding from personal memory, review a publication or search approved findings. Select **Verify applicability** to run the scoped check for a reviewed recommendation. [R19 operator guide](../specs/208-shared-knowledge/quickstart.md)


## Deploying to GCP

The installer, this wizard flow and the Claw Plan flow can place a Border or Member in your own GCP project
(`NetClaw: Deploy a Border or Member to GCP`, or `scripts/netclaw-gcp.py`). See [NetClaw in GCP](NETCLAW-IN-GCP.md).
GCP deployments are **NOT behind any authentication**: keep every URL private; users, SSO and RBAC are a much later
roadmap phase (R15-R17).

> **Azure (R10, spec 198):** Azure is an operator path, not an interactive deployer. `./scripts/install.sh` offers a read-only Azure preflight and prints the commands; billable steps need your explicit go. See [NetClaw in Azure](NETCLAW-IN-AZURE.md) and the [multi-cloud mesh](NETCLAW-MULTICLOUD-MESH.md). Azure deployments are **NOT behind any authentication**: keep every URL private; the scripted deployment runs open-lab; NetClaw 2.0 sign-in, SSO and roles use the guided multi-user setup ([Admin guide](ADMIN-GUIDE.md)).

### Connecting to an Azure (or GCP) Border from VS Code

After the operator builds a Border or HA group, each Border has its own HTTPS address. Run **NetClaw: Add Connection → Cloud Border**, enter a
friendly name and the Border's HTTPS URL, and compare the displayed cluster anchor fingerprint with the operator's record before choosing
**Trust cluster**. Add one connection per Border to exercise each ingress. Connections are listed under **Connections** in the NetClaw side bar:
hover a row and use the **pencil** (Rename) or **trash** (Remove) icon, or right-click it. Removing asks for confirmation and only forgets the
saved connection in this editor; it never stops or deletes the NetClaw or the cloud resources behind it. The palette commands
**NetClaw: Rename Connection** and **NetClaw: Remove Connection** do the same. Teardown of an Azure run invalidates its URLs; remove their connections.
