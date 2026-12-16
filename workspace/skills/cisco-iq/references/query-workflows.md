# Cisco IQ query workflows

These are examples, not the list of supported questions: plan any other question with `query-planning.md`. Every field below was checked against the Cisco IQ OpenAPI specs fetched on 2026-12-16. The check is recorded in `tests/cisco-iq/fixtures/openapi-fields.json` and enforced by `tests/cisco-iq/test_query_workflows.py`. Fields and paths marked **confirm via describe** are plausible but not proven by the published schema; check them with `describe` before use. The live server wins over this file. Placeholders are written `<like-this>`.

**Mock-tested, not live-validated** as complete workflows. The reporter observed `query.expand_not_selected`, `restgw.filter_invalid` and `NOT_FOUND`. Test envelopes are synthetic. A description takes `{"name":"asset.physicalAsset"}`. The corresponding query uses `"from":"entity:asset.physicalAsset"`. Preserve the exact approved CEL, for example `id == '<asset-id>' && status == '<status>'`. Never substitute `.EQ.` or `AND`. Include every expanded alias in the enclosing `select`, including inside each nested structured expansion. Grouped joins have separate rules.

Before any `query`: `describe` the entity (SKILL.md, "Describe first"). For every `query`: set `max` to 100 or less and a stable `orderby`, follow `after` until it is `null`, and report incomplete results as incomplete (`references/query-language.md`, "Paging").

## W1. Resolve devices to Cisco IQ assets

Input: serials or hostnames from the investigation, or from the user's approved device list. `serial` and `hostname` exist on both asset types. `model` exists only on `asset.physicalAsset`; virtual assets carry `deviceIdentifier` instead.

```json
{
  "from": "entity:asset.physicalAsset",
  "filter": "serial in ['<serial-1>', '<serial-2>']",
  "select": ["id", "hostname", "vendor", "serial", "model", "productId", "softwareType", "softwareVersion", "status"],
  "orderby": "serial asc, id asc",
  "max": 100
}
```

- Hostnames: `hostname in ['<host-1>', '<host-2>']`, or `hostname.istartsWith('<prefix>')` for a naming scheme.
- Resolve physical assets by vendor, model and serial. Use the stable ID where available. A hostname or serial alone gives candidates.
- Batch an approved population up front, for example 50 identifiers per request. A new predicate or split needs authorization and remaining calls.
- For approved virtual devices use their `deviceIdentifier`. A serial may be null.

```json
{
  "from": "entity:asset.virtualAsset",
  "filter": "deviceIdentifier in ['<device-identifier-1>', '<device-identifier-2>']",
  "select": ["id", "hostname", "deviceIdentifier", "serial", "productId", "softwareVersion", "status"],
  "orderby": "deviceIdentifier asc, id asc",
  "max": 100
}
```

- Record, per requested identifier, whether it resolved to an asset `id`. An unresolved identifier is coverage state **B** (not found, not onboarded, or not visible to this key). It is never "no vulnerabilities".

## W2. Vulnerability findings on approved devices

The question "Which of our known, approved network devices have vulnerabilities?" takes three steps.

**Step 1.** Run W1 and keep the asset `id`s.

**Step 2.** Read **all** findings for those assets, not only `FAIL`: a FAIL-only search cannot show that a check ran. A finding names its asset (`asset` relationship, physical or virtual).

```json
{
  "from": "entity:assessment.finding",
  "filter": "(asset.id == '<asset-id-1>' || asset.id == '<asset-id-2>') && tags.`cisco.assessment.securityAdvisories` == 'true'",
  "select": ["id", "severity", "result", "identifiedAt", "title", "evaluationKey", "procedure", "asset"],
  "expand": {"asset": {"select": ["id", "hostname", "serial"]}},
  "orderby": "identifiedAt desc, id asc",
  "max": 100
}
```

- `asset.id == '<id>'` traverses the many-to-one `asset` relationship by its key. This form is **confirm via describe**. The guide's own aggregate example uses `asset.id` with `expand: {"asset": {}}`. If Cisco IQ rejects it (`VALIDATION_FAILED` at `/filter`), use the form `describe` shows for an entity reference. Do not fall back to filtering on `asset.model`: a traversal to a non-key field is not documented and was seen to fail.
- Chain several assets with `||`. List membership (`in`) is documented for scalar fields only, not for traversals.
- Keep the approved `tags` clause. Removing it requires approval for a broader assessment. The documented tag keys are listed in the field table below.
- **Severity is nullable.** Do not add a severity filter unless asked. If asked for a severity, keep the filter as asked (do not widen it to unknowns) and count `severity == null` separately only when that extra scope is approved.
- Evaluation evidence: `PASS`, `FAIL`, `WARNING` and `NOT_APPLICABLE` show the check ran; `ERROR` does not. Report per device and per check (`procedure`), with `identifiedAt`. See `assessment-evidence.md`.
- Page until `after` is `null`. One device can have many findings.

**Step 3 (optional): advisory and CVE identifiers.** The CVE is **not** on the finding. The chain is finding `procedure` → `system.procedureDef` → `detail[0]` of type `system.securityAdvisoryProcedureDetails` → `securityAdvisory` → `product.securityAdvisory` → `vulnerabilities[].cve`.

```json
{
  "from": "entity:system.procedureDef",
  "filter": "id == '<procedure-id-1>' || id == '<procedure-id-2>'",
  "select": ["id", "procedureId", "title", "severity", "detail", "references"],
  "orderby": "procedureId asc, id asc",
  "max": 100
}
```

Take the `procedure-id` from the last segment of each finding's `procedure` reference (published example: `/system/v1/procedureDefs/<id>`). The id-from-reference step and filtering `procedureDef` on `id` are **confirm via describe**. For each `detail[0]` whose `_type` is `system.securityAdvisoryProcedureDetails`, take the `securityAdvisory` reference (published example: `/product/v1/securityAdvisories/<id>`).

```json
{
  "from": "entity:product.securityAdvisory",
  "filter": "id == '<advisory-id-1>' || id == '<advisory-id-2>'",
  "select": ["id", "advisoryId", "headline", "severity", "status", "bulletinUrl", "firstPublishedAt", "lastRevisedAt", "vulnerabilities"],
  "expand": {"vulnerabilities": {"select": ["cve", "cwe", "title"], "max": 100}},
  "orderby": "advisoryId asc, id asc",
  "max": 100
}
```

- `status` `INTERIM` means the advisory is still under investigation. `severity` and `cve` are nullable.
- Identifiers keep their namespace. `affectedProducts` references catalog products. A vulnerability's `productStatuses[].productId` names an advisory-local product-tree entry (`product.AdvisoryProduct`) of the **same advisory**. Never match it across advisories, to a catalog product or to a device. A product status is not a per-device CVE claim.
- The same chain gives bugs (`system.bugProcedureDetails` → `bug` → `product.bug`) and field notices (`system.fieldNoticeProcedureDetails` → `fieldNotice` → `product.fieldNotice`).

**Report** per device: hostname, serial and coverage state (A, B or C, see SKILL.md). For each failing finding, give `severity` (or "not set"), `result`, `identifiedAt` and `title` exactly as returned. Give advisory IDs and CVEs only where step 3 resolved them, and cite the tool for each claim.

## W3. Advisories, field notices and end-of-life for a device

Start from the asset (W1) and expand what the asset links to. All relationships below are published (`x-relationship-targets` in the OpenAPI specs).

```json
{
  "from": "entity:asset.physicalAsset",
  "filter": "id == '<asset-id>'",
  "select": ["id", "hostname", "productId", "softwareType", "softwareVersion", "softwareLifecycleResolution",
             "softwareEndOfLifeBulletin", "product", "coverages", "effectiveEntitlementTier", "account"],
  "expand": {
    "softwareEndOfLifeBulletin": {"select": ["bulletinNumber", "title", "bulletinUrl", "milestones"]},
    "account": {"select": ["kind"]},
    "effectiveEntitlementTier": {"select": ["id", "ordinal"]},
    "product": {"select": ["productId", "family", "hardwareEndOfLifeBulletin"], "expand": {"hardwareEndOfLifeBulletin": {"select": ["bulletinNumber", "title", "bulletinUrl", "milestones", "migrationInfo"]}}},
    "coverages": {"select": ["id", "source", "type", "status", "startDate", "endDate", "serviceLevelDescription", "warrantyType", "entitlementTier"], "max": 100,
                  "expand": {"entitlementTier": {"select": ["id", "ordinal"]},
                             "source": {"select": ["status", "sourceType", "startDate", "endDate", "coverageLineStatus", "coverageTemplate"],
                                        "expand": {"coverageTemplate": {"select": ["serviceBrand"]}}}}}
  },
  "orderby": "id asc",
  "max": 1
}
```

- `softwareLifecycleResolution` says whether Cisco IQ matched the software to a bulletin: `MATCHED`, `NO_VERSION`, `UNMATCHED` or `UNRESOLVED`. Confirm the linked bulletin and its dated milestones. A missing expansion cannot prove there is no applicable bulletin. Other resolution values leave the dates undetermined.
- `milestones` holds dated milestones such as `endOfSaleDate`, `endOfSecuritySupportDate` and `lastDateOfSupport`. Report the dates exactly as returned.
- Coverage: the source's `coverageLineStatus` governs whether a line is in force, even under a live agreement; the row `status` (`ACTIVE`, `EXPIRED`, `OVERDUE`, `SIGNED`, `TERMINATED`) asserts coverage only when `ACTIVE`; dates are inclusive. Rules and the offline check: `coverage-entitlement.md`. Do not infer entitlement, renewal need or support eligibility beyond the returned rows. If `coverages` returns 100 rows, the nested list may be truncated; page it with the expand's own `after`.
- Security advisories and field notices **evaluated against this device** come from W2 (use the `cisco.assessment.fieldNotices` tag for field notices). A catalog lookup by product, without an evaluation, can use `affectedProducts.exists(p, p.productId == '<product-id>')` on `entity:product.securityAdvisory` or `entity:product.fieldNotice`. That form is **confirm via describe**. A catalog hit means the product is named in the bulletin, not that this device is affected; say so.

## Field table

`verified` means the field or relationship is in the published schema (`tests/cisco-iq/fixtures/openapi-fields.json`). The tests parse this table.

| Entity | Field | Status |
|---|---|---|
| `asset.physicalAsset` | `id`, `hostname`, `serial`, `vendor`, `model`, `account`, `effectiveEntitlementTier`, `productId`, `softwareType`, `softwareVersion`, `status`, `softwareLifecycleResolution`, `softwareEndOfLifeBulletin`, `product`, `coverages`, `tags` | verified |
| `asset.virtualAsset` | `id`, `hostname`, `serial`, `deviceIdentifier`, `productId`, `softwareType`, `softwareVersion`, `status`, `softwareLifecycleResolution`, `softwareEndOfLifeBulletin`, `product`, `coverages` | verified |
| `assessment.finding` | `id`, `asset`, `severity`, `result`, `identifiedAt`, `title`, `evaluationKey`, `procedure`, `tags`, `detail`, `type` | verified |
| `assessment.finding` | `asset.id` (filter traversal) | confirm via describe |
| `assessment.finding` | tag keys `cisco.assessment.certificates`, `.configuration`, `.fieldNotices`, `.priorityBugs`, `.quantumReadiness`, `.securityAdvisories`, `.securityHardening`, `.softwareReleaseConformance`, `.zeroTrust` (value `"true"`) | documented (guide, browsing page); confirm via describe |
| `system.procedureDef` | `id`, `procedureId`, `title`, `severity`, `detail`, `references` | verified |
| `system.procedureDef` | filter on `id` | confirm via describe |
| `system.securityAdvisoryProcedureDetails` | `securityAdvisory` | verified |
| `system.fieldNoticeProcedureDetails` | `fieldNotice` | verified |
| `system.bugProcedureDetails` | `bug` | verified |
| `product.securityAdvisory` | `id`, `advisoryId`, `headline`, `severity`, `status`, `bulletinUrl`, `firstPublishedAt`, `lastRevisedAt`, `vulnerabilities`, `affectedProducts` | verified |
| `product.advisoryVulnerability` | `cve`, `cwe`, `title` | verified |
| `product.bug` | `bugId`, `title`, `severity`, `status`, `fixedReleases`, `versionsAffected` | verified |
| `product.fieldNotice` | `fieldNoticeId`, `title`, `impactRating`, `bulletinUrl`, `affectedProducts` | verified |
| `product.product` | `productId`, `family`, `hardwareEndOfLifeBulletin` | verified |
| `product.softwareEndOfLifeBulletin` | `bulletinNumber`, `title`, `bulletinUrl`, `milestones` | verified |
| `product.hardwareEndOfLifeBulletin` | `bulletinNumber`, `title`, `bulletinUrl`, `milestones`, `migrationInfo` | verified |
| `iam.entitlementTier` | `id`, `ordinal` | verified |
| `asset.coverage` | `id`, `type`, `status`, `startDate`, `endDate`, `serviceLevelDescription`, `warrantyType`, `entitlementTier`, `source` | verified |
| `asset.coverageSource` | `status`, `sourceType`, `startDate`, `endDate`, `coverageLineStatus`, `coverageTemplate` | verified |
| `iam.account` | `kind` | verified |
| `iam.coverageTemplate` | `serviceBrand` | verified |
| `product.securityAdvisory`, `product.fieldNotice` | `affectedProducts.exists(p, p.productId == ...)` (catalog lookup) | confirm via describe |
