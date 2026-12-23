import time
import pytest
import security_checks as sc

GOOD = {
    "show ip ssh": "SSH Enabled - version 2.0\nAuthentication methods:publickey,keyboard-interactive,password\n",
    "show running-config | section ^line vty": "line vty 0 4\n transport input ssh\nline vty 5 15\n transport input ssh\n",
    "show running-config | include ^username": "username netops privilege 15 secret 9 $9$abcdefghij$xyz\nusername viewer privilege 1 secret 9 $9$q\n",
    "show running-config | include ^aaa new-model": "aaa new-model\n",
    "show ip http server status": "HTTP server status: Disabled\nHTTP server access class: 0\nHTTP secure server status: Enabled\nHTTP secure server ciphersuite:  ecdhe-rsa-aes-gcm-sha2 \nHTTP secure server TLS version: TLSv1.2 TLSv1.3\n",
    "show running-config | include ^snmp-server community": "",
    "show ntp status": "Clock is synchronized, stratum 3, reference is 10.0.0.1\n",
    "show running-config | include ^logging": "logging buffered 64000\nlogging host 10.1.1.9 transport udp port 514\n",
    "show running-config | include ^! (Last configuration change|NVRAM config last updated|No configuration change)":
        "! Last configuration change at 10:00:00 UTC Mon Dec 21 2026 by netops\n! NVRAM config last updated at 10:00:05 UTC Mon Dec 21 2026 by netops\n",
}
GOOD_PSIRT = {"status": "healthy", "verdict": "HEALTHY: none", "checked_at": time.time()}
GOOD_CVE = {"status": "healthy", "verdict": "HEALTHY: none", "known_exploited": [], "checked_at": time.time()}


def watch(tmp_path, answers, members=(GOOD_PSIRT, GOOD_CVE), **kw):
    a = dict(GOOD); a.update(answers)

    def run(cmd):
        v = a[cmd]
        if isinstance(v, Exception):
            raise v
        return v
    return sc.SecurityWatch(run, tmp_path, members=lambda: members, **kw)


def by(snap):
    return {c["id"]: c for c in snap["checks"]}


def test_all_good_is_green(tmp_path):
    s = watch(tmp_path, {}).run_once()
    assert s["overall"] == "pass" and s["chip"] == "green", [c for c in s["checks"] if c["status"] != "pass"]
    assert len(s["checks"]) == 13


def test_each_failure_is_detected(tmp_path):
    bad = {
        "show ip ssh": "SSH Enabled - version 1.99\n",
        "show running-config | section ^line vty": "line vty 0 4\n transport input telnet ssh\n",
        "show running-config | include ^username": "username cisco privilege 15 password 0 cisco\n",
        "show running-config | include ^aaa new-model": "",
        "show ip http server status": "HTTP server status: Enabled\nHTTP server access class: 0\nHTTP secure server status: Enabled\nHTTP secure server TLS version: TLSv1.0 TLSv1.2\n",
        "show running-config | include ^snmp-server community": "snmp-server community public RO\n",
        "show ntp status": "Clock is unsynchronized, stratum 16\n",
        "show running-config | include ^logging": "logging buffered 4096\n",
        "show running-config | include ^! (Last configuration change|NVRAM config last updated|No configuration change)":
            "! Last configuration change at 11:00:00 UTC Mon Dec 21 2026 by bob\n! NVRAM config last updated at 10:00:00 UTC Mon Dec 21 2026 by bob\n",
    }
    c = by(watch(tmp_path, bad).run_once())
    want = {"ssh": "fail", "telnet": "fail", "accounts": "fail", "aaa": "warn", "http": "fail", "tls": "fail", "snmp": "fail",
            "ntp": "warn", "logging": "warn", "saved": "warn"}
    assert {k: c[k]["status"] for k in want} == want
    assert "cisco" in c["accounts"]["evidence"]
    assert "password 0" not in str(c) and "$9$" not in str(c)


def test_failed_read_is_unknown_never_pass(tmp_path):
    boom = {k: RuntimeError("ssh down") for k in GOOD}
    s = watch(tmp_path, boom).run_once()
    c = by(s)
    assert all(c[k]["status"] == "unknown" for k in ("ssh", "telnet", "accounts", "aaa", "http", "tls", "snmp", "ntp", "logging", "saved", "user_changes"))
    assert s["overall"] == "warn" and s["chip"] == "amber"


def test_cli_error_text_is_unknown(tmp_path):
    c = by(watch(tmp_path, {"show running-config | include ^snmp-server community": "% Invalid input detected at '^' marker.\n"}).run_once())
    assert c["snmp"]["status"] == "unknown"


def test_snmp_custom_community_warns_without_leaking_name(tmp_path):
    c = by(watch(tmp_path, {"show running-config | include ^snmp-server community": "snmp-server community S3cretStr RO\n"}).run_once())
    assert c["snmp"]["status"] == "warn" and "S3cretStr" not in c["snmp"]["evidence"]


def test_http_restricted_passes_and_priv15_count_warns(tmp_path):
    c = by(watch(tmp_path, {"show ip http server status": "HTTP server status: Enabled\nHTTP server access class: 10\nHTTP secure server status: Disabled\n",
                            "show running-config | include ^username": "".join(f"username a{i} privilege 15 secret 9 $9$x\n" for i in range(3))}).run_once())
    assert c["http"]["status"] == "pass" and c["tls"]["status"] == "pass" and c["accounts"]["status"] == "warn"


def test_user_diff_against_previous_run(tmp_path):
    w = watch(tmp_path, {})
    first = by(w.run_once())["user_changes"]
    assert first["status"] == "pass" and "baseline" in first["evidence"]
    assert by(w.run_once())["user_changes"]["status"] == "pass"
    w2 = watch(tmp_path, {"show running-config | include ^username": "username netops privilege 15 secret 9 $9$a\nusername viewer privilege 15 secret 9 $9$q\nusername evil privilege 15 secret 9 $9$z\n"})
    uc = by(w2.run_once())["user_changes"]     # fresh object, same data dir: baseline persisted on disk
    assert uc["status"] == "fail" and "evil" in uc["evidence"] and "viewer privilege 1 -> 15" in uc["evidence"]


def test_unreadable_accounts_do_not_rewrite_baseline(tmp_path):
    watch(tmp_path, {}).run_once()
    watch(tmp_path, {"show running-config | include ^username": RuntimeError("x")}).run_once()
    assert by(watch(tmp_path, {}).run_once())["user_changes"]["status"] == "pass"


def test_members_cached_results_mapped(tmp_path):
    ps = {"status": "attention", "verdict": "ATTENTION", "advisory_count": 3, "by_severity": {"High": 1, "Low": 2}, "checked_at": time.time()}
    kev = {"status": "attention", "known_exploited": [{"id": "CVE-2023-20198", "affects_this_release": True}], "checked_at": time.time()}
    c = by(watch(tmp_path, {}, members=(ps, kev)).run_once())
    assert c["psirt"]["status"] == "fail" and c["cve"]["status"] == "fail" and "CVE-2023-20198" in c["cve"]["evidence"]
    c = by(watch(tmp_path, {}, members=(None, {"status": "unknown", "message": "no tunnel", "checked_at": time.time()})).run_once())
    assert c["psirt"]["status"] == "unknown" and c["cve"]["status"] == "unknown"
    old = dict(GOOD_PSIRT, checked_at=time.time() - 3 * 86400)
    assert by(watch(tmp_path, {}, members=(old, GOOD_CVE)).run_once())["psirt"]["status"] == "unknown"


def test_member_refresh_is_throttled(tmp_path):
    t = [1000.0]; calls = []
    w = watch(tmp_path, {}, refresh_members=lambda run: calls.append(1) or True, clock=lambda: t[0])
    w.run_once(); w.run_once(); t[0] += 3600; w.run_once()
    assert len(calls) == 1
    t[0] += 6 * 3600; w.run_once()
    assert len(calls) == 2
    w2 = watch(tmp_path, {}, refresh_members=lambda run: calls.append(2) or False, clock=lambda: t[0])
    n = len(calls); w2.run_once(); t[0] += 600; w2.run_once(); t[0] += 1900; w2.run_once()
    assert len(calls) == n + 2    # failed refresh retries after 30 min, not every run


def test_verdict_change_is_audited_and_emitted(tmp_path):
    from audit import Audit
    from events import EventStore
    au, ev = Audit(tmp_path / "audit"), EventStore(retention_s=3600, rate_limit=500)
    a = dict(GOOD)
    w = sc.SecurityWatch(lambda c: a[c], tmp_path, audit=au, events=ev, members=lambda: (GOOD_PSIRT, GOOD_CVE))
    w.run_once(); w.run_once()
    assert not au.path.exists()
    a["show ntp status"] = "Clock is unsynchronized\n"
    assert w.run_once()["overall"] == "warn"
    rows = [r for r in au.path.read_text().splitlines() if "security.verdict_change" in r]
    assert len(rows) == 1 and "ntp:pass->warn" in rows[0]
    assert any("NETCLAW_SEC" in e["message"] for e in ev._events)
    w.run_once()
    assert len([r for r in au.path.read_text().splitlines() if "security.verdict_change" in r]) == 1
    assert au.verify_chain()


def test_state_for_without_watch_is_amber_unknown():
    class R: pass
    s = sc.state_for(R())
    assert s["chip"] == "amber" and s["checks"] == []


def test_state_endpoint_and_hud_card(tmp_path):
    from starlette.testclient import TestClient
    from edge_app import build_app
    from runtime import Runtime
    import protocols
    rt = Runtime({"NETCLAW_EDGE_DATA": str(tmp_path), "NETCLAW_EDGE_TLS": "0", "C9K_HOST": "", "SYSLOG_PORT": "0", "SNMPTRAP_PORT": "0"})
    rt.auth.check = lambda u, p: 15 if p == "pw" else None
    rt._pw = protocols.ProtocolWatch(lambda c: "", ttl=0)
    c = TestClient(build_app(rt), follow_redirects=False)
    c.post("/auth/login", data={"username": "op", "password": "pw"})
    assert c.get("/edge/api/state").json()["security"]["chip"] == "amber"     # no watch yet: honest unknown
    a = dict(GOOD)
    rt._sec = sc.SecurityWatch(lambda cmd: a[cmd], tmp_path, members=lambda: (GOOD_PSIRT, GOOD_CVE))
    rt._sec.run_once()
    sec = c.get("/edge/api/state").json()["security"]
    assert sec["chip"] == "green" and len(sec["checks"]) == 13 and sec["last_run"]
    page = c.get("/edge").text
    assert "Security posture" in page and "renderSecurity" in page
