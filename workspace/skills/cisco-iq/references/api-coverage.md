# Cisco IQ documented reads and MCP routes (spec 223)

Generated from the seven Cisco IQ OpenAPI specs (fetched 2026-12-15) by `tests/cisco-iq/render_read_routes.py`. Do not edit by hand.

**Documented, not live-verified.** A route here is a candidate. `describe` must confirm it, and the key owner's permissions decide whether it returns rows. No full-coverage claim can be made until a live run checks each route.

Route kinds:

- `root`: a `list:` action; candidate `query` root.
- `expand`: a relationship sub-collection; expand it from the parent root.
- `record`: a single-record read; use an `id ==` filter on the root.
- `gap`: no MCP route. Report it and never read it another way.

Totals: 171 reads: 66 root, 29 expand, 66 record, 10 gap.

## assessment

16 reads. Roots: `entity:assessment.assessment`, `entity:assessment.finding`, `entity:assessment.findingRecommendation`, `entity:assessment.insight`, `entity:assessment.insightRecommendation`, `entity:assessment.standardsTimeline`.

Relationship sub-collections: `entity:assessment.assessment -> supportTiers`, `entity:assessment.finding -> recommendations`, `entity:assessment.insight -> recommendations`, `entity:assessment.insight -> supportingFindings`.

## asset

32 reads. Roots: `entity:asset.connectedSystem`, `entity:asset.coverage`, `entity:asset.coverageSource`, `entity:asset.dataSource`, `entity:asset.dataSourceMapping`, `entity:asset.entitlementBundle`, `entity:asset.functionalRoleTaxonomy`, `entity:asset.growthReportResult`, `entity:asset.licensingAccount`, `entity:asset.physicalAsset`, `entity:asset.virtualAsset`.

Relationship sub-collections: `entity:asset.coverageSource -> coverages`, `entity:asset.licensingAccount -> children`, `entity:asset.physicalAsset -> children`, `entity:asset.physicalAsset -> coverages`, `entity:asset.physicalAsset -> dataSourceMappings`, `entity:asset.physicalAsset -> featureAccessOverrides`, `entity:asset.virtualAsset -> children`, `entity:asset.virtualAsset -> coverages`, `entity:asset.virtualAsset -> dataSourceMappings`, `entity:asset.virtualAsset -> featureAccessOverrides`.

## automation

11 reads. Roots: `entity:automation.celAutomation`, `entity:automation.scriptAutomation`, `entity:automation.testRequirement`, `entity:automation.testcase`, `entity:automation.testcaseRun`.

Relationship sub-collections: `entity:automation.testRequirement -> testcases`.

## iam

43 reads. Roots: `entity:iam.account`, `entity:iam.accountAccessRequest`, `entity:iam.action`, `entity:iam.apiKey`, `entity:iam.apiKeyPolicy`, `entity:iam.auditRecord`, `entity:iam.entitlementTier`, `entity:iam.featureAccessOverride`, `entity:iam.identityProvider`, `entity:iam.oauthClient`, `entity:iam.oauthClientPolicy`, `entity:iam.partnerAccess`, `entity:iam.policy`, `entity:iam.role`, `entity:iam.serviceAccount`, `entity:iam.session`, `entity:iam.user`, `entity:iam.userGroup`.

Relationship sub-collections: `entity:iam.partnerAccess -> users`, `entity:iam.role -> policies`, `entity:iam.user -> groups`, `entity:iam.userGroup -> members`.

Gaps:

- `GET /v1/discoverPartners` (`invoke:iam.discoverPartners`)
- `GET /v1/regions` (no action declared)
- `GET /v1/regions/{id}` (no action declared)

## product

29 reads. Roots: `entity:product.advisoryProduct`, `entity:product.advisoryVulnerability`, `entity:product.bug`, `entity:product.fieldNotice`, `entity:product.hardwareEndOfLifeBulletin`, `entity:product.knownExploitedVulnerability`, `entity:product.securityAdvisory`, `entity:product.softwareEndOfLifeBulletin`, `entity:product.zeroTrustCisaFunction`, `entity:product.zeroTrustCisaPillar`, `entity:product.zeroTrustCiscoPillar`, `entity:product.zeroTrustMaturityLevel`.

Relationship sub-collections: `entity:product.advisoryVulnerability -> bugs`, `entity:product.fieldNotice -> bugs`, `entity:product.securityAdvisory -> bugs`, `entity:product.securityAdvisory -> products`, `entity:product.securityAdvisory -> vulnerabilities`.

## service-delivery

2 reads. Roots: `entity:service-delivery.workspace`.

## system

38 reads. Roots: `entity:system.contactRequest`, `entity:system.feedback`, `entity:system.platformNotice`, `entity:system.procedureDef`, `entity:system.resourceGroup`, `entity:system.schemaEntity`, `entity:system.schemaEnum`, `entity:system.schemaInterface`, `entity:system.schemaNamespace`, `entity:system.schemaOperation`, `entity:system.schemaScalar`, `entity:system.schemaValueType`, `entity:system.userPreference`.

Relationship sub-collections: `entity:system.resourceGroup -> members`, `entity:system.schemaEntity -> interfaces`, `entity:system.schemaEntity -> operations`, `entity:system.schemaInterface -> extends`, `entity:system.schemaNamespace -> operations`.

Gaps:

- `GET /` (`invoke:system.listBuckets`)
- `GET /v1/objects/{bucket}` (`invoke:system.listObjectsV2`)
- `GET /v1/objects/{bucket}/{key}` (`invoke:system.getObject`)
- `GET /{bucket}` (`invoke:system.listObjects`)
- `HEAD /{bucket}` (`invoke:system.headBucket`)
- `GET /{bucket}/{key}` (`invoke:system.getObject`)
- `HEAD /{bucket}/{key}` (`invoke:system.headObject`)
