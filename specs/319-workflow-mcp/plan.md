# Implementation plan

Build on the 318 runner and preserve both existing source types. Introduce draft-mcp and explicit mcp runs. Use independent stdio processes for the two MCP dependencies. Restrict the servers to upstream inventory and show tools. The pinned CML session supplies controller API access. A separate SSH management path supplies live device reads. Verify tool results before downstream steps. Add Swamp catalog discovery and generate snapshots from the checkout.

The operator selected direct SSH with the lab VM as the only permitted management source. Use a dedicated copy because both stopped spines have no spare interfaces. Boot the copied routers with management disabled, verify the VM-only ACLs and collect host keys from the pinned console before starting the bridge. Add one management VRF and DHCP interface per router. Leave the original stopped.

Run Linux contract tests and safety cases separately from live readings. Review controller resource gates before starting the topology, before each run and read, and after the campaign. Stop only the managed copy when finished. Capture real agent interactions and compare paired usage and timing independently of reply text.
