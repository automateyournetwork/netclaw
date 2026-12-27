# NetClaw Blender quickstart

Use Blender 4.2 or newer with the same macOS or Linux login and local /tmp filesystem
as the NetClaw MCP process. Native Windows, a Windows Blender paired with WSL,
remote hosts and containers with isolated temporary directories are unsupported. No TCP listener,
host or port setting is used.

1. Stop and disable the old Blender MCP add-on and restart Blender. Remove any
   legacy host/port settings. Select Blender in the NetClaw installer and restart
   the MCP host. Verify the registration runs the bundled scripts/blender-mcp.py
   with Python in isolated mode. Reconcile any custom or third-party registrations
   manually. Do not run the old server alongside this one.
2. In Blender Preferences > Add-ons > Install from Disk, select blender_addon.py
   from the same trusted NetClaw release. Enable NetClaw Topology. Repeat the
   installation after upgrades. Use a new, trusted Blender file.
3. Press N in the 3D View, open NetClaw and choose Start session. Starting
   authorizes processes under this OS account to create one separate scene,
   recolor its devices and links, and request up to three private PNGs for
   15 minutes. Use a dedicated OS account if other applications are untrusted.
4. Ask NetClaw to draw a two-device example. The create_topology input is

   ```json
   {"devices":[{"id":"R1","kind":"router"},{"id":"SW1","kind":"switch"}],"links":[{"source":"R1","target":"SW1"}]}
   ```

5. Choose Material Preview for colors. Use camera view for framing. Save manually
   if desired. PNG export rebuilds the submitted data in a factory-startup Blender
   child, ignoring manual scene edits. Each export gets a unique directory under
   ~/.netclaw-blender. The CPU job has a 120-second watchdog while Blender's UI
   is responsive. Disconnect cancels an active job. Remove old exports manually.

Disconnect before editing the generated scene or sharing the workstation.
Loading a different file ends the session. The session file in the owner-only /tmp/netclaw-blender-<uid> directory is a credential.
Never paste it into chat. If Blender crashes, starting another session replaces
the stale socket and credential. Five rejected requests end a session. Audit
events go to Blender's stderr without labels, arguments or tokens.

Limits include 500 devices, 2,000 links, 128 ASCII characters per display field,
1 MiB per request, two active clients, ten accepted connections per second and
60 seconds per connection. Use only sanitized display data. No video, arbitrary
scripts, asset downloads, file imports, user-selected output paths or scene deletion.
