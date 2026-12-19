# Verification
`pytest tests/enterprise-compat`: 31 passed (18 earlier plus 13 new). Concurrency test: 8 users on threads each get exactly their own 4 calls. `enterprise-compat.py validate` exits 0. Not verified: any use by a running Border or HUD, persistence, live multi-user acceptance (AC28).
