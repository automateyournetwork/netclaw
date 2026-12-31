"""Reconcile Codex turn counters without persisting conversation content."""
from datetime import datetime
import hashlib
import json
import re

from .bgp import Refused

FIELDS = ("input_tokens", "cached_input_tokens", "output_tokens",
          "reasoning_output_tokens", "total_tokens")


def counters(data):
    if any(type(data.get(k)) is not int or data[k] < 0 for k in FIELDS):
        raise ValueError("Incomplete usage counters")
    if (data["cached_input_tokens"] > data["input_tokens"]
            or data["reasoning_output_tokens"] > data["output_tokens"]
            or data["input_tokens"] + data["output_tokens"] != data["total_tokens"]):
        raise ValueError("Contradictory usage counters")
    return {k: data[k] for k in FIELDS}


def output_text(value):
    """Unwrap Codex tool results, including quoted command output in text blocks."""
    blocks = value if isinstance(value, list) else [value]
    for block in blocks:
        text = block.get("text") if isinstance(block, dict) else block
        if not isinstance(text, str):
            continue
        if text.lstrip().startswith("{"):
            try:
                item = json.loads(text)
            except ValueError:
                continue
            if not isinstance(item, dict) or item.get("exit_code", 0) != 0:
                continue
            text = item.get("output")
        if isinstance(text, str):
            yield text.replace("\r\n", "\n")


def measured_turn(lines, run, receipt, at, *, rendered):
    """Require one completed turn with the runner's exact report and Git receipt.

    Never infer token use from a context gauge, absent event or final call alone.
    """
    when = datetime.fromisoformat(at)
    prior = dict.fromkeys(FIELDS, 0)
    active = None
    matches = []
    expected = rendered + f"\nGAIT commit {receipt} · operation {run}"
    for line in lines:
        if '"event_msg"' not in line and '"response_item"' not in line:
            continue
        event = json.loads(line)
        if active and event.get("type") == "response_item":
            item = event["payload"]
            if item.get("type") in ("function_call_output", "custom_tool_call_output"):
                for text in output_text(item.get("output")):
                    reports += len(re.findall(r"(?m)^\*\*[A-Z]+\*\* · [^\n]+ · run ", text))
                    if expected in text.split("\nLookup GAIT commit ")[0] and text.rstrip().endswith(expected):
                        found += 1
            continue
        if event.get("type") != "event_msg":
            continue
        data = event["payload"]
        kind = data.get("type")
        if kind == "task_started":
            if active or not data["turn_id"]:
                raise Refused("Overlapping or missing turn identity.")
            active = data["turn_id"]
            found = reports = 0
            start = datetime.fromisoformat(event["timestamp"].replace("Z", "+00:00")).replace(microsecond=0)
            acc = dict.fromkeys(FIELDS, 0)
            calls = 0
            valid = True
        elif kind == "token_count":
            info = data.get("info")
            if not info:
                continue
            total = counters(info["total_token_usage"])
            if total == prior:
                continue
            delta = counters(info["last_token_usage"])
            if active:
                valid &= all(total[k] - prior[k] == delta[k] for k in FIELDS)
                calls += 1
                for key in FIELDS:
                    acc[key] += delta[key]
            prior = total
        elif kind == "task_complete" and active:
            if active != data["turn_id"]:
                raise Refused("Mismatched turn identity.")
            end = datetime.fromisoformat(event["timestamp"].replace("Z", "+00:00"))
            if start <= when <= end and found:
                if not valid or not calls or found != 1 or reports != 1:
                    raise Refused("Unreconciled or missing usage. No tokens attributed.")
                matches.append(dict(counters(acc), calls=calls,
                                    duration_ms=data.get("duration_ms"),
                                    turn_hash=hashlib.sha256(active.encode()).hexdigest(),
                                    source="codex-turn"))
            active = None
        elif kind == "turn_aborted":
            active = None
    if len(matches) != 1:
        raise Refused("Expected a single completed turn with matching runner output and GAIT commit.")
    return matches[0]


def verified(db, home, rid, evaluation):
    """Return aggregate counters only when the run's separate GAIT usage receipt agrees."""
    import os
    from pathlib import Path
    from . import studio
    from .graph import require

    def _number(value, *, elapsed=False):
        types = (int, float) if elapsed else (int,)
        require(type(value) in types and 0 <= value < 2**53, "Invalid usage measurement.")
        return value

    row = db.execute("SELECT turn_hash,counters,receipt FROM turn_usage WHERE run=?", (rid,)).fetchone()
    if not row:
        return None
    key, raw, receipt = row
    require(re.fullmatch("[a-f0-9]{40}(?:[a-f0-9]{24})?", receipt), "Invalid usage receipt.")
    trail = Path(os.environ.get("N2N_GAIT_DIR", home / "n2n/gait")).expanduser()
    event = json.loads(studio.gait_segments.trail_at(trail, receipt).splitlines()[-1])
    counts = json.loads(raw)
    checked = counters(counts)
    expected = dict(action="usage", phase="reconciled", evaluation=evaluation,
                    usage=studio.digest(counts), total=checked["total_tokens"])
    require(event["event"] == "workflow_studio" and event["subject"] == rid
            and json.loads(event["target"]) == expected and counts["source"] == "codex-turn"
            and key == counts["turn_hash"] and re.fullmatch("[a-f0-9]{64}", key)
            and _number(counts["calls"]) > 0, "Unverified usage event.")
    duration = counts.get("duration_ms")
    cached = checked["cached_input_tokens"]
    return dict(calls=counts["calls"], total=_number(checked["total_tokens"]),
                cached=cached, uncached=checked["input_tokens"] - cached,
                output=checked["output_tokens"], reasoning=checked["reasoning_output_tokens"],
                turnMs=None if duration is None else _number(duration, elapsed=True))
