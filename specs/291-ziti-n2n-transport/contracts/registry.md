# Registry Contract: `transport: ziti`

A schema-2 entry (spec 168) with `transport: ziti`. A listen entry binds the service; a dial entry dials it.

```json
{
  "id": "members",
  "direction": "listen",
  "service": "in2n",
  "profile": "in2n-tls-exporter-v1",
  "transport": "ziti",
  "address_ref": "myrisk-in2n",
  "tls_server_name": "border.example.com",
  "ca_file": "/secure/border-ca.pem",
  "application_identity": "myrisk/border",
  "application_trust": "-----BEGIN CERTIFICATE-----\n...",
  "cert_file": "/secure/border.crt",
  "key_file": "/secure/border.key"
}
```

| Rule | Result |
|---|---|
| `routing_host`, `routing_port`, `bind_host` or `bind_port` present | refused |
| `address_ref` not letters, digits, `_` and `-` | refused |
| two `ziti` entries with the same `address_ref` | refused |
| `address_ref` changed on a listen entry | rebind of the listener (FR-006) |
| `netclaw peering transport endpoint` | prints `ziti://<address_ref>` |
| exported bundle | carries the entry without routing or bind fields |
