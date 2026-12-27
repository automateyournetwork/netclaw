# Implementation plan

[Requirements](spec.md) · [Research](research.md)

1. Write tests against a local TLS gNMI server and confirm that they fail.
2. Fix the server, add IOS XE and add a `gnmi` contract suite.
3. Update the skill and documentation.
4. Read, subscribe and cancel on the live switch, then prepare the release.

**Constitution check:** no new tool, server, credential or permission. Get and Subscribe only read.

**Rollback:** restore the previous NetClaw source.
