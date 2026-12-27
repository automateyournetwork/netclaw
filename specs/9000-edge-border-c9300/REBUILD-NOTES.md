# Rebuild notes (accumulate here; ship at the next rebuild, never during a recording)

| # | Found | Fix in the repo | On the box? |
|---|---|---|---|
| 1 | After every app restart the first CVE and PSIRT checks came back "Unknown: no VERDICT line, reply was empty" (the model API was not reachable yet through the tunnel) and stayed that way for 6 h | `risk_warm.py`: empty or no-verdict reply is transient (retried once), an unknown result is asked again in 5 min, up to 6 times; test added | NOT shipped. Until then press **Check now** on the card (one at a time) |
| 2 | In-place `app-hosting upgrade` did not bring new code; the overlay did | Find out why; rebuild the image and use it as the source of truth | Overlay in use |
| 3 | After a restart the Mac cannot reach the app until the container sends traffic to the gateway (stale gateway ARP) | Make the entrypoint send a gratuitous ARP / ping the gateway at start | Manual workaround |
| 4 | Overlay leftovers from older deliveries can shadow the image's code | Entrypoint should only apply an overlay newer than the image, or clear it on image change | Cleared once by hand (archive in `overlay-old.tgz`) |
| 5 | `viz-dist` extraction left a stray `viz-dist.new` and skipped `chown` | Ship viz as part of the image; if delivered by tar, `chown` first | Fixed by hand |
| 6 | NETCONF and SNMPv3 feeds are not demonstrated | Confirm on the switch, then record S08b | open |
| 7 | `catalyst_edge_rebuild.py --only gnmi` (rewritten) never run end to end | Run it on a fresh sandbox | open |
| 8 | Slack for CatClaw | Needs the user's Slack app tokens; egress widening approved | deferred by the user |
| 9 | Border model should be Opus 5.6 (members stay as they are) | On /edge use the Model card: Border = `anthropic/claude-opus-5-6`, approve; it takes effect on the next Edge restart | not changed yet (restart would interrupt recording) |
| 10 | Built-in tests show 'not run yet' after a restart | Baseline run about 90 s after start; filters, Up-only, L3 interfaces and counters cards, Change workflow lower by default | being built (not shipped) |
| 11 | Setting only the Border model moved every member with it (unset member default "followed the Border") | `model_config.resolve` and `risk_init.settings`: members default to sonnet-5-5, never the Border; regression test added | Box file pinned: `member_default` = sonnet-5-5 (backup `model-settings.before-member-pin.json`). Code ships at the next rebuild |
