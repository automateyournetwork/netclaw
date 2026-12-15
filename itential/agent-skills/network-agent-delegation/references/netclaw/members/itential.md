# NetClaw member: itential (Itential)

Answers questions about the Itential Platform this agent runs on: health, adapters, applications, workflows, jobs, devices, gateway services and FlowAI. Reached only through the Border's delegate tool on cluster `NetClaw`,
with `member` set to `itential`.

## Read capabilities (use these)

| Capability | What the member does with it |
|---|---|
| `documentation` | Use this skill to survey and catalog an Itential platform — when someone wants to know what's on their platform, document global assets (workflows, templates, LCM models, golden config, OM automations) that are NOT inside a named project, group them into logi… |
| `explore` | Use this skill whenever someone wants to connect to an Itential platform and browse, inspect, or discover what's there — without starting a formal delivery. |
| `flowagent-to-spec` | Convert a FlowAgent into a deterministic workflow spec. |
| `gateway4-to-gateway5` | Assess how ready an environment is to move from Itential Automation Gateway 4 (IAG4) to Gateway 5 (IAG5). |
| `itential-automation` | Itential Automation Platform (IAP) — network automation orchestration, device configuration management, compliance enforcement, workflow execution, golden config, lifecycle management, and gateway services via 65+ MCP tools. |
| `jst-to-code` | Use this skill to convert Itential transformation documents (JSTs, .jst.json) into single-file Python for the Run Code workflow task. |
| `project-to-spec` | Use this skill when a user names a specific existing Itential project and wants it documented — reverse-engineered into a requirements spec and solution design. |
| `solution-arch-agent` | Use this skill when someone has approved requirements (a customer-spec.md) and needs to assess platform feasibility or produce a solution design. |
| `spec-agent` | Use this skill to start any new automation delivery — when someone wants to automate something, build a new use case, figure out requirements, write up an HLD, or kick off a project on the Itential Platform. |

## Write capabilities (never use)

The Border refuses these with `denied` until an approval step exists. Do not delegate them,
and do not rephrase a change as a read to get past the refusal.

- `admin-config`
- `admin-platform`
- `builder-agent`
- `flowagent`
- `flowagent-skill-builder`
- `iag`
- `itential-devices`
- `itential-golden-config`
- `itential-inventory`
- `itential-json-forms`
- `itential-lcm`
- `itential-mop`
- `operator`
- `qa-agent`
