# Edge Border host networking: DNS, proxy and the path to the Internet

The Edge Border is an IOx app on the Catalyst switch. It needs the Internet for three things: the model API, the vulnerability
sources (NVD, Cisco PSIRT) and, for a real certificate, ACME. Decide how the container reaches them before you install.

## What we measured on a DevNet sandbox

On a fresh install the container's name resolution failed for every name, including the model provider
(`Temporary failure in name resolution`). The Border still worked because its Internet traffic goes through an egress proxy:
`HTTPS_PROXY=http://127.0.0.1:3128` in `edge.env`, which `scripts/edge_egress_proxy.py` serves through the reverse tunnel from your
workstation. Through that proxy NVD answered in about half a second.

So there are two supported paths. Pick one.

| Path | Use it when | What to set |
|---|---|---|
| **Egress proxy (the default here)** | A lab or sandbox where the switch has no Internet of its own | `HTTPS_PROXY` / `NO_PROXY` in `edge.env`; run `edge_egress_proxy.py` on the workstation |
| **Direct, with DNS** | A real switch that can reach the Internet or your corporate proxy | DNS servers for the app (below), and `HTTPS_PROXY` only if your network requires a proxy |

The proxy path needs no DNS in the container, because the proxy resolves names. Setting DNS as well is harmless and makes the app
less fragile (for example for tools that ignore `HTTPS_PROXY`).

## Per-app DNS

IOS XE has no per-container DNS daemon. You give the app DNS servers in one of two ways, both under its `app-hosting appid` block.

**1. Static interface configuration (recommended when the app has a static address).** Under the app's vNIC, `name-server0` (and
`name-server1`) are written into the container's `/etc/resolv.conf`:

```
configure terminal
app-hosting appid netclaw_edge
 app-vnic AppGigabitEthernet trunk
  vlan <VLAN_ID> guest-interface 0
   guest-ipaddress <APP_IP> netmask <MASK>
   app-default-gateway <GATEWAY_IP> guest-interface 0
   name-server0 <PRIMARY_DNS_IP>
   name-server1 <SECONDARY_DNS_IP>
```

**2. Docker run options (when the app uses DHCP, or you want to override).** Pass `--dns` through `run-opts`:

```
configure terminal
app-hosting appid netclaw_edge
 app-resource docker
  run-opts 2 "--dns=<PRIMARY_DNS_IP> --dns=<SECONDARY_DNS_IP>"
```

`run-opts 1` is already taken by the data volume (`-v $(APP_DATA):/var/lib/netclaw`), so use the next number and never replace
line 1. Our installer writes these blocks from `scripts/catalyst_edge.py manifest`; check what it will apply before you add your own.

## Per-app HTTP / HTTPS proxy

The app is a Docker container, so a proxy is ordinary environment variables. Two equivalent ways:

- **In `edge.env`** (what NetClaw does): `HTTPS_PROXY=http://<proxy>:<port>`, `HTTP_PROXY=...`, `NO_PROXY=localhost,127.0.0.1`. The
  installer's `settings` command delivers `edge.env` through the encrypted session, and the Border, the Edge app and every member inherit
  it. This is the better choice: the credentials-free proxy address is in one place and changes without touching the switch config.
- **In `run-opts`**: `run-opts 3 "-e https_proxy=http://<proxy>:<port> -e no_proxy=localhost,127.0.0.1"`. Use this only if you cannot use `edge.env`.

Allow-list: the proxy should allow only what the Border needs (`api.anthropic.com`, `services.nvd.nist.gov`, `www.cisa.gov`,
`apix.cisco.com`, `id.cisco.com`, plus your own NetBox). The Model card never widens egress for you; the owner adds hosts.

## Apply the change to a running app

`app-vnic` and `app-resource docker` changes do not apply to a running container. Cycle it from privileged EXEC:

```
app-hosting stop appid netclaw_edge
app-hosting deactivate appid netclaw_edge
app-hosting activate appid netclaw_edge
app-hosting start appid netclaw_edge
```

Notes from our own runs:

- The `app-hosting appid netclaw_edge` configuration block must exist when you upgrade, or the upgrade fails with
  `No interface has been configured`. If it has gone missing, re-apply the manifest block, then upgrade.
- After any restart the container gets a new MAC address and the lab gateway can hold a stale ARP entry. If your workstation cannot reach
  the app, send traffic from the container to its gateway, then clear the entry (`clear arp-cache vrf Mgmt-vrf <app-ip>`).
- NetClaw never issues `reload`. Do not reload a shared sandbox: you may not get the switch back.

## Check it

From the switch, open a shell in the container and look:

```
app-hosting connect appid netclaw_edge session
cat /etc/resolv.conf
env | grep -i proxy
```

You should see your name servers and the proxy variables. Then, from the workstation, `https://<your-name>:8443/healthz` answers `ok`
and the Edge **Feeds** and **Model** cards show the model path as reachable.

## Reference

Cisco's description of app hosting on Catalyst 9000, including `run-opts` and resource limits:
<https://www.cisco.com/c/en/us/support/docs/switches/catalyst-9500-series-switches/222780-understand-app-hosting-on-catalyst-9000.html>

The DNS (`name-server0`, `--dns`) and proxy (`-e`) settings above follow that guide's pattern. We confirmed the proxy path on a real
switch (IOS XE 26.02.01). We have **not yet** confirmed the `name-server0` and `--dns` forms on our device, so treat them as the
documented method and verify with `cat /etc/resolv.conf` after you apply them.
