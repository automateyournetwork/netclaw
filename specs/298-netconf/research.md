# Research

Tested on 2026-12-23 on a reserved DevNet Catalyst 9300-48T, IOS XE 26.02.01, with ncclient 0.7.2.

| Finding | Decision |
|---|---|
| Confirmed commit needs `netconf-yang feature candidate-datastore`, which is off by default. Turning it on restarted NETCONF for over 45 seconds | Refuse with that hint. An administrator enables it as a separate change |
| A change committed with a persist ID can be kept or cancelled from another session. A wrong ID is refused | Return the ID. This fits the bridge, where each call is a new process |
| After a 20-second limit, the change was undone in 22.8 seconds | The device enforces the limit, not NetClaw |
| A commit applies everything in the shared candidate datastore | Lock it, compare it with the running configuration first and refuse if they differ |
| Reading the configuration through every model took about 21 seconds, and a preview needs three reads | On IOS XE, read only the native model and the edited one. A preview fell from 65 to 19 seconds |
| The switch does not list the native model in its NETCONF capabilities | Use the device type from the testbed |
| Undo and timeout restore the whole running configuration | Warn that edits made by others in that time are lost |
| The connector does not check SSH host keys by default | Document `hostkey_verify: true` |
