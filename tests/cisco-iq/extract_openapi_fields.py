#!/usr/bin/env python3
"""Regenerate tests/cisco-iq/fixtures/openapi-fields.json from the Cisco IQ OpenAPI specs (spec 214).

Maintenance tool, not part of the offline suite. Needs PyYAML. Download the five specs first
(unauthenticated, no key, as of 2026-12-16):

    for n in assessment asset iam product system; do
      curl -fsS -o "$DIR/iq-$n.yaml" "https://iq.cisco.com/model/openapi/en/iq-$n.openapi-en.yaml"
    done
    python3 tests/cisco-iq/extract_openapi_fields.py "$DIR" 2026-12-16

The fixture holds only field names, enum values, entity names and file hashes: enough for the
offline tests to check that every field the cisco-iq skill uses is published, without vendoring
the 3 MB of YAML.
"""
import hashlib
import json
import sys
from pathlib import Path


URL = "https://iq.cisco.com/model/openapi/en/iq-{}.openapi-en.yaml"
NAMES = ("assessment", "asset", "iam", "product", "system")
# Components that more than one spec declares with different relationship annotations (spec 226, C1).
VARIANT_COMPONENTS = ("iam.EntitlementTierListResponse", "iam.FeatureAccessOverrideListResponse")
ENTITIES = {  # entity URN name -> component schema
    "assessment.finding": "assessment.Finding",
    "asset.physicalAsset": "asset.PhysicalAsset",
    "asset.virtualAsset": "asset.VirtualAsset",
    "iam.account": "iam.Account",
    "iam.coverageTemplate": "iam.CoverageTemplate",
    "iam.entitlementTier": "iam.EntitlementTier",
    "asset.coverage": "asset.Coverage",
    "asset.coverageSource": "asset.CoverageSource",
    "product.securityAdvisory": "product.SecurityAdvisory",
    "product.advisoryVulnerability": "product.AdvisoryVulnerability",
    "product.fieldNotice": "product.FieldNotice",
    "product.softwareEndOfLifeBulletin": "product.SoftwareEndOfLifeBulletin",
    "product.hardwareEndOfLifeBulletin": "product.HardwareEndOfLifeBulletin",
    "product.bug": "product.Bug",
    "product.knownExploitedVulnerability": "product.KnownExploitedVulnerability",
    "product.product": "product.Product",
    "system.procedureDef": "system.ProcedureDef",
}
TYPES = ("system.QueryRequest", "system.QueryResponse", "system.SecurityAdvisoryProcedureDetails",
         "system.FieldNoticeProcedureDetails", "system.BugProcedureDetails", "product.EndOfLifeSchedule",
         "assessment.SecurityAdvisoryDetails", "assessment.FieldNoticeDetails", "system.ExpandRelationship")
ENUMS = ("assessment.FindingResult", "assessment.FindingSeverity", "assessment.FindingType",
         "product.AdvisoryStatus", "product.AdvisorySeverity", "product.FieldNoticeImpactRating",
         "asset.CoverageStatus", "asset.CoverageLineStatus", "asset.SoftwareLifecycleResolution", "std.ErrorCode")


def list_actions(doc: dict) -> set:
    """Structural `x-actions` list actions of every operation (hyphenated namespaces included).

    Metadata only: a list action is not permission to call it, and read safety is never inferred
    from an action prefix.
    """
    found = set()
    for ops in (doc.get("paths") or {}).values():
        for op in (ops or {}).values():
            if isinstance(op, dict):
                found.update(a[len("list:"):] for a in op.get("x-actions") or [] if a.startswith("list:"))
    return found


def property_targets(prop) -> list | None:
    """Relationship targets of a property, on the property itself or on its array items."""
    if not isinstance(prop, dict):
        return None
    return prop.get("x-relationship-targets") or (prop.get("items") or {}).get("x-relationship-targets")


def merge_schemas(docs: list) -> tuple[dict, dict]:
    """Merge components of several specs, independent of their order (spec 226, C1).

    The first declaration of a name gives its properties; relationship targets are the union over
    every declaration, so a later spec that redeclares a component without annotations cannot hide
    them. Returns (schemas, variants) where variants[name][spec] = {field: targets} for names
    declared by more than one spec.
    """
    schemas, seen = {}, {}
    for spec, doc in docs:
        for key, value in (doc.get("components", {}).get("schemas") or {}).items():
            seen.setdefault(key, []).append((spec, value))
    variants = {}
    for key, decls in seen.items():
        merged = json.loads(json.dumps(decls[0][1]))
        props = merged.setdefault("properties", {}) if isinstance(merged, dict) else {}
        for _, value in decls:
            for field, prop in (value.get("properties") or {}).items():
                targets = property_targets(prop)
                if targets and isinstance(props.get(field), dict):
                    have = props[field].get("x-relationship-targets") or []
                    props[field]["x-relationship-targets"] = sorted(set(have) | set(targets))
                elif field not in props:
                    props[field] = prop
        schemas[key] = merged
        if len(decls) > 1:
            variants[key] = {spec: {f: property_targets(p) for f, p in sorted((v.get("properties") or {}).items())
                                    if property_targets(p)} for spec, v in decls}
    return schemas, variants


def main(directory: str, fetched: str) -> int:
    import yaml  # maintenance-only dependency
    files, actions, docs = {}, set(), []
    for name in NAMES:
        path = Path(directory) / f"iq-{name}.yaml"
        raw = path.read_bytes()
        files[name] = {"url": URL.format(name), "sha256": hashlib.sha256(raw).hexdigest()}
        doc = yaml.safe_load(raw)
        docs.append((name, doc))
        actions.update(list_actions(doc))
    schemas, variants = merge_schemas(docs)
    out = {
        "_comment": "Derived from the Cisco IQ OpenAPI specs by tests/cisco-iq/extract_openapi_fields.py. "
                    "Field names and enum values only. Do not edit by hand.",
        "fetched": fetched, "files": files,
        "listable_entities": sorted(actions),
        "relationship_variants": {k: variants[k] for k in VARIANT_COMPONENTS},
        "entities": {e: sorted((schemas[s].get("properties") or {})) for e, s in ENTITIES.items()},
        "relationships": {e: {f: p["x-relationship-targets"]
                              for f, p in sorted((schemas[s].get("properties") or {}).items())
                              if isinstance(p, dict) and p.get("x-relationship-targets")}
                          for e, s in [*ENTITIES.items(),
                                       ("system.securityAdvisoryProcedureDetails", "system.SecurityAdvisoryProcedureDetails"),
                                       ("system.fieldNoticeProcedureDetails", "system.FieldNoticeProcedureDetails"),
                                       ("system.bugProcedureDetails", "system.BugProcedureDetails")]},
        "types": {t: sorted((schemas[t].get("properties") or {})) for t in TYPES},
        "enums": {e: schemas[e]["enum"] for e in ENUMS},
        "procedure_detail_types": sorted(schemas["system.ProcedureDetails"]["discriminator"]["mapping"]),
        "finding_detail_types": sorted(schemas["assessment.FindingDetails"]["discriminator"]["mapping"]),
    }
    target = Path(__file__).resolve().parent / "fixtures" / "openapi-fields.json"
    target.parent.mkdir(exist_ok=True)
    target.write_text(json.dumps(out, indent=1, sort_keys=True) + "\n")
    print(f"wrote {target}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
