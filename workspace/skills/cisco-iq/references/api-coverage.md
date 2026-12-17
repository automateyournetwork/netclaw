# Cisco IQ documented reads and MCP routes (spec 223)

Generated from the five published Cisco IQ OpenAPI specs (fetched 2026-12-16) by `tests/cisco-iq/render_read_routes.py`. Do not edit by hand.

**Documented, not live-verified.** A route here is a candidate. `describe` must confirm it, and the effective key permissions determine access. No full-coverage claim can be made until a live run checks each route.

Route kinds:

- `root`: a `list:` action; candidate `query` root.
- `expand`: a relationship sub-collection; expand it from the parent root.
- `record`: a single-record read; use an `id ==` filter on the root.
- `gap`: no MCP route. Report it and never read it another way.

Totals: 166 reads: 64 root, 28 expand, 64 record, 10 gap.

## assessment

16 reads. Roots: `entity:assessment.assessment`, `entity:assessment.finding`, `entity:assessment.findingRecommendation`, `entity:assessment.insight`, `entity:assessment.insightRecommendation`, `entity:assessment.standardsTimeline`.

Relationship sub-collections: `entity:assessment.assessment -> supportTiers`, `entity:assessment.finding -> recommendations`, `entity:assessment.insight -> recommendations`, `entity:assessment.insight -> supportingFindings`.

## asset

36 reads. Roots: `entity:asset.connectedSystem`, `entity:asset.coverage`, `entity:asset.coverageSource`, `entity:asset.dataSource`, `entity:asset.dataSourceMapping`, `entity:asset.entitlementBundle`, `entity:asset.functionalRoleTaxonomy`, `entity:asset.growthReportResult`, `entity:asset.licensingAccount`, `entity:asset.physicalAsset`, `entity:asset.uploadJob`, `entity:asset.uploadRow`, `entity:asset.virtualAsset`.

Relationship sub-collections: `entity:asset.coverageSource -> coverages`, `entity:asset.licensingAccount -> children`, `entity:asset.physicalAsset -> children`, `entity:asset.physicalAsset -> coverages`, `entity:asset.physicalAsset -> dataSourceMappings`, `entity:asset.physicalAsset -> featureAccessOverrides`, `entity:asset.virtualAsset -> children`, `entity:asset.virtualAsset -> coverages`, `entity:asset.virtualAsset -> dataSourceMappings`, `entity:asset.virtualAsset -> featureAccessOverrides`.

## iam

47 reads. Roots: `entity:iam.account`, `entity:iam.accountAccessRequest`, `entity:iam.action`, `entity:iam.apiKey`, `entity:iam.apiKeyPolicy`, `entity:iam.auditRecord`, `entity:iam.consentNotice`, `entity:iam.consentRecord`, `entity:iam.entitlementTier`, `entity:iam.featureAccessOverride`, `entity:iam.identityProvider`, `entity:iam.oauthClient`, `entity:iam.oauthClientPolicy`, `entity:iam.partnerAccess`, `entity:iam.policy`, `entity:iam.role`, `entity:iam.serviceAccount`, `entity:iam.session`, `entity:iam.user`, `entity:iam.userGroup`.

Relationship sub-collections: `entity:iam.partnerAccess -> users`, `entity:iam.role -> policies`, `entity:iam.user -> groups`, `entity:iam.userGroup -> members`.

Gaps:

- `GET /v1/discoverPartners` (`invoke:iam.discoverPartners`)
- `GET /v1/regions` (no action declared)
- `GET /v1/regions/{id}` (no action declared)

## product

29 reads. Roots: `entity:product.advisoryProduct`, `entity:product.advisoryVulnerability`, `entity:product.bug`, `entity:product.fieldNotice`, `entity:product.hardwareEndOfLifeBulletin`, `entity:product.knownExploitedVulnerability`, `entity:product.securityAdvisory`, `entity:product.softwareEndOfLifeBulletin`, `entity:product.zeroTrustCisaFunction`, `entity:product.zeroTrustCisaPillar`, `entity:product.zeroTrustCiscoPillar`, `entity:product.zeroTrustMaturityLevel`.

Relationship sub-collections: `entity:product.advisoryVulnerability -> bugs`, `entity:product.fieldNotice -> bugs`, `entity:product.securityAdvisory -> bugs`, `entity:product.securityAdvisory -> products`, `entity:product.securityAdvisory -> vulnerabilities`.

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

## Changes since 2026-12-15

The [v2.1.7 snapshot](https://github.com/automateyournetwork/netclaw/blob/8ea69773214946702dbad7c20e22e6641bd04abc/tests/cisco-iq/fixtures/api-read-routes.json) covered 171 reads across seven schemas. An absent download does not establish that an API was removed. Confirm advertised capabilities, effective permissions and runtime results separately.

### New in this comparison (8)

- asset `GET /v1/uploadJobs`
- asset `GET /v1/uploadJobs/{id}`
- asset `GET /v1/uploadRows`
- asset `GET /v1/uploadRows/{id}`
- iam `GET /v1/consentNotices`
- iam `GET /v1/consentNotices/{id}`
- iam `GET /v1/consentRecords`
- iam `GET /v1/consentRecords/{id}`

### Historical only (13)

- automation `GET /v1/celAutomations` (root, `entity:automation.celAutomation`)
- automation `GET /v1/celAutomations/{id}` (record, `entity:automation.celAutomation`)
- automation `GET /v1/scriptAutomations` (root, `entity:automation.scriptAutomation`)
- automation `GET /v1/scriptAutomations/{id}` (record, `entity:automation.scriptAutomation`)
- automation `GET /v1/testRequirements` (root, `entity:automation.testRequirement`)
- automation `GET /v1/testRequirements/{id}` (record, `entity:automation.testRequirement`)
- automation `GET /v1/testRequirements/{id}/testcases` (expand, `entity:automation.testRequirement -> testcases`)
- automation `GET /v1/testcaseRuns` (root, `entity:automation.testcaseRun`)
- automation `GET /v1/testcaseRuns/{id}` (record, `entity:automation.testcaseRun`)
- automation `GET /v1/testcases` (root, `entity:automation.testcase`)
- automation `GET /v1/testcases/{id}` (record, `entity:automation.testcase`)
- service-delivery `GET /v1/workspaces` (root, `entity:service-delivery.workspace`)
- service-delivery `GET /v1/workspaces/{id}` (record, `entity:service-delivery.workspace`)
