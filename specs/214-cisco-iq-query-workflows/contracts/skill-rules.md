# Contract: cisco-iq skill rules (spec 214)

These rules are asserted by `tests/cisco-iq/test_query_workflows.py`.

| Rule | Location | Asserted text (excerpt) |
|---|---|---|
| Describe first | SKILL.md `## Describe first (rule)` | "Before the first `query` against an entity", "Never guess a field name", `VALIDATION_FAILED` |
| Paging | SKILL.md `## Paging and limits (rule)` | "explicit `max` of 100 or less", "stable `orderby`", "repeat until `after` is `null`", "silently missing unless you page", "first page only" |
| Null severity | SKILL.md | "nullable", `|| severity == null` |
| Coverage | SKILL.md `## Coverage rule` | states A/B/C, "not proof of absence", never "no vulnerabilities", "not affected" or "all clear" |
| Workflows | `references/query-workflows.md` | W2 vulnerability findings, W3 advisories/field notices/end-of-life, "The CVE is **not** on the finding" |
| Field honesty | `references/query-workflows.md` field table | every example field is in the table; `verified` rows exist in the schema fixture; others say "confirm via describe" |
| Tools | SKILL.md + references | tools mentioned ⊆ {discover, describe, query} allowed + `mutate` denied and mentioned only as forbidden |
