# Private Studio receipt lookup

Use `/studio-receipt NAME RUN_UUID` in a private OpenClaw administrator webchat to copy an existing Workflow Studio composition report. For example, replace the example UUID with one from the local `compose history morning` listing.

```text
/studio-receipt morning 00000000-bbbb-4000-8aaa-001122334455
```

The command returns the verified report and its **original GAIT evaluation** in a copyable code block. It never starts a workflow, contacts a router, forwards a message or invokes a model. The text is visible in webchat history. Use only a trusted single-operator Linux installation.

## Optional setup

This directory contains a local plugin. A checkout alone leaves it inactive. An operator who opts in can add the absolute path of this directory to the existing OpenClaw plugin load paths, include `netclaw-studio-receipt` in any plugin allowlist, and merge this entry under `plugins.entries`. Preserve existing settings.

```json
{
  "netclaw-studio-receipt": {
    "enabled": true,
    "config": {
      "checkout": "/home/operator/netclaw",
      "workspace": "/home/operator/.openclaw/workspace"
    }
  }
}
```

Use the matching trusted checkout and active workspace. The gateway account must own the canonical paths, including the checkout's `scripts` directory, `workflow-chat.py`, home directory and default `$HOME/.openclaw` state. Symlinks and group or world writes are refused. The child uses `/usr/bin/python3 -I` and a fixed environment. Protected and named installations are unsupported.

The handler requires the gateway's authorized sender flag and `operator.admin` scope on internal webchat. It rejects external channel and non-main agent contexts. If the gateway lacks these fields or the plugin is inactive, use the following command at the trusted checkout instead of asking a model to copy long digests.

```sh
python3 -I scripts/workflow-chat.py receipt morning 00000000-bbbb-4000-8aaa-001122334455
```

The offline tests stub the Python process. Run them from the checkout with `node --test extensions/openclaw/studio-receipt/index.test.js`. They exercise authorization, argument validation, environment isolation, output integrity and refusal behavior. They do not establish gateway routing.
