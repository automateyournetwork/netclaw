# Research: SONiC EdgeCore Edge Agent

## SONiC Container Model

SONiC runs network functions as Docker containers (bgp, swss, snmp, telemetry, and others) that communicate via a Redis state database and the Switch Abstraction Interface (SAI). Additional containers can be introduced, subject to resource and privilege constraints.

EdgeCore ships and supports SONiC images for its open networking switches. Community SONiC and vendor-supported builds differ in exact container layout and management tooling.

SONiC feature containers are baked into the NOS image and registered in CONFIG_DB. Operators enable them with `config feature`. A third-party container that is not registered that way can still be loaded with `docker load` and started with `docker run`, which is how lab images are commonly updated on a live switch. Persistence across a NOS upgrade is weaker unless the container is installed as a SONiC Application Extension (`sonic-package-manager`) or a vendor wrapper such as Dell TPCM. Those managers are not present on every community or EdgeCore image.

## Comparison to CatClaw (Catalyst IOx)

| Aspect | CatClaw (Catalyst) | SONiC Edge (this work) |
|--------|--------------------|------------------------|
| Packaging | IOx app (`netclaw_edge`) | Plain Docker container plus host collector |
| Model location | External | External |
| Install target | Switch SSD via IOx | Switch Docker runtime |
| Validation | Lab on C9300 | Not yet validated on EdgeCore hardware |
| Privileges | IOx sandbox | Collector on the host; container unprivileged, read-only snapshot mount |

## Decisions

1. **Packaging: plain Docker, not a feature container.** A feature container or Application Extension would survive NOS upgrades more cleanly, but it would also require a SONiC packaging format and a manager that community and EdgeCore images do not share. Lab install on a running switch can load a container without rebuilding the NOS. The docs state that a NOS upgrade may drop the container.
2. **Local reads: host collector, not a privileged container.** The collector runs a fixed allow list of `show` commands and one STATE_DB `HGETALL`. The container mounts the snapshot read-only and holds no switch credential. This matches the AristaClaw split of host collector and unprivileged app.
3. **Resource envelope (starting point, not measured on hardware):** 512 MB RAM, 1 CPU, read-only root, no capabilities. The model is not on the switch, so the container does not need CatClaw's 2 GB IOx pool.
4. **Persistence:** systemd units restart the collector and container. Survival across reload or NOS upgrade is not claimed.
5. **Security:** read-only by default. Write HTTP methods return 403 and are audited. The model key, if supplied, lives in a 0600 file and is never returned by the API.

## Open Questions

1. Spec number 300 still needs maintainer reservation.
2. Whether a later release should wrap this container as a SONiC Application Extension once a target image is chosen.
3. Measured CPU, memory, and disk on a physical EdgeCore switch.
4. Whether reload keeps the systemd units on the target image.

## References

- Existing CatClaw docs and `scripts/catclaw-install.sh`
- AristaClaw host collector and unprivileged container (`docs/aristaclaw/README.md`)
- SONiC container architecture (community documentation)
- SONiC Application Extension HLD (`sonic-package-manager`)
- EdgeCore SONiC distribution notes
