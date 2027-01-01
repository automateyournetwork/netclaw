# Spec 300: SONiC EdgeCore Edge Agent

**Status:** Draft. Number requires maintainer reservation
**Author:** NetworkNerd1337
**Related:** CatClaw (Catalyst IOx edge agent)

## Problem

CatClaw demonstrates that the NetClaw agent can run as a first-class application inside a switch OS (Cisco Catalyst 9300 via IOx). There is no equivalent path for SONiC-based switches, including EdgeCore hardware running community or EdgeCore-supported SONiC.

Operators of open networking platforms want the same pattern: the agent lives on the switch, the large model stays outside, and skills/MCP tools operate against the local NOS.

## Users

- Network engineers operating EdgeCore switches with SONiC
- Lab users testing NetClaw on whitebox / open NOS hardware
- Maintainers who want a second edge platform to validate the edge-agent packaging model

## Desired Behavior

1. A guided install path (similar to `scripts/catclaw-install.sh`) that can target a SONiC switch.
2. The NetClaw edge agent packaged as a Docker container that can be loaded and run alongside SONiC's existing containers.
3. Read-only by default; writes require explicit approval and are logged.
4. Model remains external (API key / provider chosen by the operator); the on-switch agent is the coordinator and tool runner.
5. Clear documentation of resource constraints, networking model, and lab-only status until validated on real hardware.

## Acceptance Criteria

- [ ] Spec number reserved with maintainers
- [x] Install script or documented procedure that can deploy the edge container to a SONiC host
- [x] Container starts, reaches a health endpoint, and can call at least one local SONiC interface (CLI or Redis/state) in read-only mode
- [x] Documentation covers EdgeCore + community SONiC differences, resource limits, and recovery
- [x] No production claims until validated on physical hardware
- [ ] Follows NetClaw artifact checklist for any new capability that is ultimately merged

## Out of Scope (this draft)

- Production qualification
- Automatic model hosting on the switch
- Changes to the core OpenClaw/Hermes runtime
- Support for non-EdgeCore SONiC platforms (can be a follow-on)
- Dashboard, change workflow, and on-switch chat against a live model
