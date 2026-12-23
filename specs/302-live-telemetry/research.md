# Research

Read on 2026-12-23 in the source, and from a reserved DevNet Catalyst 9300-48T, IOS XE 26.02.01.

| Finding | Evidence |
|---|---|
| IOS XE was refused as a vendor | `vendor must be one of ...` in `models.py`. The default port was then 6030 |
| `gnmi_get` ignored `data_type` | The local server always received `ALL` |
| Updates were stored as one text blob with path `/` | `subscribe()` in pygnmi 0.8.15 yields raw protobuf messages. The server only handled dictionaries |
| Responses over the size limit failed | The JSON was cut and then parsed again |
| The switch answered `Device has not been provisioned` | `gnxi secure-init` waits for a certificate. The skill now names this error |
| Without a CA file, any device certificate is accepted | pygnmi downloads the certificate from the device and trusts it. It still compares the name. Documented, not changed here |
