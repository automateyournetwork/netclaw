#!/usr/bin/env python3
"""Spec 211 F-025: nsm_protocol_log reads only logs Zeek wrote in its run directory.

Stdlib only (runner.py needs no containers). Builds a run directory next to an
outside "secret.log" and asks for it by traversal and by absolute path.
Prints "ok ..." / "FAIL ..." lines; exits 1 on any failure.
"""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "mcp-servers" / "nsm-mcp"))
import runner  # noqa: E402

FAILED = 0


def check(label, cond):
    global FAILED
    print(("ok   " if cond else "FAIL ") + label)
    FAILED += 0 if cond else 1


def refused(out, name):
    try:
        runner.read_zeek_log(out, name)
        return False
    except runner.NsmError as exc:
        return "available: conn" in str(exc)


with tempfile.TemporaryDirectory() as tmp:
    out = os.path.join(tmp, "runs", "zeek-1")
    os.makedirs(out)
    Path(out, "conn.log").write_text("#fields\tts\tuid\n1.0\tCabc\n")
    Path(tmp, "secret.log").write_text("#fields\tline\nTOP-SECRET\n")
    os.makedirs(os.path.join(tmp, "runs", "zeek-2"))
    Path(tmp, "runs", "zeek-2", "dns.log").write_text("#fields\tq\nother-run\n")

    rows, total = runner.read_zeek_log(out, "conn")
    check("a log Zeek wrote is still read", total == 1 and rows[0]["uid"] == "Cabc")
    check("'../../secret' traversal is refused", refused(out, "../../secret"))
    check("absolute path is refused", refused(out, os.path.join(tmp, "secret")))
    check("sibling run directory is refused", refused(out, "../zeek-2/dns"))
    check("a log Zeek did not write is refused with the available list", refused(out, "http"))
    check("empty name is refused", refused(out, ""))

sys.exit(1 if FAILED else 0)
