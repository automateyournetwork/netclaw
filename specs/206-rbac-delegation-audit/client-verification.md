# R17 named access on HUD, VS Code and Mobile

The three clients negotiate `resourceAuthorization` schema 1 on a protected Border. After sign-in, the current named session requests its available actions. A reviewer opens an assigned inbox reference independently of the requester’s private workspace. The exact review shows requester, action, targets, redacted summary, change reference, revision, digest and expiry. Decision submission rereads that review with the same named session. A confirmation from that read stays in memory. Each client records a scoped sent marker before the decision and can read the original status after a lost reply.

The requester can inspect its approved original, explicitly confirm execution and look up the original outcome. All three clients reread its exact current status, check the session and persist a per-original marker before a send. The two mapped-device diagnostics use a fixed NetBox device summary or show-version adapter. The clients remember an independent diagnostic reference for recovery.

The HUD also supports revision-checked policy assignment, including a first site-scoped grant. The native clients use their existing HTTPS connection, installation or cluster binding, cookie, Origin and CSRF controls. Knowledge searches return scoped document metadata. A negotiated peer permission check reports eligibility and expiry without launching a tool. The legacy Mobile approvals URL accepts only inbox navigation and rejects supplied review IDs, credentials, fragments or decision parameters.

## Actual client observations · December 3

A fresh standalone Border and protected HTTPS HUD ran on loopback with a private campaign CA. The operating interfaces used named test identities with distinct immutable subjects. Trusted management bootstrapped and seeded the first policy administrator and recorded synthetic independent custody for the test people. A published change template resolved its device using the regular HTTPS inventory adapter against a synthetic, token-protected NetBox response. The synthetic change exercised review and audit. The campaign made zero device changes.

| Client | Observed outcome |
| --- | --- |
| HUD, Chrome 158.0.8127.89 | The first policy administrator replaced revision 1 with scoped Engineer, Approver and Auditor assignments. In separate browser contexts, the engineer submitted a managed plan and had no reviewer inbox, the assigned reviewer approved the exact revision and the requester retrieved its approved state. The authorized audit view returned the same review. Browser storage inspection found no command template or confirmation. |
| VS Code 1.149.0 on macOS | The installed extension development host opened the native assigned-review picker and exact confirmation modal. Cancel left the original pending. Approval recorded the distinct reviewer. After account switch, the retained reviewer scope refused reuse and the engineer recovered the original approved status. |
| VS Code stale and revoked review | A trusted test operator edited the plan during the first native modal. The digest/revision recheck prevented submission. The reopened modal showed the new review. An account revocation during that modal also prevented approval. The requester independently confirmed the same review remained pending at revision 3. |
| Mobile, iPhone 17 Pro simulator on iOS 26.5 | The compiled production CloudOwnerScreen loaded a real named session, opened its assigned inbox, displayed the exact change and requested OS biometric confirmation. A Face ID match delivered by the simulator allowed a fresh server review and one independent approval. A subsequent authorized lookup returned the original approved status. |
| Mobile revocation during local confirmation | An assigned review opened in the running application. Management revoked that reviewer before the simulator Face ID match. The client dropped its session, sent zero decision requests and the requester retrieved the same pending revision by the managed preparation nonce. |
| Mobile OS link and Face ID cancellation | A separately launched production app received the substituted approval link through iOS. Its native scene refused it. With the real named reviewer signed in, the app opened its independently assigned pending revision. The simulator supplied a Face ID nonmatch. The external native observer tapped the system Cancel button and the app returned to the foreground. Across the observed sessions the Border recorded two capability checks, two inbox reads, two exact review reads and zero decisions. The requester recovered the original pending revision and digest. |
| Browser original preparation recovery | An authenticated Chrome session recovered the exact pending review using the original persisted plan and nonce. |

The Mobile qualification used simulated Face ID on an iPhone simulator. Physical iOS and Android remain unverified. The initial clean-worktree iOS build required a local GoogleService-Info.plist. Qualification used private synthetic Firebase app settings. The original attempt with incomplete synthetic settings stopped before the app could open. Each successful launch used the campaign CA and supplied the private test login after launch. R16 provider acceptance and release decisions remain separate.

## Original evidence

The private archive is `~/.local/share/netclaw/spec206-clients-uKBpraPS/`. The following SHA-256 hashes identify sanitized original observations.

| Observation | File | SHA-256 |
| --- | --- | --- |
| Browser session, policy change, decision and query | `browser-evidence.json` | `a5d0efc42377df5c6da1f048ce1feeec7732be7ab2ff8a3a8948f1a64de1c0ce` |
| Native editor cancellation, decision and account switch | `editor2/result-1796327317521.json` | `3b30be4bb5f9e3b593db08e02831ebeeb0f0f762cb49e021988646a052ad3b84` |
| Native editor revision change and revocation | `editor4/result-1796327500891.json` | `90a14e04cf28115e057f3ff624dda9c00e263655528c0101c6f03bd14c442873` |
| Simulator biometric approval and original status | `mobile-evidence.json` | `d63c3b3299c8841cf155b92fee0ec8e299191a4de6266e0e918a76a5041bf7c7` |
| Simulator revocation test output | `mobile-native-fresh-fault.log` | `6df2590bd5b054efc3f2d0adc170aae706a174b3e8901636c647741fc973daa5` |
| Revoked reviewer’s original state from the requester | `mobile-fault-original.json` | `0c5ae9d855cbc633ceeeee6e7022193adfa0ee259f48735574adfdc14626bf52` |
| Browser original preparation lookup | `prepare-status-evidence.json` | `451e29f590b1bc39229f383b648fc92812132e6b9af8d36563e43629d6454ffb` |
| Browser revocation, WebSocket and protected HTTP ingress | `ingress-browser-evidence.json` | `c0afa2dda0fcd441a7b27ed23f83295bc69dc00345b8773301632ea2428e8c36` |
| Native OS interruption and requester recovery | `mobile-os-cancellation.json` | `861271d39e52bcabcdd376aa170106e916f5d5af301bb8582b9fe29e6f8fb598` |
| Ordinary iOS app URL delivery and refusal | `ordinary-app-j4vuq7ba/ordinary-links.json` | `e063b240b4f8e8aea1a741a2d5814482599f3a2534b61bd1a19b052e767769fe` |
| Authenticated substituted URL and original recovery | `ordinary-app-j4vuq7ba/authenticated-substitution.json` | `750053a50073d740bb6ecc1b1fda2dd974a177cedf6b57bb9487354603d00a38` |
| Native Face ID Cancel and requester recovery | `ordinary-app-j4vuq7ba/mobile-system-cancellation.json` | `ce19f29c058dc8a45111d7a4f88623f5749d3d46c156b312df95f0b59bc6dee1` |
| Passing iOS native cancellation observer | `ordinary-app-j4vuq7ba/final-cancel.log` | `2a1476d094bc68c0efad7b7b6fc143a828dbb8a896e2e62f6d918e1f5e3390c3` |
| Ordinary app simulator, synthetic input and four listeners retired | `ordinary-app-j4vuq7ba/retirement.json` | `98a639ca3042022caea0fa677250fefdcada75fb334816d88c3bac920ab9a2ee` |
| Private CLI and MCP agent denials | `qualified-ingress-evidence.json` | `14903c0b431e4a26d339715dad0638b7602aff982ea28a3e86e74cac42b5b0bb` |
| Final inbound effect ledger | `final-effect-ledger.json` | `dbf3e348f5eeaa48c93a05dcf1597b032b2e82c212638e67cfd0f5a3b5b24432` |
| Owned simulator, services and listeners retired | `retirement.json` | `ab082ed73bf64a72f4c4467ffd385bb3c7239faa75eeee535df6a5339e461017` |

## Protected ingress and native limits

Chrome opened a pending assigned revision before management revoked its reviewer. The next capability check returned HTTP 401. The browser sent zero decisions and the requester recovered the same pending revision. A signed-in requester received 404 for reviewing its own change. Both a signed-in WebSocket upgrade and an anonymous upgrade to the protected TLS Border returned 403. The unclassified agent action and legacy chat route returned 404. The engineer’s normal trusted CLI policy-read command was refused.

The installed VS Code assistant MCP started over stdio and advertised its five existing tools to the official MCP client. Its normal host-local registration could not open this protected Border, and its constructor refused a protected HTTPS endpoint. The assistant registration carries its own installation identity and delegation option. It does not convey the immutable named user and fresh CSRF/session evidence that R17 requires. The scoped, signed two-child diagnostic has a separate typed user entry. The free-form assistant, general terminal and provider tool permissions remain outside that entry. The retired Border had zero delegated tasks, protected operations, named diagnostic operations, named workflow children and device/change dispatches. The fixture had no enrolled live device behind it.

On the simulator, switching to Settings during the review interrupted the app. A fresh requester sign-in confirmed the same pending original and the observed client sent zero decision requests. The production Mobile parser refused identifiers and decision parameters in source tests. The initial Flutter integration harness mounted CloudOwnerScreen directly and received zero URL events with both versions of app_links. SpringBoard held the first external open for user confirmation. A fresh simulator launched the ordinary lib/main.dart application, and a separate native XCUITest accepted the system Open prompt. The actual iOS scene rejected a URL carrying a substitute review and approval parameter and accepted the canonical inbox URI for forwarding. The production Border recorded zero access requests during those two opens. An additional malformed open reached the app with an authenticated reviewer. The signed-in session retained access to its independently assigned pending original. The project retains its original dependency lock.

HUD built and its full serialized source suite passed 600 tests with one skip. VS Code passed type checking, the extension build and 233 tests with three skips. Flutter static analysis passed and the full serialized Flutter suite passed 546 tests. During a simultaneous simulator build, a chat retry test encountered a missing temporary file after teardown. That case subsequently passed all six tests both in isolation here and in a separate clean R16 archive. The test, screen and conversation store were unchanged from R16. The native campaigns exercised independent approvals and recovery. Mapped-device UI execution, knowledge search, peer preflight and approved configuration execution were verified as client source paths; the client campaign performed no device configuration.

| Final verification | Private file | SHA-256 |
| --- | --- | --- |
| HUD full suite | `shipping-hud-suite.log` | `a1f0392fb3d9002fd721768d9c91cfcfba118d3b9c4b9c909968c49bf305045c` |
| VS Code full suite | `shipping-editor-suite.log` | `599d519f60454276293adec38f6d79c47e076cb22af29befbb19ce2a8672ac8b` |
| Flutter full suite | `qualified-mobile-suite.log` | `3aef0ee3985ec0d5a1839786f41c8d38d4154de08e9809cce32c0e28c96d74b8` |
| Flutter analyzer | `qualified-mobile-analyze.log` | `797d77cf29fc1b7d798a642a3e67a48e9491bbce96d9804747ffd92b12066918` |
| Isolated chat regression | `chat-retry-isolated.log` | `a5c4ade6aed95d24e3b783431ca508e4ae9a5496fe66e4b3cec2c0eb4d42f9aa` |
| R16 isolated comparison | `r16-chat-retry.log` | `9b9fae488da2bcb1f6740c4e7c6c29d04637df145c25a7af5f302c7e167d4407` |
