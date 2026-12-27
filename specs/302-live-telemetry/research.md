# Research

Read on 2026-12-23 in the source, and from a reserved DevNet Catalyst 9300-48T, IOS XE 26.02.01.

| Finding | Evidence |
|---|---|
| IOS XE was refused as a vendor | `vendor must be one of ...` in `models.py`. The default port was then 6030 |
| `gnmi_get` ignored `data_type` | The local server always received `ALL` |
| Updates were stored as one text blob with path `/` | `subscribe()` in pygnmi 0.8.15 yields raw protobuf messages. The server only handled dictionaries |
| Responses over the size limit failed | The JSON was cut and then parsed again |
| The switch answered `Device has not been provisioned`, also with its self-signed certificate | After a CA-signed certificate was installed and named in `gnxi secure-trustpoint`, its state went from `Default` to `Provisioned`. The skill now says so |
| Every subscription was refused: `Unsupported subscription list qos selection` | pygnmi always sends a QoS marking of 0. The client now sends none |
| Subscriptions stayed active but delivered nothing | pygnmi `subscribe()` closes its request side at once, and IOS XE then sends nothing. The client now uses `subscribe2()` and reports errors that its iterator would hide |
| Native paths were refused: `Unsupported Path::Origin value` | IOS XE needs the origin `rfc7951` for its own models. The server adds it |
| `ON_CHANGE` on an OpenConfig port state was refused by the switch | The skill tells the user to fall back to `SAMPLE` |
| Without a CA file, any device certificate is accepted | pygnmi downloads the certificate from the device and trusts it. It still compares the name. Documented, not changed here |
