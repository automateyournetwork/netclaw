# Spec 249: protected contract v3, one approved multi-step analysis (issue #472: AC2, AC8, AC15, AC21, AC22) — 2.1.26

#472 stays open. Contract v1/v2 approve one exact tool call and two model calls. v3 approves an **analysis**: a task, the read-only tools and resources the agent may use, and a budget. The model chooses each call's arguments. Every call is checked before it runs, and the analysis stops, without replay, on any refusal or uncertain outcome. v1/v2 behave exactly as before. v3 is opt-in: nothing issues it unless the operator's Border does.

- FR-1 (schemas): `protected_analysis.py` defines `netclaw.execution.approval.v3`, `result.v3` and `ack.v3`. `protected_contract.validate_payload` dispatches only these three ids to it. Signatures cover the schema id (`netclaw.r02/<schema>\0<body>`), so a v3 approval can never verify as v1/v2, or the reverse.
- FR-2 (approval): `principal border member model_profile analysis limits grant change_request_ref`, plus id, nonce, issue time and review digest.
  - `analysis` = `{task (1-2000 chars, no control chars), tools (sorted, unique, 1-4 read-only tools), resources (sorted, unique, ≤256), tool_schema_sha256, endpoint_sha256, inventory_revision}`.
  - `limits` = the ten `V3_LIMITS` fields. Model calls are 2-65 and at most tool calls + 1; tool calls are 1-64; output, tokens, wall time and devices are under structural caps.
  - Expiry is within the wall limit. `grant = {grant_id, grant_sha256}`.
  - The principal must be a named local account (owner or operator), never the open-lab operator or a bare device key.
  - The model must be a hosted profile (no Ollama). Writes are refused (`change_request_ref` must be null).
- FR-3 (Border policy): `AnalysisAuthority` binds an analysis to a live spec 240 grant before it is signed. The grant must exist, belong to this user, be unexpired and unrevoked, and name this member as its agent. Tools and resources must sit inside the grant. Limits must sit inside both the operator ceilings (`config/enterprise-budgets.json`) and the grant. The analysis runs in a child session whose budget is carved from the grant's.
- FR-4 (per-step authority): before **every** tool step, `authorize_step` checks liveness, scope, and the tool-call and device budget. Before every model call, `authorize_model` checks liveness and that model calls remain. After every model call, `charge_model` charges its real token usage; missing usage is refused. The first breach latches the budget. Each decision is appended to the hash-chained audit log with user, grant, session, parent session, tool and resource.
- FR-5 (member ledger): `StepLedger` (durable SQLite, `synchronous=FULL`) claims each step before it starts. A step that started and never finished is **unknown**: no later step of that analysis starts, including after a restart, and the same tool and arguments never run twice. A step the Border refused before it started is recorded as refused, not unknown.
- FR-6 (broker): `AnalysisBroker` runs, in order: the tool is in the analysis; the tool's fixed argument policy (the same one v1 applies); the resource is in the analysis; durable claim; the Border's per-step gate; the read; durable finish. A policy refusal is answered to the model; a Border refusal stops the analysis and becomes its outcome.
- FR-7 (executor, v3 only):
  - `DockerExecutor.run(..., model_gate=)` requires the hosted MCP runtime, the OpenClaw harness and the model gate; v3 with Ollama, Hermes, the HA cluster path or no model gate is refused.
  - The agent sees only the analysis's tools.
  - The prompt is the signed task, framed so that tool output is data and never instructions.
  - The relay accepts only the analysis's tools with an argument object.
  - Each step's evidence is kept under `tool/step-NN`.
  - The result carries the step ledger and usage. An unknown step makes the outcome unknown; a Border refusal is reported by its own code.
- FR-8 (inference fence): `InferenceFence.claim(..., maximum=N, steps_finished=k)`: up to N calls, and call k+1 only after k tool calls were answered (with evidence or a definite refusal). The relay asks the Border before dispatch and charges after a known outcome. A budget breach withholds the response from the agent.
- FR-9 (guard): `ProviderFence` and `protected-guard.py` accept a call limit of 2-65 for hosted providers (the local Ollama guard stays at 2). The executor starts the guard with the signed `max_inference_calls`, and inspection requires that exact value.
- FR-10 (MCP binding): `invoke_mcp(..., policy_selection=True)` keeps the binding's server, tool, schema and source pins, and checks arguments against the tool's policy per call instead of one frozen selection. `inventory_revision` for v3 is `policy_revision(binding)`. Not with the HA path.
- FR-11: `labs/foundry/qualify_member.py analysis --scenario chain|revoke|budget|tokens|unknown` drives the production executor with an in-process `AnalysisAuthority` acting as the Border.

Not delivered here (spec 250 and later): the Border service (`prepare`/`decision`/receipts, persistence of grants and sessions), HUD screens for grants and analyses, Entra principals, concurrent users, conversations, sub-agents, memory and discovery namespaces, MCP kinds other than `subnet_summary` and NetBox reads, and the HA cluster path for v3.
