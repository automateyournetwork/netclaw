# Operator walkthrough

Start with an isolated, credential-free testbed. Run the upstream test suite against a synthetic device, verify one read and compare name, alias and connection metadata. Check an over-budget batch before connecting. Hold one mock device and confirm another finishes while the timeout is reported. Release the blocked worker and verify teardown.

Install only a reviewed upstream revision through the existing pyATS installer. Keep default behavior until enabling a specific control. Use [the managed migration guide](../../docs/PYATS-HTTP-MIGRATION.md) for configuration and rollback. Never reuse an approved private command to test the connection cache.
