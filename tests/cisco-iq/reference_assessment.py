"""Reference evaluator for the cisco-iq evidence rules (spec 224). Test code, not a runtime component.

Executes `references/assessment-evidence.md` so the rules are proven consistent: visibility,
completeness and evaluation are separate; ERROR and empty results are not evidence; PASS supports
only its own check; the requested set is the denominator. Stdlib only.
"""
EVALUATED = {"PASS", "FAIL", "WARNING", "NOT_APPLICABLE"}


def assess(requested, resolution, findings, complete, check, effective_tier=None):
    """Return {device: state} plus a reconciled summary.

    requested:      device names (duplicates allowed; counted once)
    resolution:     {device: asset id | "ambiguous" | "not_found"}
    findings:       [{"asset": id, "procedure": check id, "result": ...}]
    complete:       {asset id: bool} - every page and nested page read
    check:          the check (procedure id) the question is about
    effective_tier: {asset id: tier or None}; None hides every finding
    """
    effective_tier = effective_tier or {}
    devices = list(dict.fromkeys(requested))
    out = {}
    for d in devices:
        aid = resolution.get(d, "not_found")
        if aid in ("ambiguous", "not_found"):
            out[d] = ("B", aid)
            continue
        if not complete.get(aid, False):
            out[d] = ("C", "incomplete read")
            continue
        if aid in effective_tier and effective_tier[aid] is None:
            out[d] = ("C", "effective tier null: findings hidden")
            continue
        results = {f["result"] for f in findings if f["asset"] == aid and f["procedure"] == check}
        if results & EVALUATED:
            out[d] = ("A", ",".join(sorted(results & EVALUATED)))
        elif "ERROR" in results:
            out[d] = ("C", "ERROR only: not evaluated")
        else:
            out[d] = ("C", "no evaluation evidence for the check")
    summary = {"requested": len(devices), "A": 0, "B": 0, "C": 0}
    for state, _ in out.values():
        summary[state] += 1
    return out, summary
