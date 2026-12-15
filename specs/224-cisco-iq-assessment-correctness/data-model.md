# Data Model: Spec 224

| Dimension | Values |
|---|---|
| Visible | `resolved` (one asset), `not_found`, `ambiguous` |
| Complete | `yes`, or what is missing (page, nested page, error) |
| Evaluated (per check) | evidence `PASS`/`FAIL`/`WARNING`/`NOT_APPLICABLE`; none for `ERROR` or absent |
| State | A assessed, B not found/not visible/ambiguous, C incomplete |

Summary: `requested` (distinct) = A + B + C.
