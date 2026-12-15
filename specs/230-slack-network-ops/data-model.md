# Persistent state

A private operator binding supplies the authorized team, channel, bot, actor, agent definition ID and hash of reviewed agent behavior. The binding is local to this gateway. Slack and Platform credentials come from the existing private mounts.

Each accepted message has a key derived from the bound Slack workspace, channel and exact timestamp. The row retains the initiating thread and actor, initial decision, timestamps and optional session ID. No prompt, report, access token or approval form is stored.

A start reservation precedes the outbound call. A known refusal is terminal. A lost response stays uncertain and must be reconciled manually. A confirmed session can be running, waiting on a person or terminal. Only the original session can advance its record. Each notification is reserved once before delivery. A retry of the original message cannot repeat the start or a previously reserved notice. Expired monitoring never implies rejection or approval.
