# OpenZiti lab (spec 291)

A throwaway OpenZiti network for trying [docs/N2N-OVER-OPENZITI.md](../../docs/N2N-OVER-OPENZITI.md) on one host.
Every claw binds or dials its OpenZiti service in-process; there is no tunneler and no OpenZiti config.

## Bring up

```sh
N2N_PYTHON="$(cat ~/.openclaw/python-runtimes/records/n2n)"     # on every claw, in its HOME
"$N2N_PYTHON" -m pip install -r mcp-servers/protocol-mcp/requirements-ziti.txt   # openziti 1.7.1
ziti edge quickstart --home /tmp/zq &          # controller localhost:1280 + router :3022, admin/admin
ziti edge login localhost:1280 -u admin -p admin -y
labs/openziti/setup.sh /tmp/zjwt               # identities, services, policies; one JWT per identity
```

| Identity | Role | Scenario |
|---|---|---|
| `border-myrisk` | `myrisk-border` | classic and registry Border: binds `myrisk-in2n` and `myrisk-en2n` |
| `member1` | `myrisk-members` | member: dials `myrisk-in2n` |
| `border-a` | `border-a` | eN2N Border A: binds `border-a-mesh` |
| `border-b` | `border-a-peers` | eN2N Border B: dials `border-a-mesh` |

Then follow the guide, one claw home per claw (`HOME=<claw dir>` and a distinct `BGP_LISTEN_PORT` and
`BGP_API_PORT` per daemon on one host). Each claw enrolls its own JWT with `netclaw peering ziti enroll`. A JWT
enrolls once: to repeat a scenario, delete the identity and create it again with the same command from `setup.sh`.

## Check

- `ss -ltnp` for a claw's daemon pid shows no iN2N, eN2N or mesh listener; only the loopback API port remains.
- `ziti edge list terminators` shows one terminator per bound service.
- Negative: create an identity without the `myrisk-members` role, enroll it, and point a member at it. The member
  logs `OpenZiti dial of myrisk-in2n failed: (-18, 'service not available')` and the Border sees no dial-in.

## Live test

`test_ziti_live.py` checks the SDK wrapper against this network: the caller name on accept, and bind and dial
errors. Enroll `border-a`, `border-b` and `member1` with `--home <dir>/<name>`, then run
`NETCLAW_ZITI_LAB=1 NETCLAW_ZITI_LAB_HOMES=<dir> pytest labs/openziti/test_ziti_live.py`.

`setup.sh` is safe to run again: it skips what exists.

Lab results: [specs/291-ziti-n2n-transport/verification.md](../../specs/291-ziti-n2n-transport/verification.md).
