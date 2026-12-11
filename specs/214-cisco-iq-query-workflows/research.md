# Research: Cisco IQ Query Workflows (spec 214)

## R1. Sources

- Guide prose (issue #392, read 2026-12-08): `/apidocs/mcp-server`, `/apidocs/browsing`, `/apidocs/reference`, `/apidocs/relationships`. HTML returns 403 to automation.
- OpenAPI specs fetched 2026-12-11 (HTTP 200, no auth). Hashes are in `specs/213-cisco-iq-contract-drift/research.md` R1 and in `tests/cisco-iq/fixtures/openapi-fields.json`. Extraction tool: `tests/cisco-iq/extract_openapi_fields.py` (PyYAML, maintenance only).

## R2. Facts verified in the schemas (2026-12-11)

| Fact | Where |
|---|---|
| `system.QueryRequest` members: `from` (required), `filter`, `select`, `orderby`, `max` (schema 0-50000), `after`, `count`, `expand`, `groupby`, `apply`, `having`, `compute` | iq-system |
| `system.QueryResponse`: `items` and `after` required; `after` "Null when the current page is the last"; `count` only when requested | iq-system |
| `count` "rejected together with `after`" on a structured read; `orderby` null still gives a stable order | iq-system |
| `system.ExpandRelationship`: `select`, `filter`, `orderby`, `max` (1-100), `expand`, `relationship`, `after`, `count` | iq-system |
| `assessment.Finding` fields incl. `asset`, `result`, `severity` (nullable), `identifiedAt`, `title`, `evaluationKey`, `procedure`, `tags`, `detail`; **no** `status`, `name` or `cve` | iq-assessment |
| `FindingResult` = ERROR, FAIL, NOT_APPLICABLE, PASS, WARNING; `FindingSeverity` = CRITICAL, HIGH, MEDIUM, LOW, INFORMATIONAL | iq-assessment |
| `finding.asset` targets `asset.PhysicalAsset` and `asset.VirtualAsset`; example `/asset/v1/physicalAssets/<id>` | `x-relationship-targets` |
| `finding.procedure` targets `system.ProcedureDef`, example `/system/v1/procedureDefs/<id>` | iq-assessment |
| `system.ProcedureDef.detail` holds exactly one entry; discriminator includes `system.securityAdvisoryProcedureDetails` (`securityAdvisory` → `product.SecurityAdvisory`), `system.fieldNoticeProcedureDetails`, `system.bugProcedureDetails` | iq-system |
| `product.SecurityAdvisory`: `advisoryId`, `headline`, `severity`, `status` (FINAL, INTERIM), `bulletinUrl`, `firstPublishedAt`, `lastRevisedAt`, `vulnerabilities` → `product.AdvisoryVulnerability` (`cve`, `cwe`, `title`) | iq-product |
| `asset.PhysicalAsset` has `model`; `asset.VirtualAsset` does not (it has `deviceIdentifier`) | iq-asset |
| Asset → `softwareEndOfLifeBulletin` (`product.SoftwareEndOfLifeBulletin`), `product` (`product.Product` → `hardwareEndOfLifeBulletin`), `coverages` (`asset.Coverage`); `softwareLifecycleResolution` = MATCHED, NO_VERSION, UNMATCHED, UNRESOLVED | iq-asset, iq-product |
| Listable entity names (`list:<entity>` actions) confirm the URN names used in `from` | all specs |
| Finding `tags` description names `cisco.assessment.*` keys with value "true" | iq-assessment |

## R3. Facts only in guide prose (quoted in #392)

- The structured query caps `max` at 100 (default 25). The schema bound alone reads 50000, so the prose is the stricter rule and the skill follows it.
- The filter grammar subset: string methods in method form; `in` for scalar lists; `exists()`/`all()` for to-many; natural-key traversal for many-to-one; backtick-quoted dotted tag keys.
- Null semantics (verbatim in the skill reference).
- The full tag key list, including `securityAdvisories`, `priorityBugs` and `quantumReadiness`, which the schema description does not enumerate. Marked "documented; confirm via describe".
- 422 meaning; an empty `items[]` is a success and can be caused by row-level policy.

## R4. Decisions

- **Asset filter.** `asset.id == '<id>'` chained with `||`. Rationale: the guide's corrected aggregate example uses `asset.id`. Traversal to a non-key field (`asset.model`) is not documented and was observed to fail (issue #392). Marked "confirm via describe".
- **CVE chain.** Three hops: finding (select `procedure`) → `procedureDef` by id → `securityAdvisory` by id with nested `vulnerabilities` expand. Taking the id from the last path segment of the reference is marked "confirm via describe".
- **End-of-life and coverage.** Expand from the asset. All relationships are published; no extra filter grammar is needed.
- **Catalog lookup by product** (`affectedProducts.exists(...)`) is secondary and marked "confirm via describe". It shows that the product is named in a bulletin, not that the device was evaluated.
- **Alternative rejected.** Embedding the full schema in the skill. Too large, and the live server is authoritative anyway.
