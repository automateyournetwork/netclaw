"""OSPFv2 constants.  Section references are to RFC 2328 unless noted."""

OSPF_PROTO = 89                      # IP protocol number (A.1)
VERSION = 2

ALL_SPF_ROUTERS = "224.0.0.5"        # A.1
ALL_D_ROUTERS = "224.0.0.6"          # A.1
BACKBONE_AREA = "0.0.0.0"

# Packet types (A.3.1)
PKT_HELLO, PKT_DBD, PKT_LSR, PKT_LSU, PKT_LSACK = 1, 2, 3, 4, 5
PKT_NAMES = {1: "Hello", 2: "DBD", 3: "LSR", 4: "LSU", 5: "LSAck"}

# Authentication types (D.1).  Only null authentication is implemented.
AUTH_NULL = 0

# Options (A.2)
OPT_MT = 0x01
OPT_E = 0x02
OPT_MC = 0x04
OPT_NP = 0x08
OPT_L = 0x10
OPT_DC = 0x20
OPT_O = 0x40
OPT_DN = 0x80

# DBD flags (A.3.3)
DBD_MS = 0x01
DBD_M = 0x02
DBD_I = 0x04

# LS types (A.4.1)
LS_ROUTER, LS_NETWORK, LS_SUMMARY_NET, LS_SUMMARY_ASBR, LS_AS_EXTERNAL = 1, 2, 3, 4, 5
LS_NSSA = 7
LS_OPAQUE_LINK, LS_OPAQUE_AREA, LS_OPAQUE_AS = 9, 10, 11
KNOWN_LS_TYPES = {1, 2, 3, 4, 5, 7, 9, 10, 11}
LS_NAMES = {1: "router", 2: "network", 3: "summary-network", 4: "summary-asbr",
            5: "as-external", 7: "nssa-external", 9: "opaque-link",
            10: "opaque-area", 11: "opaque-as"}

# Router-LSA flags (A.4.2) and link types
RTR_B, RTR_E, RTR_V = 0x01, 0x02, 0x04
LINK_P2P, LINK_TRANSIT, LINK_STUB, LINK_VIRTUAL = 1, 2, 3, 4

# Architectural constants (Appendix B)
LS_REFRESH_TIME = 1800
MIN_LS_INTERVAL = 5
MIN_LS_ARRIVAL = 1
MAX_AGE = 3600
CHECK_AGE = 300
MAX_AGE_DIFF = 900
LS_INFINITY = 0xFFFFFF
INITIAL_SEQ = 0x80000001
MAX_SEQ = 0x7FFFFFFF
DEFAULT_DESTINATION = "0.0.0.0"

# Interface defaults (Appendix C.3)
DEFAULT_HELLO_INTERVAL = 10
DEFAULT_DEAD_INTERVAL = 40
DEFAULT_RXMT_INTERVAL = 5
DEFAULT_INF_TRANS_DELAY = 1
DEFAULT_COST = 10
DEFAULT_MTU = 1500

# Interface types supported (broadcast and point-to-point only)
NET_BROADCAST = "broadcast"
NET_P2P = "point-to-point"

# Interface states (9.1)
IF_DOWN = "Down"
IF_PASSIVE = "Passive"
IF_WAITING = "Waiting"
IF_P2P = "Point-to-Point"
IF_DR_OTHER = "DROther"
IF_BACKUP = "Backup"
IF_DR = "DR"
