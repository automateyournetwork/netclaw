# Private Studio reports and receipts

In a private OpenClaw administrator webchat, choose a saved Workflow Studio composition and copy a run UUID from `compose history morning`. Replace the example name and UUID in either command.

```text
/studio-report morning 00000000-bbbb-4000-8aaa-001122334455
/studio-receipt morning 00000000-bbbb-4000-8aaa-001122334455
```

**`/studio-report`** displays a single verified Markdown report in the `netclaw.report.v1` format for native or Swamp runs. The same six sections show findings, workflow steps in saved order, measurements, provider calls, chat usage and evidence. A dash means unavailable or inapplicable. Chat usage and reply checks appear when recorded and verified. The command checks the requested name, run, evidence fields and report format before displaying the local renderer's Markdown.

**`/studio-receipt`** returns the original verified report and its **GAIT evaluation** in a copyable code block. Use this for exact historical receipt text.

Both commands read one existing run without starting a workflow, contacting routers, forwarding messages or invoking a model. The text is visible in webchat history. Use only a trusted single-operator Linux installation.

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

Both commands require the gateway's authorized sender flag and `operator.admin` scope on internal webchat. They reject external channel and non-main agent contexts. If the gateway lacks these fields or the plugin is inactive, use the equivalent command at the trusted checkout.

```sh
python3 -I scripts/workflow-chat.py report morning 00000000-bbbb-4000-8aaa-001122334455 --markdown
python3 -I scripts/workflow-chat.py receipt morning 00000000-bbbb-4000-8aaa-001122334455
```

The offline tests stub the Python process. Run them from the checkout with `node --test extensions/openclaw/studio-receipt/index.test.js`. They exercise authorization, argument validation, environment isolation, output integrity and refusal behavior. They do not establish gateway routing.
