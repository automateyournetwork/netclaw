# Research

Tested on 2026-12-23 on a reserved DevNet Catalyst 9300-48T, IOS XE 26.02.01, through `pyats_rest_request`.

| Request | Live result |
|---|---|
| Model list with `fields=name;revision` | 200, about 41 KB |
| One interface, native, IETF, OpenConfig and operational models | 200, 0.1 to 0.3 s each |
| Selected fields from interface and environment operational data | 200, under 1 KB |
| Unknown path | 404, `uri keypath not found` |
| BGP state with no BGP configured | 200, with only empty default entries |
| `PATCH` of one description, then `DELETE` of that leaf | 204 each. The interface returned to its earlier state |
| `PATCH` with an unknown leaf | 400, naming the leaf. Nothing changed |

## Decisions

- **Fix the existing tool.** The first test called the function directly and passed. Through the MCP layer, every JSON body was refused, because the SDK decodes JSON strings before the tool sees them. [pyATS_MCP #30](https://github.com/automateyournetwork/pyATS_MCP/pull/30) fixes this.
- **No new tool.** The fixed one covers every case. It has no guard on destructive requests, so the skill sets the limits.
- **Certificates.** The switch has a self-signed certificate without an address, so even trusting that certificate fails the name check. The connector supports `verify` with a CA file or `false`. The skill recommends a proper device certificate. The live tests used `verify: false`, in a temporary testbed file only.
- **Pinning a certificate fingerprint** was considered. The connector opens its session internally, so it would need a patch to the library.
