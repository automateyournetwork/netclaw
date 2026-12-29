"""First-hop redundancy speakers for the Edge Border: HSRP v1/v2 (Cisco) and VRRP v3 (RFC 5798).

Both are control-plane participants like the OSPF, IS-IS and LLDP speakers: they hear the switch's group, hold a real state
machine and report who is Active/Master. They do not claim the virtual IP or MAC on the Border's interface, so the default
priority is low and preempt is off; the switch stays the forwarder."""
