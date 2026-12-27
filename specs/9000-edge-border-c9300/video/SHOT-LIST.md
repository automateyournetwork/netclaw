# Shot list: screens to capture (windows only, no secrets)

Capture with `video/tools/shoot.sh "<App>" <name> [delay]`. Passwords stay hidden; crop anything else.
Rule: nothing from the switch or sandbox is changed to get a screenshot. Read-only pages and `show` commands only.

## A. DevNet portal (Chrome, logged in)
| Name | What to have on screen |
|---|---|
| devnet-01-sandbox-catalog | DevNet Sandbox catalog, search "Catalyst 9300" |
| devnet-02-catalyst-card | The Catalyst 9300 sandbox card/detail page (reservation durations 8 h to 5 days) |
| devnet-03-my-reservations | My reservations list (status, time left) |
| devnet-04-reservation-details | The reservation detail: switch address, VPN info (passwords hidden) |
| devnet-05-anyconnect | AnyConnect/VPN connected state (menu bar item only) |

## B. App Hosting documentation (Cisco docs)
| Name | Page |
|---|---|
| docs-01-app-hosting-overview | IOx / Application Hosting on Catalyst 9000 overview |
| docs-02-app-gig-trunk | AppGigabitEthernet trunk and vNIC networking |
| docs-03-resource-profile | app-resource / custom resource profile (memory, CPU) |
| docs-04-docker-run-opts | `run-opts` and docker-run options |
| docs-05-guest-shell | Guest Shell (the 2024 Cisco Live idea) |
| docs-06-ssd-storage | USB SSD / app-hosting storage |
Tell me if you want me to look for the exact URLs; I will not guess links.

## C. Your setup (Terminal, read-only commands)
| Name | Command/screen |
|---|---|
| setup-01-show-iox | `show iox` (already open) |
| setup-02-app-hosting-list | `show app-hosting list` |
| setup-03-app-hosting-detail | `show app-hosting detail appid netclaw_edge` |
| setup-04-version | `show version \| include uptime\|Version\|Model` |
| setup-05-repo-env-names | `.env` key NAMES only, never values |

## D. NetClaw on the switch (after the other session finishes FRR)
`/edge`, `/chat`, `/chat/canvas`, `/edge/viz`, plus the routing views once BGP/OSPF/EIGRP/IS-IS neighbours are up.

## E. New in the 2.2 candidate (2026-12-25)
The full still list (S01-S30) and clips (W17-W30) for the new cards live in `ASTRA-VIDEO-WEB-CAPTURE-FOOTAGE.md` (section 3b). Cards: Time and NTP, Border container, Timeline, Why? drawer, Layer 2 stability, Cables optics and power, Queue statistics, Control plane and tables, Logins certificates and licence, Trends, NetFlow and QoS (cards and `/edge/viz` panels).
