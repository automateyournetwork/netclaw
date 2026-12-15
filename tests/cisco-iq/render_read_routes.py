#!/usr/bin/env python3
"""Render references/api-coverage.md from fixtures/api-read-routes.json (spec 223). Stdlib only."""
import json
import sys
from collections import defaultdict
from pathlib import Path

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "api-read-routes.json"


def render(data: dict) -> str:
    routes = data["routes"]
    out = [
        "# Cisco IQ documented reads and MCP routes (spec 223)",
        "",
        f"Generated from the seven Cisco IQ OpenAPI specs (fetched {data['fetched']}) by "
        "`tests/cisco-iq/render_read_routes.py`. Do not edit by hand.",
        "",
        "**Documented, not live-verified.** A route here is a candidate. `describe` must confirm it, and "
        "the key owner's permissions decide whether it returns rows. No full-coverage claim can be made "
        "until a live run checks each route.",
        "",
        "Route kinds:",
        "",
        "- `root`: a `list:` action; candidate `query` root.",
        "- `expand`: a relationship sub-collection; expand it from the parent root.",
        "- `record`: a single-record read; use an `id ==` filter on the root.",
        "- `gap`: no MCP route. Report it and never read it another way.",
        "",
    ]
    by_ns = defaultdict(list)
    for r in routes:
        by_ns[r["namespace"]].append(r)
    total = defaultdict(int)
    for r in routes:
        total[r["route"]] += 1
    out.append(f"Totals: {len(routes)} reads: " + ", ".join(f"{total[k]} {k}" for k in ("root", "expand", "record", "gap")) + ".")
    out.append("")
    for ns in sorted(by_ns):
        rows = by_ns[ns]
        roots = sorted({r["target"] for r in rows if r["route"] == "root"})
        expands = sorted({r["target"] for r in rows if r["route"] == "expand"})
        gaps = [r for r in rows if r["route"] == "gap"]
        out.append(f"## {ns}")
        out.append("")
        out.append(f"{len(rows)} reads. Roots: " + (", ".join(f"`{t}`" for t in roots) or "none") + ".")
        out.append("")
        if expands:
            out.append("Relationship sub-collections: " + ", ".join(f"`{t}`" for t in expands) + ".")
            out.append("")
        if gaps:
            out.append("Gaps:")
            out.append("")
            for g in gaps:
                acts = ", ".join(f"`{a}`" for a in g["actions"]) or "no action declared"
                out.append(f"- `{g['method']} {g['path']}` ({acts})")
            out.append("")
    return "\n".join(out).rstrip() + "\n"


if __name__ == "__main__":
    sys.stdout.write(render(json.loads(FIXTURE.read_text())))
