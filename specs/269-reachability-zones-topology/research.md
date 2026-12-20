# Research

- IOS zone-based policy firewall rules (Cisco configuration guide): traffic between an interface in a zone and one in no zone is dropped. Traffic between zones needs a zone-pair with an inspect policy. Intrazone traffic passes by default. The self zone is allowed unless a zone-pair involving self exists. `inspect` keeps state for return traffic, `pass` does not, and `class-default` defaults to drop.
- The zone and inspect configuration is outside the existing running-config section filter (`^interface|^ip route|...`). Adding a second, conditional section command keeps every non-zoned device's command count unchanged.
- Evidence fingerprints use SHA-256 over the canonical JSON of what was collected. The same output gives the same fingerprint, so a cached re-analysis validates the earlier conclusion, while any change in a device's output invalidates every conclusion that used it.
