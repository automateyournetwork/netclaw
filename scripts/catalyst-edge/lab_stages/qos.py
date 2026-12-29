"""Lab stage: a harmless LAB QoS policy (MQC) so the /edge QoS card, posture and the edge-qos skill have real counters (spec 9000 T106).

WHERE IT IS ATTACHED, AND WHY
  Only LAB_PORT, one SPARE PHYSICAL ACCESS PORT. Cat9K egress queuing policies are physical-port only (not SVI), so a Vlan cannot carry it.
  It is NEVER attached to AppGigabitEthernet1/0/1 (carries netclaw_edge management and the app trunk), GigabitEthernet0/0 (Mgmt-vrf),
  the uplinks, or any port in use. Before running, the lead MUST confirm LAB_PORT is down/unused:
      show interfaces GigabitEthernet1/0/24 status        (expect notconnect, access, no description)
  and change LAB_PORT below if it is not. Nothing here shuts, renames or re-VLANs the port.
WHAT IT DOES
  Ingress LAB-QOS-IN : classes EF, AF41, AF21, CS1 matched on DSCP, each `set dscp` to its own value (no re-marking, only counters).
  Egress  LAB-QOS-OUT: 3 queues = EF strict priority (10% police) / LAB-BUSINESS (AF41+AF21, 40% remaining) / class-default (60%, includes CS1).
LAB MODE only. Never reloads/erases/formats. Save (write memory) only after the checks pass, as the driver does.
"""
LAB_PORT = "GigabitEthernet1/0/24"

STAGE = {
    "name": "qos",
    "order": 20,
    "wait": 5,
    "needs": [],
    "config": [
        "class-map match-any LAB-EF", "match dscp ef", "exit",
        "class-map match-any LAB-AF41", "match dscp af41", "exit",
        "class-map match-any LAB-AF21", "match dscp af21", "exit",
        "class-map match-any LAB-CS1", "match dscp cs1", "exit",
        "class-map match-any LAB-BUSINESS", "match dscp af41", "match dscp af21", "exit",
        "policy-map LAB-QOS-IN",
        "class LAB-EF", "set dscp ef", "exit",
        "class LAB-AF41", "set dscp af41", "exit",
        "class LAB-AF21", "set dscp af21", "exit",
        "class LAB-CS1", "set dscp cs1", "exit",
        "class class-default", "exit",
        "exit",
        "policy-map LAB-QOS-OUT",
        "class LAB-EF", "priority level 1", "police rate percent 10", "exit", "exit",
        "class LAB-BUSINESS", "bandwidth remaining percent 40", "exit",
        "class class-default", "bandwidth remaining percent 60", "exit",
        "exit",
        f"interface {LAB_PORT}",
        "service-policy input LAB-QOS-IN",
        "service-policy output LAB-QOS-OUT",
        "exit",
    ],
    "checks": [
        ("show class-map", r"Class Map match-any LAB-EF[\s\S]*dscp ef", "LAB-EF matches DSCP EF"),
        ("show policy-map", r"Policy Map LAB-QOS-OUT[\s\S]*LAB-BUSINESS", "egress 3-queue policy defined"),
        (f"show policy-map interface {LAB_PORT}", r"Service-policy output:\s*LAB-QOS-OUT", "egress policy attached to the lab port"),
        (f"show policy-map interface {LAB_PORT}", r"Service-policy input:\s*LAB-QOS-IN", "ingress marking policy attached to the lab port"),
        (f"show running-config interface {LAB_PORT}", r"service-policy output LAB-QOS-OUT", "attachment is in the running config"),
    ],
    "rollback": [
        f"interface {LAB_PORT}", "no service-policy input LAB-QOS-IN", "no service-policy output LAB-QOS-OUT", "exit",
        "no policy-map LAB-QOS-IN", "no policy-map LAB-QOS-OUT",
        "no class-map match-any LAB-BUSINESS", "no class-map match-any LAB-CS1", "no class-map match-any LAB-AF21",
        "no class-map match-any LAB-AF41", "no class-map match-any LAB-EF",
    ],
}
