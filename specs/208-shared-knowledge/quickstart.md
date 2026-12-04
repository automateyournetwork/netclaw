# Shared knowledge setup

Use a named Border with R17 policy and an approved private workspace. Add teamKnowledge to the protected HUD configuration with absolute cohortFile, embeddingPython and modelDirectory paths. The cohort must be approved for the entire team. Configure the same placement on the identity authority in its private team-knowledge.json. Provision an R17 prepare grant for the author, read for the team and a scoped Approver grant for an independent reviewer. Provision separate diagnose grants for live verification.

Stage the Chroma all-MiniLM-L6-v2 ONNX model and tokenizer from its verified archive on each enabled Border. The embedding interpreter uses the existing ONNX Runtime, tokenizers and NumPy packages. The Border reads only the installed files. Content is embedded locally.

Use Team knowledge in the named workspace to select a private finding, edit its projection, preview and confirm. Sign in independently to review the exact revision. Readers can then search, inspect provenance and request a current verification. A superseding finding names its approved predecessor and passes the same review.
