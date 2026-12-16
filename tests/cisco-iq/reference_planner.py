"""Reference planner for the cisco-iq planning rules (spec 223). Test code, not a runtime component.

It executes `workspace/skills/cisco-iq/references/query-planning.md` against a synthetic contract, so
the written rules are shown to be executable and consistent: equivalent-path fallback, the 3-path
bound with no cycles, FORBIDDEN as terminal, a ledger whose denominator is the requested set, and
identity joins that never use hostname alone. Stdlib only.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

MAX_PATHS = 3


class Problem(Exception):
    def __init__(self, code: str, at: str = ""):
        super().__init__(code)
        self.code, self.at = code, at


@dataclass
class SyntheticContract:
    """A tiny Cisco IQ: roots with records, relationships and per-path switches.

    records:      {root: {id: record}}
    references:   {(parent_root, rel): target_root}; a parent record holds `rel` as a list of ids
    back_refs:    {(target_root, rel): field}; a target record's field holding the parent id
    expandable / reference_readable / inverse_filterable: sets of (parent_root, rel) enabling each path
    forbidden:    roots the key owner may not read
    """
    records: dict
    references: dict
    back_refs: dict = field(default_factory=dict)
    expandable: set = field(default_factory=set)
    reference_readable: set = field(default_factory=set)
    inverse_filterable: set = field(default_factory=set)
    forbidden: set = field(default_factory=set)
    calls: list = field(default_factory=list)

    def _read(self, root: str, ids=None, where=None):
        self.calls.append((root, tuple(sorted(ids)) if ids else None, where))
        if root in self.forbidden:
            raise Problem("FORBIDDEN")
        rows = self.records.get(root, {})
        out = [r for i, r in sorted(rows.items()) if ids is None or i in ids]
        if where:
            k, vals = where
            out = [r for r in out if r.get(k) in vals]
        return out

    def expand(self, parent_root, parent_ids, rel):
        if (parent_root, rel) not in self.expandable:
            raise Problem("VALIDATION_FAILED", f"/expand/{rel}")
        target = self.references[(parent_root, rel)]
        if target in self.forbidden:
            raise Problem("FORBIDDEN")
        parents = self._read(parent_root, parent_ids)
        tgt = self.records.get(target, {})
        return {p["id"]: [tgt[i] for i in p.get(rel, []) if i in tgt] for p in parents}

    def reference_read(self, parent_root, parent_ids, rel):
        if (parent_root, rel) not in self.reference_readable:
            raise Problem("VALIDATION_FAILED", f"/filter/{rel}")
        parents = self._read(parent_root, parent_ids)
        target = self.references[(parent_root, rel)]
        wanted = {i for p in parents for i in p.get(rel, [])}
        rows = {r["id"]: r for r in self._read(target, wanted)} if wanted else {}
        return {p["id"]: [rows[i] for i in p.get(rel, []) if i in rows] for p in parents}

    def inverse_filter(self, parent_root, parent_ids, rel):
        if (parent_root, rel) not in self.inverse_filterable:
            raise Problem("VALIDATION_FAILED", "/filter")
        target = self.references[(parent_root, rel)]
        back = self.back_refs[(target, rel)]
        rows = self._read(target, where=(back, set(parent_ids)))
        out = {pid: [] for pid in parent_ids}
        for r in rows:
            out[r[back]].append(r)
        return {k: sorted(v, key=lambda r: r["id"]) for k, v in out.items()}


PATHS = ("expand", "reference_read", "inverse_filter")


@dataclass
class Ledger:
    requested: list
    facts: dict = field(default_factory=dict)
    sources: dict = field(default_factory=dict)
    unresolved: dict = field(default_factory=dict)
    paths_tried: dict = field(default_factory=dict)
    retrieved_at: str = ""
    freshness: str = "unknown"

    @property
    def covered(self) -> list:
        return [r for r in self.requested if r not in self.unresolved and r in self.facts]


def resolve_related(contract: SyntheticContract, parent_root: str, parent_ids: list, rel: str,
                    order=PATHS) -> Ledger:
    """Resolve one fact (the related records under `rel`) for every requested parent."""
    ledger = Ledger(requested=list(dict.fromkeys(parent_ids)))
    ledger.retrieved_at = datetime.now(timezone.utc).isoformat()
    tried: list = []
    for name in order[:MAX_PATHS]:
        if name in tried:  # never the same path twice
            continue
        tried.append(name)
        try:
            result = getattr(contract, name)(parent_root, ledger.requested, rel)
        except Problem as p:
            if p.code == "FORBIDDEN":  # terminal: no alternative path
                for r in ledger.requested:
                    ledger.unresolved[r] = "forbidden"
                break
            continue
        for r in ledger.requested:
            if r not in result:
                ledger.unresolved[r] = "not_visible"
                continue
            ledger.facts[r] = sorted(x["id"] for x in result[r])
            ledger.sources[r] = [f"{parent_root}/{r} -[{rel} via {name}]-> {x['id']}" for x in result[r]]
        break
    else:
        for r in ledger.requested:
            ledger.unresolved.setdefault(r, "no_path")
    if not ledger.facts and not ledger.unresolved:
        for r in ledger.requested:
            ledger.unresolved[r] = "no_path"
    ledger.paths_tried[rel] = tried
    return ledger


def join_population(inventory: list[dict], assets: list[dict]) -> dict:
    """Use a full physical natural key or the virtual device identifier. Treat candidates as ambiguous."""
    out = {}
    for dev in inventory:
        serial, vendor = (dev.get("serial") or "").upper(), (dev.get("vendor") or "").lower()
        by_serial = [a for a in assets if serial and (a.get("serial") or "").upper() == serial
                     and (a.get("vendor") or "").lower() == vendor]
        if dev.get("deviceIdentifier"):
            exact = [a for a in assets if a.get("deviceIdentifier") == dev["deviceIdentifier"]]
        else:
            exact = [a for a in by_serial if dev.get("model") and a.get("model") == dev["model"]]
        if len(exact) == 1 and exact[0].get("id"):
            out[dev["name"]] = exact[0]["id"]
        elif exact or by_serial or any(dev.get("hostname") and a.get("hostname") == dev["hostname"] for a in assets):
            out[dev["name"]] = "ambiguous"
        else:
            out[dev["name"]] = "not_found"
    return out
