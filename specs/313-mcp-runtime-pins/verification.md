# Verification

## Offline checks

From the repository root, run the following commands with the installer test
dependencies installed.

```bash
python3 -m pytest -o addopts='' -q -rs tests/unit/test_installer*.py tests/test_setup_catalog.py tests/test_setup_components.py tests/test_setup_registration.py
python3 scripts/verify-spec-artifacts.py
python3 scripts/check-dependency-pins.py
python3 scripts/build-catalog.py --check
python3 scripts/check-catalog-metadata.py
python3 scripts/verify-catalog-coverage.py
python3 scripts/reconcile-mcp.py --surface catalog --surface dependencies --surface docs --surface meraki-ids --surface packages --surface portability
bash -n scripts/install.sh
bash -n scripts/lib/install-steps.sh
bash -n scripts/lib/catalog.sh
git diff --cached --check
```

The focused package, preflight, registration merge and setup catalog run
passed 89 tests. The tests use synthetic launchers and managed configuration
fixtures and check missing Splunk, stable flags, environment preservation,
direct version pins and custom command conflicts.

## Package acquisition and local discovery

Release metadata and artifacts were fetched into separate throwaway homes.
PyPI returned 404 for the previous Splunk distribution name. No substitute
was downloaded. npm warned about a deprecated transitive dependency,
`@modelcontextprotocol/server-legacy`.

On macOS, with network access denied by sandbox-exec, cached packages, disabled
npm install scripts and synthetic credentials, each versioned launcher completed
MCP initialize and tools/list. Grafana usage stats were disabled. PagerDuty
attempted its startup user lookup, which the sandbox blocked. It still listed
its tools, including writes. The explicit Python 3.12 selection was retested.

| Integration | Tools observed |
| --- | ---: |
| GitLab | 40 |
| Atlassian | 61 |
| PagerDuty | 101 |
| Grafana | 88 |

No live provider calls succeeded. No tool writes, real credentials, Splunk
deployment, browser, Docker, Linux execution or complete host setup were tested.
These pins constrain direct versions. They do not lock transitive packages or
prevent all first-use resolution. See the [migration guide](../../docs/MCP-RUNTIME-PINS.md).

The full command above passed 237 tests and 16 subtests. The remaining checks
passed, including all six reconciliation surfaces.

## Integration with spec 289

After rebasing onto the AWS branch, the preflight regression tests caught
a conflicting optional Graphviz check. Restored the AWS uv requirement,
regenerated the installer hashes and reran the full installer selection above.
237 tests and 16 subtests passed. Specification, catalog, dependency,
reconciliation, shell syntax and whitespace checks passed.

## Upgrade without managed registration state

Review found that `merge_config` treated the previous unpinned GitLab,
Atlassian, PagerDuty, Grafana and Splunk defaults as custom commands when
`openclaw.json.netclaw-managed.json` was absent. Setup then refused the
upgrade and left the unpinned launchers in place. Exact legacy matchers now
migrate those five previous defaults, including registrations that already
carry a working directory. Custom commands remain refused.

The installer selection above passed 238 tests after that repair. Catalog,
dependency, reconciliation, shell syntax and whitespace checks passed again.
No live provider, Splunk, browser, Docker or complete host setup was retested.
