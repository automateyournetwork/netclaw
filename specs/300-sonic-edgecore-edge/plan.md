# Plan: SONiC EdgeCore Edge Agent

## Approach

1. **Draft alignment (this PR)**  
   Reserve a spec number and confirm scope with maintainers before implementation.

2. **Packaging**  
   Produce a Docker image containing the NetClaw edge agent (OpenClaw/Hermes runtime + selected skills). Keep the image small and read-only by default.

3. **Install path**  
   Add a guided script (or document an operator procedure) that:
   - Checks workstation prerequisites
   - Builds or pulls the image
   - Loads the image onto the SONiC switch
   - Starts the container with constrained mounts and network access
   - Reports a health endpoint

4. **Local interaction**  
   Define a minimal read-only interface to SONiC (CLI exec or state DB). Gate any write path behind existing approval/audit mechanisms.

5. **Documentation & verification**  
   Document lab-only status, resource limits, recovery steps, and differences between community SONiC and EdgeCore-supported builds. Require physical-hardware validation before any production claim.

## Constraints

- Must follow Spec Kit process and artifact checklist for any mergeable change
- Prefer read-only defaults
- Model stays external
- No credentials in the repository

## Risks

- SONiC container lifecycle and privilege model differ significantly from IOx
- Resource limits on switch platforms may be tight
- Persistence and reload behavior need explicit design
- Community vs. vendor SONiC builds may require conditional logic
