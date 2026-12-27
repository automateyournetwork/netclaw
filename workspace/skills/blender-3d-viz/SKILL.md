---
name: blender-3d-viz
description: "Create 3D network topology visualizations in Blender from CDP/LLDP neighbor data"
license: Apache-2.0
user-invocable: true
metadata:
  openclaw:
    requires:
      bins: ["python3"]
---

# Blender 3D Network Visualization

Use only the bundled blender-mcp tools. Ask the operator to open a NetClaw session
in Blender on the same account first. See [quickstart](quickstart.md). Never
request a session token or submit Python, raw telemetry, configs or credentials.
Use short sanitized display aliases. Do not include addresses unless explicitly requested.

1. Call get_scene_info for session counts and export status.
2. Submit one create_topology snapshot with devices and links. Device IDs are
   unique. Use router, switch, firewall or host. Optional label replaces the
   display ID. Optional status is up, down or unknown. Links reference two
   distinct device IDs. Collapse parallel links into one undirected pair.
3. Call update_device_status with id and status or update_link_status with source,
   target and status. Changes affect this topology only.
4. On explicit export request, call render_topology with empty arguments. Poll
   get_scene_info every two seconds until export is a relative PNG name or failed.
   The file is under the operator's ~/.netclaw-blender directory.

For a different topology, ask the operator to disconnect and start another
session. Never clear a scene or fall back to a general-purpose code tool.
