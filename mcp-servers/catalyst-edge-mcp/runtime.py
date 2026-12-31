"""Wires the pieces together from the environment; one instance per process (shared by MCP, gateway and listeners)."""
from __future__ import annotations
import os, time
from pathlib import Path
from audit import Audit
from auth import DeviceAuthenticator, ParamikoChecker, RateLimiter, SessionStore
from change_engine import ChangeEngine
from device import Device, SshNetconfTransport
from events import EventStore, FeedRegistry, normalize_syslog
from listeners import RestconfPoller, parse_trap, trap_event, start_udp, TelemetryFeed
from auth_backends import make_checker
from cr_hook import CrHook
from subscriptions import gnmi_specs as subscriptions_specs

VERSION = "0.1.0"
# IOS XE needs the rfc7951 origin for native (Cisco-IOS-XE-*) YANG paths; a bare module prefix is rejected as an unknown origin
# Native IOS XE models (OpenConfig is not served on this image).  The list-wide ".../interface/statistics" path is accepted
# but its stream is closed by the switch (gnmib, 26.02.01); the wildcard-keyed form streams one update per interface.
from subscriptions import default_gnmi_paths   # the path list now lives in the subscription catalog (subscriptions.py)
DEFAULT_PATHS = default_gnmi_paths()


class Runtime:
    def __init__(self, env=None):
        e = env if env is not None else os.environ
        self.env = e
        self.started = time.time()
        self.mode = e.get("NETCLAW_EDGE_MODE", "lab")
        platform = e.get("NETCLAW_EDGE_PLATFORM", "iosxe")
        if platform not in ("iosxe", "nxos", "eos"):
            raise ValueError("Unsupported Edge platform")
        self.nexus = None
        if platform == "eos":
            from eos import environment
            self.env = e = environment(e)
        if platform in ("nxos", "eos"):
            from nxos.fabric import Fabric
            if platform == "eos":
                from eos.device import checker as nx_checker
            else:
                from nxos.access import checker as nx_checker
            self.nexus = Fabric(e)
            self.nexus_chat = e.get("NETCLAW_NXOS_CHAT", "local")
            if self.nexus_chat not in ("local", "gateway") or e.get("NETCLAW_EDGE_HUD", "0") != "0":
                raise ValueError("Use local or gateway chat and the built-in Nexus dashboard")
        self.host = e.get("C9K_HOST", "") if self.nexus is None else ""
        data = Path(e.get("NETCLAW_EDGE_DATA", "/var/lib/netclaw"))
        self.audit = Audit(data / "audit", border_id=e.get("NETCLAW_EDGE_ID", "edge"))
        self.events = EventStore(retention_s=int(e.get("SYSLOG_RETENTION_HOURS", "24")) * 3600,
                                 rate_limit=int(e.get("SYSLOG_RATE_LIMIT", "500")),
                                 persist_path=(data / "events" / "events.jsonl") if e.get("NETCLAW_EDGE_EVENTS_PERSIST", "1") != "0" else None)
        self.feeds = FeedRegistry()
        self.feeds.register("syslog", "syslog", 600)
        self.feeds.register("snmp-trap", "snmp-trap", 3600)
        self.sessions = SessionStore(idle_s=int(e.get("NETCLAW_EDGE_SESSION_IDLE_MIN", "15")) * 60)
        # NETCLAW_EDGE_AUTH = local (default: the switch's own AAA over SSH) | tacacs | radius; a bad value stops startup (never weaker auth)
        check = nx_checker(e) if self.nexus else make_checker(e, self.host, lambda: ParamikoChecker(self.host))
        self.auth = DeviceAuthenticator(check, self.sessions, RateLimiter(), self.audit)
        self.transport_factory = lambda: SshNetconfTransport(self.host, e.get("C9K_USERNAME", ""), e.get("C9K_PASSWORD", ""))
        # production: every apply needs the external change-request system's approval of that exact change hash
        self.cr_hook = CrHook.from_env(e, audit_id=e.get("NETCLAW_EDGE_ID", "edge")) if self.mode == "production" else None
        self.engine = ChangeEngine(self.transport_factory, self.audit, data / "changes", mode=self.mode, cr_hook=self.cr_hook,
                                   state_check=self._state_problem)
        self.engine.events = self.events        # the latency test listens to the event store
        self.telemetry = None
        self.netconf = None
        from monitors import MonitorEngine
        import subscriptions
        self.monitors = MonitorEngine.from_env(self.events, e)
        self.sub_catalog = subscriptions.catalog(e)
        self._udp = []
        # NetFlow v5/v9/IPFIX collector (T107): UDP NETCLAW_EDGE_FLOW_PORT (default 2055, 0 disables); bounded store, see flowstore.py
        self.flow_port = int(e.get("NETCLAW_EDGE_FLOW_PORT", "0" if self.nexus else "2055") or 0)
        self.flows = None
        if self.flow_port:
            from flowstore import FlowStore
            self.flows = FlowStore()
            self.feeds.register("netflow", "netflow", 600)

    def start_risk(self):
        """Start the on-box RISK (Border daemon, Border agent, real HUD, members) once its runtimes are installed.

        They are separate processes under a small restart loop, not threads of this app. Off until the bootstrap has
        run (the marker file is written by it), so a fresh image still comes up with just the Edge app."""
        import subprocess
        data = Path(self.env.get("NETCLAW_EDGE_DATA", "/var/lib/netclaw"))
        py, init = data / "venvs/n2n/bin/python", data / "src/deploy/catalyst-edge/risk_init.py"
        if not (py.is_file() and init.is_file() and (data / "risk-enabled").is_file()):
            return None
        env = {k: v for k, v in self.env.items()}
        env.update(NETCLAW_DATA=str(data), PATH="/usr/local/bin:/usr/bin:/bin")
        log = open(data / "risk.log", "ab")   # the RISK's own log (the app's stdout is not readable on the box)
        self._risk = subprocess.Popen([str(py), str(init), "run"], env=env, cwd=str(data / "src"), stdout=log, stderr=subprocess.STDOUT)
        return self._risk

    def device(self):
        return Device(self.transport_factory())

    def _state_problem(self, transport):
        st = Device(transport).state()
        return None if st["iox_running"] else "IOx is not running on the switch; refusing to act."

    def on_syslog(self, data, addr):
        ev = normalize_syslog(data, "syslog")
        self.events.add(ev)
        ev["stored_mono"] = time.monotonic()      # t3 for the latency test: when the event was stored (Border monotonic clock)
        self.monitors.process(ev)
        self.feeds.seen("syslog")

    def on_flow(self, data, addr):
        if self.flows is not None and self.flows.ingest(data, addr[0]):
            self.feeds.seen("netflow")

    def on_trap(self, data, addr):
        parsed = parse_trap(data)
        if parsed:
            self.events.add(trap_event(parsed, addr[0]))
            self.feeds.seen("snmp-trap")

    def on_trap_v3(self, parsed, addr):
        from snmpv3 import trap_to_event
        self.events.add(trap_to_event(parsed, addr[0]))
        self.feeds.seen("snmp-trap")

    async def _start_snmp(self, bind):
        """SNMPv3 authPriv traps/informs from the private users file; SNMPv2c only if NETCLAW_EDGE_SNMP_V2C=1 (off by default)."""
        e = self.env
        port = int(e.get("SNMPTRAP_PORT", "162"))
        data = Path(e.get("NETCLAW_EDGE_DATA", "/var/lib/netclaw"))
        self.snmpv3 = None
        try:
            from snmpv3 import V3Receiver, load_users, boots_counter, make_engine_id, start_v3
            users = load_users(data / "snmpv3-users.json")
            self.snmpv3 = V3Receiver(users, make_engine_id(e.get("NETCLAW_EDGE_ID", "edge")), boots=boots_counter(data / "snmpv3-engine.json"))
            self._udp.append(await start_v3(self.snmpv3, self.on_trap_v3, bind, port))
            self.snmp_note = "snmpv3"
        except Exception as exc:      # no users / bad file: no v3 listener (and nothing weaker unless explicitly asked)
            self.snmp_note = f"snmpv3 off: {type(exc).__name__}"
        if not getattr(self, "nexus", None) and e.get("NETCLAW_EDGE_SNMP_V2C") == "1" and self.snmpv3 is None:
            self._udp.append(await start_udp(self.on_trap, bind, port))
            self.snmp_note = "snmpv2c (explicitly enabled)"

    async def start_listeners(self):
        e = self.env
        if self.nexus:
            # No IOS XE automation, participants, IOx probes or change handlers.
            bind = e.get("NETCLAW_EDGE_BIND", "127.0.0.1")
            self._udp.append(await start_udp(self.on_syslog, bind, int(e.get("SYSLOG_PORT", "5514"))))
            await self._start_snmp(bind)
            return
        self.start_risk()
        if e.get("NETCLAW_EDGE_TUNNEL_SECRET"):
            from tunnel import TunnelHub, DEFAULT_ALLOW
            allow = [h for h in e.get("NETCLAW_EDGE_EGRESS_ALLOW", "").replace(",", " ").split()] or list(DEFAULT_ALLOW)
            self.tunnel = TunnelHub(e["NETCLAW_EDGE_TUNNEL_SECRET"], allow, log=lambda m: print(m, flush=True))
            self._forwards = []
            for item in e.get("NETCLAW_EDGE_FORWARDS", "").replace(",", " ").split():   # "3000=hud.local:80"
                lp, _, tgt = item.partition("=")
                if lp.isdigit() and tgt:
                    self._forwards.append(await self.tunnel.start_forward(int(lp), tgt))
            self._proxy = await self.tunnel.start_proxy("127.0.0.1", int(e.get("NETCLAW_EDGE_PROXY_PORT", "3128")))
        bind = e.get("NETCLAW_EDGE_BIND", "0.0.0.0")
        self._udp.append(await start_udp(self.on_syslog, bind, int(e.get("SYSLOG_PORT", "514"))))
        await self._start_snmp(bind)
        if self.flows is not None:
            try:
                self._udp.append(await start_udp(self.on_flow, e.get("NETCLAW_EDGE_FLOW_BIND", bind), self.flow_port))
            except OSError as exc:      # port taken: the feed shows stalled and the card says why; never stop the app
                self.flows.disabled = f"bind failed: {exc.strerror or exc}"
        if self.host and e.get("C9K_USERNAME"):
            self.telemetry = TelemetryFeed(self.host, e["C9K_USERNAME"], e.get("C9K_PASSWORD", ""), DEFAULT_PATHS, self.feeds)
            self.telemetry.paths = subscriptions_specs(self.sub_catalog)
            self.telemetry.start()
            self._start_netconf(e)
            self.restconf = RestconfPoller(f"https://{self.host}/restconf", e["C9K_USERNAME"], e.get("C9K_PASSWORD", ""),
                                           self.feeds, self.events, interval_s=int(e.get("NETCLAW_EDGE_POLL_S", "30")))
            self.restconf.start()
            try:
                import security_checks
                security_checks.attach(self)   # always-on read-only posture checks
            except Exception as exc:
                print(f"security watch not started: {type(exc).__name__}", flush=True)

    def _start_netconf(self, e):
        """NETCONF / YANG-Push subscriptions: only when the owner enabled some (none are on by default)."""
        from subscriptions import NetconfSubscriber, NcclientAdapter
        ncs = NetconfSubscriber(self.sub_catalog, lambda: NcclientAdapter(self.host, e["C9K_USERNAME"], e.get("C9K_PASSWORD", ""), int(e.get("NETCLAW_EDGE_NETCONF_PORT", "830"))))
        if ncs.entries:
            self.netconf = ncs
            ncs.start()

    def health(self):
        return {"ok": True, "version": VERSION, "mode": self.mode, "uptime_s": int(time.time() - self.started),
                "feeds": {k: v["status"] for k, v in self.feeds.status().items()},
                "egress": ("off" if getattr(self, "tunnel", None) is None else ("up" if self.tunnel.up else "down"))}

    def endpoint_local(self, message):
        """Answer an endpoint question (spec 9003 T13) from the switch's own tables. The question and the answer stay on the box: no model, no federation, no log.
        Returns None when the message is not an endpoint question or the explorer cannot answer, so the agent handles it as before."""
        try:
            import endpoints as _E
            if not _E.is_endpoint_question(message):
                return None
            import ext_endpoints as _X
            a = _X.ask_view(self, message)
            if not a.get("available") or a.get("intent") == "unknown":
                return None
            lines = [a["text"]]
            if a.get("evidence"):
                lines += ["", "Evidence:"] + ["- " + str(x) for x in a["evidence"][:20]]
            if a.get("limits"):
                lines += ["", "Limits:"] + ["- " + str(x) for x in a["limits"][:4]]
            return "\n".join(lines)
        except Exception:   # noqa: BLE001
            return None
