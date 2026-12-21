# Operator and client contract

Legacy clients keep their tool names and default response schemas. The operator may enable selective static inventory, read limits, scoped connection reuse and compact or typed output. See the [operator walkthrough](../quickstart.md).

- Single show, batch show and diagnostic helpers must distinguish device I/O failure from parsing failure. A supported fallback is a cleaned observation from the same read.
- A budget refusal has an error status and a reason. Limited reads carry scoped totals. An uncertain timeout names the affected device and leaves cleanup unconfirmed. No command, credential or unredacted exception is added to cancellation state.
- HTTP requests keep the bridge's loopback bearer, bounded response, matching JSON-RPC IDs and notification behavior. Session attachment rechecks the initial identity before dispatch. Managed private operations retain their own one-use admission.
- Structured mode carries an object and compatible text. Neither raw parser traces nor new authority come from a client. Tests must distinguish acknowledgement, completion and lost replies.
