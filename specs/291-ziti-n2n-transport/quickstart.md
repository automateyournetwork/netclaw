# Quickstart (administrator)

A classic Border and one member. Full steps for every setup: [docs/N2N-OVER-OPENZITI.md](../../docs/N2N-OVER-OPENZITI.md).

```bash
pip install -r mcp-servers/protocol-mcp/requirements-ziti.txt      # on every claw: openziti 1.7.1
labs/openziti/setup.sh ./jwts                                       # OpenZiti admin: identities, services, policies, one JWT each

# Border
netclaw peering ziti enroll jwts/border-myrisk.jwt
python3 scripts/migrate-in2n-transport.py --env-file ~/.openclaw/.env --cert /secure/border.crt \
  --key /secure/border.key --ziti-service myrisk-in2n \
  --ziti-identity ~/.openclaw/n2n/ziti/border-myrisk.json --apply
systemctl --user restart netclaw-mesh
netclaw risk token member1

# Member
netclaw peering ziti enroll jwts/member1.jwt
# .env: N2N_BORDER_ENDPOINT=ziti://myrisk-in2n, N2N_IN2N_TLS_NAME, N2N_ZITI_IDENTITY, N2N_ENROLLMENT_TOKEN
N2N_MEMBER_ENV_FILE=~/.openclaw/.env python3 scripts/in2n-member.py

# Check: no iN2N listener on the Border
ss -ltn
```

Validate offline: `pytest tests/n2n/test_ziti_transport_291.py`.
