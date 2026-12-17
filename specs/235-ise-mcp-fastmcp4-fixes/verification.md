# Verification
- `apply-fastmcp-patches.py --component ise --check`: 5 reviewed files ready; re-apply is a no-op.
- `pytest tests/fastmcp` (ISE tests plus migration suite): 11 passed.
- Behavior on a patched copy with FastMCP 4.1.2 / mcp 2.3.0 and a stubbed API client: list result became `{"response": [1, 2]}`; a node endpoint with no hostname queried `/api/v1/deployment/node` then `/api/v1/profile/ise1` and `/ise2`; `hostname="../x"` was refused; `get_rate_limit_info()` returned `has_capacity`; `ISE_VERIFY_SSL=/Opt/CA/Bundle.pem` kept its case.
- **Not verified:** no live ISE 3.4 was available. The reporter offered to test. Endpoints marked "intermittent" in the issue (`network_access_authorization_profiles`) are covered only by the dict wrapping.
