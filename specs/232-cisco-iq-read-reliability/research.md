# Decisions and evidence

## Current published contracts

On 2026-12-16 we independently downloaded the public [Cisco IQ API Reference](https://iq.cisco.com/apidocs/reference) schemas using `https://iq.cisco.com/model/openapi/en/iq-{name}.openapi-en.yaml`. The five SHA-256 values below allow re-extraction without distributing vendor documents.

```text
3bf1eee9105a55b65b1b6c540f3822681c02534f0d1f5de837cfd90efeccefba  iq-assessment.openapi-en.yaml
7e14c78fa0e7cd5cd24dfd04e1c4c111bc973881496a43d4ff47d27c2d3d41d5  iq-asset.openapi-en.yaml
a8a3bf1ac0b2b66fe8624dcbbb87dc53f6fe746457e8c2adafca00d4575a1ffd  iq-iam.openapi-en.yaml
21855526024b860d7434d81cdbe220936690085cd1fc06b69fd39e2f238750d8  iq-product.openapi-en.yaml
14f14bcde3c92dd7ea4c151230ebd20ab10dc74af458ec9d8f9e476cc5bf0d41  iq-system.openapi-en.yaml
```

The read key includes HTTP method, namespace and path. Of 171 historical reads, 158 remain and eight are new. Retain the 13 absent rows separately in the existing fixture. The current 166 reads classify as 64 candidate roots, 64 records, 28 relationships and ten gaps. A schema or discriminator cannot establish MCP availability. Use a discovered bare name for description and the confirmed entity URN for query. The reporter's live observations inform regressions. All new protocol fixtures are synthetic.

[System](https://iq.cisco.com/model/openapi/en/iq-system.openapi-en.yaml) requires `items` and `after`. An explicit null ends pagination. Grouping has different count rules. `fieldLabels` is for structured file export. [Asset](https://iq.cisco.com/model/openapi/en/iq-asset.openapi-en.yaml) distinguishes navigation links, reference lists and actual rows. Test arrays and paged child objects, withhold aggregate conclusions on partial evidence and reserve final nested wire verification for an authorized tenant.

The [IAM contract](https://iq.cisco.com/model/openapi/en/iq-iam.openapi-en.yaml) gives the key an independent role and resource-group assignment. The reporter identifies conflicting [MCP guidance](https://iq.cisco.com/apidocs/mcp-server). The published schema does not establish how the running MCP server resolves this conflict. Require least privilege on the key, explicit revocation and fresh runtime qualification. Never infer revocation from an owner role change.

## Protocol and runtime

Follow [MCP request identity](https://modelcontextprotocol.io/specification/2025-06-18/basic) and [Streamable HTTP](https://modelcontextprotocol.io/specification/2025-06-18/basic/transports). One per-session counter covers every request including pages. Check the exact response ID and carry the negotiated version even on notifications and stateless connections. Preserve the shared parser's other callers.

In isolated OpenClaw 2026.10.35, the [Code Mode guest API](https://docs.openclaw.ai/tools/code-mode/guest-api) recovered a large result in its originating surface with zero new backend calls. A replacement surface with the same IDs could not reload it. A guest could catch that error and call a nested tool. A pending-call limit of one admitted three sequential calls. [Tool admission](https://docs.openclaw.ai/plugins/hooks/tool-policy) cannot observe every guest-local error. The headless script limit is per invocation. Use a single trusted request owner for strict operation, with no model-controlled restart, credential access or alternate route. Interactive instructions remain advisory.

## Installation

The pinned runtime accepted `mcp.servers` with a read filter and rejected a top-level `mcpServers` fixture. Preserve the single legacy layout when editing one, use the native layout for new registrations and reject ambiguity. The existing `deploy-skills.py` can preview, copy and restore one skill. Keep the agents' workspaces separate and preserve the effective allowlist, including inherited entries. Confirm visibility through the installed loader. Skill visibility alone cannot enforce MCP access.
