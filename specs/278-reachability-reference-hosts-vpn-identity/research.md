# Research

- **Neighbour hosts:** a working host next to the failing one (the same server subnet, or another member of the same pool) shares most of the path and policy. The first difference is then likely to be the one that matters. Limiting candidates to permitted hosts in the same /24 or /64 keeps them grounded in evidence and bounded.
- **Identity:** in NAC deployments, two users on the same switch reach a server differently because of their authorization (dACL, SGT, posture). Naming the attribute that differs is the comparison operators need.
- **Shared PEs:** listing every VPN on a shared PE in each customer's answer discloses one customer's peers to another. Scoping the inventory to the VRFs the flow used keeps the answer about that customer.
- **DevNet always-on (2026-12-20):** the router carries no access lists or pools, so no candidates are found there. The regression is unchanged.
