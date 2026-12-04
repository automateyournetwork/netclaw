# Trusted observation profiles

A deployment operator installs `team-knowledge-profiles.json` beside the private named authority. A client references a profile by name. A profile determines the allowed inventory, ISE origin, methods and anticipated facts. The Border opens authenticated HTTPS connections to those destinations. The ISE connection uses the configured CA, Basic authentication and a fixed GET for each observation. The Border projects a matched predicate and a fingerprint. Raw monitoring records and credentials stay in the integration.

A linked use needs a current team grant and a separate R17 `diagnose` grant for every target. Discovery resolves current inventory classification. It invokes ISE diagnostics only when preparing a linked publication or checking applicability. The `member` field identifies the policy scope for this Border-owned integration.

## ISE authentication

The example uses synthetic endpoints, IDs and an EAP-TLS condition. The operator identifies the exact network access device in NetBox and the corresponding ISE network device name, a scoped endpoint MAC, and the authentication policy used by that incident. Both the monitoring and OpenAPI services in this profile must be available on the configured ISE HTTPS origin. The separate `resource-netbox.json` holds NetBox credentials and trust.

```json
{
  "schema": 1,
  "profiles": {
    "ise-auth-case": {
      "inventory_origin": "https://netbox.example.test",
      "inventory_instance": "campus",
      "device": 1,
      "member": "ise-monitor",
      "classification": {
        "site": ["campus/site-2"],
        "device_role": ["campus/role-3"],
        "device_group": [],
        "tag": []
      },
      "origin": "https://ise.example.test",
      "ca_file": "/private/netclaw/ise-ca.pem",
      "credential_file": "/private/netclaw/ise-reader.json",
      "policy_id": "376e381e-5942-4b38-a53b-5e1e70948fe7",
      "condition_sha256": "c513757c9aca3ca48a6d8eab04861f8894016c1f1e2e9076343b703217385f87",
      "mac": "02:00:00:00:00:37",
      "network_device": "campus-sw-1",
      "failure_code": "12514"
    }
  }
}
```

The credential file is a JSON object with `username` and `password`. Both files require owner-only access in an owner-only directory. The condition digest is the SHA-256 of the actual ISE policy's complete `condition` object in the canonical JSON encoding used by `protected_contract.sha256`. In this example it identifies the following object.

```json
{"conditionType":"ConditionAttributes","isNegate":false,"dictionaryName":"Network Access","attributeName":"EapAuthentication","operator":"equals","attributeValue":"EAP-TLS"}
```

The adapter checks the monitoring node software version and node type, reads the exact configured policy set by ID, and checks that it is enabled. It requests the latest authentication record for the one configured MAC in the last 300 seconds. The current successful predicate requires a failed authentication with matching device, caller MAC, policy name, timestamp and numeric failure reason. It rechecks scope between reads. An empty response, wrong device, old event or changed condition withholds the recommendation. The version check covers the ISE deployment. A firmware claim about the network switch requires a separate observation. [Cisco troubleshooting API](https://developer.cisco.com/docs/identity-services-engine/latest/using-api-calls-for-troubleshooting/) · [Cisco policy API](https://www.cisco.com/c/en/us/support/docs/security/identity-services-engine-33/222404-use-openapi-to-retrieve-ise-policy-infor.html)

## Inventory

A `netbox-inventory` profile binds one to eight ordered device IDs and each expected site, role, set of tags and set of device groups. Reuse checks every target. The per-device `last_updated` revision participates in the baseline. An empty profile supports historical publication. Returned evidence kinds are `ise-authentication`, `netbox-inventory` and `historical`. [Inventory profile example](../quickstart.md#verification-profiles)
