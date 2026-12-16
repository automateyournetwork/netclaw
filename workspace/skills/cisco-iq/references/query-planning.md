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

### Large discovery and skill results

OpenClaw 2026.10.35 was tested with a real Gateway, a scripted provider and synthetic MCP
data. In a single trusted cell reduce the full result to the exact names, kinds, field constraints
and relationships needed. Match case exactly. For example, `describe({"name":"asset.physicalAsset"})`
uses a bare name. Only an advertised entity permits `"from":"entity:asset.physicalAsset"`.
`product.Product` is a schema type and `product.product` its wire discriminator. The Product download
declares no Product list action. Prefer the confirmed asset relationship until a direct root is proven.

If the first cell returns a saved reference, use the returned `value.reference.id` in the same
reply and catalog. For the observed wrapper, this later cell extracts one exact match locally.

```js
const loaded = await results.load(id)
const rows = loaded?.structuredContent?.entities
if (!Array.isArray(rows)) throw new Error("incomplete discovery")
const matching = rows.filter(x => x.kind === "entity" && x.name === "asset.physicalAsset")
if (matching.length !== 1) throw new Error("unresolved entity")
return { name: matching[0].name, urn: matching[0].urn }
```

The local variable `id` must contain that actual handle. Validate the full payload and its
completeness indicators first. A preview or a different shape cannot resolve the entity.
`skills_read` returned an object with `name` and `content`. Store expiry, cancellation, permission
changes, catalog replacement or a new reply can invalidate the handle. Treat `invalid_input` on
a missing handle as a local failure. Halt the request owner. Never substitute a new backend read.
Native guest code can catch a failure. Use the operator's isolated bounded path for strict limits.

Keep the unchanged skill and schema within their approved lifetime. Batch the work into one
delegation, keep intermediate pages local and settle once with counts, gaps, provenance and time.
Retain the existing prompt prefix. Cache hits and billing must be measured separately.

## 3. Read in sets

- Project only the needed fields (`select`); batch distinct ids (for example 50 per approved request).
- Follow a typed reference by its id, for example a finding's `procedure` (`/system/v1/procedureDefs/<id>`). Never follow one by searching on a name.
- Aggregates: `groupby` + `apply` (+ `having`) for counts per bucket, `compute` for derived values. An aggregate is not a list. An inverse aggregate (`x-inverse-queryable` with `query: AGGREGATE`, declared on assets via findings) gives counts per asset, not a reverse list and not evidence about individual records.
- Each to-many `expand` pages on its own cursor. An unfinished nested page makes that parent's answer incomplete.

## 4. Recover through an equivalent authorized path

When a path fails with `VALIDATION_FAILED`, `BAD_USER_INPUT` or an unsupported traversal, stop under a first-error rule. Otherwise review the next equivalent path for **that fact** and obtain approval within the same allowance.

1. **Expand** the relationship from the parent root.
2. **Reference read**: read the parent's reference ids, then query the target root with `id ==` filters in batches.
3. **Inverse filter**: query the target root, filtering on its reference back to the parent's id.

Rules:

- At most **3 paths per fact**, and never the same path twice (no cycles).
- **`FORBIDDEN` ends the fact.** No alternative path, no other transport, no rephrasing. Discovery never grants permission.
- An alternative must keep the approved account, resource scope, projection and purpose. If it would change any of them, do not send it.
- If every path fails, give a **qualified partial answer** (section 6).

## 5. Population and identity across sources

- Join records only on an identity both sides share: physical vendor, model and serial, virtual `deviceIdentifier`, or a typed id from the same namespace. Vendor plus serial alone identifies candidates. **Never join on hostname alone.** A hostname-only match makes the record `ambiguous`, not `not found`.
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
