# Operator walkthrough

1. Use the configured managed pyATS server for an authorized IOS XE device. Request `pyats_run_show_command` with `device_name` from its testbed, `command` set to `show ip route vrf EXAMPLE 192.0.2.10`, `output_mode` set to `route_evidence` and `retries` set to 1. Use only an approved destination. The example is synthetic.
2. Inspect the command status, parser status and evidence quality separately. Review each path's source. Preserve a conflict. Do not repeat the query just to repair a parser omission.
3. To test offline, put the returned `evidence` object inside the `route_lookups` list of a private snapshot and use the matching tenant, routing instance and destination. Expect evidence citations and an indeterminate verdict when no other data exists.
4. Run `python3 scripts/run-contract-tests.py --suite reachability` in a prepared checkout. See [verification](verification.md) for the isolated native replay and the limits of the live observations.
