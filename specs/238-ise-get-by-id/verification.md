# Verification
- Patches applied to a scratch copy with FastMCP 4.1.2: server registers 72 tools including `ers_get_by_id` (visible in `list_tools`); `networkdevice`/`a-1` calls `/ers/config/networkdevice/a-1`; an unknown resource and an id of `../../a` are refused without an API call.
- `--check` reports 6 reviewed files; `pytest tests/fastmcp`: see PR.
- Not verified: against a live ISE 3.4 (the #473 reporter offered to test).
