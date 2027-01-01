# Plan: SONiC EdgeCore Edge Agent

## Approach

1. **Draft alignment**
   Reserve a spec number and confirm scope with maintainers. Implementation of the lab packaging path proceeds on this branch so the draft PR can carry working code.

2. **Packaging**
   Produce a Docker image containing the NetClaw edge coordinator (health, read-only tools, external model settings). Build `linux/amd64` and `linux/arm64`. Keep the image small. Do not host a model on the switch.

3. **Install path**
   Guided script `scripts/sonic-edge/install.sh`:
   - Checks workstation prerequisites
   - Builds or reuses the image tarball for the switch CPU
   - Loads the image onto the SONiC switch
   - Starts the host collector and the container with constrained mounts and published health port
   - Reports `/healthz`
   - Supports `status` and `uninstall`

   On-switch helper: `deploy/sonic-edge/on-switch.sh` (`load`, `start`, `status`, `stop`, `uninstall`).

4. **Local interaction**
   A host collector runs a fixed list of read-only `show` commands and one STATE_DB read, then writes `snapshot.json`. The container serves that snapshot. Write HTTP calls are refused and logged. There is no configuration approval path in this release.

5. **Documentation and verification**
   Document lab-only status, resource limits, recovery steps, and differences between community SONiC and EdgeCore-supported builds. Require physical-hardware validation before any production claim.

## Packaging choice

Plain Docker plus systemd, not a SONiC feature container. Feature containers and `sonic-package-manager` packages are tied to SONiC image build and extension tooling that community and EdgeCore builds do not share. See [research.md](research.md).

## Constraints

- Must follow Spec Kit process and artifact checklist for any mergeable change
- Prefer read-only defaults
- Model stays external
- No credentials in the repository

## Risks

- SONiC container lifecycle and privilege model differ significantly from IOx
- Resource limits on switch platforms may be tight
- Persistence and reload behavior need hardware measurement
- Community vs. vendor SONiC builds may require conditional logic later
- A NOS upgrade can drop an unregistered container
