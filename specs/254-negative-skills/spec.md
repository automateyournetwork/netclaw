# Spec 254: negative sweep and workspace skills in authenticated execution (issue #472: AC16, AC18) — 2.1.31

#472 stays open.

- FR-1 (AC16, prompts): an injected task is carried verbatim as data. The model's attempts are each refused before any effect: a write tool, a disallowed show command, an ungranted memory write, another namespace's key, calls past the approved count. The approval stays the reviewed tools, resources and limits.
- FR-2 (AC16, UI restrictions): calling the Border directly, without the HUD, gains nothing the HUD would hide. Refused: ungranted tools, resources or members; limits over the grant; another user's grant; granting or amending as a non-owner; approving another user's analysis or a changed review; extra decision fields.
- FR-3 (AC16, MCP annotations): v3 tools are a fixed source list. A member catalog that advertises a write tool, or annotates one read-only, is refused at the Border. The owner cannot grant one.
- FR-4 (AC16, Code Mode): protected execution runs with Code Mode and tool search off. Runtime, filesystem, web, sessions, automation and nodes groups are denied, and no plugins are loaded. The relay refuses any call outside the analysis's tools, including sub-agent session tools.
- FR-5 (AC16, sub-agents and members): a sub-agent cannot delegate again or ask for more tool calls than its parent has left. A member asking for a tool, resource or binding the approval never covered is refused and audited.
- FR-6 (AC18): a hosted runtime may pin up to four existing workspace `SKILL.md` files (`analysis_skills`: path and sha256; names from their directories, sorted, unique). The v3 binding then names them (`skills`), and its tool schema digest covers their exact bytes, so the user's signed approval binds the skills. Every run re-reads and re-checks them; a changed byte refuses the run (`analysis_skill_changed`) before any model call. Their reviewed text is added to the analysis prompt, framed as context that authorizes nothing, for device analyses too. Without pinned skills every earlier binding value is unchanged. The HUD shows a binding's skills.
- Out of scope: skills executing code or adding tools; skills remain text context.
