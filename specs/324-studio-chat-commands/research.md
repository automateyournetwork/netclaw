# Design decisions

The installed OpenClaw gateway supplies webchat channel, authorization, scopes, agent identity and session information to a registered command. Its TUI client can send a chat message through the gateway and observe the final reply. Registering direct commands allows the same verified Markdown to reach chat without a second model rendering pass.

A separate model-assisted route already exists. Its measured counters and reply checks are useful for prior runs. A direct plugin request has neither a model reply to score nor a model usage trace. The timeline groups those runs separately and the usage importer refuses to attach a model trace. Comparisons retain per-metric pair counts.

A successful evaluation and a successful workspace turn are distinct events. The saved evaluation can survive a later chat logging failure. The recovery flow checks history before another action. The command challenge binds the displayed result to this invocation. It cannot deduplicate a new message submitted later by the user.

The latest selection can change between messages. Reuse the same saved version and verify the run IDs before and after a comparison when scheduled jobs can add records. Historical performance evidence and newly observed controller state have different scopes.
