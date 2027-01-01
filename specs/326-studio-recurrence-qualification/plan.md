# Implementation plan

Use a private directory lock for scheduled workers. Acquire it before validating and claiming the occurrence, then hold it until the workflow has committed and GAIT and the registry have been updated. Keep the shorter schedule-management lock separate. Waiting workers must recheck opt-ins, schedule ownership, the original due time and the most recent claim. Refuse stale work at ten minutes. The gateway's command timeout includes waiting.

Project the gateway's running timestamp into the schedule's original time zone. Show a queued occurrence separately from a current claim. Mark any earlier receipt as belonging to the previous slot. Hide a stale next time during dispatch.

Use the Linux lab gateway and a six-router read-only composition. Match cron events, Studio reports, local GAIT, workspace turns, Swamp history and structured chat responses. Preserve a baseline before changing concurrency. Restore the gateway's original worker setting before recovery and daily tests. Guard power operations by the managed topology identity and available resources.
