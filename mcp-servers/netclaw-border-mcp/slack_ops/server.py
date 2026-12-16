"""Private Slack report MCP. Stdio only, no registration with a model or gateway service."""
import json
import os
import sys
import threading

from fastmcp import FastMCP

from connections import CONFIG, DATA, Binding, connections
from reports import Reports


def server(reports):
    mcp = FastMCP("netclaw-network-ops", mask_error_details=True)
    lock = threading.Lock()

    @mcp.tool(annotations={"readOnlyHint": False, "destructiveHint": False, "openWorldHint": True})
    def slack_report(team: str, channel: str, owner: str, ts: str, thread: str) -> dict:
        """Verify a live Slack mention, start one report or show that thread's status."""
        with lock:
            return {"outcome": reports.receive(team, channel, owner, ts, thread)}

    @mcp.tool(annotations={"readOnlyHint": False, "destructiveHint": False, "openWorldHint": True})
    def check_reports() -> dict:
        """Deliver pending review links or completion notices for this binding."""
        with lock:
            return {"active": reports.tick()}

    return mcp


def main():
    os.umask(0o077)
    settings = json.loads(CONFIG.read_text())
    if sys.argv[1:] == ["--review"]:
        # Read-only inspection. Never rewrite the operator's review automatically.
        settings["review"] = "0" * 64
        binding = Binding(**settings)
        slack, platform = connections(binding)
        slack.verify_identity()
        print("Reviewed definition fingerprint", platform.review(binding.agent))
        return
    binding = Binding(**settings)
    slack, platform = connections(binding)
    if sys.argv[1:] == ["--check"]:
        slack.verify_identity()
        if platform.review(binding.agent) != binding.review:
            raise SystemExit("Review the configured agent and child tool definitions again.")
        me = platform._get("/whoami")
        if ("startSession" not in me.get("methods", {}).get("AgentSessionManager", [])
                or "/work-center/" not in me.get("routes", [])):
            raise SystemExit("The Itential principal needs session operator and Work Center visibility.")
        print("Slack bot, workspace, reviewed agent, operator method and Work Center route verified.")
        return
    if sys.argv[1:]:
        raise SystemExit("Expected no arguments, --review or --check")
    reports = Reports(DATA / "reports.sqlite3", binding, slack, platform)
    server(reports).run(transport="stdio", show_banner=False)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        raise SystemExit("Check the private Network Ops binding, credentials and gateway dependencies.") from None
