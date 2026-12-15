#!/usr/bin/env python3
"""Regenerate tests/cisco-iq/fixtures/openapi-fields.json from the Cisco IQ OpenAPI specs (spec 214).

Maintenance tool, not part of the offline suite. Needs PyYAML. Download the five specs first
(unauthenticated, no key):

    for n in assessment asset product system iam; do
      curl -fsS -o "$DIR/iq-$n.yaml" "https://iq.cisco.com/model/openapi/en/iq-$n.openapi-en.yaml"
    done
    python3 tests/cisco-iq/extract_openapi_fields.py "$DIR" 2026-12-11

The fixture holds only field names, enum values, entity names and file hashes: enough for the
offline tests to check that every field the cisco-iq skill uses is published, without vendoring
the 3 MB of YAML.
"""
import hashlib
import json
import re
import sys
from pathlib import Path

import yaml  # maintenance-only dependency

URL = "https://iq.cisco.com/model/openapi/en/iq-{}.openapi-en.yaml"
NAMES = ("assessment", "asset", "product", "system", "iam")
ENTITIES = {  # entity URN name -> component schema
    "assessment.finding": "assessment.Finding",
    "asset.physicalAsset": "asset.PhysicalAsset",
    "asset.virtualAsset": "asset.VirtualAsset",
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


def main(directory: str, fetched: str) -> int:
    schemas, files, actions = {}, {}, set()
    for name in NAMES:
        path = Path(directory) / f"iq-{name}.yaml"
        raw = path.read_bytes()
        files[name] = {"url": URL.format(name), "sha256": hashlib.sha256(raw).hexdigest()}
        doc = yaml.safe_load(raw)
        for key, value in (doc.get("components", {}).get("schemas") or {}).items():
            schemas.setdefault(key, value)
        actions.update(re.findall(r"- list:([a-zA-Z]+\.[a-zA-Z]+)", raw.decode()))
    out = {
        "_comment": "Derived from the Cisco IQ OpenAPI specs by tests/cisco-iq/extract_openapi_fields.py. "
                    "Field names and enum values only. Do not edit by hand.",
        "fetched": fetched, "files": files,
        "listable_entities": sorted(actions),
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
