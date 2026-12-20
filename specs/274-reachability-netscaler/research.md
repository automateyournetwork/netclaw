# Research

- **NITRO** (`/nitro/v1/config/<resource>`) accepts `X-NITRO-USER` and `X-NITRO-PASS` headers on each request. Bindings can be read in bulk with `?bulkbindings=yes`. Responses are `{"<resource>": [ ... ]}`.
- **Backend source:** the NetScaler sends to backends from a SNIP in their subnet (or a net profile's source IP) unless Use Source IP is enabled globally (`nsmode usip`) or per service or service group.
- **Redirection mode** `MAC` is direct server return: the destination address is not translated.
- **Extended ACLs** are evaluated in priority order on packets the appliance receives. Configured changes take effect only after `apply ns acls`; the entry's `kernelstate` shows whether it is applied. With no matching entry, the default is to allow.
- **Management access:** the NSIP always answers management. A SNIP answers it only with `mgmtaccess ENABLED`, and each protocol (ssh, telnet, gui, snmp) can be disabled.
- **HA:** `hanode` id 0 is the local node; its `state` is Primary or Secondary.
- **No NetScaler was available** (no DevNet always-on NetScaler, and none in the lab), so qualification is on fixtures in these documented shapes. That was the approach for FTD/FMC (2.1.48).
