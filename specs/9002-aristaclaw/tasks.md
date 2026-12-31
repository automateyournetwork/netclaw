# Tasks

- [x] T1 Prove a container runs from flash, unprivileged, in the management VRF
- [x] T2 Collector with fixed reads, absent-feature detection and size limits
- [x] T3 Parser to the shared tables, with a sanitized fixture
- [x] T4 Sign-in and privilege mapping over eAPI
- [x] T5 Change types, session driver, guards and automatic rollback
- [x] T6 Image, daemons and stop behavior
- [x] T7 Chat page accepts EOS answers, from source
- [x] T8 Contract suite `eos_edge`
- [x] T9 Operator guide
- [x] T14 AI agent container, read tools only, key hidden and encrypted
- [x] T15 Agent answers with a real model
- [ ] T16 Rebuild and commit `deploy/catalyst-edge/chat-dist` (maintainer): `cd ui/netclaw-visual && npm ci --ignore-scripts && npx vite build -c vite.chat-edge.config.js`
- [ ] T10 Maintainer agrees scope and spec number
- [ ] T11 Rebase on spec 9001 and repeat the live checks
- [ ] T12 Version, changelog and release notes, coordinated with the maintainer
- [ ] T13 MLAG and a physical platform
- [X] T14 Keep device code out of `chat_app.py`: the EOS profile hands the chat its wording (`tests/eos_edge/test_platform_wording.py`)
- [X] T17 Path and client answers on EOS: right exit port, EOS terms, connected routes without "via None", the switch's own MAC never listed as a host (`tests/eos_edge/test_paths.py`)
