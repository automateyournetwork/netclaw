# Design rationale

The [Studio HUD](../../docs/WORKFLOW-HUD.md) already verifies historical reports and protects reads. The editor needs separate authorization because a save changes the library and a live run can contact devices. A session-bound review identifies the exact request the operator approved. A browser must never provide CLI arguments, file paths or runtime credentials.

The [operations registry](../../scripts/workflow_studio/registry.py) enforces 1–15 operations followed by one private report, unique earlier dependencies, a status gate for device reads and typed inputs. Reuse these rules. Local computations still need their reviewed provider installed. The [Composer](../../scripts/workflow_studio/composer.py) pins source bindings and version history. The [direct command](../../scripts/workflow_studio/delivery.py) already binds a run to the saved definition and its GAIT evaluation. Keep both mechanisms authoritative.
