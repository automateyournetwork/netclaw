# Quickstart (spec 214)

Ask NetClaw, with Cisco IQ enabled (spec 213):

> Which of these approved devices have open vulnerabilities in Cisco IQ? FOC1234X0AB, FOC5678Y1CD

The skill:
1. `describe` `asset.physicalAsset`, then `query` it with `serial in [...]` (W1).
2. `describe` `assessment.finding`, then `query` failing findings for the asset ids, `max` 100, `orderby identifiedAt desc`, following `after` to the end (W2).
3. Optionally resolve advisory IDs and CVEs through `procedure` → `procedureDef` → `securityAdvisory` → `vulnerabilities`.
4. Report each device as A (assessed), B (not found or not visible) or C (incomplete).

Validate offline: `bash tests/cisco-iq/run-tests.sh`. Regenerate the schema fixture after Cisco IQ publishes new specs: download the five YAML files, then `python3 tests/cisco-iq/extract_openapi_fields.py <dir> <date>` (needs PyYAML), and rerun the suite.
