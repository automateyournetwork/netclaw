# 294 – Container privilege defaults

An operator running the gNMI server or experimental Itential Gateway through
the supplied Compose files should not grant Linux capabilities or allow a
process to gain new privileges. Preserve the gateway's required data volumes,
read-only secret mounts and loopback bindings. The gNMI image should exclude
unrelated build context and prevent its runtime account from modifying server
code. Keep stdio and outbound device and change-control connectivity.
