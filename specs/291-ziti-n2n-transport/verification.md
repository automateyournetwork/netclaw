# Verification: spec 291 N2N over OpenZiti

Date: 2026-12-21. Host: Ubuntu 24.04 VM (Linux 6.8, x86_64), Python 3.12 venv with `protocol-mcp` requirements plus
`openziti` 1.7.1 (C SDK 1.18.3). OpenZiti `ziti edge quickstart` v2.0.9 on the same host; identities, services and
policies from `labs/openziti/setup.sh`. Each claw ran as its own process with its own `HOME`.

## Status

| Area | Status |
|---|---|
| Registry `ziti` entries without routing/bind fields, uniqueness by `address_ref`, `route()` | **Offline**, passes |
| Identity errors and file mode, lazy import, SDK calls off the event loop, errno mapping (stub `openziti`) | **Offline**, passes |
| Caller name rule (FR-019), enrollment order (FR-021), classic settings checked before start (FR-009) | **Offline**, passes |
| Real SDK: caller name on accept, bind without policy, dial without policy, dial with nobody bound (FR-008) | **Live** (`labs/openziti/test_ziti_live.py`), passes |
| Classic Border exits 2 on a failed bind or with `N2N_IN2N_PORT` (FR-009) | **Live**, passes |
| Existing strict iN2N and eN2N adversarial scenarios through the ziti code path | **Offline**, passes |
| Classic Border `N2N_IN2N_ZITI_SERVICE` and member `ziti://` (FR-009, FR-010) | **Offline** and **live**, passes |
| Migrate flags (FR-011), enroll naming and modes (FR-012) | **Offline** and **live**, passes |
| Registry Border and member, `netclaw peering transport start` (FR-002, FR-013) | **Offline** and **live**, passes |
| eN2N mesh over `N2N_MESH_ZITI_SERVICE`, `/n2n/connect ziti://` (FR-014, FR-015) | **Offline** and **live**, passes |
| BGP peer matched by OpenZiti identity name; MD5 refused (FR-015, FR-016) | **Offline**, passes; the live eN2N run logs the caller as `ziti-identity:border-b`. The name is not verified (research R5) |
| NCTUN to `ziti://` (FR-017) | **Offline**, passes |
| Identity without a Dial policy | **Live**: refused, see below |
| Protected (native) enrollment over OpenZiti | **Not covered** (out of scope) |
| Full install with `scripts/install.sh` | **Live** (guide trial 2, six claw homes on one host). The systemd units from `scripts/in2n-services.py` are not tested |
| `openziti` on macOS or WSL2 | **Not tested**. PyPI has only the source archive; it builds on Linux x86_64 |
| Two identities in one process | **Fails upstream** (ziti-sdk-py double free); design uses one |

## Live runs

Commands as in the guide sections 3 to 5, run against the quickstart.

| Scenario | Result |
|---|---|
| 1. Classic | `migrate-in2n-transport.py --ziti-service myrisk-in2n --ziti-identity ...` wrote `N2N_IN2N_ZITI_SERVICE` and `N2N_ZITI_IDENTITY` and removed `N2N_IN2N_PORT`. Daemon: `iN2N Border on OpenZiti service myrisk-in2n, no TCP listener`. Member: `dialed Border ziti://myrisk-in2n as myrisk/member1 ... 'pinned': True, 'state': 'enrolled'`; `netclaw risk members`: `myrisk/member1 active`. |
| 2. Registry | `register`, `validate`, `start` exit 0; `start` ran the owned daemon (`federation_ready: true`). `export --id members` and the member's `import` carried the ziti entry (stored keys: no `routing_*`, no `bind_*`). Member enrolled; `netclaw peering status`: `in2n ziti://myrisk-in2n TLS=True admitted=True`. `ziti edge list terminators`: one each for `myrisk-in2n` and `myrisk-en2n`. |
| 4. Classic eN2N | A: `Listening for BGP, NCFED and NCTUN on OpenZiti service border-a-mesh`. B: `/n2n/connect` with `"host": "ziti://border-a-mesh"`, no port. A: `Incoming connection from ziti-identity:border-b`, `NCFED handshake from AS65001`. `/n2n/status` on both: the other Border `federated`. |
| Negative | Identity `outsider` (role `not-a-member`, no Dial) as a member: `OpenZiti dial of myrisk-in2n failed: (-18, 'service not available')`, retried with backoff; the Border accepted 0 dial-ins. |

`ss -ltnp` per claw process during the runs:

| Process | TCP listeners |
|---|---|
| Classic Border | `127.0.0.1:21179` (mesh, no `N2N_MESH_ZITI_SERVICE` set), `127.0.0.1:28179` (API). No iN2N listener |
| Registry Border | `127.0.0.1:31179` (mesh), `127.0.0.1:38179` (API). No iN2N or eN2N listener |
| eN2N Border A | `127.0.0.1:48179` (API) only. No mesh listener |
| eN2N Border B | `127.0.0.1:51179` (mesh), `127.0.0.1:58179` (API) |
| Members | none |

Found and fixed during the live runs: `netclaw peering ziti enroll` created a missing `n2n` directory with the
umask's mode, and the registry then refused the home (`owner_invalid: private directory required`). It now creates
missing directories 0700 (test added).

FR-018 was added after the live runs, and later changed from a loopback bind to no TCP mesh listener for any claw
that uses OpenZiti. The lab set `BGP_LISTEN_HOST=127.0.0.1` explicitly, so the runs above show loopback mesh ports.
A guide trial on 2026-12-22 found that Border B, which sets only `N2N_ZITI_IDENTITY`, listened on `0.0.0.0`; that
led to the change. The offline tests cover the default and its overrides.

Live rerun, 2026-12-22, fresh `ziti edge quickstart` v2.0.9, guide section 5 with no `BGP_LISTEN_HOST` on either
Border. Border B sets only `NETCLAW_LOCAL_AS`, `NETCLAW_ROUTER_ID`, `N2N_ENABLED` and `N2N_ZITI_IDENTITY`, and uses
the default mesh port 1179:

| Check | Result |
|---|---|
| Border B log | `No TCP listener for BGP, NCFED and NCTUN: this claw only dials out` |
| Border A log | `Listening for BGP, NCFED and NCTUN on OpenZiti service border-a-mesh`; `Incoming connection from ziti-identity:border-b` |
| `netclaw peering status` | A shows `as65001-1.1.1.1 Border B federated`; B shows `as65007-7.7.7.7 Border A federated` |
| `ss -ltnp` | A: `127.0.0.1:48179` (API) only. B: `127.0.0.1:8179` (API) only. Nothing on 1179 |

## Review fixes, 2026-12-22

A review found claims that held only against the test stub. Fixes and live results, on a fresh `ziti edge
quickstart` v2.0.9 with `labs/openziti/setup.sh`:

| Check | Result |
|---|---|
| `labs/openziti/setup.sh` run twice | both exit 0; the second run creates nothing and keeps the JWTs |
| `NETCLAW_ZITI_LAB=1 pytest labs/openziti/test_ziti_live.py` | 4 passed; without the flag, 4 skipped |
| Accept, honest caller | the Border sees `ziti-identity:border-b` |
| Bind with `member1` (no Bind policy) | `ZitiUnavailable: OpenZiti bind of border-a-mesh failed: service not available (-18); the identity needs a Bind policy ...` |
| Dial with nobody bound | dial returns in 0.19 s; the first read raises `ConnectionResetError` 0.05 s later |
| Classic Border daemon, identity without Bind | exit 2, `Refusing to start: iN2N on OpenZiti: OpenZiti bind of myrisk-in2n failed ...` |
| Classic Border daemon, `N2N_IN2N_PORT` also set | exit 2, `Refusing to start: set N2N_IN2N_ZITI_SERVICE or N2N_IN2N_PORT, not both` |
| Classic Border daemon, `border-myrisk` identity | starts: `iN2N Border on OpenZiti service myrisk-in2n, no TCP listener`, with the loopback warning |
| `pip install --require-hashes -r requirements-ziti.txt` (uv, clean venv) | builds and imports `openziti` 1.7.1 |

Not changed: the caller identity name is still chosen by the dialer (research R5). The guide says so and makes the
Dial policy the control.

## Guide trial fixes, 2026-12-22

A new-user trial of `docs/N2N-OVER-OPENZITI.md` found 26 gaps. After the fixes (FR-022 to FR-024 and the guide
rewrite), sections 3 and 4 were walked live as written on `ziti edge quickstart`:

| Check | Result |
|---|---|
| Section 3, member | `verified hub attestation`; `netclaw risk members` shows the member `active`; Border listens on the API loopback port only |
| Section 4, `transport init` on the Border | prints `installationId`, `myrisk/border` with the CA PEM, `as65001-10.0.0.1` with the key pin |
| Section 4, `transport start` | returns after the binds; Border listens on the API loopback port only |
| Section 4, member after `transport init` and `import` | `verified hub attestation`, `active`; the member opens no listener |
| `.env` with `N2N_ROLE` twice (the old `cat >>` step) | daemon refuses with `inconsistent_role`; `netclaw env set` leaves one line |

## Guide trial 2, 2026-12-22

A second new-user trial ran the guide as written, with the real installer, on a separate Ubuntu 24.04 host with
Python 3.13. Sections 1, 2, 4, 5 and 6 passed. Section 3 failed at the member's first dial, and passed with the CA fix
below.

| Finding | Fix |
|---|---|
| The section 1 CA has no key usage; Python 3.13 and newer refuse it in strict mode | CA command adds `keyUsage=critical,keyCertSign,cRLSign`; checked with `openssl verify -x509_strict` |
| The installer's `openclaw onboard --install-daemon` restarts the first claw's gateway; `HOME` does not separate `systemctl --user` | guide: onboard a second claw with `--no-install-daemon` first |
| Installer prompts, and `Tool/provider readiness failed` with `runtime_probe_timeout` | guide: which prompts to skip; the claw works after that error |
| `$N2N_PYTHON` is empty in a new terminal | guide repeats the line before each member command |
| Enroll again, `netclaw risk remove` confirmation, TUN permission, federation time | guide wording |
| Before and after page and lab README: bare `pip install`, an old loopback mesh port | use the recorded n2n Python; only the API port remains |
| `N2N_IN2N_ZITI_SERVICE` with `N2N_ENDPOINT_REGISTRY` and no registry file: `FileNotFoundError` traceback | `main()` checks the classic settings before it reads the registry, logs `Refusing to start` and exits 2 (FR-009) |

Not changed, out of scope: the installer itself (it could skip `--install-daemon` when a gateway runs), `netclaw
peering status` saying "not running" while the daemon is busy, and the installer's Node.js version message.

## Guide trial 3, 2026-12-23

A third trial ran the guide at `1732b955` on the same host, with Python 3.14. Sections 1, 2, 3, 5 and 6 passed as
written; the section 3 member was admitted with the new CA. Every negative check gave the expected result, both
registry cases included. The host's gateway was not restarted.

| Finding | Fix |
|---|---|
| Section 3 to 4: `transport start` keeps the running section 3 daemon, so the member is refused | section 4 stops the daemon before `transport start` (tested: member admitted) |
| The onboard command for a second claw exits 1 on the first claw's gateway health check | adds `--skip-health` (tested: exit 0) |
| The installer can also report `runtime_expected_tools_missing` | the guide names both reasons |
| No command removes a setting | `netclaw env set N2N_IN2N_ZITI_SERVICE=` (tested: registry Border started) |
| The platform setup menu is not in the guide | the guide names the entry to choose |

## Guide trial 4, 2026-12-23

A fourth trial ran the guide at `ca4bc4a2` on the same host, with Python 3.14. Every section passed as written in a
private claw home: 3, 4 as a change from 3, 4 on a new network with fresh homes, 5 and 6. Every negative check gave
the expected result. The host's gateway was not restarted.

| Finding | Fix |
|---|---|
| The installer stops in a group-writable claw home (`configure-testbed.py`, `unsafe_parent`) | the guide says to create each home with `mkdir -m 700` (tested: exit 0) |
| `netclaw env set BGP_LISTEN_HOST=` stops the daemon; it refuses an empty value, as before this spec | the guide says to delete the line to undo it (tested: daemon started) |
| The before and after page appends to `.env`, runs no stop before `transport start`, and runs the member with `python3` | both sides use `netclaw env set`, the stop and `$N2N_PYTHON` |
| `peering ziti enroll` says to add a line to `.env` | it prints the `netclaw env set` command |

## Offline tests

`TMPDIR` on `/dev/shm` (SQLite fsync on this VM is slow), `--timeout` on every run.

| Command | Result |
|---|---|
| `pytest tests/n2n/test_ziti_transport_291.py test_ngrok_transport_168.py test_direct_transport_168.py test_endpoint_registry_168.py test_211_transport_auth.py test_internal_tls_security.py test_protected_enrollment_172.py test_ngrok_lifecycle_168.py` | 281 passed, after the blind review fixes (T021). Their four new tests fail without the fixes |
| `pytest tests/n2n` (full, 17 min) | 3845 passed, 28 skipped, 70 failed, 230 errors |
| The 24 files with failures or errors, on the base commit (`git archive HEAD`) | the same 70 failed and 230 errors (protected-mode, replication and HA suites that need lab state this host lacks). Two recovery tests that differed between the runs fail and pass the same way on both trees when rerun alone |
| `run-contract-tests.py --suite <s> --prepare` for convergence-read, convergence-read-integration, installer, integration, n2n, netconverter, setup-installer and unit, on `git archive` trees of this branch and its base | the same tests fail on both trees, by name. They need what this host lacks: `pip` for the system Python, the pinned convergence service checkout, Playwright Chromium, lab state. One test of this spec failed only without `openziti` installed, as in CI; fixed in `e2a73b13` |
| `python3 scripts/verify-spec-artifacts.py` | exit 0 |
| `python3 scripts/reconcile-mcp.py` | exit 0, run with a venv that holds the MCP servers' Python modules. With the host's bare `python3` the `startup` check fails on 28 missing modules, the same on the base commit |
