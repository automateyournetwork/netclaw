# Plan

1. `netscaler.py`: resource allowlist, Device from nsip and route, virtual servers in the BIG-IP virtual shape, ACLs, management access, HA.
2. Engine: `_build_netscaler`; port-aware VIP choice (`_pick_vip`); `td<n>` contexts; ACLs and management access on arrival; content-switching limitation; source-translation wording; a disabled virtual server blocks.
3. `nitro_getter`, `collect_netscaler`; CLI and server; configuration keys.
4. Tests on NITRO-shaped fixtures, live IOS regression, docs, release 2.1.51.

## Tasks
- [x] Model
- [x] Engine
- [x] Collection and wiring
- [x] Tests, docs, release
