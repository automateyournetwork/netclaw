"""EIGRP Connector — read-only view of the EIGRP speaker for the MCP layer."""


class EIGRPConnector:
    """Provides agentic-layer access to EIGRP neighbour, topology and route state.

    Deliberately read-only: the speaker advertises only its configured loopback
    prefixes and exposes no way to inject routes.
    """

    def __init__(self, speaker):
        self.speaker = speaker

    def summary(self) -> dict:
        cfg = self.speaker.cfg
        return {
            "asn": cfg.asn, "router_id": cfg.router_id, "interface": cfg.interface,
            "address": cfg.address, "k_values": list(cfg.k),
            "hello_interval": cfg.hello_interval, "hold_time": cfg.hold_time,
            "originated": [f"{o.prefix}/{o.prefix_len}" for o in cfg.originate],
        }

    async def get_neighbors(self):
        return self.speaker.neighbor_table()

    async def get_topology(self):
        return self.speaker.topology_table()

    async def get_routes(self):
        return self.speaker.route_table()
