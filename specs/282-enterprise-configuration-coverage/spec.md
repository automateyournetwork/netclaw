# Configuration-driven enterprise coverage

Spec 282

## User scenarios and testing

An operator reviewing an existing OpenClaw installation needs the configured agents, workspaces, tools and integration instances in front of them before adoption. #472 AC5 and AC23 require a preview that distinguishes available paths from configured, used and authorized components. A reviewer must see an explicit gap for every unknown dependency.

## Requirements

- FR-001. Refresh runtime, provider, authentication, MCP and capability rows with tests, live evidence where available and explicit limits. Keep unsupported Code Mode visible.
- FR-002. Union supported MCP shapes and account for scoped local, remote, disabled and custom integrations, even when an ID recurs. Discover agents, skills and workspaces independently.
- FR-003. Separate actual configuration and explicit usage or authorization declarations from product qualification. Mark missing or unsafe sources as incomplete.
- FR-004. Use the same discovery and gap counts in preview and matrix. Include restrictions, runtime, permissions, test and qualification evidence, without secret values or file paths in reports.
- FR-005. Cover every optional reachability registration field in the installer defaults. Keep supplied credentials as runtime references and omit live values from generated configuration.

## Success criteria

An empty configuration enables no registry capability. Fixtures show two same-named MCP definitions, multiple workspaces, a disabled server, custom providers, supplementary inventory, hostile identifiers, symlink refusal and no preview writes. The release validates its registry and preserves the pinned-key signature checks.

## Clarifications and scope

Metadata can demonstrate configuration. Active usage and authorization require an explicit inventory declaration and never confer authority. Customer deployment validation remains with the operator.
