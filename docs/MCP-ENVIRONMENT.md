# MCP process environment and migration

The shared component launcher now requires a list of allowed environment names
for each of its 25 components. An empty list grants no provider settings.
An absent policy fails startup. Review the [component declarations](../config/installer-access.json)
before enabling a provider. Components with independent native launch commands
do not automatically inherit this policy.

## Operator changes

- Rerun registration after updating the checkout. Restart affected clients and
  inspect older Hermes sidecars for values copied from the NETCLAW namespace.
  Keep backups private and rotate exposed credentials if appropriate.
- Keep runtime paths and executable settings under the operator account.
  Component settings can come from the selected literal dotenv file. Explicit
  process values win. HOME, PATH, temporary directory, locale, certificate and
  proxy bypass settings come only from the launching process. Proxy URLs and
  ambient Python and Node import options are no longer forwarded. Sites that
  need a proxy must review that component's transport configuration.
- Use the existing pyATS credential references for per-device credentials.
  Device names must use uppercase alphanumeric segments. The change directory
  remains tied to the selected runtime. Keep separate device groups in separate
  runtime accounts when credentials must be isolated from one another.
- The single-call client recognizes the installed wrappers, `component-launch.py`
  commands, exact legacy skill commands, and the HUD RAG, GAIT, Jev and Pal
  entry points. Custom commands now start with a small process environment.
  For a trusted custom command only, pass each required variable by name.
  Avoid placing credentials on the command line.

```sh
python3 scripts/mcp-call.py --pass-env EXAMPLE_TOKEN "python3 /opt/example/server.py" --list-tools
```

Managed commands reject additional keys. The legacy ISE command still supports
its historical username, password and base URL assignments. Avoid those inline
assignments on multi-user hosts. Failure responses and child stderr are
suppressed. To troubleshoot, use synthetic data in an isolated test account.
Successful tool responses are returned as supplied and can contain sensitive data.

## Limits and rollback

This boundary limits accidental forwarding. It cannot isolate an untrusted
executable from files, the OS account, shared keychains, its parent process
or other network access. Keep the checkout, interpreter, custom command,
selected dotenv and launcher paths trusted. Do not authorize untrusted commands
or let untrusted callers select custom environment names. The launcher does
not revoke existing keys or remove values from existing files.

If a provider lacks a required setting, add the specific name to its policy,
test it and restart that component. For rollback restore matching scripts and
configuration together and disable affected components until reviewed.
