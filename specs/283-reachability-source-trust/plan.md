# Implementation plan

Use the existing stdlib HTTP and optional Paramiko collector. Require known hosts, with an explicit standalone lab switch. Use a single operator-owned tenant profile per process and exact endpoint mappings, private credential files, per-source CA trust and disabled HTTP redirects. Keep the CLI and server on one implementation. Partition stored evidence, update generated configuration, and verify named and legacy paths.

## Constitution check

No additional agent tools, network writes, production connections, testbed changes, signed command changes or automatic enrollment. Expose status and fixed failure codes only. Use temporary files, controlled clients and loopback TLS for verification.

## Tasks

Complete the [task ledger](tasks.md) in order. Record executed gates and remaining live dependencies in [verification](verification.md).
