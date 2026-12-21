# AWS MCP setup and migration

## Before installing

Install uv and Python 3.12. Select AWS in setup. Both installer paths install
hash-locked wheels into a private runtime before registering any AWS server.
Only the installer needs uv. The six stdio registrations run locally without
package resolution. Calls to cloud tools still contact AWS and can incur costs.

## Choose the identity

1. Give the runtime account a dedicated, minimally privileged AWS profile.
   Prefer IAM Identity Center (SSO) or an assumed role. For temporary session
   credentials, keep the access key, secret and session token together in the
   named AWS credentials profile. Refresh expired sessions outside NetClaw.
2. Configure AWS files under the runtime user's home. For managed deployments
   use the selected installation's `.setup/os-home/.aws` and log in under
   that same home. Do not copy an entire personal credentials directory.
3. Set `AWS_PROFILE` to the profile name in the wizard or HUD. Optionally
   set `AWS_REGION` (default `us-east-1`). Run setup again and check discovery.
   An authenticated read using the intended account is a separate check.
4. Remove obsolete `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` and
   `AWS_SESSION_TOKEN` from shared environment files and service environments
   after checking other consumers. Restrict access to backups and rotate or
   revoke old keys when appropriate. Setup does not delete credentials.

The launcher discards inherited key material, endpoint overrides and unrelated
environment settings before importing packages. Instance metadata is disabled.
The operator controls the trusted profile files, executable paths and account.
Some network and monitoring tools accept explicit profile names, so keep only
authorized profiles in that home. Enforce read-only access with IAM policies.
The IAM server starts with its read-only default and no extra command flags.
Other tools may initiate queries. Discovery does not prove account permissions.

## Compatibility

- Cost Explorer now exposes only `cost-explorer` from AWS Billing and Cost
  Management. Refresh cached tool schemas and update callers of old tool names.
- Diagram accepts structured labels and edges through `generate_diagram`.
  It returns SVG, with no file writes, profile, cloud discovery or supplied
  Python code. Use separately authorized inventory for live topology.
- Canonical legacy OpenClaw commands migrate on reinstall. Custom commands
  require manual review. Check Hermes sidecar changes before applying them.
  Recreate member registrations so they receive only the profile and region.
- Installation publishes a runtime record after wheel verification. A changed
  package tree or lock blocks startup. Reinstall from a trusted checkout to
  recover. Retain prior generations until old sessions exit. To roll back,
  restore matching source, runtime record and backed-up configuration together.
  Disable AWS during rollback if the old configuration would run floating code.

## Updating dependencies

Review the upstream releases and change `config/aws-mcp/core.in`. Regenerate
the lock from the repository root and review every dependency and hash change.

```sh
uv --no-config pip compile --python-version 3.12 --universal --only-binary :all: --generate-hashes --no-header --no-annotate config/aws-mcp/core.in -o config/aws-mcp/core.txt
```

Repeat the [verification checks](../specs/289-aws-mcp-runtime/verification.md).
The installed file inventory detects local drift. It does not protect against
an account that can rewrite the launcher, inventory or interpreter. Environment
filtering does not sandbox the filesystem or protect credentials left in another
process. A package hash does not independently establish publisher identity.
