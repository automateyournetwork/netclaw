"""Bounded, verified timelines for the local Studio history and usage commands."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from functools import partial
import re
import sqlite3

from . import graph, reports, studio
from .bgp import Refused
from .graph import require

HELP = "Use history|usage NAME [vN] [1..20]."
TOKENS = ("cached", "uncached", "output", "total")
DIRECT = studio.COMMAND_ORIGIN


def _parse(argv):
    require(2 <= len(argv) <= 4 and all(isinstance(a, str) for a in argv), HELP)
    action, name, *args = argv
    require(action in ("history", "usage") and re.fullmatch(studio.NAME, name), HELP)
    target = None
    if args and re.fullmatch(r"v[1-9][0-9]{0,7}", args[0]):
        target = int(args.pop(0)[1:])
    require(not args or (len(args) == 1 and re.fullmatch(r"[1-9]|1[0-9]|20", args[0])), HELP)
    return action, name, target, int(args[0]) if args else 10


def _tokens(measured):
    """Report only sums backed by measured turns. A zero and no observations differ."""
    return " / ".join(str(sum(u[key] for u in measured)) if measured else "—" for key in TOKENS)


def _render(action, name, target, records):
    scope = f"v{target}" if target is not None else "All versions"
    count = len(records)
    lines = [f"Studio {action} · {name}",
             f"{scope} · {count} {'run' if count == 1 else 'runs'} · newest first · GAIT verified"]
    if action == "usage":
        lines.append("Tokens · cached input / uncached input / output / total")
    groups = {engine: [] for engine in graph.ENGINES}
    for view, origin in records:
        engine, scenario, status = view["engine"], view["scenario"], view["status"]
        usage, elapsed = view["usage"], view["elapsed_ms"]
        require(engine in groups and scenario in (*graph.SCENARIOS, "mcp", "cml", "ops")
                and status in ("HEALTHY", "CRITICAL", "WARNING", "INCOMPLETE")
                and type(elapsed) in (int, float) and 0 <= elapsed < 2**53, "Unexpected run metadata.")
        direct = origin == DIRECT
        measured = usage["total"] is not None
        require(not (direct and measured), "Direct command has conflicting model usage.")
        groups[engine].append((direct, usage))
        lines.extend(["", f'{view["run"]} · v{view["version"]} · {engine} · {scenario} · {status}'])
        note = "direct command · no model" if direct else "usage unknown"
        if direct and "schedule" in view:
            trigger = view["schedule"]
            note = f'scheduled · no model · slot {trigger["slot"]} · schedule {trigger["id"]}'
        workflow = f"workflow {elapsed} ms"
        if action == "history":
            at = datetime.fromisoformat(view["at"])
            require(at.tzinfo, "Missing run time zone.")
            stamp = at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            lines.append(f"{stamp} · {workflow} · " + (f'{usage["total"]} tokens' if measured else note))
        elif measured:
            calls = usage["calls"]
            turn = usage["turnMs"] if usage["turnMs"] is not None else "—"
            lines.append(f"{_tokens([usage])} · {calls} {'call' if calls == 1 else 'calls'} · "
                         f"{workflow} · turn {turn} ms")
        else:
            lines.append(f"{_tokens([])} · {note} · {workflow}")
    if action == "usage":
        lines.extend(["", "Engine totals · measured tokens only"])
        for engine, runs in groups.items():
            if runs:
                measured = [u for _, u in runs if u["total"] is not None]
                direct = sum(flag for flag, _ in runs)
                unknown = len(runs) - len(measured) - direct
                lines.extend([f"{engine} · {len(measured)} measured · {direct} direct · {unknown} unknown",
                              _tokens(measured)])
    return "\n".join(lines)


def execute(home, argv):
    """Keep selection order and verify the entire window before returning any output."""
    action, name, target, limit = _parse(argv)
    try:
        rows = reports._select(home, name, target, limit)
        read = partial(reports._view, home, name, target, with_origin=True)
        with ThreadPoolExecutor(max_workers=2) as pool:
            records = list(pool.map(read, reversed(rows)))
        return _render(action, name, target, records)
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, OSError, OverflowError, sqlite3.Error):
        raise Refused("Cannot verify this timeline. Check the private library and retained GAIT records.") from None
