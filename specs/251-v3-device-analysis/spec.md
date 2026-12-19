# Spec 251: contract v3 device-centric and cross-integration analyses (issue #472: AC28 in part) — 2.1.28

#472 stays open. Until now every protected device read allowed exactly one command, `show version`. A v3 analysis may now read an IOS-XE device with a fixed set of read-only show commands, and one analysis may combine that device read with the summary calculator. v1/v2 and the named-device path are unchanged, byte for byte.

- FR-1 (commands): `protected_analysis.V3_SHOW_COMMANDS` = `show access-lists`, `show cdp neighbors`, `show interfaces`, `show inventory`, `show ip arp`, `show ip interface brief`, `show ip protocols`, `show ip route`, `show version`. Exact strings without arguments; nothing that prints configuration, keys or secrets (no running/startup config, `show tech`, pipes). A different command is refused with `command_not_allowed` before the ledger claims the step. One attempt, timeout 1–120 s.
- FR-2 (adapter): a separate pinned pair, `scripts/protected-analysis-tool-broker.py` and `scripts/lib/protected_pyats_analysis.py`, reuses the v1 adapter (`protected_pyats`) unchanged and replaces only the command check. Each step runs in its own one-operation child. The runtime's `pyats` config gains an optional `analysis_adapter_sha256`; without it a pyATS member offers no analyses.
- FR-3 (native build): the v3 adapter accepts exactly two Unicon 25.2 install manifests: the macOS arm64 one the v1 adapter pins, and Linux x86_64 (`adc8ac4e…`). They were compared: all 536 `.py` files byte-identical, the same 44 compiled modules built for x86_64.
- FR-4 (bindings): `analysis_binding(config)` defines what a runtime offers:
  - MCP calculator only (spec 249 values, unchanged);
  - device only (tool `pyats_run_show_command`, resource = the testbed's single device);
  - combined (both tools; resources = the device and `calculator`).
  - The device schema digest covers the v1 tool contract, the v3 adapter pins and the command set; the inventory revision covers the testbed and the command set. The combined runtime's digests bind both parts.
- FR-5 (runtime): a combined runtime (`hosted` + `pyats` + `mcp` + `relay_transport`) is valid for v3 only; v1/v2 refuse it (`analysis_only_runtime`). The executor dispatches each step by tool. The prompt lists the allowed commands when the device tool is in the analysis.
- FR-6 (one device per testbed): the resolved endpoint is pinned per device, so a v3 testbed names one IOS-XE device. Several devices need several members (or a later spec).
- Out of scope: other vendors and platforms, F5/ASA, multi-device testbeds, NetBox in v3.
