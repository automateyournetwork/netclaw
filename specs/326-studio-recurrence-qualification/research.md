# Operational findings

OpenClaw owns dispatch. With the lab defaults two simultaneous triggers ran sequentially. With two workers, both commands could be alive before either had stored a result. A lock that protects only the claim permits a second scheduled writer to contend for the database during the first workflow. The worker lock covers that interval and the subsequent evidence checks. A manual command or another operator is outside its scope.

During a live dispatch, the gateway can still advertise the current trigger as the next run. A schedule may retain yesterday's verified report until the new slot is claimed. Interpret report links by UTC slot. Use history and GAIT to reconcile a claim with no confirmed result.

The lab's CML Personal license declined API-token creation. Its interactive login lasted 24 hours. A two-day test that shuts down between slots needs a refreshed session that covers the second boot, collection and shutdown. A readiness failure is a blocked observation.
