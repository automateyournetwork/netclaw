# Decisions

NetClaw already deploys workspace skills to both harnesses and selects a runtime home in scripts/runtime-selection.py. Use one skill plus a fixed Python entrypoint. The signed named workflow in spec 206 has a separate authority model and stays unchanged. Use NetClaw's segmented GAIT writer for each operation and use GAIT MCP to verify session logging in the chat runner.

The managed pyATS component supplies inventory and structured or raw summary output. The [pinned tool](https://github.com/automateyournetwork/pyATS_MCP/blob/35c2fbbe58835133cc71aa203d1ffc25b71e544e/pyats_mcp_server.py) returns JSON inside MCP content. Use a closed set of IOS XE shapes and reject incomplete evidence. [Swamp assertions](https://swamp-club.com/manual/reference/workflows) can evaluate counts without device access. Both [Hermes](https://hermesagent.com/docs/user-guide/features/cron) and [OpenClaw](https://docs.openclaw.ai/automation/cron-jobs/payloads) support scheduling independently.

## Pilot trade-offs

- The [CML 2.11 CLI endpoint](https://developer.cisco.com/docs/modeling-labs/cml-release-notes/) supports server-side Unicon/pyATS. Binding to existing node IDs keeps the test isolated without enabling SSH management. The static pyATS path uses its own inventory check.
- The original benchmark exposed two incorrect IDs in generated text. Use the retained Git event and exact tool result for usage attribution. The chat layer can still misquote identifiers. Keep a separate operator lookup.
- Each engine performs deterministic checks. Model calls occur in chat and can vary with logging, retries and provider cache behavior. The two workflows share a collector and do not compare orchestration frameworks.
