# CatClaw in VS Code (Edge Border profile)

Status: **unpublished candidate** (a pre-release `.vsix` may be built locally for review; nothing is published or deployed to the box or the switch; the client-build release gate stands: owner approval required).
Server: `mcp-servers/catalyst-edge-mcp/vscode_profile.py`. Extension: `extensions/netclaw-vscode` (`src/client/edge.ts`, `src/views/edge.ts`).

## How to connect

1. In VS Code: **NetClaw: Add connection → Cloud Border**, enter `https://<your-edge-host>:8443` (a bare origin, no path).
2. **NetClaw: Sign in to cloud Border**: choose *Named account* and enter your **switch** username and password (the Edge checks them against the switch; privilege 15 = "Administrator" label, anything else = "Operator"). The password goes in one HTTPS request body, never into a URL, a log or the saved profile.
3. The **CatClaw** icon appears in the Activity Bar. Run **CatClaw: What can I do here?** for the walkthrough.

If discovery fails the message now names the check that failed (for example `Failed check: Border role and execution mode`). An Edge that predates the profile answers without `role: "border"` and the message says so.

## What the Edge advertises (`GET /api/runtime`)

```json
{"kind":"openclaw","role":"border","installationId":"<uuid>","label":"NetClaw Edge Border",
 "netclaw":{"version":"<VERSION>","minimumClient":"2.0.0"},
 "readiness":{"ready":true,"executionVerified":false},
 "capabilities":{"protectedProfile":true,"protectedOperations":true,"protectedProduction":true,"identityAdministration":{"schema":1},
   "edgeProfile":{"schema":1,"features":["connect","sign-in","status","findings","timeline","why","ask","cards","members","neighbours","chat","refconfig","handoff"],
                  "edgePath":"/edge","compatibilityFlags":true,"protectedOperations":false,"explainAsk":true,"writes":false},
   "attachments":true,"modelSelection":false,"effort":false,"convergence":false,"federation":false,"hostedAvatar":false,"writes":false}}
```

**Honest limits of this contract.** The extension's discovery accepts only (a) *open-lab* Borders, which advertise "anyone can use this" (the Edge must NOT, it requires a real switch login), or (b) the *named account* contract, which also demands `protectedProfile/protectedOperations/protectedProduction: true`. The Edge runs no protected owner operations; those three flags exist only to satisfy that contract, and `edgeProfile.protectedOperations: false` / `compatibilityFlags: true` say so. An older (2.0.0) extension therefore connects and shows an Edge as a named-account Border whose operations answer 501; the new Edge mode hides all of that.

## Features

| Feature | Status | Source endpoint (all need the switch sign-in) |
|---|---|---|
| Discovery, sign-in, sign-out | **Built, tested** (real extension code vs the live handler) | `GET /api/runtime`, `GET/POST/DELETE /api/hud/owner/session` |
| Status bar colour + reason, click = Why? | Built; data adapter tested; **not seen in a running VS Code** | `GET /api/hud/edge/status` (catclaw_health verdict) |
| Findings tree (severity → card) | Built; adapter tested | `GET /api/hud/edge/findings` (`findings.all_findings`) |
| Problems panel (source `CatClaw`, severity mapped, virtual `catclaw://edge/<card>` docs) | Built; mapping tested | same as Findings |
| Timeline tree (episodes expand) | Built; adapter tested | `GET /api/hud/edge/timeline` (`timeline.timeline`) |
| Cards tree + card page (data, plain words, Why? evidence) | Built; adapter tested. Lists the **extension cards** (card_ext registry) and the **core dashboard cards** (`explain_cards.CORE`, section "Core dashboard cards"); a core card's page shows its description plus the Why? evidence | `GET /api/hud/edge/cards[/<id>]`, `GET /api/hud/edge/explain?card=` |
| Ask NetClaw on a card | Built; **needs the explain/ask route** (`explain_ask.py`, another agent's). Advertised as `edgeProfile.explainAsk`; the card page hides the box when absent | `POST /api/hud/edge/explain/ask` (same guards as `/edge/api/explain/ask`, header `X-Edge-Action: explain`) |
| Members tree (cold / warm / hot from the supervisor's `members-status.json` via `capabilities.read_member_status`; on-box supervised members such as netbox/pyats are listed even if the Border does not enrol them; state, live, on-box/NCFED remote/phone) | Built; adapter tested | `GET /api/hud/edge/members` (`members_api.remote_members`) |
| Routing neighbours tree | Built; adapter tested | `GET /api/hud/edge/neighbours` |
| `@catclaw` chat (wakes a sleeping gateway first, shows the state) | Built; reply adapter tested; **not run in VS Code Chat** | `GET /api/chat/gateway`, `POST /api/chat/gateway/wake`, `POST /api/chat/conversations`, `POST /api/chat` |
| CatClaw: Why is this red? | Built | worst finding → card page |
| Parent-switch reference config; diff against running-config | Built; server side tested with a fake switch | `GET /api/hud/edge/refconfig`, `GET /api/hud/edge/refconfig/running` (policy-gated `show running-config \| section <kw>`; lines that may hold a secret are withheld) |
| Open Dashboard / Live Telemetry (`/edge/viz`) / Chat page / Timeline / Mobile enrollment | **Opens inside VS Code** (Simple Browser via the loopback proxy, see below); system-browser one-use ticket is the fallback | `POST /api/hud/edge/handoff` → `GET /edge-profile/open?ticket=` |
| Change workflow (proposals, approve/apply) | **Designed only, not built.** Use `/edge`, where it stays behind privilege 15, `X-Edge-Action` and its confirmation | `/edge/api/change/*` |
| "Open in VS Code" link from the Edge pages | **Designed only** (the page owner is another agent) | see below |
| Everything else the ordinary extension offers (operations, accounts, workspace, SSO, RAG, MCP, terminal, testbed, N2N, graph) | Answers `501 {"error":"not_available_on_edge"}`; commands say "not available on an Edge Border" | `/api/hud/*`, `/api/n2n`, `/api/graph`, `/api/terminal/*`, `/api/testbed/*`, `/api/mcp/*`, `/api/rag/*`, `/api/budget/*`, `/api/env/*` … |

Nothing here changes the switch, the model, members or NetBox. Those stay on the Edge web pages.

## Full pages inside VS Code: the loopback embed proxy

The Edge refuses framing (`X-Frame-Options: DENY`, CSP `frame-ancestors 'none'`) and its cookie is `SameSite=Strict`; relaxing either would weaken the Edge, and `/edge` belongs to other modules. So the **extension host** runs a tiny proxy (`src/client/edgeproxy.ts`) and VS Code's built-in **Simple Browser** (`simpleBrowser.api.open`) shows `http://127.0.0.1:<port>/<token>/edge`. Simple Browser was chosen over our own webview+iframe: same iframe mechanism, but with VS Code's own port mapping (works when the extension host is remote), navigation bar and reload, and no extra CSP/script of ours to maintain. Setting `netclaw.edge.embedPages` (default on); if the embed cannot start (Simple Browser disabled, ticket refused, setting off) the commands fall back to the system browser with the one-use ticket, exactly as before. Commands: Open Dashboard, Live Telemetry (`/edge/viz`), Chat page (`/chat`), Timeline (`/edge#timeline`), Mobile enrollment (`/edge/mobile`; a 404 says the Edge does not serve it).

How it works: the proxy asks the Edge for a one-use ticket with the owner session, redeems it itself (server-side, in the extension host) and keeps the resulting `nc_edge` cookie **in memory**; every forwarded request carries that cookie. Because the Edge pages use root-absolute URLs (`/edge/api/..`), a request without the token prefix is accepted only with a same-origin Referer that carries the prefix and is bounced with a 307 to the prefixed path (no page body is rewritten). On a 401 or a bounce to the sign-in page it renews the ticket once and replays. The embedded `/edge` page is the real page: whatever the signed-in switch user may do there (change workflow, model, members) is gated exactly as in a browser (privilege 15, `X-Edge-Action`, confirmations); the proxy adds no capability and removes none.

### Threat model

| Threat | Control |
|---|---|
| Another local user/process uses the proxy | Bound to `127.0.0.1` only, random port; every path needs a 256-bit random token (constant-time compare) or a same-origin Referer carrying it; otherwise an empty 404. The token is in the Simple Browser URL (visible to the person at the screen, like any local URL) and never logged. Residual: a process running as the same OS user that can read the VS Code process memory or window can obtain it; that user can already read the extension's secrets. |
| DNS rebinding / a web page in a browser calling `127.0.0.1:<port>` | `Host` must be exactly `127.0.0.1:<port>` or `localhost:<port>` (else 421); the token is required in addition; there are no CORS headers (upstream `Access-Control-*` is dropped) and cookies are never used for the proxy's own auth. |
| Cookie leakage | The Edge cookie is attached on the extension-host side only; all `Set-Cookie` are dropped; the browser's own `Cookie`/`Authorization` are never forwarded; the ticket is one-use, 60 s, session-bound; no credential is in any URL. |
| Open proxy / SSRF | One Edge origin fixed at start (must be `https`), requests are built from a path only (no authority), `//`, `\`, control characters, `..` refused, redirects to any other origin refused (502), `/edge-profile/*` and `/api/hud/owner/*` (credential minting) refused. |
| Resource abuse | Request body ≤ 8 MiB (413), non-stream response ≤ 64 MiB (cut), GET header timeout 60 s, POST 15 min, stream cap 2 h, 64 connections; WebSocket upgrades refused (the Edge pages use `fetch` and `EventSource` only). |
| Lifetime | Stopped (cookie cleared) when the session ends, the connection changes, or the extension deactivates. |
| Header stripping weakens the Edge | Only on the proxied responses inside the extension host: `X-Frame-Options`, CSP `frame-ancestors`, `upgrade-insecure-requests`. The Edge itself is unchanged and still refuses framing from a browser. |

Never logged: headers, bodies, URLs, cookies. `netclaw.catclaw._embedState` / `_snapshot` are read-only diagnostics commands (the proxy URL is returned only when `NETCLAW_EDGE_TEST=1`).

## "Open in VS Code" deep link (designed, not built)

Shape: `vscode://NetClaw.netclaw/edge?host=<edge-origin>&card=<id>`; it would be handled by the extension's existing `onUri` activation (see `activationEvents`), which would select/offer the saved Edge connection and run `netclaw.catclaw.openCard`. The link belongs in the Edge page header (`hud_page.py`, not touched here).

## Tests and what was verified

* Python (`tests/catalyst_edge/test_vscode_profile.py`): a Python mirror of the extension's checks; the **real TypeScript** `discoverCloudBorder` and `OwnerClient` run by node against the Edge app served live on loopback; owner-cookie attributes; CSRF and Origin refusals; 501 fallback; ticket one-use/expiry; secret withholding; core cards in `/cards`; cold/warm/hot in `/members`.
* Extension unit tests: `test/edge-profile.test.mjs` (detection, route allow-list, adapters) and `test/edge-proxy.test.mjs` (Host/token checks, header stripping, redirect rewrite, ticket renewal, POST/Origin handling, size limit, SSE streaming, WebSocket refusal, stop) against a fake upstream.
* **Real VS Code** (`npm run test:edge-editor`, `scripts/edge-editor.mjs` + `test/editor-edge.cjs`): launches the installed VS Code (`--extensionDevelopmentPath`) against the real Edge app (`test/fixtures/edge-dev-app.py`: dev sign-in, canned findings/members) over HTTPS with a throw-away certificate. Asserts: discovery accepted, switch sign-in, status bar item, Findings/Cards (incl. core)/Members (cold/hot)/Timeline trees, Problems diagnostics (source CatClaw), Simple Browser tab titled by the real Edge page, the proxy serving `/edge`, `/edge/viz`, `/chat`, `/edge/api/state`, refusals, and proxy shutdown on sign-out. A screenshot of the window was captured.
* **Not verified:** a remote extension host (Simple Browser port mapping is VS Code's, not exercised); clicking inside the embedded pages by a human (a page screenshot was taken, interaction was not scripted); the real switch, the real box, a CA-signed certificate (the test trusts its own via `NODE_TLS_REJECT_UNAUTHORIZED=0`); chat with a live model; the explain/ask route against a live model; Windows/Linux editors.
