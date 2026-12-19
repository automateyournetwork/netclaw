# Research

- **Confirmed only.** A recommendation built on a guessed cause is worse than none. Placing the call after the stale-evidence step means stale analyses, whose root causes became hypotheses, produce nothing. An unmanaged next hop is not a root cause, so it produces nothing either.
- **The prefix comes from evidence.** The host /32 would work but is rarely what an engineer wants, and a guessed /24 can be wrong. The owning device's connected network is authoritative. A covering managed route is the next best choice, and its source is shown.
- **The next hop must not recreate the problem.** A neighbor that sends the destination straight back would loop, and a neighbor inside an observed loop is part of the problem, so both are excluded.
- **The mechanism follows what is already deployed.** If both sides already run OSPF, adding a static route hides the real fault (a missing advertisement). Otherwise a static route is the minimal change. Route leaking is named, but leaking itself is not evaluated yet (AC19).
- **Live.** Read-only routers with a real routing fault are not available (both the workshop CSR and the DevNet always-on IOS-XE have default routes, and devices are never configured). Positive cases are therefore qualified on fixtures. Live checks confirm that nothing is invented when a path leaves the evidence or is delivered.
