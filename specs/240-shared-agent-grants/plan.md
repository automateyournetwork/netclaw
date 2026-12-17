# Plan
Stdlib-only module beside `enterprise_budget.py`, which it consumes. No enforcement code changed. Tests load the two modules through a synthetic package so the heavy `bgp` package initialisers are not imported. Persistence and contract wiring are deliberately deferred to a reviewed contract version.
