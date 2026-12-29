# NetClaw over OpenZiti: before and after

Today, claws on other hosts can reach a Border claw only if you open a port in its firewall and give them a public
address. With OpenZiti, the Border dials out instead. You open no port, and there is no public address to share.

| Setup | Ports to open before | After |
|---|---|---|
| [Classic Border, members on other hosts](#classic-border-members-on-other-hosts) | 11790 | None |
| [Registry Border, members on other hosts](#registry-border-members-on-other-hosts) | 11790 and 11791 | None |
| [Classic eN2N, two Borders peer](#classic-en2n-two-borders-peer) | 1179 | None |

Protected mode over OpenZiti is not covered.

OpenZiti is optional: a Border that uses TCP ports today keeps working with no change. NetClaw still checks TLS
certificates, enrollment tokens and peer consent. OpenZiti decides who can reach the Border. NetClaw decides who is
admitted.

NetClaw is already installed on each claw host in every setup below.

You need an OpenZiti network that runs outside the claw hosts (`ziti edge quickstart` starts one for a trial), the
`ziti` CLI for the OpenZiti admin, and the `openziti` Python package on each claw that uses OpenZiti:

```sh
N2N_PYTHON="$(cat ~/.openclaw/python-runtimes/records/n2n)"
"$N2N_PYTHON" -m pip install -r mcp-servers/protocol-mcp/requirements-ziti.txt
```

The prompt names the host role. For settings, checks and limits, read [N2N over OpenZiti](N2N-OVER-OPENZITI.md).

## Classic Border, members on other hosts

After, the Border offers the OpenZiti service `myrisk-in2n` and members connect to that name.

### Prerequisite: OpenZiti admin

Run these once, on any host with the `ziti` CLI, logged in to your OpenZiti network. Only the After steps need them.
Then copy each `.jwt` file to its claw.

```sh
admin$ ziti edge create identity border-myrisk -o border-myrisk.jwt -a myrisk-border
admin$ ziti edge create service myrisk-in2n
admin$ ziti edge create service-policy myrisk-in2n-bind Bind --service-roles @myrisk-in2n --identity-roles '#myrisk-border'
admin$ ziti edge create service-policy myrisk-in2n-dial Dial --service-roles @myrisk-in2n --identity-roles '#myrisk-members'
admin$ ziti edge create identity member1 -o member1.jwt -a myrisk-members
```

### Border claw

Before:

```sh
border-claw$ sudo ufw allow 11790/tcp
border-claw$ python3 scripts/migrations/migrate-in2n-transport.py \
          --env-file ~/.openclaw/.env \
          --cert /secure/border.crt \
          --key /secure/border.key \
          --bind 0.0.0.0 \
          --apply
border-claw$ systemctl --user restart netclaw-mesh
border-claw$ netclaw risk token member1
# listening on 11790
```

After:

```sh
border-claw$ netclaw peering ziti enroll border-myrisk.jwt
border-claw$ python3 scripts/migrations/migrate-in2n-transport.py \
          --env-file ~/.openclaw/.env \
          --cert /secure/border.crt \
          --key /secure/border.key \
          --ziti-service myrisk-in2n \
          --ziti-identity ~/.openclaw/n2n/ziti/border-myrisk.json \
          --apply
border-claw$ systemctl --user restart netclaw-mesh
border-claw$ netclaw risk token member1
# listening on the OpenZiti overlay, no open ports
```

### Member claw

Before:

```sh
member-claw$ netclaw env set N2N_BORDER_ENDPOINT=border.example.com:11790
member-claw$ netclaw env set N2N_ENROLLMENT_TOKEN='<token>'
member-claw$ python3 scripts/migrations/migrate-in2n-transport.py \
          --env-file ~/.openclaw/.env \
          --ca-file /secure/border-ca.pem \
          --apply
member-claw$ N2N_MEMBER_ENV_FILE=~/.openclaw/.env "$N2N_PYTHON" scripts/in2n-member.py
# dials border.example.com:11790, listens on no port
```

After:

```sh
member-claw$ netclaw peering ziti enroll member1.jwt
member-claw$ netclaw env set N2N_BORDER_ENDPOINT=ziti://myrisk-in2n
member-claw$ netclaw env set N2N_IN2N_TLS_NAME=border.example.com
member-claw$ netclaw env set N2N_ZITI_IDENTITY=$HOME/.openclaw/n2n/ziti/member1.json
member-claw$ netclaw env set N2N_ENROLLMENT_TOKEN='<token>'
member-claw$ python3 scripts/migrations/migrate-in2n-transport.py \
          --env-file ~/.openclaw/.env \
          --ca-file /secure/border-ca.pem \
          --apply
member-claw$ N2N_MEMBER_ENV_FILE=~/.openclaw/.env "$N2N_PYTHON" scripts/in2n-member.py
# dials the OpenZiti overlay, listens on no port
```

`N2N_IN2N_TLS_NAME` is the name in the Border's certificate. A `ziti://` address has no host name, so the member needs
it to check the certificate.

## Registry Border, members on other hosts

After, each registry entry names an OpenZiti service instead of an address and a port.

### Prerequisite: OpenZiti admin

Run these once, on any host with the `ziti` CLI, logged in to your OpenZiti network. Only the After steps need them.
Then copy each `.jwt` file to its claw.

```sh
admin$ ziti edge create identity border-myrisk -o border-myrisk.jwt -a myrisk-border
admin$ ziti edge create service myrisk-in2n
admin$ ziti edge create service myrisk-en2n
admin$ ziti edge create service-policy myrisk-bind Bind --service-roles @myrisk-in2n,@myrisk-en2n --identity-roles '#myrisk-border'
admin$ ziti edge create service-policy myrisk-in2n-dial Dial --service-roles @myrisk-in2n --identity-roles '#myrisk-members'
admin$ ziti edge create identity member1 -o member1.jwt -a myrisk-members
```

### Border claw

Write `/secure/registry-input.json` first (next section). Then copy `border-bundle.json` to each member.

Before:

```sh
border-claw$ sudo ufw allow 11790/tcp
border-claw$ sudo ufw allow 11791/tcp
border-claw$ netclaw env set N2N_ENDPOINT_REGISTRY=$HOME/.openclaw/n2n/registry.json
border-claw$ netclaw peering transport register \
          --file /secure/registry-input.json \
          --expected-revision 0
border-claw$ netclaw peering transport validate
border-claw$ ./scripts/peering-setup.sh stop
border-claw$ netclaw peering transport start
border-claw$ netclaw peering transport export --id members > border-bundle.json
border-claw$ netclaw risk token member1
# listening on 11790 and 11791
```

After:

```sh
border-claw$ netclaw peering ziti enroll border-myrisk.jwt
border-claw$ netclaw env set N2N_ENDPOINT_REGISTRY=$HOME/.openclaw/n2n/registry.json
border-claw$ netclaw env set N2N_ZITI_IDENTITY=$HOME/.openclaw/n2n/ziti/border-myrisk.json
border-claw$ netclaw peering transport register \
          --file /secure/registry-input.json \
          --expected-revision 0
border-claw$ netclaw peering transport validate
border-claw$ ./scripts/peering-setup.sh stop
border-claw$ netclaw peering transport start
border-claw$ netclaw peering transport export --id members > border-bundle.json
border-claw$ netclaw risk token member1
# listening on the OpenZiti overlay, no open ports
```

### Border registry input: `/secure/registry-input.json`

With `transport` set to `ziti`, `address_ref` is the service name. The entry drops `routing_host`, `routing_port`,
`bind_host` and `bind_port`.

Before:

```json
{
  "schemaVersion": 2,
  "installationId": "<installation id>",
  "revision": 1,
  "entries": [
    {
      "id": "members",
      "direction": "listen",
      "service": "in2n",
      "profile": "in2n-tls-exporter-v1",
      "transport": "direct_tcp",
      "address_ref": "border-static-ip",
      "routing_host": "border.example.com",
      "routing_port": 11790,
      "tls_server_name": "border.example.com",
      "ca_file": "/secure/border-ca.pem",
      "application_identity": "myrisk/border",
      "application_trust": "-----BEGIN CERTIFICATE-----\n...",
      "bind_host": "10.128.0.5",
      "bind_port": 11790,
      "cert_file": "/secure/border.crt",
      "key_file": "/secure/border.key"
    },
    {
      "id": "peers",
      "direction": "listen",
      "service": "en2n",
      "profile": "en2n-tls13-v1",
      "transport": "direct_tcp",
      "address_ref": "border-static-ip",
      "routing_host": "border.example.com",
      "routing_port": 11791,
      "tls_server_name": "border.example.com",
      "ca_file": "/secure/border-ca.pem",
      "application_identity": "as65001-10.0.0.1",
      "application_trust": "<sha256 of the Border application key>",
      "bind_host": "10.128.0.5",
      "bind_port": 11791,
      "cert_file": "/secure/border.crt",
      "key_file": "/secure/border.key"
    }
  ]
}
```

After:

```json
{
  "schemaVersion": 2,
  "installationId": "<installation id>",
  "revision": 1,
  "entries": [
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
    },
    {
      "id": "peers",
      "direction": "listen",
      "service": "en2n",
      "profile": "en2n-tls13-v1",
      "transport": "ziti",
      "address_ref": "myrisk-en2n",
      "tls_server_name": "border.example.com",
      "ca_file": "/secure/border-ca.pem",
      "application_identity": "as65001-10.0.0.1",
      "application_trust": "<sha256 of the Border application key>",
      "cert_file": "/secure/border.crt",
      "key_file": "/secure/border.key"
    }
  ]
}
```

### Member claw

Before:

```sh
member-claw$ netclaw env set N2N_ENDPOINT_REGISTRY=$HOME/.openclaw/n2n/registry.json
member-claw$ netclaw peering transport import \
          --file border-bundle.json \
          --expected-revision 0
member-claw$ netclaw env set N2N_ENROLLMENT_TOKEN='<token>'
member-claw$ N2N_MEMBER_ENV_FILE=~/.openclaw/.env "$N2N_PYTHON" scripts/in2n-member.py
# dials border.example.com:11790, listens on no port
```

After:

```sh
member-claw$ netclaw peering ziti enroll member1.jwt
member-claw$ netclaw env set N2N_ENDPOINT_REGISTRY=$HOME/.openclaw/n2n/registry.json
member-claw$ netclaw peering transport import \
          --file border-bundle.json \
          --expected-revision 0
member-claw$ netclaw env set N2N_ZITI_IDENTITY=$HOME/.openclaw/n2n/ziti/member1.json
member-claw$ netclaw env set N2N_ENROLLMENT_TOKEN='<token>'
member-claw$ N2N_MEMBER_ENV_FILE=~/.openclaw/.env "$N2N_PYTHON" scripts/in2n-member.py
# dials the OpenZiti overlay, listens on no port
```

The admin commands let members dial `myrisk-in2n`. No identity can dial `myrisk-en2n` until you add a Dial policy for a
peer Border. The `application_identity` of the `en2n` entry is the Border's own eN2N identity, `as<AS>-<router id>`. The
daemon refuses any other.

## Classic eN2N, two Borders peer

Border A (AS65007) waits and Border B (AS65001) dials: the lower AS number dials, as today. The mesh port 1179 carries
BGP, eN2N and tunnels, so the one OpenZiti service carries all three.

### Prerequisite: OpenZiti admin

Run these once, on any host with the `ziti` CLI, logged in to your OpenZiti network. Only the After steps need them.
Then copy each `.jwt` file to its claw.

```sh
admin$ ziti edge create identity border-a -o border-a.jwt -a border-a
admin$ ziti edge create service border-a-mesh
admin$ ziti edge create service-policy border-a-mesh-bind Bind --service-roles @border-a-mesh --identity-roles '#border-a'
admin$ ziti edge create service-policy border-a-mesh-dial Dial --service-roles @border-a-mesh --identity-roles '#border-a-peers'
admin$ ziti edge create identity border-b -o border-b.jwt -a border-a-peers
```

### Border claw A (waits)

Before:

```sh
borderA-claw$ sudo ufw allow 1179/tcp
borderA-claw$ netclaw daemon-api POST /n2n/consent '{
            "as": 65001,
            "router_id": "1.1.1.1",
            "display_name": "Border B"
          }'
# listening on 1179
```

After:

```sh
borderA-claw$ netclaw peering ziti enroll border-a.jwt
borderA-claw$ netclaw env set N2N_MESH_ZITI_SERVICE=border-a-mesh
borderA-claw$ netclaw env set N2N_ZITI_IDENTITY=$HOME/.openclaw/n2n/ziti/border-a.json
borderA-claw$ systemctl --user restart netclaw-mesh
borderA-claw$ netclaw daemon-api POST /n2n/consent '{
            "as": 65001,
            "router_id": "1.1.1.1",
            "display_name": "Border B"
          }'
# listening on the OpenZiti overlay, no open ports
```

### Border claw B (dials)

Before:

```sh
borderB-claw$ netclaw daemon-api POST /n2n/connect '{
            "peer": "as65007-7.7.7.7",
            "host": "border-a.example.com",
            "port": 1179,
            "display_name": "Border A"
          }'
# dials border-a.example.com:1179
```

After:

```sh
borderB-claw$ netclaw peering ziti enroll border-b.jwt
borderB-claw$ netclaw env set N2N_ZITI_IDENTITY=$HOME/.openclaw/n2n/ziti/border-b.json
borderB-claw$ systemctl --user restart netclaw-mesh
borderB-claw$ netclaw daemon-api POST /n2n/connect '{
            "peer": "as65007-7.7.7.7",
            "host": "ziti://border-a-mesh",
            "display_name": "Border A"
          }'
# dials the OpenZiti overlay
```

Border B still has its own mesh listener on TCP 1179. These steps do not change it, and no firewall rule opens it here.
To move it to OpenZiti, give Border B its own service and set `N2N_MESH_ZITI_SERVICE` there too.
