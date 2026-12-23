# A separate FRR router for the Catalyst's IOx (spec 9000): its own container, vnic and MAC on the private /29.
# To the switch it is an independent neighbour: BGP (AS 65100), OSPF area 0, IS-IS L2, EIGRP AS 100.
FROM quay.io/frrouting/frr:10.2.1
COPY daemons /etc/frr/daemons
COPY frr.conf /etc/frr/frr.conf
COPY vtysh.conf /etc/frr/vtysh.conf
RUN chown -R frr:frr /etc/frr && chmod 640 /etc/frr/frr.conf
