# MCP runtime packages and migration

The native registrations in [openclaw.json](../config/openclaw.json) select
the following direct releases. Both OpenClaw and the Hermes converter use them.

| Server | Launcher | Operator considerations |
| --- | --- | --- |
| GitLab | `npx -y @zereight/mcp-gitlab@3.4.2` | Review the provider token scope and refresh tool discovery. |
| Atlassian | `uvx mcp-atlassian==0.24.10` | Verify Jira and Confluence permissions independently. |
| PagerDuty | `uvx --python 3.12 pagerduty-mcp==1.1.0 --enable-write-tools` | Requires Python 3.12.x. The existing write tools remain enabled. Use a restricted account and require operator approval for changes. |
| Grafana | `uvx mcp-grafana==2.10.0` | The template sets `GRAFANA_USAGE_STATS=disabled`. Review any local overrides. |
| Splunk | `splunk-mcp` | Supply an approved local stdio executable in a trusted directory on the runtime PATH. |

## Upgrading

1. Review the executable, Python interpreter and package sources available to
   the runtime account. Preinstall Python 3.12 if interpreter downloads are
   prohibited. Direct version pins still allow first-use downloads and
   transitive dependency resolution. They do not authenticate publishers.
2. For Splunk, obtain a compatible server from your approved distribution
   channel and verify its provenance before making it available. The previous
   PyPI package name was unavailable. Setup checks for a local executable and
   does not run a package installer for Splunk. Confirm its support for
   `SPLUNK_HOST`, `SPLUNK_TOKEN` and `SPLUNK_VERIFY_SSL` before enabling credentials.
   Omit this integration if you lack a reviewed executable.
3. Rerun setup for the selected components. The previous unpinned defaults
   migrate to the new templates even when managed registration state is
   missing. Review custom commands and Hermes sidecars manually. Resolve
   conflicts by comparing the table with your existing configuration and
   retaining required operator controls. Refresh tool discovery before use.
4. If a launcher fails, disable that integration and restore the prior reviewed
   configuration and matching runtime together. Keep unversioned launchers
   disabled until you have reviewed their source and release.

To upgrade a pin, review release metadata, runtime compatibility and required
permissions. Update the registration, installer messages and regression
expectations together and repeat the [verification checks](../specs/291-mcp-runtime-pins/verification.md).
