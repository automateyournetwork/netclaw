# Implementation plan

Extend the existing OpenClaw plugin. Parse a bounded positional grammar in JavaScript, pass validated arguments to an isolated Python program and project typed responses into private webchat. Keep registration available even when execution is disabled so the plugin can explain the opt-in.

Store up to twenty owner-only schedule records in the Studio directory. Serialize changes with a directory lock. Persist intent before adding a job through the authenticated gateway CLI. Match the issued job by ID, an immutable definition and target binding, fixed argument vector, clock, isolation and delivery policy. Recheck the current configuration and running job on each invocation. Disable dispatch locally before attempting removal.

Record a durable slot claim, release the management lock and use the direct engine entry point. Bind the schedule to the evaluation in the existing execution transaction. Reopen the exact run to verify the target and GAIT before linking its report in chat. Use the normal timeline, usage and comparison paths. Keep the native installation independent of Swamp.

Validate parsing, interrupted registration and execution, one-use inputs, timezone changes, result substitution and removals in isolated tests. Run both real clocks on the lab VM and cross-check provider evidence and model activity. Remove only the temporary jobs and restore the topology's initial power state.
