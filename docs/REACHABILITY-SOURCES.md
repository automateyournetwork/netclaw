# Reachability source configuration

The [reachability engine](REACHABILITY.md) can read an offline snapshot or collect evidence on behalf of a standalone operator. Starting with 2.1.60, normal SSH requires a pinned host key. Multiple BIG-IP or NetScaler endpoints require named source entries. A tool request cannot supply a destination for a management connection, change a trust setting or choose a credential file.

## Before upgrading

1. Keep an offline copy of your existing source settings and use a separate cache directory for each deployment. An offline snapshot takes precedence over live collection.
2. Put the approved SSH keys into a dedicated OpenSSH `known_hosts` file. Check each fingerprint through an independent trusted channel. Include `[address]:port` entries for nonstandard ports. Set `REACHABILITY_KNOWN_HOSTS` to that file. The testbed supplies the SSH address, port and login. A targeted inventory must agree with the testbed.
3. For standalone REST collection, create an operator-owned private directory outside the checkout. Set its mode to `0700`. Use a distinct read-only account and an owner-only JSON credential file per endpoint. Set each file and the source profile to `0600` or `0400`. Use canonical absolute paths without symlinks. Never put secrets in command arguments, tool input, chat or a committed file.
4. Bind one tenant per process. Use separate installation identities, private files, caches and access controls for separate customers. A tenant label alone cannot restrict an APIC account's fabric scope. Limit each account at the source. When combining a profile and a testbed, use a testbed scoped to the same customer. Device tenant labels, if present, must agree.
5. For protected members, the approved engine digest covers all engine modules. Review the change and prepare a new binding before upgrading. A changed engine with an old pin is refused. These standalone settings do not extend a signed grant or add device commands to a protected member.

## REST profile

Each credential file contains one JSON object with only the string fields `username` and `password`. Have the operator's secret manager provision it. The source profile contains references. For example, two NetScaler peers in one customer environment can use different accounts and trust anchors.

```json
{
  "schema_version": 1,
  "tenant": "example-east",
  "sources": [
    {
      "kind": "netscaler",
      "name": "edge-a",
      "host": "edge-a.example.org:443",
      "credential_file": "/srv/example-east/edge-a.json",
      "ca_bundle": "/srv/example-east/pki-a.crt"
    },
    {
      "kind": "netscaler",
      "name": "edge-b",
      "host": "edge-b.example.org",
      "credential_file": "/srv/example-east/edge-b.json",
      "ca_bundle": "/srv/example-east/pki-b.crt"
    }
  ]
}
```

- Valid kinds are `bigip`, `netscaler`, `ise`, `apic` and `fmc`. One profile can have up to 128 sources with unique names. The result schema supports one ISE, APIC and FMC instance each. Use multiple entries for BIG-IP and NetScaler.
- A host is a DNS name, IP address or bracketed IPv6 literal with an optional port. Use aliases without sensitive information. Aliases and tenants start with a letter or digit and allow ASCII letters, digits, periods, underscores and hyphens up to 96 characters.
- Each optional `ca_bundle` names a PEM trust bundle owned by root or the operator and protected against group or world writes. With no bundle the platform's normal trust configuration applies. Every client verifies the certificate and hostname and refuses redirects. APIC and FMC authenticate with a fixed login request. Subsequent reads use allowlisted paths.
- Set `REACHABILITY_SOURCE_PROFILES` in the MCP server's private runtime configuration or pass `--source-profiles` to the CLI. Remove old endpoint variables for the same process. The reader refuses mixed settings and conflicting tenant or reference-flow arguments.
- Targeted mode supports only the platforms described in the [analysis guide](REACHABILITY.md). For BIG-IP, the alias, address and port must match the profile. A full source pass is needed for controller data. Legacy standalone REST variables remain available for a single endpoint per integration. Never reuse those settings across tenants.

```bash
export REACHABILITY_KNOWN_HOSTS="$HOME/lab/known_hosts"
python3 mcp-servers/reachability-mcp/analyze.py \
  --source-profiles /srv/example-east/sources.json \
  --testbed "$HOME/lab/testbed.yaml" \
  --cache "$HOME/.local/share/netclaw/example-east" \
  --output json "can 192.0.2.10 reach 198.51.100.5 on tcp 443"
```

## Verify and roll back

Use `reachability_sources` to check which settings are present. It exposes flags and counts. A present flag does not prove reachability. Check a known read-only flow with a small device budget, then a mismatched tenant that must produce `collection_refused`. For each private CA, verify that a wrong trust bundle fails on an isolated test endpoint. Review the local audit and retained evidence with the operator. Keep raw evidence private.

A plain `collection_failed` reports an exception class. Check file ownership, permissions, exact endpoint identity, pinned keys, certificate chain and source permissions locally. Never solve an enterprise trust failure by selecting a lab exception.

In a disposable lab, `--lab-allow-unknown-ssh` or the server's `REACHABILITY_LAB_ALLOW_UNKNOWN_SSH=1` permits unverified SSH. The legacy TLS exceptions are `--insecure` and `REACHABILITY_INSECURE=1`. These are independent. Both are incompatible with source profiles. The CLI warns on standard error and the server identifies enabled exceptions in live results. Neither is an agent tool option.

To roll back, stop the standalone instance, restore the previous source settings and matching software and verify the restored configuration offline. Preserve audit records. Use a fresh private cache after changing permissions. Avoid live reads until peer identities and account scope have been confirmed.
