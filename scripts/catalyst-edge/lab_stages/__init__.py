"""Feature stages for scripts/catalyst-edge/catalyst_edge_features_lab.py (spec 9000). One module per stage; each defines STAGE (or build(env) -> STAGE).

STAGE = {"name": str, "order": int, "wait": int, "config": [IOS lines], "checks": [(show command, regex that must match, what it proves)],
         "rollback": [IOS lines], "needs": [stage names]}
Optional keys: "audit" [read-only show commands printed before applying], "best_effort" [config lines applied one by one; a rejection is
a warning, not a failure], "soft_checks" [3-tuples whose failure is a warning], "rollback_checks" [3-tuples whose regex must NOT match
after a rollback; default: the stage's own top-level config lines must be gone], "notes" [what was skipped and why].
Secrets appear only as <C9K_NAME> placeholders; the driver fills them from the private env at apply time and never prints them.
"""
