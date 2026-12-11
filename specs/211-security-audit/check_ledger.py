#!/usr/bin/env python3
"""Spec 211: every audit item has exactly one final state across triage/*.md summary tables."""
import re, sys, pathlib, collections
root = pathlib.Path(__file__).parent
STATES = ("ALREADY-FIXED", "FALSE-POSITIVE", "FIXED", "ACCEPTED", "DEFERRED")
expected = [f"F-{i:03d}" for i in range(1, 82)] + [f"C#{i}" for i in range(1, 32)] + ["App-D"]
found = collections.defaultdict(list)
for md in sorted((root / "triage").glob("[A-GZ]-*.md")):
    for line in md.read_text().splitlines():
        if not line.startswith("|") or "---" in line:
            continue
        cells = [c.strip() for c in line.strip("|").split("|")]
        if len(cells) < 3:
            continue
        idcell = cells[0]
        state = next((s for c in cells[1:4] for s in STATES if s in c.upper()), None)
        if not state:
            continue
        ids = re.findall(r"F-0\d\d", idcell)
        ids += ["C#" + n for n in re.findall(r"(?:C#|App\.? ?C ?#?|#)(\d+)", idcell) if not idcell.startswith("F-")]
        if re.search(r"App(endix)?\.? ?D", idcell):
            ids.append("App-D")
        for i in dict.fromkeys(ids):
            found[i].append((md.name, state))
missing = [e for e in expected if e not in found]
# The coordinator ledger (Z-*) resolves items that two clusters recorded differently.
for k, v in found.items():
    z = [x for x in v if x[0].startswith("Z-")]
    if z:
        found[k] = z
multi = {k: v for k, v in found.items() if len({s for _, s in v}) > 1}
counts = collections.Counter(v[0][1] for k, v in found.items() if k in expected)
print("states:", dict(counts), "total:", sum(counts.values()), "/", len(expected))
print("missing:", missing)
print("conflicting:", multi)
sys.exit(1 if missing or multi else 0)
