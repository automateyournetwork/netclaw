# Data model

| Entity | Identity and constraints | Lifetime |
| --- | --- | --- |
| Invocation | Collector-generated ID, optional exact tenant, device, platform, original command, observation milliseconds, parser version. VRF and host come from the validated command. | One authorized attempt |
| Capture | Immutable invocation identity attached to original output. Recovery requires exact equality with the parsed invocation, including the timestamp. | Local process only |
| Lookup | Schema version, targeted scope, normalized command context, optional prefix, protocol, quality, reasons and ordered paths. One IPv4 host per request. | Sanitized result may enter an operator-controlled snapshot |
| Path | Descriptor position, selected marker, hop, interface, metric and share. Field provenance distinguishes parser output from deterministic recovery. | Same scope as the lookup |
| Analysis | Evidence reference, sanitized observations, limitations and next facts. | Existing analysis retention |

A command may succeed and parsing may fail. A parse may succeed and evidence may remain incomplete. Only a validated complete or recovered observation can describe next-hop candidates. Processing never changes a device or authorizes a next read.
