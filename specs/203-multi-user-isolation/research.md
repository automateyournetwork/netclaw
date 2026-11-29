# R15b research decisions

- [Runtime boundaries](runtime-research.md) establish the distinction between a conversation key and a separately confined user process. Qualification uses both OpenClaw and Hermes under an OS-enforced boundary.
- [Client surfaces](client-research.md) cover the real protected HUD, editor and Mobile entry points, their transport gates and account-switch state.
- [Content residency](storage-research.md) compares a dedicated replicated data cohort with a synchronous PostgreSQL deployment. R15b uses rqlite so multi-location writes and linearizable reads can share an established consensus implementation, independently of the identity quorum.
- The original owner binding is evidence of possession within its installation. Recovery requires both that proof and the current original-owner named session. Existing history imports as records and never resubmits old prompts or terminal operations.
