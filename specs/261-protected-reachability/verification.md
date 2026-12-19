# Verification

## Offline
- `tests/n2n/test_protected_reachability_261.py` (19 tests):
  - nine refused argument shapes, plus IPv4 and ICMP accepted;
  - the resource rule (tool and resource together, only with device reads);
  - the binding fold (tools, resources and schema digest change; endpoint and inventory revision do not);
  - a changed byte and an added module refused, and a restored file accepted;
  - the runtime field only on hosted v3 device runtimes;
  - the engine over two Genie-parsed routers: ALLOWED; one router: INDETERMINATE, naming `10.12.0.2`; failed reads ignored; output within 16 KiB;
  - bytes re-checked on every run;
  - broker: the tool out of the analysis, budget exhaustion, a device out of scope;
  - sub-agent tools;
  - the prompt;
  - the v1 adapter unchanged from `origin/main`.
- `tests/n2n`, `tests/reachability`, `tests/enterprise-compat`: 4,141 passed, 18 skipped. The 17 `test_replication_*` failures fail identically on `main` with this change stashed (environment, ChromaDB). They are not caused by this spec.

## Live (2026-12-19), workshop VPN, read-only
`labs/foundry/qualify_service.py --scenario reachability --device-config …` on VM `nc472-amd64`. The chain was:
- the real Border and member `ProtectedOperations`, named accounts, and the production `DockerExecutor`;
- OpenClaw 2026.12.16 and the DefenseClaw guard `sha256:200fed16…`;
- Foundry `gpt-oss-120b-dz`;
- the workshop CSR1000v (`poc-1kv`, IOS-XE 17.3.5) over an SSH reverse tunnel.

Alice's analysis made four brokered steps, all finished:
1. `show ip interface brief`
2. `show ip route`
3. `subnet_calculator` on 10.0.0.0/20
4. `reachability_analyze` from the next address on the up interface to 8.8.8.8, tcp/443

Results:
- The engine parsed the live Genie output. Path: `poc-1kv` → GigabitEthernet1 → 10.0.0.1 (unmanaged). Verdict INDETERMINATE, operationally supported, `next_hops_outside_evidence: ['10.0.0.1']`, with the configuration limitation stated.
- Completed, 5 model calls, 35,020 input tokens.
- Receipt verified and acknowledged. Audit: 16 records, valid chain. 106 s.
- The first attempt was refused at the Border with `request_exceeds_grant`: the lab grant's `max_devices: 2` was smaller than the three resources. The lab grant was raised to 4.
- Evidence is under `~/.local/share/netclaw/spec261-20261219/` (0600). It contains no key or password. The device credential on the VM was shredded.
