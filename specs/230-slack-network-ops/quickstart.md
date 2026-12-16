# Request a Network Ops report

Follow [gateway setup](../../docs/NETCLAW-ON-ITENTIAL-GATEWAY.md) to connect Slack and bind the reviewed NetClaw Network Ops definition. In the configured channel, mention the bot with a report subject.

> @NetClaw run NetClaw Network Ops for a read-only summary of lab inventory counts

To use the fixed summary of NetBox and CML counts when a subject is omitted, set `inventory_default` to `true` in the private gateway binding. Leave it disabled to ask what to investigate.

The bot reports the session reference in that thread. Open each Work Center link in your signed-in Itential browser. Review the report there. Make your own decision. The bot cannot complete the task. A session can finish even if the report was rejected.

For a status update or to recover a missed link, reply in the original thread.

> @NetClaw NetClaw Network Ops status

The automatic watch lasts up to 24 hours. If the bot reports an unknown start, check Agent Sessions before issuing another request. Do not replay the original event.
