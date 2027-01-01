# Research: SONiC EdgeCore Edge Agent

## SONiC Container Model

SONiC runs network functions as Docker containers (bgp, swss, snmp, telemetry, etc.) that communicate via a Redis state database and the Switch Abstraction Interface (SAI). Additional containers can be introduced, subject to resource and privilege constraints.

EdgeCore ships and supports SONiC images for its open networking switches. Community SONiC and vendor-supported builds differ in exact container layout and management tooling.

## Comparison to CatClaw (Catalyst IOx)

| Aspect | CatClaw (Catalyst) | Proposed SONiC Edge |
|--------|--------------------|---------------------|
| Packaging | IOx app (`netclaw_edge`) | Docker container |
| Model location | External | External |
| Install target | Switch SSD via IOx | Switch Docker runtime |
| Validation | Lab on C9300 | Not yet validated |
| Privileges | IOx sandbox | Docker + host mounts (TBD) |

## Open Questions

1. Preferred packaging: plain Docker vs. SONiC feature container conventions?
2. How does the agent discover and talk to local state (Redis, CLI, gNMI/REST)?
3. Resource envelope on typical EdgeCore SONiC platforms?
4. Persistence across switch reload?
5. Security model for host mounts and privileged operations?

## References

- Existing CatClaw docs and `scripts/catclaw-install.sh`
- SONiC container architecture (community documentation)
- EdgeCore SONiC distribution notes
