#!/bin/sh
# frr_lab start-up (spec 9000). IOx will not give the container CAP_SYS_ADMIN and its kernel has no vxlan/dummy, but it has veth and vrf.
mk() { ip link add "$1" type veth peer name "$2" 2>/dev/null; ip link set "$1" up; ip link set "$2" up; }
# One image, three role apps (frr_ospf / frr_isis): FRR_ROLE picks the protocol, FRR_IP is this app's address on VLAN 3999.
# No VRFs: VRF VLANs on the AppGig trunk crash IOxman on this platform (sandbox 2026-12-24).
ROLE="${FRR_ROLE:-}"; IP="${FRR_IP:-172.31.254.3}"
if [ -n "$ROLE" ]; then
  python3 /opt/gen_config.py /etc/frr || { echo "frr-lab: bad FRR_ROLE '$ROLE'" >&2; exit 2; }
  chown -R frr:frr /etc/frr; chmod 640 /etc/frr/frr.conf
  [ "$ROLE" = isis ] && mk is0 is1
  NAME="frr-$ROLE"
else
  mk eg0 eg1; mk is0 is1; NAME="frr-lab"   # legacy single app: every protocol from the baked frr.conf
fi
# VRRP (FRR_VRRP=<vrid>:<vip>[:prio[:preempt]]): vrrpd does not create its virtual-MAC interface; it looks for a macvlan on eth0 whose MAC is
# 00:00:5e:00:01:<vrid>. Without it the router refuses to start ("No VRRP interface").
if [ -n "${FRR_VRRP:-}" ]; then
  VR="${FRR_VRRP%%:*}"; HEX=$(printf '%02x' "$VR")
  ip link add "vrrp4-$VR" link eth0 addr "00:00:5e:00:01:$HEX" type macvlan mode bridge 2>/dev/null && ip link set "vrrp4-$VR" up \
    || echo "frr-lab: could not create the VRRP macvlan vrrp4-$VR (FRR will take no part in VRRP)" >&2
fi
# LLDP speaker on the VLAN 3999 link: NetClaw's own speaker (lldpd needs CAP_SYS_CHROOT, which IOx does not grant).
[ -d /opt/lldp ] && (cd /opt && nohup python3 -m lldp --interface eth0 --sys-name "$NAME" --sys-desc "NetClaw FRR lab router ($NAME)" --mgmt-ipv4 "$IP" --tx-interval 30 >/var/log/lldp.log 2>&1 &)
exec /usr/lib/frr/docker-start
