# State and ownership

- **Binding** covers the selected installation, endpoint and region, in-memory credential and exact expected account. Each run starts unverified. A valid catalog and one matching row with explicit terminal cursor establish the binding for this run only.
- **Session** owns a negotiated protocol, optional server session identifier and monotonic request ID. No ID is recycled after a failed request.
- **Read run** owns the approved ordered inputs, backend allowance, repair policy, page progress and first terminal reason. It starts with the account probe. Each tool dispatch debits once before I/O. Denial, transport uncertainty, insufficient evidence or exhaustion ends further dispatch. A completed or stopped run cannot reopen.
- **Correction** needs the original input, an unchanged binding, an available call and explicit permission. Only missing selections for already requested expansions qualify. Every other change goes to review. A refusal always wins.
- **Evidence** belongs to a unique requested identity and a page of one query. A child cursor belongs to one parent and relationship. Retain provenance and time. Incomplete, unknown, empty, null and evaluated are separate states.
- **Native saved result** lives in its originating reply and catalog. A preview alone never proves completeness. Failure to load ends a strict workflow before another dispatch.
