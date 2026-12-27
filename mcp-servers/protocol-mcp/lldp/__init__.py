"""LLDP (IEEE 802.1AB) neighbour speaker for the NetClaw Border (spec 9000).

Advertises the Border as an LLDP neighbour so the switch lists it next to the other apps, and records any
neighbour whose frames reach the interface. Read-only: it never changes anything on the network except
sending its own identification frame every ``tx_interval`` seconds.
"""
