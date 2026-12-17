# Spec 238: ISE get-by-id tool and admin-group guide (2.1.15, follow-up to spec 235 and #473)

- FR-1: A read-only `ers_get_by_id(resource, id)` tool returns one ERS object. `resource` must be an ERS resource already listed in `urls.json`; `id` matches `[A-Za-z0-9-]{1,64}`; the path is built only from those two validated values.
- FR-2: `docs/ISE-MCP.md` documents the ISE admin groups per API family (ERS/OpenAPI vs MnT) and the removed endpoints.
- Decision: no per-version endpoint gating. The two removed endpoints are unavailable on ISE 3.4; supporting older ISE would need a version probe and is not reviewed. Recorded as a known limit.
- Delivery: another hash-pinned edit set (`tools/factory.py`, `server.py`) in `config/fastmcp-external-patches.json`.
