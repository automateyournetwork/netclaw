# Registration Contract

```json
"cisco-iq-mcp": {
  "url": "<REGION ENDPOINT>",
  "transport": "streamable-http",
  "headers": {"Authorization": "Bearer ${CISCO_IQ_API_KEY}"},
  "env": {"CISCO_IQ_API_KEY": "${CISCO_IQ_API_KEY}"}
}
```
Transport: Streamable HTTP. The entry MUST set `"transport": "streamable-http"` (spec 213): OpenClaw uses legacy SSE when a remote entry has only a `url` (found by spec 201, release 1.27.1). `update` adds the member to registrations written by 2.0.0. Endpoints: emea `https://eu-central-1.iq.cisco.com/mcp`, us `https://us-west-2.iq.cisco.com/mcp`, apjc `https://ap-southeast-2.iq.cisco.com/mcp`.

Global host (optional, `--host global`, spec 213): `url` is `https://iq.cisco.com/mcp` and `headers` also holds `"X-IQ-Region": "US" | "EMEA" | "APJC"` from the mandatory region. No other headers. Exactly one `Authorization` header (a duplicate gets 401).

Source: the official guide as quoted verbatim in issue #391 (read 2026-12-08); originally issue #346.
