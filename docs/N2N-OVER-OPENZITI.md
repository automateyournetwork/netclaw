# N2N over OpenZiti: no open ports on the Border

Distributed iN2N members and eN2N peers have to reach the Border's listeners. The existing choices are a
reachable cloud address ([direct](../specs/168-ngrok-transport-contract/deferred-docs/REMOTE-TRANSPORT.md)) or an
[ngrok](../specs/168-ngrok-transport-contract/deferred-docs/NGROK-TRANSPORT.md) reserved TCP address. OpenZiti is
a third choice: the NetClaw daemon embeds the OpenZiti SDK and binds an OpenZiti service by name. The Border makes
**outbound** connections to the OpenZiti network and opens no TCP listener for N2N. Only identities you authorize
can dial the service. There is nothing to scan, no firewall hole, and no address that changes on restart.

No tunneler, no intercept or host configs, and no DNS name. You create identities, services and two policies with
plain `ziti edge create` commands, enroll each claw once, and set a few environment variables.

NetClaw's own TLS, pinned application trust, exporter binding, enrollment tokens and consent are unchanged and
still decide who is admitted. OpenZiti only decides who can reach the Border. Spec: `specs/291-ziti-n2n-transport/`.

To see what changes for an operator, read the [before and after steps](N2N-OPENZITI-BEFORE-AFTER.md) for each
setup.

[Cloudflare Tunnel](../specs/108-cloudflare-tunnel-transport/spec.md) (spec 108) is also outbound-only, for eN2N
between Borders. It needs a Cloudflare account and a DNS name you own. This guide also covers iN2N members, and
needs no domain.

```
member claw (SDK, dials myrisk-in2n) ==OpenZiti==> Border claw (SDK, binds myrisk-in2n)
  identity member1, role #myrisk-members              identity border-myrisk, role #myrisk-border
```

Sections 1 and 2 apply to every setup. Then do **one** of section 3 (classic Border) or section 4 (registry Border)
for iN2N members, and section 5 for eN2N between Borders.

## 1. Before you start

### An OpenZiti network

You need a controller and at least one edge router. For production, run your own following the
[OpenZiti docs](https://openziti.io/docs/), or use a hosted one (see *Self-hosted or hosted* below). To try it out,
`ziti edge quickstart` runs both in one process, with the admin user `admin` and the password `admin`:

```sh
admin$ ziti edge quickstart --home ~/zq &        # controller localhost:1280, router localhost:3022
admin$ ziti edge login localhost:1280 -u admin -p admin -y
admin$ ziti edge list edge-routers               # wait until ONLINE is true
```

The login works before the router is ready. Wait until the router shows `ONLINE` `true`, or the claws cannot
connect. In the commands below, `admin$` is the OpenZiti admin, logged in with `ziti edge login`. The admin copies
each `.jwt` file to its claw.

### NetClaw on each claw

Install NetClaw with at least the `protocol` and `n2n` components, so the `netclaw` command exists:

```sh
claw$ ./scripts/install.sh --components "protocol n2n"
```

The installer asks some questions. For this guide you can skip the provider, the channels and DefenseClaw. In the menu
*What would you like to set up?*, choose *Network platforms and credentials* and keep the defaults, then answer no to
*Configure protocol peering now?*. If the OpenClaw chat screen opens, press `Ctrl+D` to continue. If the installer ends
with `Tool/provider readiness failed` and the `readiness.json` that it names says `runtime_probe_timeout` or
`runtime_expected_tools_missing`, the components are installed and you can continue.

Run every command in this guide from the NetClaw repository directory. A claw's settings are in
`~/.openclaw/.env`. Set them with `netclaw env set NAME=VALUE ...`, which replaces any line with the same name and
keeps the file `0600`. Do not append with `cat >>`: the installer already wrote some names, such as
`N2N_ROLE=standalone`, and the daemon refuses to start when `.env` names `N2N_ROLE` twice. If you use the systemd
units from `scripts/in2n-services.py`, `netclaw env set` writes `~/.openclaw/mesh.systemd.env` instead.

The installer records the Python that the claw's daemon uses. Install the optional, pinned `openziti` package into
it (`pip` builds it from source, which takes a few seconds):

```sh
claw$ N2N_PYTHON="$(cat ~/.openclaw/python-runtimes/records/n2n)"
claw$ "$N2N_PYTHON" -m pip install -r mcp-servers/protocol-mcp/requirements-ziti.txt   # openziti 1.7.1
```

`netclaw peering ziti` and `netclaw peering transport` use this Python. Members run `scripts/in2n-member.py` with
it too (sections 3 and 4).

**Restart the daemon** means:

```sh
claw$ ./scripts/peering-setup.sh stop
claw$ ./scripts/peering-setup.sh start
```

If you installed the systemd units, use `systemctl --user restart netclaw-mesh` instead. `start` waits until every
OpenZiti service is bound. If the daemon refuses to start, `start` fails and the reason is in
`~/.openclaw/netclaw-federation/daemon.log`.

To run several claws on one host, give each one its own `HOME` and its own `BGP_LISTEN_PORT` and `BGP_API_PORT` in its
`.env`. `labs/openziti/README.md` does this. Create each home with `mkdir -m 700`, in a directory that is not
group-writable: the installer refuses a group-writable home. A separate `HOME` does not separate `systemctl --user`
services. Before you run the installer for a second claw, onboard it without a service, or its OpenClaw gateway replaces
the first one. The installer then skips its OpenClaw wizard:

```sh
claw$ openclaw onboard --non-interactive --accept-risk --auth-choice skip --no-install-daemon --skip-health
```

### TLS files for the Border

Sections 3 and 4 need a TLS certificate for the Border, as every other iN2N transport does. Members check it against
a CA. If you do not have one, make a private CA and a certificate for the name `border.example.com` (any name works;
use the same name below):

```sh
border-claw$ chmod go-w ~ ~/.openclaw
border-claw$ mkdir -m 700 ~/border-tls && cd ~/border-tls
border-claw$ openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 365 \
          -subj '/CN=myrisk border CA' -addext 'keyUsage=critical,keyCertSign,cRLSign' \
          -keyout border-ca.key -out border-ca.pem
border-claw$ openssl req -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes \
          -subj '/CN=border.example.com' -addext 'subjectAltName=DNS:border.example.com' \
          -keyout border.key -out border.csr
border-claw$ openssl x509 -req -in border.csr -CA border-ca.pem -CAkey border-ca.key -CAcreateserial \
          -days 365 -copy_extensions copy -out border.crt
border-claw$ chmod 600 ~/border-tls/* && cd -
```

The certificate must name the Border in its subject alternative name. The CA certificate must have the key usage
`keyCertSign` (Python 3.13 and newer check it). Only `border-ca.pem` goes to the members; keep `border-ca.key` and
`border.key` on the Border. Registry files (section 4) must be owner-only (`0600`), and no parent directory may be
group- or world-writable; the `chmod go-w` line does that.

## 2. Enroll a claw

Each claw enrolls its own identity once:

```sh
claw$ netclaw peering ziti enroll border-myrisk.jwt     # writes ~/.openclaw/n2n/ziti/border-myrisk.json
claw$ netclaw peering ziti status                       # lists enrolled identities and the OpenZiti settings
```

The identity file is named after the JWT file. It holds a private key, so it is written `0600` in a `0700`
directory and is never printed. `--home` enrolls into another claw home. Point the claw at the file with
`netclaw env set N2N_ZITI_IDENTITY=<path>`. A JWT enrolls once: to enroll again, the admin deletes the identity
and creates it again, and you remove the old identity file.

**One identity per process.** ziti-sdk-py 1.7.1 aborts when one process binds a service with one identity and
dials with another. Each claw process loads one identity, from `N2N_ZITI_IDENTITY`.

## 3. Classic Border and members

A classic `netclaw risk` Border. Before, the Border opened TCP port 11790 to its members. Do this section **or**
section 4, not both.

```sh
admin$ ziti edge create identity border-myrisk -o border-myrisk.jwt -a myrisk-border
admin$ ziti edge create service myrisk-in2n
admin$ ziti edge create service-policy myrisk-in2n-bind Bind \
          --service-roles @myrisk-in2n \
          --identity-roles '#myrisk-border'
admin$ ziti edge create service-policy myrisk-in2n-dial Dial \
          --service-roles @myrisk-in2n \
          --identity-roles '#myrisk-members'
border-claw$ netclaw peering ziti enroll border-myrisk.jwt
border-claw$ ./scripts/peering-setup.sh start
border-claw$ netclaw risk role border myrisk in2n
border-claw$ python3 scripts/migrations/migrate-in2n-transport.py \
          --env-file ~/.openclaw/.env \
          --cert ~/border-tls/border.crt \
          --key ~/border-tls/border.key \
          --ziti-service myrisk-in2n \
          --ziti-identity ~/.openclaw/n2n/ziti/border-myrisk.json \
          --apply
border-claw$ ./scripts/peering-setup.sh stop
border-claw$ ./scripts/peering-setup.sh start
border-claw$ netclaw risk token member1
```

`netclaw risk role border myrisk in2n` makes the claw the Border of the risk `myrisk` and writes `N2N_ROLE`,
`N2N_RISK_NAME` and `N2N_ENABLED_STACKS` to `.env`. It needs the daemon running. If you chose the Border Claw option
in the installer, the claw is a Border already, and the command changes nothing.

`--ziti-service` writes `N2N_IN2N_ZITI_SERVICE` and removes `N2N_IN2N_PORT`: the Border uses one or the other,
never both. It needs `--cert` and `--key`, because members still check the Border's TLS certificate.
`--ziti-identity` writes `N2N_ZITI_IDENTITY` and must name an existing file. Without `--apply` the script only
shows the change.

After the restart, the daemon log says `iN2N Border on OpenZiti service myrisk-in2n, no TCP listener`. The daemon
does not start if the service does not bind (for example, the identity has no Bind policy), if `N2N_IN2N_PORT` is
also set, or if `N2N_ENDPOINT_REGISTRY` is also set (section 4 covers the registry).

A claw with any OpenZiti setting opens no TCP listener on the BGP mesh port 1179 either, so it only dials out. To
federate with other Borders over OpenZiti, see section 5. To accept eN2N peers over TCP again, set
`BGP_LISTEN_HOST=0.0.0.0`. The daemon logs a warning at startup when it makes this change. To undo it, delete the
`BGP_LISTEN_HOST` line from `~/.openclaw/.env`: the daemon refuses an empty value.

`netclaw risk token member1` prints a single-use enrollment token. The label `member1` is only a note; the member's
ID comes from the member's own `N2N_MEMBER_ID`.

On each member, with the token, the member's own JWT, and a copy of `border-ca.pem`:

```sh
admin$ ziti edge create identity member1 -o member1.jwt -a myrisk-members
member-claw$ netclaw peering ziti enroll member1.jwt
member-claw$ netclaw env set \
          N2N_ROLE=member \
          N2N_RISK_NAME=myrisk \
          N2N_MEMBER_ID=myrisk/member1 \
          N2N_BORDER_ENDPOINT=ziti://myrisk-in2n \
          N2N_IN2N_TLS_NAME=border.example.com \
          N2N_ZITI_IDENTITY=$HOME/.openclaw/n2n/ziti/member1.json \
          N2N_ENROLLMENT_TOKEN='<token>'
member-claw$ python3 scripts/migrations/migrate-in2n-transport.py \
          --env-file ~/.openclaw/.env \
          --ca-file ~/border-ca.pem \
          --apply
member-claw$ N2N_PYTHON="$(cat ~/.openclaw/python-runtimes/records/n2n)"
member-claw$ N2N_MEMBER_ENV_FILE=~/.openclaw/.env "$N2N_PYTHON" scripts/in2n-member.py
```

`N2N_MEMBER_ID` is `<risk>/<member name>`. `N2N_IN2N_TLS_NAME` is the name in the Border's certificate. A `ziti://`
address carries no host name: without `N2N_IN2N_TLS_NAME`, every dial fails and the member log names the missing
setting.

`in2n-member.py` runs in the foreground and logs `verified hub attestation` when the Border admits it. To run it as
a service, see `scripts/in2n-services.py` in [N2N-RISK.md](N2N-RISK.md). The member is now connected, but it runs no
tasks until you give it a scope with `N2N_MEMBER_SCOPE` ([N2N-RISK.md](N2N-RISK.md)).

A token is spent when a member enrolls. If a member enrolled with a wrong `N2N_MEMBER_ID`, run
`netclaw risk remove <wrong id>` on the Border (it asks for confirmation), create a new token, and correct the member
with `netclaw env set`.

## 4. Registry Border and members

A Border with a schema-2 endpoint registry
([field reference](../specs/168-ngrok-transport-contract/deferred-docs/REMOTE-TRANSPORT.md)).
Before, the Border opened TCP ports 11790 (iN2N) and 11791 (eN2N). Do this section **or** section 3, not both. To
change from section 3 to this one, keep the identities, `myrisk-in2n` and its Dial policy; create only
`myrisk-en2n` and the `myrisk-bind` policy, and clear the old service with `netclaw env set N2N_IN2N_ZITI_SERVICE=`.

```sh
admin$ ziti edge create identity border-myrisk -o border-myrisk.jwt -a myrisk-border
admin$ ziti edge create service myrisk-in2n
admin$ ziti edge create service myrisk-en2n
admin$ ziti edge create service-policy myrisk-bind Bind \
          --service-roles @myrisk-in2n,@myrisk-en2n \
          --identity-roles '#myrisk-border'
admin$ ziti edge create service-policy myrisk-in2n-dial Dial \
          --service-roles @myrisk-in2n \
          --identity-roles '#myrisk-members'
border-claw$ netclaw peering ziti enroll border-myrisk.jwt
border-claw$ netclaw env set \
          N2N_ROLE=border \
          N2N_RISK_NAME=myrisk \
          N2N_ENABLED_STACKS=both \
          NETCLAW_LOCAL_AS=65001 \
          NETCLAW_ROUTER_ID=10.0.0.1 \
          N2N_ZITI_IDENTITY=$HOME/.openclaw/n2n/ziti/border-myrisk.json
border-claw$ netclaw peering transport init --file ~/border-tls/border.crt
```

`transport init` creates the claw's installation identity and, on a Border, the risk CA. It is safe to run again.
It prints the values that the registry needs:

```json
{
  "installationId": "3ca9c50e-...",
  "in2n": {
    "application_identity": "myrisk/border",
    "application_trust": "-----BEGIN CERTIFICATE-----\n..."
  },
  "en2n": {
    "application_identity": "as65001-10.0.0.1",
    "application_trust": "9f2c..."
  }
}
```

Write the registry input with those values. Copy each one exactly as printed, including the `\n` in the
certificate:

```json
{
  "schemaVersion": 2,
  "installationId": "<installationId>",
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
      "ca_file": "/home/<you>/border-tls/border-ca.pem",
      "application_identity": "<in2n.application_identity>",
      "application_trust": "<in2n.application_trust>",
      "cert_file": "/home/<you>/border-tls/border.crt",
      "key_file": "/home/<you>/border-tls/border.key"
    },
    {
      "id": "peers",
      "direction": "listen",
      "service": "en2n",
      "profile": "en2n-tls13-v1",
      "transport": "ziti",
      "address_ref": "myrisk-en2n",
      "tls_server_name": "border.example.com",
      "ca_file": "/home/<you>/border-tls/border-ca.pem",
      "application_identity": "<en2n.application_identity>",
      "application_trust": "<en2n.application_trust>",
      "cert_file": "/home/<you>/border-tls/border.crt",
      "key_file": "/home/<you>/border-tls/border.key"
    }
  ]
}
```

Save it as `~/border-tls/registry-input.json` (`chmod 600`), then register and start it. `transport start` does not
restart a daemon that runs already, so the block stops it first:

```sh
border-claw$ netclaw env set N2N_ENDPOINT_REGISTRY=$HOME/.openclaw/n2n/registry.json
border-claw$ netclaw peering transport register \
          --file ~/border-tls/registry-input.json \
          --expected-revision 0
border-claw$ netclaw peering transport validate
border-claw$ ./scripts/peering-setup.sh stop
border-claw$ netclaw peering transport start
border-claw$ netclaw peering transport export --id members > border-bundle.json
border-claw$ netclaw risk token member1
```

A `transport: ziti` entry has no `routing_host`, `routing_port`, `bind_host` or `bind_port`. Its `address_ref` is
the OpenZiti service name: the Border binds it, and members and peers dial it. Service names use letters, digits,
`_` and `-` only. Two entries cannot name the same service. A Border registry has two listen entries, `in2n` and
`en2n`; the daemon refuses to start iN2N without the eN2N entry.

`tls_server_name` is the Border certificate's name, as for every other transport. The `en2n` entry's
`application_identity` is the Border's own eN2N identity, `as<NETCLAW_LOCAL_AS>-<NETCLAW_ROUTER_ID>`; the daemon
refuses any other. Its `application_trust` is the SHA-256 of the public key in `cert_file`.

On each member, with `border-bundle.json`, the token and the member's own JWT:

```sh
admin$ ziti edge create identity member1 -o member1.jwt -a myrisk-members
member-claw$ chmod go-w ~ ~/.openclaw
member-claw$ netclaw peering ziti enroll member1.jwt
member-claw$ netclaw env set \
          N2N_ROLE=member \
          N2N_RISK_NAME=myrisk \
          N2N_MEMBER_ID=myrisk/member1 \
          N2N_ENDPOINT_REGISTRY=$HOME/.openclaw/n2n/registry.json \
          N2N_ZITI_IDENTITY=$HOME/.openclaw/n2n/ziti/member1.json \
          N2N_ENROLLMENT_TOKEN='<token>'
member-claw$ netclaw peering transport init
member-claw$ netclaw peering transport import \
          --file border-bundle.json \
          --expected-revision 0
member-claw$ N2N_PYTHON="$(cat ~/.openclaw/python-runtimes/records/n2n)"
member-claw$ N2N_MEMBER_ENV_FILE=~/.openclaw/.env "$N2N_PYTHON" scripts/in2n-member.py
```

One Border bundle works for every member, because the member dials the service name, not an address. The bundle
carries the Border's CA, so the member needs no `border-ca.pem` here. The notes at the end of section 3 about the
foreground process, the scope and a wrong member ID apply here too.

## 5. Classic eN2N between two Borders

The mesh port 1179 carries BGP, eN2N and tunnels, so one OpenZiti service carries all three. Tunnels also need
permission to create a TUN device. Border A (AS65007) waits and Border B (AS65001) dials, as today: the lower AS dials.
Before, Border A opened TCP port 1179. Each Border needs its own AS number and router ID; the eN2N identity is
`as<AS>-<router id>`.

```sh
admin$ ziti edge create identity border-a -o border-a.jwt -a border-a
admin$ ziti edge create service border-a-mesh
admin$ ziti edge create service-policy border-a-mesh-bind Bind \
          --service-roles @border-a-mesh \
          --identity-roles '#border-a'
admin$ ziti edge create service-policy border-a-mesh-dial Dial \
          --service-roles @border-a-mesh \
          --identity-roles '#border-a-peers'
borderA-claw$ netclaw peering ziti enroll border-a.jwt
borderA-claw$ netclaw env set \
          NETCLAW_LOCAL_AS=65007 \
          NETCLAW_ROUTER_ID=7.7.7.7 \
          N2N_MESH_ZITI_SERVICE=border-a-mesh \
          N2N_ZITI_IDENTITY=$HOME/.openclaw/n2n/ziti/border-a.json
```

Restart the daemon (section 1), then allow Border B:

```sh
borderA-claw$ netclaw daemon-api POST /n2n/consent '{
            "as": 65001,
            "router_id": "1.1.1.1",
            "display_name": "Border B"
          }'
```

With `N2N_MESH_ZITI_SERVICE` set, the BGP speaker binds that service instead of opening port 1179, and advertises
`ziti://border-a-mesh` as its mesh endpoint. If the identity has no Bind policy for the service, it does not
start. An edge router that is offline is not detected at startup: the bind succeeds, and peers cannot connect until
a router is online.

```sh
admin$ ziti edge create identity border-b -o border-b.jwt -a border-a-peers
borderB-claw$ netclaw peering ziti enroll border-b.jwt
borderB-claw$ netclaw env set \
          NETCLAW_LOCAL_AS=65001 \
          NETCLAW_ROUTER_ID=1.1.1.1 \
          N2N_ZITI_IDENTITY=$HOME/.openclaw/n2n/ziti/border-b.json
```

Restart the daemon on Border B, then dial Border A:

```sh
borderB-claw$ netclaw daemon-api POST /n2n/connect '{
            "peer": "as65007-7.7.7.7",
            "host": "ziti://border-a-mesh",
            "display_name": "Border A"
          }'
```

Border B only dials, so it opens no TCP listener at all. `/n2n/connect` takes `ziti://<service>` as the host, with
no port. Both calls answer `consent_pending_remote`; that is normal. After up to a minute,
`netclaw peering status` shows the other Border as `federated` on both claws. `netclaw daemon-api` sends the daemon
API key; a plain `curl` to `127.0.0.1:8179` is refused with `daemon_unauthorized`.

**Static BGP peers** in `NETCLAW_BGP_PEERS` can use OpenZiti too. The setting is a JSON list:

| Peer entry | Meaning |
|---|---|
| `{"as": 65007, "ip": "ziti://border-a-mesh"}` | dial Border A's mesh service |
| `{"as": 65001, "ziti_identity": "border-b"}` | wait for Border B; match it by the caller's OpenZiti identity name |

```sh
borderB-claw$ netclaw env set 'NETCLAW_BGP_PEERS=[{"as": 65007, "ip": "ziti://border-a-mesh"}]'
borderA-claw$ netclaw env set 'NETCLAW_BGP_PEERS=[{"as": 65001, "ziti_identity": "border-b"}]'
```

Restart both daemons. If B dials before A has bound its service, BGP tries again after 120 seconds.

An OpenZiti caller has no IP address, so a passive peer is matched by the OpenZiti identity name of the caller.
The dialing side reports that name, and the OpenZiti SDK that NetClaw uses does not verify it. So any identity with
Dial on the mesh service can use the name of another identity. The Dial policy is what controls access: give Dial on
a Border's mesh service only to the identities of its peers, and treat each one as able to use any peer's name.
NetClaw's NCFED keys, TLS and consent still run on top. TCP-MD5 does not apply to an OpenZiti connection: a peer
with an `md5` key and a `ziti://` address or a `ziti_identity` refuses to start.

## 6. Check it

- `ss -ltn` shows no iN2N or eN2N listener and nothing on port 1179, on the Borders and the members. Only the local
  control API (`127.0.0.1:8179`) and the non-N2N listeners under *Limits* may remain.
- `netclaw peering ziti status` lists the enrolled identity and the OpenZiti settings.
- On the Border, `netclaw risk members` shows the member `active`. With a registry, `netclaw peering status` prints
  the `in2n` entry with `admitted=True` once a member is admitted. On a classic claw, its `transport : stopped` line
  describes only the registry transport; ignore it.
- An identity without the Dial policy cannot reach the service: the member logs `service not available`, and the
  Border sees no connection.

**Give each Border its own roles.** Every identity that binds a service becomes a terminator for it, and the
network spreads dials across the terminators. If two Borders shared one bind role, some dials would reach the
wrong Border (its TLS name then refuses them). In the same way, give each risk's members their own Dial role, so a
member of one risk cannot reach another risk's Border.

`labs/openziti/setup.sh <dir>` creates all identities, services and policies in this guide on a throwaway network,
such as a quickstart. See [labs/openziti/README.md](../labs/openziti/README.md).

## Self-hosted or hosted

The steps above assume you run the OpenZiti network yourself: the controller, the edge routers, their PKI and
their upgrades. You do not have to. Hosted OpenZiti networks are also available, for example from
[NetFoundry](https://netfoundry.io/), the company that maintains OpenZiti. With a hosted network the steps start at
step 2, and nothing in NetClaw changes.

## Limits

- OpenZiti decides reachability; it does not replace NetClaw's TLS, pinning, enrollment tokens or consent. Keep
  all of them.
- Protected (native) enrollment over OpenZiti is not covered by this change and is untested. Use `direct_tcp` for
  protected enrollment.
- One OpenZiti identity per claw process (see section 2). The identity file must be readable by its owner only
  (`chmod 600`); the daemon refuses any other mode.
- A caller's OpenZiti identity name is not verified (section 5). Every identity with Dial on a service can reach it
  and can use any name.
- A `ziti://` mesh endpoint is understood only by claws with this change. Mesh endpoint discovery
  (`NETCLAW_MESH_OPEN`) and claws without it skip a `ziti://` endpoint; connect those peers with `/n2n/connect`.
- An OpenZiti claw that also takes eN2N peers over TCP, for example through ngrok, needs `BGP_LISTEN_HOST`
  (section 3).
- Tested on Linux x86_64 only. PyPI has no prebuilt `openziti` packages: `pip` builds it from source and downloads
  the OpenZiti C SDK from GitHub during the build. macOS and WSL2 are not tested.
- NetClaw Mobile's Edge WebSocket listener is not N2N and binds `0.0.0.0` by default. On a Border with Mobile
  enabled, set `N2N_EDGE_WS_HOST=127.0.0.1`.
- The local control API (`127.0.0.1:8179`) and the HUD still listen on loopback; they are not N2N listeners.
