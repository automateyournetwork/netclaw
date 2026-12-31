# Verification: spec 317

## Offline

Run in an environment with the server's `requirements.txt`, from the repository root:

| Command | Result |
|---|---|
| `python3 mcp-servers/eve-ng-mcp-server/tests/test_eve_pro_reads.py` | 13 passed |
| `python3 mcp-servers/eve-ng-mcp-server/tests/test_eve_read_only.py` | 9 passed |
| `python3 mcp-servers/eve-ng-mcp-server/tests/test_211_eve_hardening.py` | 10 passed |
| `python3 mcp-servers/eve-ng-mcp-server/tests/test_eve_skills_smoke.py` | PASS, 39 tools (failed on `main` before T010) |
| `python3 -m pytest tests/unit/test_tls_default_boundaries.py` | 66 passed |

An earlier 12-test version of `test_eve_pro_reads.py` was also run on the previous code: 10 of the 12 failed. The other two cover behavior that didn't change.

## Live, read-only

EVE-NG Professional 6.5.0-27, six labs, 18 running nodes. The test process also blocked anything but reads. With `EVE_READ_ONLY=true`:

- 13 tools offered. A delete tool and a config text tool were not available.
- All six labs were listed once and opened.
- All 15 running telnet consoles matched the port EVE-NG reported. Before the change, the guess was wrong for all 18 running nodes, and one guess was another node's console.
- Config summaries covered 17 nodes, 12 with a stored config, and contained no config text.

## Not tested

- Community on a real server. It was only simulated.
- Console commands, starting, stopping, wiping or any other write, on any edition.
- The path trick in research R5 against a real server.
