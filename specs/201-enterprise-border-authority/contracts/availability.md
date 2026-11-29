# Deployment and outage contract

| Arrangement | Event | Expected operator result | Evidence |
|---|---|---|---|
| Standalone on-prem Border with local dependencies | Cloud routes and cloud identity unavailable before startup and on restart | Local Border and enrolled member complete an authorized local read | Border and member identities, local-only dependency and route inventory, original signed result and acknowledgment |
| Cloud HA with enrolled on-prem member | One Border lost, another eligible Border retains authority | Fresh requests can use the surviving authority | Local partial attachment observation, one effect and one fresh admission |
| One provider holds all eligible Borders and cloud claws | Complete loss of that provider or isolated equivalent | Cloud participants unavailable. Surviving on-prem member goes cold and continues heartbeat/reconnect attempts | Member-local transition timestamps, attempt counters, zero new protected effects |
| Same topology on restoration | Enrolled Border returns before quorum | Contact becomes visible, protected work remains unavailable | Pinned transport handshake, application-attachment state, authority refusal and unchanged effect counters |
| Same topology after quorum returns | Prior operation interrupted, new request separately approved | Original response can be reconciled or explicitly remains unknown. Fresh work completes once | Original ID and counters, independent new approval and result |
| One enterprise with cloud and on-prem Borders | Request enters opposite location from member | Its authorized route preserves the organization's caller, scope and member binding | Both directions, attributable receipts and refusal outside member scope |
| Independently administered peer | Explicit export withdrawn | New request under that export is refused | Peer/organization binding, recorded withdrawal and zero new member effects |

A WAN partition in a shared lab demonstrates the local behavior under loss of reachability. Record the fault mechanism and actual placement for every run. The outage test must distinguish operations already past an effect boundary from starts attempted during isolation. A reachable Border never grants emergency or ordinary users extra member permissions.

The [measured results](../verification.md) cover every row. In this implementation quorum is required to confirm current enrollment during the application handshake. A returning TLS peer can therefore be reachable while the local member still reports zero eligible attachments.
