# Research

- **Who chooses what the server reaches.** With an agent in the loop, letting the model pass a testbed path or host list would let device output steer collection. Sources therefore come only from the operator's environment, and the agent supplies the question. The protected tool (spec 261) goes further: it reads only brokered reads.
- **Why names, not addresses.** The CLI named BIG-IPs `BIGIP_<host>`, so the live run's leak check caught the private management host in a root-cause statement. Results are shared with models and logs, so device names must not carry addresses.
- **Host keys.** paramiko's `AutoAddPolicy` accepts any key, which is fine for a lab CLI but weak for a registered server that sends passwords. `RejectPolicy` with an operator-pinned `known_hosts` closes it. The live run showed an empty file refusing the device (`SSHException`) and the pinned file succeeding.
- **Error types only.** Paramiko and urllib messages can include hosts, user names or banners, so failures return `type(exc).__name__`.
- **Gate drift.** Three gates were already failing on main: reconcile `catalog`, the contract-suite manifest and the setup-installer effects audit. Each came from an earlier change that skipped one surface. All three are repaired here.
