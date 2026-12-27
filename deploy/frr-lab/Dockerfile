# A separate FRR router for the Catalyst's IOx (spec 9000): its own container, vnic and MAC on the private /29.
# To the switch it is an independent neighbour: BGP (AS 65100), OSPF area 0, IS-IS L2, EIGRP AS 100.
ARG FRR_TAG=10.2.1
FROM alpine:3.20 AS shim
RUN apk add --no-cache gcc musl-dev
COPY capshim.c /capshim.c
RUN gcc -shared -fPIC -O2 -o /capshim.so /capshim.c

FROM quay.io/frrouting/frr:${FRR_TAG}
COPY --from=shim /capshim.so /usr/lib/capshim.so
ENV LD_PRELOAD=/usr/lib/capshim.so
RUN apk add --no-cache iproute2
COPY lldp-src /opt/lldp
COPY entry.sh /usr/lib/frr/entry.sh
COPY gen_config.py /opt/gen_config.py
COPY daemons /etc/frr/daemons
COPY frr.conf /etc/frr/frr.conf
COPY vtysh.conf /etc/frr/vtysh.conf
RUN addgroup root frrvty && addgroup root frr && chown -R frr:frr /etc/frr && chmod 640 /etc/frr/frr.conf

CMD ["/usr/lib/frr/entry.sh"]
