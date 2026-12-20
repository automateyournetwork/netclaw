# Verified reachability sources and tenant boundaries

Spec 283

## User scenarios and testing

A standalone deployment uses several ADCs and controllers with different accounts and certificate authorities. An analyst needs a read-only result without allowing a request to select another tenant, move credentials between endpoints or weaken peer verification. This addresses #481 `3.3–3.5.

## Requirements

- FR-001. Require pinned host keys on every normal SSH path, label a deliberate lab exception and prevent target substitution.
- FR-002. Bind each REST source to an operator-selected endpoint and tenant, private references and optional CA bundle. Refuse insecure profile overrides and redirects.
- FR-003. Eliminate environment mutation, isolate cache reuse across profiles and enforce the same policy on targeted reads.
- FR-004. Publish registered settings and migration examples with explicit scope and secret handling.
- FR-005. Verify that the protected v1 adapters retain the reviewed v2.1.57 bytes even in a checkout without remote Git references.

## Success criteria

Verify rejection before transport, independent NetScaler account use, TLS trust isolation and redirect denial, tenant mismatch refusal, registration parity and the full reachability suite.

## Clarifications and scope

One tenant per standalone process. Selecting a tenant in a flow supplies context only. Each deployment still needs credential scoping, source review and independent live qualification. Existing enterprise workers require reviewed engine pins.
