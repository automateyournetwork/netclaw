# R19 implementation plan

**Language/Version**: Node 24.19, React 18, existing Python 3.12 federation/runtime environments, TypeScript and Flutter.
**Primary Dependencies**: Existing named identity, private workspace, rqlite, pinned read-only inventory and current observation sources. Offline ONNX MiniLM through the existing Chroma Python dependency stack.
**Storage**: Explicitly designated team cohort stores confirmed projections and their vectors. Independent named authority holds immutable publication pointers, reviewer decisions and resource grants.

Reuse the protected workspace transports and R17 identity, policy and audit. Keep private drafts in the author’s process. Reconstruct previews against the original memory revision on confirmation. Stage confirmed content before issuing a pointer and require an exact digest match on reads. Author and reviewer must be independently attested. Reassess audience, authorization and device classification before delivery.

Run a local sentence encoder with pinned public model files. Use cosine similarity for scoped search and duplicate flags. Each searchable result includes provenance and an explanation. A validated recommendation requires both live incident evidence and unchanged target facts. A superseding revision goes through the full author and reviewer workflow. Explicit feature 064 disclosure uses a deliberate operator export of eligible public metadata. Existing protected profiles opt in explicitly.

## Constitution review

The feature uses named Border ingress and the existing resource policy for both human and runtime access. Authority remains server-side. Both private runtimes use scoped chat dispatch. Only configured read-only probes may observe incident facts. Independent implementation work covers the named authority, trusted read adapter and native clients. HUD, semantic indexing and service integration use the public contract.
