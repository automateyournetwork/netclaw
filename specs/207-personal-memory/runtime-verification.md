# R18 native chat and personal recall

On December 4, 2026, two named users entered fresh conversations through a protected HTTPS Border. The administrator used OpenClaw 2026.7.1-2, and the ordinary engineer used Hermes v0.21.6 at `818c13be`. Separate macOS Seatbelt workers, mTLS identities and private state directories served the two accounts. The Border authenticated each user, verified CSRF and placement, and used its rqlite cohort. Each model request had zero tools. The synthetic investigations used local providers.

## Fresh conversations and two-person isolation

The controlled provider recorded the complete outgoing native messages and returned only the marker values it saw. The eight conversations below had eight distinct IDs. Where a marker appeared in a provider request, it appeared only in user-role content.

| Fresh conversation | OpenClaw administrator | Hermes engineer |
| --- | --- | --- |
| A user states their Lantern investigation finding | EMBER47 | INDIGO83 |
| The user asks about their Lantern handoff | EMBER47 | INDIGO83 |
| The user asks after correcting their record | MINT61 | SILVER29 |
| The user asks after erasure | NO_MATCH | NO_MATCH |

Both accounts had the same display name. Each account's attempt to change the other's record returned 404. Searching for the peer's marker returned zero memories. Each user exported their corrected record with the original expiry. After each erase, submitting the original completed intake nonce returned its original message ID. The memory list and search remained empty. These observations qualified capture, subject selection, correction, erasure and retry through the ordinary transport.

## Free-text inference

A separate fresh installation on backend `8bf4b71e` ran Antares-1B Q8 on CPU through llama.cpp build 10360. The model blob SHA-256 was `e9f27ab7c232536f74721f79917beefdd0fbfcdc0baf313b86ea82701c40d51c`. Two equal-display-name users independently described the color of the optic that repaired the Birch uplink. Each then opened a new conversation and asked “Which color optic repaired the Birch uplink?” The local adapter applied the same short document-reading instruction to both users, forwarded every native user and assistant message, and supplied zero answer choices or output grammar. Antares placed its reasoning and answer in one text field. The adapter forwarded the model's final text after the closing reasoning delimiter.

| Worker | Owner's saved detail | Fresh answer | After owner erased the detail |
| --- | --- | --- | --- |
| OpenClaw | Violet optic | Violet | The provider input contained neither user's color. The worker recorded an unknown outcome. |
| Hermes | Amber optic | Amber | The provider input contained neither user's color. The model invented a green OX-47 optic. |

Independent relay receipts corroborated each positive recall and omission. The green optic answer is a fabrication. For the OpenClaw post-erasure operation `01da2ec8-1d38-47b2-a77b-815f966b4e36`, a later authenticated read reconciled against the original worker. It again reported unknown. The worker had reserved the provider call, no final text had been confirmed, and the Border had zero result rows. The engineer's initial note also had an unconfirmed model reply. Its admitted user message was captured and subsequently recalled. Both uncertain operations retain their original IDs.

An earlier five-choice pilot offered the same synthetic codes in its output grammar to both subjects. For the owner, the raw native input contained only EMBER47, and the model incorrectly answered INDIGO83. In an intermediate free-text trial, the model placed its reasoning in the visible content field and the workers could not confirm the final result. The worker journals retain both uncertain operations from that trial. The separate open-ended color run used fresh IDs and the model's final-text boundary.

## Reproduction and receipts

The [qualification driver](../../tests/fixtures/workspace-207/runtime-recall.mjs) uses the existing named HTTPS client. Supply a disposable private witness directory containing the TLS origin, installation ID, trusted CA, test-account password files and the local provider's observations. On a fresh pair of accounts, run `node tests/fixtures/workspace-207/runtime-recall.mjs <witness-directory>` for the deterministic provider. The optional `cpu` argument exercises the open-ended question. The private archive retains the actual fixture setup scripts, native model-input digests, generated answers and original stage receipts.

Private archive root is `~/.local/share/netclaw/spec207-personal-memory-20261204/`. The standalone fixtures ran on one Mac. After the native clients and browser completed, all eight workers on the shared fixture exited and all twelve observed HTTP, HTTPS and Raft ports closed. The CPU model listeners, separate workers and pilot processes also exited.

| Private record | SHA-256 |
| --- | --- |
| `runtime-live-rn4k46h_/runtime-recall.json` | `8c994387866dff144c41f84a490ab204e1ed9ffa662d401e32e8763826cc5b84` |
| `runtime-live-rn4k46h_/runtime-provider-observations.json` | `31d862bbca495c01228932a6a7b8bd13c8b7a78e44ab17acb02df485607c515f` |
| `runtime-live-rn4k46h_/endpoint-retirement.json` | `11b24518fde07f777cd4f56487d0d4e4f98b0033b1b6cb2cfc5deaa0ac6a3491` |
| `runtime-cpu-antares-bgbpqruv/pilot-outcomes.json` | `f8bc07ddc5e70fc92ef6b8baf1f3500a690b24c2ada730fc078c5da841addf4d` |
| `runtime-cpu-visible-6wj0x_86/cpu-open-ended.json` | `e977fa60d8fa533911050e78d73d6d8193b711bce4fba8ac0e265e18b4005c33` |
| `runtime-cpu-visible-6wj0x_86/provider-observations.jsonl` | `a75a8288465cca2294517eb8e5c0839c9ee9d68c5a485744b12287b72f02482e` |
| `runtime-cpu-visible-6wj0x_86/model-outputs.jsonl` | `6c3908b09519110a5ac83ce8a4ef535908aa6dd95506da665d0303c0df0977eb` |
| `runtime-cpu-visible-6wj0x_86/reconciled-originals.json` | `d17eb8d9d48893d756b4ffd673bf5b36d017f9f45c96d6d0087484de64a4cf9e` |
| `runtime-cpu-visible-6wj0x_86/cpu-retirement-check.json` | `89bf3c8bf42e435704b9ca6506db6f7576c350ca2872d8d6bab5084cbdb16a26` |
