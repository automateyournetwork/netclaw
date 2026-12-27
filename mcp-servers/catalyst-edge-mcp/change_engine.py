"""Propose -> approve -> lock -> snapshot -> apply (confirmed commit) -> verify -> confirm or roll back (FR-014..FR-017, FR-022, FR-025)."""
from __future__ import annotations
import json, re, secrets, threading, time
from pathlib import Path
from device import DeviceError
from policy import PolicyError, check_capture_cli, check_latency_cli, LATENCY_IF, check_show, check_tdr_cli, is_forbidden, is_protected, require_write, APPROVER
from cr_hook import change_hash
import cli_change
import functools
import json
import os
import re

CONFIRM_TIMEOUT_S = 120


def math_ceil1(x):
    import math
    return math.ceil(x * 10) / 10.0


class ChangeEngine:
    def __init__(self, transport_factory, audit, store_dir, mode="lab", cr_hook=None, verifier=None,
                 evidence=None, state_check=None, snapshot_dir="usbflash1:", clock=time.time, sleep=time.sleep):
        self.tf, self.audit, self.mode, self.cr_hook = transport_factory, audit, mode, cr_hook
        self.verifier, self.evidence, self.state_check = verifier, evidence, state_check
        self.snapshot_dir, self.clock, self.sleep = snapshot_dir, clock, sleep
        self.dir = Path(store_dir); self.dir.mkdir(parents=True, exist_ok=True)
        self._p: dict[str, dict] = {}
        self._file = self.dir / "changes.json"
        self._load()
        self._mutex = threading.Lock()   # FR-022: one change in flight
        self.capture = None              # capture.CaptureManager, built on first use (action type 'capture', T100)
        self._tdr: dict | None = None    # last TDR result per interface (action type 'tdr'), persisted under <data>/diag/tdr.json

    # -- proposal ---------------------------------------------------------
    def propose(self, session, operation, target, diff, netconf=None, cli=None,
                expect_present=(), expect_absent=()):
        if operation not in ("create", "update", "delete"):
            raise PolicyError("bad_operation", "Operation must be create, update or delete.")
        require_write(session["role"], self.mode, self.cr_hook)
        body = "\n".join(cli or []) + (netconf or "")
        if is_forbidden(body):
            self.audit.record("propose", "refused", actor=session["user"], target=target, session=session["id"], reason="forbidden")
            raise PolicyError("forbidden", "This command is not permitted.")
        pid = "chg-" + secrets.token_hex(5)
        p = {"id": pid, "operator": session["user"], "operation": operation, "target": target, "diff": diff,
             "netconf": netconf, "cli": list(cli or []), "expect_present": list(expect_present),
             "expect_absent": list(expect_absent), "protected": is_protected(body + " " + target),
             "state": "proposed", "approver": None, "snapshot": None, "evidence": None, "created": self.clock()}
        if netconf and not cli:
            import cli_change
            alt = cli_change.derive(operation, target, netconf)
            if alt:
                p["cli_alt"], p["alt_name"], p["alt_desc"] = alt["cli"], alt["name"], alt["description"]
        p["change_hash"] = change_hash(p)
        self._p[pid] = p
        self.audit.record("propose", "ok", actor=session["user"], target=target, session=session["id"],
                          proposal_id=pid, protected=p["protected"], operation=operation)
        return self._view(p)

    def capmgr(self):
        if self.capture is None:
            from capture import CaptureManager
            self.capture = CaptureManager(self.dir.parent)
        return self.capture

    def propose_capture(self, session, params):
        """Action type 'capture' (T100): validated EPC proposal. It only PROPOSES; approve/apply stay with a human approver."""
        require_write(session["role"], self.mode, self.cr_hook)
        import capture
        try:
            v = self.capmgr().validate(params)
        except PolicyError as exc:
            self.audit.record("propose", "refused", actor=session["user"], target="capture", session=session["id"], reason=exc.code)
            raise
        cid = capture.new_id()
        diff = (f"Packet capture on {v['interface']} ({v['match']}), up to {v['duration']} s / {v['packets']} packets / "
                f"{v['buffer_mb']} MB; " + ("the switch reads it and the temporary file is removed." if self.capmgr().mode == "switch"
                                              else "the file is pulled to the Border and removed from the switch."))
        if v.get("allow_own_interface") and capture._OWN_IF.match(v["interface"]):
            diff = "ON CATCLAW'S OWN PORT (the requester ticked: this is CatClaw's own port, I understand). " + diff
        out = self.propose(session, "create", f"capture:{v['interface']}", diff, cli=capture.build_cli(cid, v))
        p = self._p[out["id"]]
        p["kind"], p["capture"] = "capture", {"id": cid, **v}
        return self._view(p)

    def _apply_capture(self, t, p, session):
        import capture
        mgr, cap, pid = self.capmgr(), p["capture"], p["id"]
        check_capture_cli(p["cli"])
        try:
            mgr.preflight(t, cap)
        except PolicyError as exc:
            self.audit.record("apply", "refused", actor=session["user"], approver=p["approver"], target=p["target"],
                              session=session["id"], proposal_id=pid, reason=exc.code)
            raise
        try:
            ev = mgr.run_capture(t, cap["id"], cap, p["cli"])
            p["state"] = "applied"
            ok, why = mgr.verify(t, cap["id"])
            if not ok:
                raise PolicyError("verify_failed", why)
            info = mgr.read_on_switch(t, cap["id"]) if mgr.mode == "switch" else mgr.pull(cap["id"])
            mgr.cleanup_switch(t, cap["id"])
            if mgr.mode == "switch":
                info = {**info, **mgr.cleanup_verify(t, cap["id"])}
                mgr.save_result(cap["id"], info)           # saved AFTER the clean-up re-read, so the card shows what was really left
            p["evidence"] = {**ev, **info}
            p["state"] = "verified"
            self.audit.record("apply", "ok", actor=session["user"], approver=p["approver"], target=p["target"],
                              session=session["id"], proposal_id=pid, evidence=p["evidence"])
        except capture.NothingMatched as nm:
            mgr.cleanup_switch(t, cap["id"])
            mgr.cleanup_local(cap["id"])
            p["evidence"] = {**nm.evidence, "result": nm.message, **mgr.cleanup_verify(t, cap["id"])}
            mgr.save_result(cap["id"], {"read_on_switch": True, "packets": 0, "summary": nm.message, "note": "Nothing was stored.", **mgr.cleanup_verify(t, cap["id"])})
            p["state"] = "verified"
            self.audit.record("apply", "ok", actor=session["user"], approver=p["approver"], target=p["target"], session=session["id"],
                              proposal_id=pid, evidence=p["evidence"])
        except Exception as exc:   # noqa: BLE001  any failure: delete the capture point, the flash file and any partial local file
            self._rollback_capture(p, session, getattr(exc, "message", None) or type(exc).__name__)
        return self._view(p)

    def _rollback_capture(self, p, session, why):
        mgr, cid = self.capmgr(), p["capture"]["id"]
        try:
            mgr.cleanup_switch(self.tf(), cid)
        except Exception:   # noqa: BLE001
            pass
        mgr.cleanup_local(cid)
        seen = getattr(mgr, "last_seen", {}).get(cid) or {}
        p["state"], p["evidence"] = "rolled_back", {"reason": str(why)[:600], **({"packets_in_buffer": seen.get("packets_in_buffer"), "buffer_said": seen.get("buffer_said")} if seen else {})}
        self.audit.record("rollback", "rolled_back", actor=session["user"], target=p["target"], session=session["id"],
                          proposal_id=p["id"], reason=str(why)[:600], **({"packets_in_buffer": seen.get("packets_in_buffer"), "buffer_said": seen.get("buffer_said")} if seen else {}))

    # -- TDR cable test (action type 'tdr'): DISRUPTIVE (the link can drop), so it is a proposal a human approves ----------------
    TDR_WAIT_S, TDR_POLL_S, TDR_POLLS = 10, 5, 3
    TDR_WARNING = "This may drop the link for up to ~10 seconds while the cable test runs on the port."

    def _tdr_file(self):
        return self.dir.parent / "diag" / "tdr.json"

    def tdr_results(self) -> dict:
        if self._tdr is None:
            try:
                self._tdr = json.loads(self._tdr_file().read_text())
            except (OSError, ValueError):
                self._tdr = {}
        return self._tdr

    def _tdr_store(self, iface, entry):
        res = self.tdr_results()
        res[iface] = entry
        f = self._tdr_file()
        f.parent.mkdir(parents=True, exist_ok=True)
        try:
            import os
            os.chmod(f.parent, 0o700)
            tmp = f.with_suffix(".tmp")
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as fh:
                json.dump(res, fh)
            os.replace(tmp, f)
        except OSError:
            pass   # the in-memory copy is still correct; persistence is best effort

    def propose_tdr(self, session, params):
        """Action type 'tdr': validated proposal only. Approve/apply stay with a human approver; the tools can never run it."""
        require_write(session["role"], self.mode, self.cr_hook)
        import diag
        params = params if isinstance(params, dict) else {}
        try:
            iface, flags = diag.tdr_interface(params.get("interface"))
        except PolicyError as exc:
            self.audit.record("propose", "refused", actor=session["user"], target="tdr", session=session["id"], reason=exc.code)
            raise
        reason = re.sub(r"[^\x20-\x7e]", " ", str(params.get("reason") or ""))[:200].strip()
        diff = (f"TDR cable test on {iface}. {self.TDR_WARNING} Copper ports only; fibre and AppGigabitEthernet report 'not supported'. "
                + ("This port is in the uplink module: check it is not the path you depend on. " if "uplink_module" in flags else "")
                + "Nothing is changed in the configuration, so there is nothing to roll back."
                + (f" Reason: {reason}" if reason else ""))
        out = self.propose(session, "create", f"tdr:{iface}", diff, cli=diag.build_tdr_cli(iface))
        p = self._p[out["id"]]
        p["kind"], p["tdr"] = "tdr", {"interface": iface, "flags": flags, "reason": reason}
        return self._view(p)

    # -- latency test (Episode 22): how long from sending a command to hearing about it, on the Border's own monotonic clock ----------------
    LAT_REPEATS, LAT_START_WAIT_S, LAT_PAUSE_S, LAT_JITTER_S, LAT_CPU_MAX, LAT_HEAR_MARGIN_S = 30, 5.0, 3.5, 0.5, 70, 1.5
    LAT_CLI = ["configure terminal", f"interface {LATENCY_IF}", "description catclaw-latency-test", "shutdown", "no shutdown", "exit",
               f"no interface {LATENCY_IF}", "end"]

    @classmethod
    def latency_minutes(cls):
        """Honest estimate: start wait + every switching (pause + half the random part + command) + CPU reads, listening tail and clean-up (about 12 s)."""
        secs = cls.LAT_START_WAIT_S + 2 * cls.LAT_REPEATS * (cls.LAT_PAUSE_S + cls.LAT_JITTER_S / 2 + 0.02) + 12
        return max(1, round(secs / 60))

    def propose_latency(self, session, params=None):
        """Action type 'latency': a fixed plan, no parameters. Approve/apply stay with a human approver."""
        require_write(session["role"], self.mode, self.cr_hook)
        n = self.LAT_REPEATS
        diff = (f"Latency test on ONE empty test interface, {LATENCY_IF} (no address, no neighbours). It is created, left alone for "
                f"{int(self.LAT_START_WAIT_S)} s, then switched off and on {n} times ({2 * n} switchings, one command at a time in one open SSH session, "
                f"{self.LAT_PAUSE_S:g} s plus a small random pause between them), and removed again at the end; this takes about {self.latency_minutes()} minutes. "
                "For every switching CatClaw notes, on its own monotonic clock, when the command was sent, when the prompt came back, when the switch's "
                "link message was heard and when it was stored as an event. It refuses to start if the interface already exists, stops and cleans up if the "
                f"switch CPU goes above {self.LAT_CPU_MAX}% or anything unexpected appears, and never writes the startup configuration.")
        out = self.propose(session, "create", f"latency:{LATENCY_IF}", diff, cli=list(self.LAT_CLI))
        p = self._p[out["id"]]
        p["kind"], p["latency"] = "latency", {"interface": LATENCY_IF, "repeats": n}
        return self._view(p)

    def _lat_events(self, since_mono):
        ev = getattr(self, "events", None)
        if ev is None:
            raise PolicyError("no_event_store", "The Border's event store is not attached to the change engine: the latency test cannot listen for the switch's messages.")
        since = getattr(self, "_lat_since", None)
        found = ev.search(component=LATENCY_IF, limit=500, since=since)
        return [e for e in found if e.get("received_mono") is not None and e["received_mono"] >= since_mono - 0.001]

    @staticmethod
    def _lat_cpu(text):
        m = re.search(r"five seconds:\s*(\d+)%", text or "")
        return int(m.group(1)) if m else None

    def _apply_latency(self, t, p, session):
        import random, statistics
        pid, mono, rnd = p["id"], getattr(self, "mono", time.monotonic), getattr(self, "rng", random.Random())
        check_latency_cli(p["cli"])
        if getattr(self, "events", None) is None:          # a hard error, never an empty result: refuse before touching the switch
            p["state"] = "failed"
            p["evidence"] = {"summary": "The test did not start: the Border's event store is not attached to the change engine, so it could not hear anything. Nothing was changed.",
                             "note": "", "cleanup": "Nothing was created."}
            self.audit.record("apply", "failed", actor=session["user"], approver=p["approver"], target=p["target"], session=session["id"],
                              proposal_id=pid, reason="no_event_store")
            return self._view(p)
        laps, problems, ev_out, started, created, removed, checked, aborted = [], [], {}, False, False, False, None, None
        flapping = None
        down_rx = re.compile(r"%LINK-\d-(?:UPDOWN|CHANGED): Interface " + LATENCY_IF + r", changed state to (administratively down|down)")
        up_rx = re.compile(r"%LINK-\d-UPDOWN: Interface " + LATENCY_IF + r", changed state to up")
        proto_rx = re.compile(r"%LINEPROTO-\d-UPDOWN: Line protocol on Interface " + LATENCY_IF + r", changed state to (up|down)")
        sess = None
        try:
            existing = t.run(check_show(f"show running-config interface {LATENCY_IF}"))
            if re.search(r"^interface " + LATENCY_IF + r"\b", existing or "", re.M):
                raise PolicyError("exists", f"{LATENCY_IF} already exists on the switch; the test refuses to start and changed nothing.")
            self._lat_since = self.clock() - 5.0
            sess = t.shell_session()

            def run(cmd):
                if cmd not in __import__("policy").LATENCY_CLI_ALLOWED:
                    raise PolicyError("forbidden", "Command not in the fixed latency list.")
                r = sess.send(cmd)
                if re.search(r"^% ", r["text"], re.M):
                    raise DeviceError("cli_error", f"The switch refused '{cmd}': " + re.sub(r"\s+", " ", r["text"])[:160])
                return r

            def cpu():
                r = run("do show processes cpu | include CPU utilization")
                return self._lat_cpu(r["text"])
            run("configure terminal")
            c0 = cpu()
            if c0 is not None and c0 > self.LAT_CPU_MAX:
                raise PolicyError("cpu_high", f"Switch CPU is {c0}% before the test: not starting.")
            run(f"interface {LATENCY_IF}"); run("description catclaw-latency-test"); created = True
            p["state"] = "applied"
            self.sleep(self.LAT_START_WAIT_S)
            t_start = mono()
            started = True
            LISTEN_S = 6.0                       # a message may come well after the command (this switch announces a link change about 2 s later)
            stats_used = set()

            def assign():
                """Book every stored event on its own lap, strictly by interface, state and order (idempotent; called all the time)."""
                allev = sorted([e for e in self._lat_events(t_start) if e.get("source_feed") == "syslog"], key=lambda e: e["received_mono"])
                for kind, rx_for in (("_link", lambda lp: down_rx if lp["cmd"] == "shutdown" else up_rx),
                                     ("_proto", lambda lp: proto_down if lp["cmd"] == "shutdown" else proto_up)):
                    for i, lp in enumerate(laps):
                        if lp.get(kind) is not None:
                            continue
                        limit = laps[i + 2]["t0"] if i + 2 < len(laps) else float("inf")     # the next command of the SAME kind
                        for e in allev:
                            if (kind, id(e)) not in stats_used and lp["t0"] <= e["received_mono"] < limit and rx_for(lp).search(e["message"]):
                                stats_used.add((kind, id(e))); lp[kind] = e
                                break
            proto_down = re.compile(r"%LINEPROTO-\d-UPDOWN: Line protocol on Interface " + LATENCY_IF + r", changed state to down")
            proto_up = re.compile(r"%LINEPROTO-\d-UPDOWN: Line protocol on Interface " + LATENCY_IF + r", changed state to up")

            def unheard_old():
                now = mono()
                old = [lp for lp in laps if now - lp["t0"] > LISTEN_S]
                tail = 0
                for lp in reversed(old):
                    if lp.get("_link") is None:
                        tail += 1
                    else:
                        break
                return tail

            for i in range(self.LAT_REPEATS):
                for cmd in ("shutdown", "no shutdown"):
                    r = run(cmd)
                    laps.append({"n": len(laps) + 1, "cmd": cmd, "t0": r["t0"], "t1": r["t1"], "t1_ms": round((r["t1"] - r["t0"]) * 1000, 1), "_link": None, "_proto": None})
                    pause_end = r["t1"] + self.LAT_PAUSE_S + rnd.random() * self.LAT_JITTER_S
                    while mono() < pause_end:
                        assign()
                        self.sleep(0.01)         # the whole pause is spent listening: spacing stays 2 s plus the random part
                    assign()
                    if unheard_old() >= 3:
                        raise DeviceError("no_events", f"Three switchings in a row were not heard within {int(LISTEN_S)} s: stopping (is syslog reaching the Border?).")
                    if len(laps) % 6 == 0:
                        c = cpu()
                        laps[-1]["cpu_after"] = c
                        if c is not None and c > self.LAT_CPU_MAX:
                            raise PolicyError("cpu_high", f"Switch CPU reached {c}%: stopping and cleaning up.")
            drain_end = mono() + LISTEN_S                    # listen a last few seconds for the final switchings
            while mono() < drain_end and any(lp.get("_link") is None for lp in laps):
                assign(); self.sleep(0.02)
            assign()
            # fill the per-lap numbers from the booked events; late = heard after the NEXT command was sent (counted, never moved to another lap)
            for i, lap in enumerate(laps):
                e, pr = lap.get("_link"), lap.get("_proto")
                nxt = laps[i + 1]["t0"] if i + 1 < len(laps) else None
                if e is not None:
                    lap["heard_ms"] = round((e["received_mono"] - lap["t0"]) * 1000, 1)                      # t2 - t0
                    lap["stored_ms"] = round((e["stored_mono"] - lap["t0"]) * 1000, 1) if e.get("stored_mono") is not None else None   # t3 - t0
                    lap["heard_msg"] = re.search(r"%[A-Z]+-\d-[A-Z_]+", e["message"])[0]
                    lap["heard_after_prompt"] = e["received_mono"] > lap["t1"]
                    lap["device_time"] = e.get("device_time")
                    lap["late"] = bool(nxt is not None and e["received_mono"] > nxt)
                else:
                    lap["heard_ms"], lap["late"] = None, False
                lap["proto_ms"] = round((pr["received_mono"] - lap["t0"]) * 1000, 1) if pr is not None else None
            allev = [e for e in self._lat_events(t_start) if e.get("source_feed") == "syslog" and re.search(r"%LINK-", e["message"])]
            extra = [e for e in allev if ("_link", id(e)) not in stats_used]
            ev_out["extra_link_messages"] = [e["message"][:100] for e in extra][:10]
            ev_out["extra"] = len(extra)
            fl = [e for e in (self._lat_events(laps[0]["t0"]) if laps else []) if e.get("source_feed") == "monitor" and e.get("flapping")]
            flapping = ({"raised_ms_after_first_command": round((fl[0]["received_mono"] - laps[0]["t0"]) * 1000, 1), "message": fl[0]["message"][:160]}
                        if fl else None)
        except (PolicyError, DeviceError) as exc:
            aborted = (getattr(exc, "message", None) or str(exc))[:200]
        except Exception as exc:   # noqa: BLE001
            aborted = f"{type(exc).__name__}: {str(exc)[:160]}"
        finally:
            if sess is not None and created:
                try:
                    for cmd in ("exit", f"no interface {LATENCY_IF}", "end"):
                        sess.send(cmd)
                    removed = True
                except Exception:   # noqa: BLE001
                    removed = False
            if sess is not None:
                sess.close()
        try:
            if created or aborted:
                after = t.run(check_show(f"show running-config interface {LATENCY_IF}"))
                checked = not re.search(r"^interface " + LATENCY_IF + r"\b", after or "", re.M)
        except Exception:   # noqa: BLE001
            checked = None
        for l in laps:
            l.pop("_link", None); l.pop("_proto", None)
        heard = [l["heard_ms"] for l in laps if l.get("heard_ms") is not None]
        ev = self._latency_summary(laps, heard, flapping, aborted, removed, checked, started, ev_out.get("extra_link_messages"))
        p["evidence"] = ev
        p["state"] = "verified" if (started and not aborted and checked) else "failed"
        try:
            self._latency_save(pid, laps, ev)
        except OSError:
            pass
        self.audit.record("apply", "ok" if p["state"] == "verified" else "failed", actor=session["user"], approver=p["approver"], target=p["target"],
                          session=session["id"], proposal_id=pid, reason=aborted, laps=len(laps), heard=len(heard), removed=removed, checked=checked)
        return self._view(p)

    @staticmethod
    def _pct_up(vals, q):
        """Percentile, rounded UP to the next sample (never flattering): with n values P95 is the value at rank ceil(q*n)."""
        import math
        v = sorted(vals)
        return v[min(len(v) - 1, max(0, math.ceil(q * len(v)) - 1))] if v else None

    def _latency_summary(self, laps, heard, flapping, aborted, removed, checked, started, ev_extra=None):
        import statistics
        n = len(laps)
        late = [l["n"] for l in laps if l.get("late")]
        missing = [l["n"] for l in laps if l.get("heard_ms") is None]
        before_prompt = [l["n"] for l in laps if l.get("heard_ms") is not None and not l.get("heard_after_prompt")]
        stats = None
        if heard:
            stats = {"count": len(heard), "median_ms": round(statistics.median(heard), 1), "p95_ms": round(math_ceil1(self._pct_up(heard, .95)), 1),
                     "p99_ms": round(math_ceil1(self._pct_up(heard, .99)), 1), "max_ms": round(max(heard), 1), "min_ms": round(min(heard), 1)}
        cmd_ms = [l["t1_ms"] for l in laps]
        if not started:
            summary = "The test did not start" + (f": {aborted}" if aborted else ".")
        else:
            lead = ""
            if aborted:
                lead = (("The test stopped itself safely" if (removed and checked) else "The test stopped early and the clean-up needs a look") + f": {aborted} ")
            body = f"{len(heard)} of {n} switchings heard. "
            if stats:
                body += f"Middle: {stats['median_ms']} ms. Nineteen out of twenty: {stats['p95_ms']} ms. Slowest: {stats['max_ms']} ms. "
            summary = lead + body + "From sending the command to hearing about it, on CatClaw's own clock."
            if cmd_ms:
                summary += f" Command to prompt back: middle {round(statistics.median(cmd_ms), 1)} ms, slowest {round(max(cmd_ms), 1)} ms."
        notes = []
        if aborted:
            notes.append(f"Stopped early: {aborted}")
        if ev_extra:
            notes.append(f"Double or unexpected link messages: {len(ev_extra)} ({'; '.join(ev_extra[:3])}).")
        notes.append(f"Missing: {len(missing)}" + (f" (laps {missing[:20]})" if missing else "") + f". Late (heard after the next command was sent): {len(late)}"
                     + (f" (laps {late[:20]})" if late else "") + ". Heard before the prompt came back: " + str(len(before_prompt)) + ".")
        detail = [f"laps: {n}; heard {len(heard)}; with n={len(heard)} the 99th percentile is practically the slowest value."]
        if stats:
            detail.append(f"heard (command sent to LINK message stored), ms: median {stats['median_ms']}, P95 {stats['p95_ms']}, P99 {stats['p99_ms']}, max {stats['max_ms']}, min {stats['min_ms']}")
        if cmd_ms:
            detail.append(f"command sent to prompt back (t1), ms: median {round(statistics.median(cmd_ms), 1)}, max {round(max(cmd_ms), 1)}")
        detail.append("t1 (prompt back) and t2 (message heard) can come in either order; both are listed per lap.")
        detail.append("t4 (first read confirming the new state) was left out: it would need another connection and was not measured.")
        if flapping:
            detail.append(f"flapping alert raised {flapping['raised_ms_after_first_command']} ms after the first command: {flapping['message']}")
        else:
            detail.append("no flapping alert was seen")
        for l in laps:
            detail.append(f"#{l['n']:>2} {l['cmd']:<11} prompt {l['t1_ms']:>7} ms  heard {l.get('heard_ms')} ms  stored {l.get('stored_ms')} ms  "
                          f"line-protocol {l.get('proto_ms')} ms  {l.get('heard_msg', '-')}" + ("  LATE" if l.get("late") else "")
                          + ("  before-prompt" if l.get("heard_ms") is not None and not l.get("heard_after_prompt") else ""))
        removal = ("Loopback210 is removed, checked." if (removed and checked) else
                   "Loopback210 was NOT confirmed removed: check the switch." if started or aborted else "Nothing was created.")
        return {"summary": summary, "note": " ".join(notes), "cleanup": removal, "capture_point_gone": checked if checked is not None else None,
                "file_gone": removed, "decoded_by_switch": "\n".join(detail), "fold_title": "All switchings, one line each", "stats": stats, "flapping": flapping, "laps_count": n,
                "heard_count": len(heard), "missing": missing, "late": late, "extra_messages": ev_extra}

    def _latency_save(self, pid, laps, ev):
        d = self.dir.parent / "latency"
        d.mkdir(parents=True, exist_ok=True)
        f = d / f"latency-{pid}.json"
        fd = os.open(f, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w") as fh:
            json.dump({"id": pid, "saved_at": self.clock(), "clock": "Border monotonic seconds; *_ms are relative to each command's own t0", "laps": laps,
                       "summary": {k: ev.get(k) for k in ("summary", "note", "cleanup", "stats", "flapping")}}, fh)
        ev["raw_file"] = str(f)

    def apply_background(self, pid, session):
        """For a long change (the latency test, about 4 minutes): validate now, run in a worker thread, return at once. The page polls the change state
        instead of waiting for one HTTP answer that a browser or proxy could cut off (Chrome gives up on a silent request at about 300 s)."""
        p = self._get(pid)
        require_write(session["role"], self.mode, self.cr_hook)
        if p["state"] != "approved":
            raise PolicyError("not_approved", "The change must be approved first.")
        p["_bg"] = True

        def work():
            try:
                self.apply(pid, session)
            except Exception as exc:   # noqa: BLE001  report it on the change, never lose it in a thread
                p["state"] = "failed"
                p["evidence"] = {"summary": "The change could not run: " + (getattr(exc, "message", None) or f"{type(exc).__name__}")[:200],
                                 "note": "", "cleanup": "Check the switch."}
            finally:
                p.pop("_bg", None)
        threading.Thread(target=work, daemon=True, name=f"apply-{pid}").start()
        return self._view(p)

    def tdr_status(self, pid):
        p = self._get(pid)
        if p.get("kind") != "tdr":
            raise PolicyError("not_tdr", "That proposal is not a TDR test.")
        ev = p.get("evidence") or {}
        return {"id": pid, "state": p["state"], "interface": p["tdr"]["interface"], "flags": p["tdr"]["flags"],
                "warning": self.TDR_WARNING, "result": ev.get("result"), "warnings": ev.get("warnings"), "reason": ev.get("reason")}

    def _apply_tdr(self, t, p, session):
        import diag
        pid, info = p["id"], p["tdr"]
        check_tdr_cli(p["cli"])                      # only the two exact cable-diagnostics lines for this one port
        iface = info["interface"]
        test, show = p["cli"]
        warnings, result, raw = [], None, ""
        try:
            sw = diag.clean(t.run(check_show(f"show interfaces {iface} switchport")))
            if re.search(r"Operational Mode:\s*trunk", sw, re.I):
                warnings.append("The port is an operational trunk: the link drop will interrupt everything carried on it.")
            if "uplink_module" in info["flags"]:
                warnings.append("The port is in the uplink module.")
            t.run(test)
            p["state"] = "applied"
            self.sleep(self.TDR_WAIT_S)
            for n in range(self.TDR_POLLS + 1):
                raw = diag.clean(t.run(show), cap=1500)
                result = diag.parse_tdr(raw)
                if not (result and result["state"] == "in_progress") or n == self.TDR_POLLS:
                    break
                self.sleep(self.TDR_POLL_S)
            p["evidence"] = {"interface": iface, "result": result, "raw": raw if result is None else None, "warnings": warnings,
                             "note": "TDR does not change configuration; there is nothing to roll back."}
            p["state"] = "verified"
            self._tdr_store(iface, {"at": self.clock(), "id": pid, "result": result, "warnings": warnings})
            self.audit.record("apply", "ok", actor=session["user"], approver=p["approver"], target=p["target"], session=session["id"],
                              proposal_id=pid, verdict=(result or {}).get("verdict"), state_seen=(result or {}).get("state"))
        except Exception as exc:   # noqa: BLE001  the test changes no configuration: report the failure, nothing to undo
            p["state"], p["evidence"] = "failed", {"reason": (getattr(exc, "message", None) or type(exc).__name__)[:200], "warnings": warnings}
            self.audit.record("apply", "failed", actor=session["user"], approver=p["approver"], target=p["target"], session=session["id"],
                              proposal_id=pid, reason=p["evidence"]["reason"])
        return self._view(p)

    def approve(self, pid, session, elevated=False):
        p = self._get(pid)
        require_write(session["role"], self.mode, self.cr_hook)
        if p["state"] != "proposed":
            raise PolicyError("bad_state", f"Proposal is {p['state']}.")
        if p["protected"] and not elevated:
            self.audit.record("approve", "refused", actor=session["user"], target=p["target"], session=session["id"],
                              proposal_id=pid, reason="protected_needs_elevated")
            raise PolicyError("elevated_required", "This change touches a protected setting and needs elevated approval.")
        p["state"], p["approver"] = "approved", session["user"]
        self.audit.record("approve", "ok", actor=p["operator"], approver=session["user"], target=p["target"],
                          session=session["id"], proposal_id=pid, elevated=elevated)
        return self._view(p)

    # -- apply ------------------------------------------------------------
    def apply(self, pid, session):
        p = self._get(pid)
        require_write(session["role"], self.mode, self.cr_hook)
        if p["state"] != "approved":
            raise PolicyError("not_approved", "The change must be approved first.")
        if not self._mutex.acquire(blocking=False):
            raise PolicyError("busy", "Another change is in flight; retry shortly.")
        t = self.tf()
        locked = False
        try:
            self._cr_gate(p, session)
            if self.state_check:
                problem = self.state_check(t)
                if problem:
                    self.audit.record("apply", "refused", actor=session["user"], approver=p["approver"], target=p["target"],
                                      session=session["id"], proposal_id=pid, reason=problem)
                    raise PolicyError("unexpected_state", problem)
            if p.get("kind") == "capture":
                return self._apply_capture(t, p, session)    # not a configuration change: no lock/snapshot, own cleanup
            if p.get("kind") == "tdr":
                return self._apply_tdr(t, p, session)        # cable test: no lock/snapshot, nothing to roll back
            if p.get("kind") == "latency":
                return self._apply_latency(t, p, session)    # one empty test loopback, removed again: no snapshot, never writes startup-config
            use_cli = None
            if p["netconf"]:        # only a NETCONF change needs the candidate-datastore lock; a CLI change works on switches without it
                try:
                    t.lock(); locked = True
                except DeviceError as exc:
                    if exc.code == "candidate_unavailable" and p.get("cli_alt"):
                        use_cli = list(p["cli_alt"])      # approved alternative, built on the server and covered by the approval hash
                        p["method"] = "cli"
                        self.audit.record("apply", "fallback_cli", actor=session["user"], target=p["target"], session=session["id"],
                                          proposal_id=pid, reason="no candidate datastore; applying the approved CLI alternative",
                                          cli=use_cli)
                    else:
                        raise
            if use_cli is not None:
                pre = self._cli_precheck(t, p)
                if pre:
                    p["state"] = "failed"
                    p["reason"], p["switch_changed"] = pre, False
                    self.audit.record("apply", "failed", actor=session["user"], target=p["target"], session=session["id"],
                                      proposal_id=pid, reason="precondition", detail=pre, switch_changed=False)
                    return self._view(p)
            p["state"] = "locked"
            snap = f"{self.snapshot_dir}netclaw-edge-{pid}.cfg"
            t.snapshot(snap); p["snapshot"] = snap; p["state"] = "snapshotted"
            self.audit.record("snapshot", "ok", actor=session["user"], target=snap, session=session["id"], proposal_id=pid)
            before = self.evidence("before", p) if self.evidence else None
            via_netconf = bool(p["netconf"]) and use_cli is None
            if via_netconf:
                t.edit_candidate(p["netconf"]); t.commit_confirmed(CONFIRM_TIMEOUT_S)
            else:
                out = t.apply_cli(use_cli if use_cli is not None else p["cli"])
                bad = cli_change.cli_failed(out)
                p["state"] = "applied"
                if bad:                       # the switch refused a line: that is a failure, never "applied"
                    self._rollback(t, p, session, False, f"the switch refused the CLI change: {bad}")
                    return self._view(p)
            p["state"] = "applied"
            ok, why = self._verify(t, p, before)
            if ok:
                if via_netconf:
                    t.confirm()
                p["state"] = "verified"
                p["applied_at"] = self.clock()
                self.audit.record("apply", "ok", actor=session["user"], approver=p["approver"], target=p["target"],
                                  session=session["id"], proposal_id=pid, evidence=p["evidence"])
            else:
                self._rollback(t, p, session, via_netconf, why)
            return self._view(p)
        except DeviceError as exc:
            # Management loss or device failure after we started: an unconfirmed commit reverts itself; also restore.
            if p["state"] in ("applied", "snapshotted", "locked"):
                self._safe_restore(p, session, str(exc))
            else:
                p["state"] = "failed"
                p["reason"], p["switch_changed"] = str(exc)[:300], False     # stopped before the switch was touched
                self.audit.record("apply", "failed", actor=session["user"], target=p["target"], session=session["id"],
                                  proposal_id=pid, reason=exc.code, detail=str(exc)[:300], switch_changed=False)
            raise
        finally:
            if locked:
                try:
                    t.unlock()
                except Exception:
                    pass
            self._mutex.release()

    def _cr_gate(self, p, session):
        """FR-026: in production, the CR system must approve this exact change hash right now. Fails closed."""
        if self.mode != "production":
            return
        try:
            h = change_hash(p)
            if h != p.get("change_hash"):
                raise PolicyError("cr_mismatch", "The change was altered after it was proposed; refusing to apply.")
            check = getattr(self.cr_hook, "check", None)
            if check is None:
                raise PolicyError("cr_unconfigured", "No change-request hook is configured; refusing to apply.")
            res = check(p, session, h)
        except PolicyError as exc:
            self.audit.record("apply", "refused", actor=session["user"], approver=p["approver"], target=p["target"],
                              session=session["id"], proposal_id=p["id"], reason=exc.code, change_hash_prefix=p["change_hash"][:24])
            raise
        p["cr"] = res
        self.audit.record("cr.approved", "ok", actor=session["user"], approver=p["approver"], target=p["target"],
                          session=session["id"], proposal_id=p["id"], **res)

    def _verify(self, t, p, before):
        try:
            if self.verifier:
                ok, ev = self.verifier(t, p, before)
                p["evidence"] = ev
                return ok, None if ok else "verifier rejected the result"
            cfg = t.run("show running-config")
            miss = [x for x in p["expect_present"] if x not in cfg]
            extra = [x for x in p["expect_absent"] if x in cfg]
            p["evidence"] = {"missing": miss, "unexpected": extra}
            return (not miss and not extra), (None if not (miss or extra) else "expected state not reached")
        except DeviceError as exc:
            return False, f"lost the device during verification ({exc.code})"

    def _rollback(self, t, p, session, via_netconf, why):
        try:
            if via_netconf:
                t.cancel_commit()
            elif p.get("method") == "cli" and p.get("alt_name") and self._targeted_undo(t, p):
                pass                              # undid exactly this change and confirmed it; the whole-config restore is the last resort
            else:
                t.restore(p["snapshot"])
            p["state"] = "rolled_back"
            p["reason"], p["switch_changed"] = str(why)[:300], False
        except Exception:
            self._safe_restore(p, session, why)
            return
        self.audit.record("rollback", "rolled_back", actor=session["user"], target=p["target"],
                          session=session["id"], proposal_id=p["id"], reason=why)

    def _cli_precheck(self, t, p):
        """-> a reason when the CLI alternative must not run (nothing is changed), else None. Also remembers what to undo."""
        name = p["alt_name"]
        try:
            ifs = t.run("show running-config | include ^interface Loopback")
        except Exception as exc:
            return f"could not read the switch before changing it ({type(exc).__name__})"
        exists = re.search(rf"^interface {re.escape(name)}\s*$", ifs or "", re.M) is not None
        p["pre_existed"], p["pre_desc"] = exists, None
        if p["operation"] == "create" and exists:
            return f"{name} already exists on the switch, so nothing was created"
        if p["operation"] in ("update", "delete") and not exists:
            return f"{name} does not exist on the switch, so there is nothing to {p['operation']}"
        if exists:
            cfg = t.run(f"show running-config interface {name}") or ""
            m = re.search(r"^\s*description (.+)$", cfg, re.M)
            p["pre_desc"] = m.group(1).strip() if m else None
        return None

    def _targeted_undo(self, t, p):
        """Undo only this one Loopback change and confirm the switch is back to what it was. False -> caller restores the snapshot."""
        name = p["alt_name"]
        try:
            if p["operation"] == "create" and not p.get("pre_existed"):
                undo = [f"no interface {name}"]
            elif p["operation"] == "update" and p.get("pre_existed"):
                undo = [f"interface {name}", f"description {p['pre_desc']}" if p.get("pre_desc") else "no description"]
            else:
                return False                      # delete: only the snapshot can bring the interface back
            if cli_change.cli_failed(t.apply_cli(undo)):
                return False
            ifs = t.run("show running-config | include ^interface Loopback") or ""
            gone = re.search(rf"^interface {re.escape(name)}\s*$", ifs, re.M) is None
            if p["operation"] == "create":
                return gone
            cfg = t.run(f"show running-config interface {name}") or ""
            m = re.search(r"^\s*description (.+)$", cfg, re.M)
            return (m.group(1).strip() if m else None) == p.get("pre_desc")
        except Exception:
            return False

    def _safe_restore(self, p, session, why):
        try:
            self.tf().restore(p["snapshot"])
            p["state"] = "rolled_back"
            outcome = "rolled_back"
        except Exception:
            p["state"] = "failed"
            outcome = "failed"
            p["switch_changed"] = None          # unknown: the restore failed, so the switch may hold the change
        if p["state"] == "rolled_back":
            p["switch_changed"] = False
        p["reason"] = str(why)[:300]
        self.audit.record("rollback", outcome, actor=session["user"], target=p["target"], session=session["id"],
                          proposal_id=p["id"], reason=why)

    def rollback(self, pid, session, acknowledge=False):
        p = self._get(pid)
        require_write(session["role"], self.mode, self.cr_hook)
        if p.get("kind") == "capture":
            self._rollback_capture(p, session, "operator requested")
            return self._view(p)
        if p.get("kind") == "latency":  # the test removes its own interface before it finishes: nothing to restore. Cancel it if it has not run.
            if p["state"] in ("proposed", "approved"):
                p["state"] = "rolled_back"
            p["evidence"] = {**(p.get("evidence") or {}), "rollback_note": "The latency test removes its own interface; nothing to roll back."}
            self.audit.record("rollback", "ok", actor=session["user"], target=p["target"], session=session["id"],
                              proposal_id=p["id"], reason="latency: nothing to roll back")
            return self._view(p)
        if p.get("kind") == "tdr":      # a cable test changes no configuration: nothing to restore. Cancel it if it has not run.
            if p["state"] in ("proposed", "approved"):
                p["state"] = "rolled_back"
            p["evidence"] = {**(p.get("evidence") or {}), "rollback_note": "TDR does not change configuration; nothing to roll back."}
            self.audit.record("rollback", "ok", actor=session["user"], target=p["target"], session=session["id"],
                              proposal_id=p["id"], reason="tdr: nothing to roll back")
            return self._view(p)
        if p.get("restored"):
            raise PolicyError("restored_read_only", "This change was restored from the audit log after a restart; its plan and snapshot name were not kept, so it cannot be rolled back from here.")
        if not p.get("snapshot"):
            raise PolicyError("no_snapshot", "This proposal has no snapshot to restore.")
        if p.get("state") != "verified":
            raise PolicyError("not_applied", f"This change is {p.get('state')}, so there is nothing applied to roll back.")
        self._operator_rollback(p, session, acknowledge)
        return self._view(p)

    def _later(self, p):
        """Changes applied AFTER this one that are still in force: a whole-snapshot restore would undo them too."""
        t0 = p.get("applied_at") or 0
        return [q for q in self._p.values() if q["id"] != p["id"] and q.get("state") == "verified" and not q.get("restored")
                and (q.get("applied_at") or 0) > t0]

    def _operator_rollback(self, p, session, acknowledge):
        t = self.tf()
        by = session["user"]
        later = []
        if p.get("method") == "cli" and p.get("alt_name") and p["operation"] in ("create", "update") and self._targeted_undo(t, p):
            # undid exactly this one interface change and re-read the switch: later changes are untouched
            p["state"], p["switch_changed"] = "rolled_back", True
            p["rollback_check"] = {"ok": True, "text": f"Checked: {p['alt_name']} is " + ("absent from" if p["operation"] == "create" else "back to its old description in") + " the running configuration. Other changes were not touched."}
        else:
            later = self._later(p)
            if later and not acknowledge:
                names = ", ".join(f"{q['id']} ({q['operation']} {q['target']})" for q in later)
                raise PolicyError("later_changes", "Rolling this back restores the whole configuration snapshot taken before it, which would ALSO undo "
                                  f"{len(later)} later change(s): {names}. Confirm to roll back all of them.")
            try:
                t.restore(p["snapshot"])
            except Exception as exc:
                p["state"], p["switch_changed"] = "failed", None
                p["reason"] = f"rollback failed ({type(exc).__name__}); the switch may still hold the change: check it"
                self.audit.record("rollback", "failed", actor=by, target=p["target"], session=session["id"], proposal_id=p["id"], reason="operator requested")
                return
            p["state"], p["switch_changed"] = "rolled_back", True
            p["rollback_check"] = self._check_after_restore(t, p, later)
            if later:
                for q in later:
                    q["state"] = "rolled_back"
                    q["rollback_note"] = f"undone together with {p['id']} (whole-snapshot restore)"
        p["reason"] = "operator requested"
        p["rolled_back_by"], p["rolled_back_at"] = by, self.clock()
        if p["rollback_check"].get("ok") is False:
            p["switch_changed"] = None
        self.audit.record("rollback", "rolled_back", actor=by, target=p["target"], session=session["id"], proposal_id=p["id"],
                          reason="operator requested", check=p["rollback_check"], also_undone=[q["id"] for q in later])

    def _check_after_restore(self, t, p, later):
        """Re-read the switch after the snapshot restore. For a create, what it made must be gone; for anything else say plainly that it was not re-read."""
        try:
            cfg = t.run("show running-config")
        except Exception:
            return {"ok": None, "text": "The snapshot was restored, but the switch could not be re-read to confirm it."}
        if p["operation"] == "create" and p.get("expect_present"):
            left = [x for x in p["expect_present"] if x in cfg]
            if left:
                return {"ok": False, "text": "CHECK FAILED: still in the running configuration after the restore: " + ", ".join(left[:4])}
            return {"ok": True, "text": "Checked: what this change created is no longer in the running configuration."}
        return {"ok": None, "text": "The snapshot was restored (the switch accepted it). Not re-read line by line for this kind of change."}

    # -- helpers ----------------------------------------------------------
    # -- persistence: a restart must not make the change history vanish ---------------------------------------------------------
    def _save(self):
        """Keep every configuration change (not capture/TDR runs, which have their own stores) in <store>/changes.json, 0600, atomically."""
        try:
            keep = [p for p in self._p.values() if p.get("kind") not in ("capture", "tdr", "latency")]
            tmp = self._file.with_suffix(".tmp")
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as f:
                json.dump(keep[-200:], f, default=str)
            os.replace(tmp, self._file)
        except Exception:
            pass                                   # never let bookkeeping break a change

    def _load(self):
        try:
            rows = json.loads(self._file.read_text())
        except (OSError, ValueError):
            rows = []
        for p in rows if isinstance(rows, list) else []:
            if not isinstance(p, dict) or not p.get("id"):
                continue
            if p.get("state") in ("applied", "snapshotted", "locked"):
                # the app stopped while the switch was being changed: say so, never guess that it worked
                p["state"], p["reason"], p["switch_changed"] = "failed", "the app restarted while this change was being applied; check the switch", None
            self._p[p["id"]] = p
        self._restore_from_audit()

    def _restore_from_audit(self):
        """Changes made before persistence existed: bring back what the audit log truthfully records (id, operation, target, who, outcome).
        Their plan text was not kept, so they are shown read-only and cannot be rolled back from here."""
        lines = []
        try:
            for l in open(self.audit.path):
                try:
                    lines.append(json.loads(l))
                except ValueError:
                    continue            # one torn or damaged line must not hide the whole history
        except OSError:
            return
        by: dict = {}
        for e in lines:
            pid = e.get("proposal_id")
            if pid and str(pid).startswith("chg-") and pid not in self._p:
                by.setdefault(pid, []).append(e)
        for pid, es in by.items():
            first = next((e for e in es if e.get("action") == "propose" and e.get("outcome") == "ok"), None)
            if first is None:
                continue
            state, approver, reason = "proposed", None, None
            for e in es:
                a, o = e.get("action"), e.get("outcome")
                if a == "approve" and o == "ok":
                    state, approver = "approved", e.get("approver")
                elif a == "apply" and o == "ok":
                    state = "verified"
                elif a == "apply" and o == "failed":
                    state, reason = "failed", (e.get("extra") or {}).get("detail") or (e.get("extra") or {}).get("reason")
                elif a == "rollback" and o in ("rolled_back", "ok"):
                    state = "rolled_back"
                elif a == "rollback" and o == "failed":
                    state = "failed"
            self._p[pid] = {"id": pid, "operator": first.get("actor"), "operation": (first.get("extra") or {}).get("operation") or "update",
                            "target": first.get("target"), "diff": f"{(first.get('extra') or {}).get('operation', 'change')} {first.get('target')}",
                            "netconf": None, "cli": [], "expect_present": [], "expect_absent": [], "protected": bool((first.get("extra") or {}).get("protected")),
                            "state": state, "approver": approver, "snapshot": None, "evidence": None, "created": first.get("ts"),
                            "change_hash": "", "restored": "restored from the audit log after a restart: the plan text was not kept, so it is read-only",
                            **({"reason": str(reason)[:300], "switch_changed": None} if reason else {})}

    def _get(self, pid):
        if pid not in self._p:
            raise PolicyError("unknown_proposal", "No such proposal.")
        return self._p[pid]

    @staticmethod
    def _view(p):
        v = {k: p[k] for k in ("id", "operation", "target", "diff", "protected", "state", "approver", "snapshot", "evidence", "change_hash")}
        if p.get("_bg") and p["state"] == "approved":
            v["state"] = "applying"          # a long change started in the background has not reached its first step yet
        if p.get("restored"):
            v["restored"] = p["restored"]
        if p.get("kind") in ("capture", "tdr", "latency"):
            v["kind"] = p["kind"]            # nothing to undo once these finish: the page offers no Roll back
        for k in ("rollback_check", "rolled_back_by", "rolled_back_at", "rollback_note", "applied_at"):
            if p.get(k):
                v[k] = p[k]
        if p.get("method") == "cli":
            v["method"] = "applied by CLI with a snapshot; undone by CatClaw if the check fails (no confirmed-commit timer on this path)"
        if p.get("reason"):
            v["reason"] = p["reason"]
            v["switch_changed"] = p.get("switch_changed")      # False = nothing changed; None = unknown, check the switch
        return v


def _persisting(fn):
    @functools.wraps(fn)
    def wrapper(self, *a, **k):
        try:
            return fn(self, *a, **k)
        finally:
            self._save()
    return wrapper


for _name in ("propose", "approve", "apply", "rollback"):
    setattr(ChangeEngine, _name, _persisting(getattr(ChangeEngine, _name)))
