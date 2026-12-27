"""Spec 9000: MIB catalog, syslog monitors, subscription catalog, NETCONF/YANG-Push with a fake client, and the monitors card.
Fixtures only: no switch, no network."""
import pytest

import card_ext
import ext_monitors
import listeners
import mibs
import monitors
import subscriptions
from events import EventStore, normalize_syslog


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


def engine(clock=None, **kw):
    clock = clock or Clock()
    store = EventStore(clock=clock)
    return monitors.MonitorEngine(store, clock=clock, **kw), store, clock


def feed(eng, line):
    return eng.process(normalize_syslog(line))


# ---- MIBs ------------------------------------------------------------------------------------------------------------
def test_decode_known_traps():
    d = mibs.decode_trap("1.3.6.1.2.1.15.0.2")
    assert d["name"] == "bgpBackwardTransNotification" and d["severity"] == 3 and d["feature"] == "bgp" and d["exact"]
    assert mibs.decode_trap("1.3.6.1.6.3.1.1.5.3")["name"] == "linkDown"
    assert mibs.decode_trap("1.3.6.1.4.1.9.9.13.3.0.4")["name"] == "ciscoEnvMonFanNotification"


def test_prefix_and_unknown():
    d = mibs.decode_trap("1.3.6.1.4.1.9.9.449.0.7")
    assert d and not d["exact"] and d["mib"] == "CISCO-EIGRP-MIB"
    assert mibs.decode_trap("1.3.6.1.4.1.99999.1") is None


def test_catalog_integrity():
    names = {m[0] for m in mibs.MIBS}
    for need in ("BGP4-MIB", "OSPF-MIB", "ISIS-MIB", "CISCO-EIGRP-MIB", "LLDP-MIB", "CISCO-CDP-MIB", "BRIDGE-MIB", "CISCO-ENVMON-MIB",
                 "CISCO-ENTITY-FRU-CONTROL-MIB", "CISCO-FLASH-MIB", "CISCO-PROCESS-MIB", "CISCO-MEMORY-POOL-MIB", "CISCO-CONFIG-MAN-MIB", "IF-MIB"):
        assert need in names
    for oid, (n, sev, meaning, mib) in mibs.TRAPS.items():
        assert 0 <= sev <= 7 and mib in names | {"SNMPv2-MIB"} and meaning


def test_trap_event_decodes_and_keeps_unknown_raw():
    mibs.reset_recent()
    p = {"version": 1, "community": "x", "varbinds": [(listeners._TRAP_OID, "1.3.6.1.2.1.15.0.2")]}
    ev = listeners.trap_event(p, "10.0.0.1")
    assert "bgpBackwardTransNotification" in ev["message"] and ev["severity"] == 3 and ev["mib"] == "BGP4-MIB"
    p2 = {"version": 1, "community": "x", "varbinds": [(listeners._TRAP_OID, "1.3.6.1.4.1.99999.1")]}
    ev2 = listeners.trap_event(p2, "10.0.0.1")
    assert "1.3.6.1.4.1.99999.1" in ev2["message"] and "mib" not in ev2
    r = mibs.recent()
    assert r[0]["name"] is None and r[1]["name"] == "bgpBackwardTransNotification"


def test_linkdown_trap_unchanged():
    ev = listeners.trap_event({"version": 1, "community": "x", "varbinds": [(listeners._TRAP_OID, "1.3.6.1.6.3.1.1.5.3"),
                                                                          ("1.3.6.1.2.1.2.2.1.1.5", 5)]}, "1.2.3.4")
    assert ev["severity"] == 3 and ev["component"] == "ifIndex 5" and ev["message"] == "SNMP trap linkDown from 1.2.3.4"


# ---- monitors: one test per rule -------------------------------------------------------------------------------------
CASES = [
    ("bgp_adj", "%BGP-5-ADJCHANGE: neighbor 10.0.0.2 Down BGP Notification sent", 3),
    ("bgp_adj", "%BGP-5-ADJCHANGE: neighbor 10.0.0.2 vpn vrf RED Up", 5),
    ("ospf_adj", "%OSPF-5-ADJCHG: Process 1, Nbr 10.1.1.1 on GigabitEthernet1/0/1 from LOADING to FULL, Loading Done", 5),
    ("ospf_adj", "%OSPF-5-ADJCHG: Process 1, Nbr 10.1.1.1 on GigabitEthernet1/0/1 from FULL to DOWN, Neighbor Down: Dead timer expired", 3),
    ("isis_adj", "%CLNS-5-ADJCHANGE: ISIS: Adjacency to r2 (GigabitEthernet1/0/2) Down, hold time expired", 3),
    ("eigrp_nbr", "%DUAL-5-NBRCHANGE: EIGRP-IPv4 100: Neighbor 10.0.0.2 (GigabitEthernet1/0/1) is down: holding time expired", 3),
    ("stp", "%SPANTREE-2-LOOPGUARD_BLOCK: Loop guard blocking port Gi1/0/3 on VLAN0010.", 2),
    ("env_fan", "%PLATFORM_ENV-1-FAN_NOT_PRESENT: Fan 1 is not present", 1),
    ("env_psu", "%PLATFORM_ENV-1-PSU_FAIL: Power supply B failed", 1),
    ("env_temp", "%PLATFORM_ENV-1-TEMP_CRITICAL: Switch 1 temperature is critical", 1),
    ("env_other", "%PLATFORM_ENV-1-SOMETHING: unknown environmental thing", 1),
    ("neighbor_disc", "%CDP-4-NATIVE_VLAN_MISMATCH: Native VLAN mismatch discovered on Gi1/0/1", 4),
    ("neighbor_disc", "%LLDP-4-TOO_MANY_NEIGHBORS: Too many neighbors on Gi1/0/2", 4),
    ("link", "%LINK-3-UPDOWN: Interface GigabitEthernet1/0/5, changed state to down", 4),
    ("link", "%LINEPROTO-5-UPDOWN: Line protocol on Interface GigabitEthernet1/0/5, changed state to up", 5),
    ("link", "%LINK-5-CHANGED: Interface GigabitEthernet1/0/6, changed state to administratively down", 5),
    ("config_change", "%SYS-5-CONFIG_I: Configured from console by admin on vty0 (10.1.1.1)", 5),
    ("login_failed", "%SEC_LOGIN-4-LOGIN_FAILED: Login failed [user: admin] [Source: 10.0.0.5] [localport: 22] [Reason: Login Authentication Failed]", 4),
    ("flash_disk", "%IOSXE-3-PLATFORM: bootflash: filesystem is full", 3),
    ("reload", "%SYS-5-RELOAD: Reload requested by admin. Reload Reason: Reload command.", 4),
    ("reload", "%SYS-5-RESTART: System restarted --", 4),
]


@pytest.mark.parametrize("rid,line,sev", CASES)
def test_each_rule(rid, line, sev):
    eng, store, _ = engine()
    out = feed(eng, line)
    assert [a["monitor"] for a in out] == [rid], out
    assert out[0]["severity"] == sev and out[0]["explanation"] and out[0]["source_feed"] == "monitor"
    assert any(e.get("monitor") == rid for e in store.search())


def test_every_rule_is_covered():
    assert {c[0] for c in CASES} == {r["id"] for r in monitors.RULES}


def test_nonmatching_and_plain_lines_ignored():
    eng, store, _ = engine()
    assert feed(eng, "<189>Dec 24 something unrelated happened") == []
    assert feed(eng, "%SYS-6-LOGGINGHOST_STARTSTOP: Logging to host started") == []


def test_disabled_monitor_raises_nothing():
    eng, _, _ = engine(off=["bgp_adj"])
    assert feed(eng, "%BGP-5-ADJCHANGE: neighbor 10.0.0.2 Down") == []
    st = {s["id"]: s for s in eng.status()}
    assert st["bgp_adj"]["enabled"] is False
    eng.set_enabled("bgp_adj", True)
    assert feed(eng, "%BGP-5-ADJCHANGE: neighbor 10.0.0.2 Down")


def test_from_env():
    eng = monitors.MonitorEngine.from_env(None, {"NETCLAW_EDGE_MONITORS_OFF": "link, stp"})
    assert not {s["id"]: s for s in eng.status()}["link"]["enabled"]


def test_dedupe_and_rate_limit_and_flap():
    eng, store, clock = engine()
    down = "%LINK-3-UPDOWN: Interface GigabitEthernet1/0/5, changed state to down"
    up = "%LINK-3-UPDOWN: Interface GigabitEthernet1/0/5, changed state to up"
    n = 0
    for i in range(40):                      # a flapping link, one transition per second
        clock.t += 1
        n += len(feed(eng, down if i % 2 == 0 else up))
    alerts = [e for e in store.search() if e.get("monitor") == "link"]
    assert n < 12 and len(alerts) == n       # far fewer than 40 lines
    assert sum(1 for a in alerts if a["flapping"]) >= 1
    st = {s["id"]: s for s in eng.status()}["link"]
    assert st["hits_24h"] == 40 and st["suppressed"] > 0 and st["last_hit"] == clock.t


def test_hard_cap_per_minute():
    eng, store, clock = engine()
    out = []
    for i in range(100):                     # 100 distinct neighbours in one second
        out += feed(eng, f"%BGP-5-ADJCHANGE: neighbor 10.0.{i}.1 Down")
    assert len([a for a in out if not a["flapping"]]) == 20
    clock.t += 61
    assert feed(eng, "%BGP-5-ADJCHANGE: neighbor 10.9.9.9 Down")


def test_dedupe_window_expires():
    eng, _, clock = engine()
    line = "%SYS-5-RELOAD: Reload requested by admin."
    assert feed(eng, line) and not feed(eng, line)
    clock.t += 61
    assert feed(eng, line)


# ---- subscriptions -----------------------------------------------------------------------------------------------------
def test_default_paths_unchanged():
    from runtime import DEFAULT_PATHS
    assert DEFAULT_PATHS == ["rfc7951:/Cisco-IOS-XE-interfaces-oper:interfaces/interface[name=*]/statistics",
                             "rfc7951:/Cisco-IOS-XE-process-cpu-oper:cpu-usage/cpu-utilization",
                             "rfc7951:/Cisco-IOS-XE-memory-oper:memory-statistics/memory-statistic",
                             "rfc7951:/Cisco-IOS-XE-environment-oper:environment-sensors/environment-sensor"]
    assert subscriptions.gnmi_specs(subscriptions.catalog()) == DEFAULT_PATHS


def test_catalog_shape_and_off_by_default():
    ids = [e["id"] for e in subscriptions.CATALOG]
    assert len(ids) == len(set(ids))
    kinds = {e["kind"] for e in subscriptions.CATALOG}
    assert kinds == {"gnmi", "netconf", "yang-push", "rest"}
    for e in subscriptions.CATALOG:
        assert e["mode"] in ("sample", "on_change", "notification") and e["feature"]
        if e["enabled"]:
            assert e["id"] in ("gnmi_if_stats", "gnmi_cpu", "gnmi_mem", "gnmi_env", "rest_poll")
        else:
            assert e["note"]
        if e["mode"] == "sample":
            assert e["interval_s"]


def test_owner_enable_override():
    cat = subscriptions.catalog({"NETCLAW_EDGE_SUBS_ENABLE": "gnmi_bgp,gnmi_if_state", "NETCLAW_EDGE_SUBS_DISABLE": "gnmi_cpu"})
    specs = subscriptions.gnmi_specs(cat)
    assert {"path": subscriptions._X + "Cisco-IOS-XE-interfaces-oper:interfaces/interface[name=*]/oper-status", "mode": "on_change", "interval_s": None} in specs
    assert not any("process-cpu" in (p if isinstance(p, str) else p["path"]) for p in specs)


def test_telemetry_feed_builds_subscriptions_for_both_forms():
    from events import FeedRegistry
    tf = listeners.TelemetryFeed("h", "u", "p", ["a"], FeedRegistry(), interval_s=10)
    assert tf._sub("a") == {"path": "a", "mode": "sample", "sample_interval": 10 * 10**9}
    assert tf._sub({"path": "b", "mode": "on_change"}) == {"path": "b", "mode": "on_change"}
    assert tf._sub({"path": "c", "mode": "sample", "interval_s": 30})["sample_interval"] == 30 * 10**9


class FakeNc:
    def __init__(self, fail_get=False):
        self.calls, self.notes, self.fail_get, self.closed = [], [], fail_get, False

    def get(self, xp):
        self.calls.append(("get", xp))
        if self.fail_get:
            raise RuntimeError("rpc-error")
        return "<data>" + "x" * 5000 + "</data>"

    def create_subscription(self, stream):
        self.calls.append(("create", stream))

    def establish_subscription(self, xp, period_cs, on_change):
        self.calls.append(("establish", xp, period_cs, on_change))

    def take_notification(self, timeout):
        return self.notes.pop(0) if self.notes else None

    def close(self):
        self.closed = True


def nc_entries(*ids):
    return subscriptions.catalog({"NETCLAW_EDGE_SUBS_ENABLE": ",".join(ids)})


def test_netconf_subscriber_with_fake_client():
    clock = Clock()
    fake = FakeNc()
    s = subscriptions.NetconfSubscriber(nc_entries("nc_bgp", "nc_stream_netconf", "yp_cpu", "yp_if_oper"), lambda: fake, clock=clock)
    assert {e["id"] for e in s.entries} == {"nc_bgp", "nc_stream_netconf", "yp_cpu", "yp_if_oper"}
    s.setup(fake)
    assert ("create", "NETCONF") in fake.calls and ("establish", "/cpu-usage/cpu-utilization", 3000, False) in fake.calls
    assert ("establish", "/interfaces/interface/oper-status", None, True) in fake.calls
    fake.notes.append(("yp_cpu", "<push-update/>"))
    assert s.step(fake) == 2                       # one poll + one pushed update
    assert s.state["nc_bgp"]["samples"] == 1 and len(s.state["nc_bgp"]["payload"]) == 2000
    assert s.state["yp_cpu"]["state"] == "active" and s.state["yp_if_oper"]["state"] == "subscribed"
    assert s.step(fake) == 0                       # not due again yet
    clock.t += 61
    assert s.step(fake) == 1


def test_netconf_errors_are_per_entry_and_reported():
    fake = FakeNc(fail_get=True)
    s = subscriptions.NetconfSubscriber(nc_entries("nc_bgp"), lambda: fake)
    s.step(fake)
    assert s.state["nc_bgp"]["state"] == "error" and "rpc-error" in s.state["nc_bgp"]["error"]


def test_netconf_unavailable_without_ncclient():
    s = subscriptions.NetconfSubscriber(nc_entries("nc_bgp"), None)
    try:
        import ncclient  # noqa: F401
        pytest.skip("ncclient installed")
    except ImportError:
        pass
    s.run()                                        # returns at once, no thread loop
    assert s.state["nc_bgp"]["state"] == "unavailable"
    rows = subscriptions.status(nc_entries("nc_bgp"), None, s)
    assert next(r for r in rows if r["id"] == "nc_bgp")["state"] == "unavailable"


def test_nothing_netconf_runs_by_default():
    assert subscriptions.NetconfSubscriber(subscriptions.catalog(), lambda: FakeNc()).entries == []


def test_status_states():
    class T:
        latest = {"Cisco-IOS-XE-process-cpu-oper:cpu-usage/cpu-utilization/five-seconds": {"value": 3, "at": 990.0}}
        last_error = "boom"

    class Rt:
        telemetry, restconf = T(), None
    rows = {r["id"]: r for r in subscriptions.status(subscriptions.catalog(), Rt, None, now=1000.0)}
    assert rows["gnmi_cpu"]["state"] == "active" and rows["gnmi_cpu"]["last_age_s"] == 10.0
    assert rows["gnmi_mem"]["state"] == "no data" and rows["gnmi_mem"]["error"] == "boom"
    assert rows["rest_poll"]["state"] == "not running" and rows["gnmi_bgp"]["state"] == "disabled"


# ---- card ------------------------------------------------------------------------------------------------------------
class FakeRt:
    def __init__(self, started):
        self.started, self.telemetry, self.restconf, self.netconf = started, None, None, None
        self.monitors = monitors.MonitorEngine(None, off=["stp"])
        self.sub_catalog = subscriptions.catalog()


def test_card_registers_and_collects():
    import time
    card_ext.reset()
    assert "monitors" in card_ext.registry() and not [p for p in card_ext.problems() if "ext_monitors" in p]
    d = card_ext.collect(FakeRt(time.time() - 1000), "monitors")
    assert d["available"] and len(d["monitors"]) == len(monitors.RULES) and d["subscriptions"]
    iss = ext_monitors.ISSUES(d)
    titles = " ".join(i["title"] for i in iss)
    assert "monitor(s) disabled" in titles
    assert "Subscription gnmi_cpu has never produced data" in titles
    assert all(i["severity"] in ("critical", "high", "attention", "info") for i in iss)


def test_card_quiet_when_fresh_and_never_raises():
    import time
    d = ext_monitors.collect(FakeRt(time.time()))
    assert not [i for i in ext_monitors.ISSUES(d) if "never produced" in i["title"]]   # grace period after start
    assert ext_monitors.collect(object())["available"] in (True, False)
    assert ext_monitors.ISSUES({"available": False}) == []
