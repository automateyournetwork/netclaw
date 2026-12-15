# Planning a Cisco IQ answer (spec 223)

**Mock-tested, not live-validated.** These rules were exercised by a reference planner against a synthetic contract (`tests/cisco-iq/reference_planner.py`), not against Cisco IQ.

Any question that authorized Cisco IQ reads can answer is in scope. W1–W3 in `query-workflows.md` are examples, not a list of supported questions. No question needs a fixed starting entity.

## 1. Facts, scope and evidence first

Before any call, write down:

- **The population**: which records the question is about, and which source defines membership. Examples: "our approved devices" comes from the investigation, inventory or testbed; "advisories for this product family" comes from Cisco IQ itself.
- **The facts** needed for each member, and the evidence each claim needs. A count answers a different question from a list.
- **The scope**: the account behind this registration. Conversation context can narrow a request. It cannot widen it.

Do not make the user name tools, sources, identifiers or paths.

## 2. Discover, describe, then choose a path

- `discover(intent)` finds candidate entities, connecting paths and actions. It is not an exact lookup.
- `describe(name)` resolves one exact entity, action or type name. Keep its kind and spelling. A schema name (`product.Product`) and a `_type` value (`product.product`) are different things. Neither proves that a `query` root exists. `references/api-coverage.md` lists the documented roots; there is no products list root.
- Choose among the paths `describe` confirms, by:
  - **cardinality**: to-one expands cheaply; to-many expands page at 100;
  - **polymorphic targets**: a reference to physical *or* virtual assets needs both roots;
  - **filterability**: only filter on fields `describe` marks filterable;
  - **cost**: fewer calls, fewer rows, only the needed fields.

## 3. Read in sets

- Project only the needed fields (`select`); batch distinct ids (for example 50 per request, halve on a long-filter rejection).
- Follow a typed reference by its id, for example a finding's `procedure` (`/system/v1/procedureDefs/<id>`). Never follow one by searching on a name.
- Aggregates: `groupby` + `apply` (+ `having`) for counts per bucket, `compute` for derived values. An aggregate is not a list. An inverse aggregate (`x-inverse-queryable` with `query: AGGREGATE`, declared on assets via findings) gives counts per asset, not a reverse list and not evidence about individual records.
- Each to-many `expand` pages on its own cursor. An unfinished nested page makes that parent's answer incomplete.

## 4. Recover through an equivalent authorized path

When a path fails with `VALIDATION_FAILED`, `BAD_USER_INPUT` or an unsupported traversal, try the next equivalent path for **that fact**:

1. **Expand** the relationship from the parent root.
2. **Reference read**: read the parent's reference ids, then query the target root with `id ==` filters in batches.
3. **Inverse filter**: query the target root, filtering on its reference back to the parent's id.

Rules:

- At most **3 paths per fact**, and never the same path twice (no cycles).
- **`FORBIDDEN` ends the fact.** No alternative path, no other transport, no rephrasing. Discovery never grants permission.
- An alternative must keep the approved account, resource scope, projection and purpose. If it would change any of them, do not send it.
- If every path fails, give a **qualified partial answer** (section 6).

## 5. Population and identity across sources

- Join records only on an identity both sides share: vendor plus serial (Cisco IQ's serial identity scheme), or a typed id from the same namespace. **Never join on hostname alone.** A hostname-only match makes the record `ambiguous`, not `not found`.
- Two candidates for one record are `ambiguous`: claim neither presence nor absence.
- Reuse reliable evidence (inventory, testbed, memory) for membership. Keep each identifier's namespace. A testbed's device name is not a Cisco IQ id.

## 6. The answer ledger (always)

Every answer reports:

- **requested**: the distinct records asked about (the denominator; never only those a join returned);
- **covered**: records with every requested fact resolved;
- **unresolved**: each other record with a reason (`ambiguous`, `forbidden`, `no_path`, `not_visible`, `incomplete`);
- a **source reference** per claim (root, path, record id);
- the **retrieval time**, plus the observation time when the record carries one. Otherwise say freshness is **unknown**.

## 7. Reuse metadata carefully

- Reuse `discover`/`describe` results only for the same endpoint, registration (account and key) and contract.
- On `VALIDATION_FAILED` for a cached field, on a key rotation or permission change, or on a tool-list change, throw the cached metadata away and describe again.
- Keep metadata and results separate: a cached schema is not data.

## 8. Integration gaps

Some documented reads have no MCP route. Examples are object storage (`system` buckets and objects), `iam` regions and partner discovery. NetClaw does not read them through another interface on its own. Report the gap and what would close it. File access and binary content are never assumed. REST-only behaviour (`Link` paging, conditional `304` reuse, `Retry-After`) does not apply to the MCP tools.
