#!/usr/bin/env python3
"""Regenerate tests/cisco-iq/fixtures/api-read-routes.json from the five Cisco IQ OpenAPI specs (spec 223).

Maintenance tool, not part of the offline suite. Needs PyYAML. Download the specs first
(unauthenticated, no key):

    for n in assessment asset iam product system; do
      curl -fsS -o "$DIR/iq-$n.yaml" "https://iq.cisco.com/model/openapi/en/iq-$n.openapi-en.yaml"
    done
    git show 8ea69773214946702dbad7c20e22e6641bd04abc:tests/cisco-iq/fixtures/api-read-routes.json > "$DIR/previous.json"
    python3 tests/cisco-iq/extract_read_routes.py "$DIR" 2026-12-16

For every documented read (GET/HEAD operation) it records the operation's declared `x-actions`
and how NetClaw can reach it through the MCP `query` tool:

- `root`: a `list:<ns>.<entity>` action. Candidate query root `entity:<ns>.<entity>`; describe first.
- `expand`: a relationship sub-collection (`/{id}/<relationship>`, declared with the parent's
  `read:` action). Reach it by expanding the relationship from the parent root.
- `record`: a single-record read (`read:` action). Reach it with an `id ==` filter on the root.
- `gap`: anything else (no list/read action, object storage, file content). NetClaw has no route.

Nothing here proves the MCP server accepts a route. That needs `describe` and a live read.
"""
import hashlib
import json
import re
import sys
from pathlib import Path

import yaml  # maintenance-only dependency

URL = "https://iq.cisco.com/model/openapi/en/iq-{}.openapi-en.yaml"
NAMES = ("assessment", "asset", "iam", "product", "system")
READ = ("get", "head")


def classify(path: str, actions: list[str]) -> tuple[str, str | None]:
    lists = [a.split(":", 1)[1] for a in actions if a.startswith("list:")]
    reads = [a.split(":", 1)[1] for a in actions if a.startswith("read:")]
    rel = re.fullmatch(r".*/\{id\}/([A-Za-z]+)", path)
    if rel and reads:  # sub-collections declare the parent's read action
        return "expand", f"entity:{reads[0]} -> {rel.group(1)}"
    if lists:
        return "root", f"entity:{lists[0]}"
    if reads:
        return "record", f"entity:{reads[0]}"
    return "gap", None


def main(directory: str, fetched: str) -> int:
    files, routes = {}, []
    for name in NAMES:
        raw = (Path(directory) / f"iq-{name}.yaml").read_bytes()
        files[name] = {"url": URL.format(name), "sha256": hashlib.sha256(raw).hexdigest()}
        doc = yaml.safe_load(raw)
        for path, item in sorted((doc.get("paths") or {}).items()):
            for method, op in item.items():
                if method not in READ or not isinstance(op, dict):
                    continue
                actions = [a for a in (op.get("x-actions") or []) if isinstance(a, str)]
                kind, target = classify(path, actions)
                routes.append({"namespace": name, "method": method.upper(), "path": path,
                               "operationId": op.get("operationId"), "actions": actions,
                               "route": kind, "target": target})
    # Preserve only the difference from the pinned v2.1.7 snapshot in this same fixture.
    previous = (Path(directory) / "previous.json").read_bytes()
    if hashlib.sha256(previous).hexdigest() != "c15ed9715639986810a4228a8b38e7c529c98679522405211aa2c520da3e9b5d":
        raise ValueError("Expected the original v2.1.7 read snapshot")
    prior = json.loads(previous)

    def identity(row):
        return row["namespace"], row["method"], row["path"]

    old = {identity(row): row for row in prior["routes"]}
    new = {identity(row): row for row in routes}
    if len(routes) != len(new) or any(new[k] != old[k] for k in new.keys() & old.keys()):
        raise ValueError("Review duplicate operations or changed routes before updating the snapshot")
    out = {
        "comparison": {
            "baseline": prior["fetched"], "historical_total": len(old),
            "added": [list(k) for k in sorted(new.keys() - old.keys())],
            "historical_only": [old[k] for k in sorted(old.keys() - new.keys())],
        },
        "_comment": "Derived from the Cisco IQ OpenAPI specs by tests/cisco-iq/extract_read_routes.py. "
                    "Documented reads and their candidate MCP routes. Do not edit by hand.",
        "fetched": fetched, "files": files, "routes": routes,
    }
    target = Path(__file__).resolve().parent / "fixtures" / "api-read-routes.json"
    target.write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
    print(f"wrote {target}: {len(routes)} reads")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
