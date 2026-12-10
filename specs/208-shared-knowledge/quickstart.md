# Shared knowledge setup

Use a named Border with R17 policy and an approved private workspace. Add teamKnowledge to the protected HUD configuration with absolute cohortFile, embeddingPython and modelDirectory paths. The cohort must be approved for the entire team. Configure the same placement on the identity authority in its private team-knowledge.json. Provision an R17 prepare grant for the author, read for the team and a scoped Approver grant for an independent reviewer. Provision separate diagnose grants for live verification.

Stage the Chroma all-MiniLM-L6-v2 ONNX model and tokenizer from its verified archive on each enabled Border. The embedding interpreter uses the existing ONNX Runtime, tokenizers and NumPy packages. The Border reads only the installed files. Content is embedded locally.

Use Team knowledge in the named workspace to select a private finding, edit its projection, preview and confirm. Sign in independently to review the exact revision. Readers can then search, inspect provenance and request a current verification. A superseding finding names its approved predecessor and passes the same review.

## Identities and placement

Trusted management attests each author and reviewer as a distinct human. Use the R17 account and resource-policy management workflow. The R19 integration is `knowledge:team` and its tool is `team-knowledge`. Scope each binding to the necessary actions, locations and devices. The same group's replicated placements must match at each participating Border. Configure `team-knowledge.json` under the named authority’s state directory with `schema` set to 1, `collection` set to `knowledge:team` and `placement` equal to the team's verified 64-character placement digest. Use the existing private-file permissions. [R17 operator guide](../206-rbac-delegation-audit/quickstart.md)

The encoder uses Chroma’s all-MiniLM-L6-v2 ONNX archive, SHA-256 `913d7300ceae3b2dbc2c50d1de4baacab4be7b9380491c27fab7418616a16ec3`. Stage the extracted directory containing `model.onnx` and `tokenizer.json`. Every encode checks both files and operates offline. At the default thresholds a cosine score of 0.35 qualifies a search result and 0.85 flags a possible duplicate. No automatic merge occurs.

## Verification profiles

An empty profile keeps a finding available as a historical reference. A named profile is installed in the private `team-knowledge-profiles.json` on each participating Border. The existing `resource-netbox.json` supplies the managed inventory instance, private TLS trust, read credential and approved group mappings. Only approved resource identities enter the finding.

For general inventory, use a `netbox-inventory` profile with a fixed ordered list of one to eight targets and the expected classification of each. The following example uses synthetic IDs.

```json
{"schema":1,"profiles":{"rack-pair":{"kind":"netbox-inventory","inventory_origin":"https://netbox.example.test","inventory_instance":"dc","member":"inventory-reader","targets":[{"device":1,"classification":{"site":["dc/site-2"],"device_role":["dc/role-3"],"tag":[],"device_group":[]}},{"device":2,"classification":{"site":["dc/site-2"],"device_role":["dc/role-3"],"tag":[],"device_group":[]}}]}}}
```

An ISE profile binds one managed inventory device and network device name, the exact expected policy ID, condition digest, endpoint MAC, failure code and installed ISE trust and credential files. The verifier checks current NetBox metadata, the live ISE version, the exact enabled policy and a matching authentication failure during the last five minutes. Give the reader the applicable diagnostic grant in addition to team read. A recommendation is advisory. Any later configuration change still follows its regular authorization workflow. [Profile implementation](../../mcp-servers/protocol-mcp/bgp/federation/team_knowledge_facts.py)

## Explicit card export

An administrator with current scoped read and administer grants can select **Export metadata for a knowledge card** on an approved revision. The downloaded JSON contains its title, type, entry ID, digest and approval time. Publishing a team finding writes solely to the team's cohort and named authority.

To advertise the selected snapshot, choose the destination RAG instance and configure feature 064 peer visibility for its documents collection before ingesting the file. Use an isolated catalog when the audience differs from that of existing documents. Call the existing `rag_ingest` with the downloaded file and the approved title. Check the resulting card as an allowed and an excluded peer. An exported file is a snapshot. The operator controls withdrawal of that copy and its peer visibility if the team finding is later superseded. [Feature 064](../064-knowledge-capability-cards/spec.md)

**Lifetime (spec 209).** Team knowledge entries expire after `days.knowledge` in `<home>/netclaw-federation/retention.json`, **90 days by default** ([docs/RETENTION.md](../../docs/RETENTION.md)). Expiry also removes the entry's search index and embeddings. Rejected and superseded entries do not consume permanent capacity, and authorized administrators can delete an entry outright.
