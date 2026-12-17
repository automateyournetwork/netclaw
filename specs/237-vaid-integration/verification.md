# Verification
- `pytest examples/netclaw-vaid/tests`: 18 passed (11 upstream tests adapted to the in-tree loader, 7 new gate tests), with vaid-mint 0.12.0, vaid-pop 0.3.0.
- `python run.py` completed every step and `python auditor.py` on its bundle reported PASS, stating that revocation is not offline-provable.
- Not verified: a running Border or independent MCP server using the gate; VAID packages newer than 0.12.0.
