"""Spec 9000 cards: queue stats (g1), IOx app health (g3), Layer 2 stability (i2), control plane (i3), physical (i4), identity (i5), findings.
Parsers run against REAL captured output (fixtures_cards/); layouts the lab switch cannot produce use clearly labelled SYNTHETIC text."""
import json
import shutil
import subprocess

import pytest

from cardfake import FakeRT, fixture
import cardkit
import card_ext
import devparse as D
import findings
import policy
import ext_time, ext_qosq, ext_ioxapp, ext_l2stability, ext_controlplane, ext_physical, ext_identity

CARDS = (ext_time, ext_qosq, ext_ioxapp, ext_l2stability, ext_controlplane, ext_physical, ext_identity)


@pytest.fixture(autouse=True)
def fresh():
    cardkit.RETRY_PAUSE_S = 0
    cardkit.reset_cache()
    cardkit._PREV.clear()
    ext_l2stability.reset()
    yield


def clean(name):
    return cardkit.clean(fixture(name))


def sev(data, s):
    return [f for f in data["findings"] if f["severity"] == s]


# ---------------------------------------------------------------- plumbing
def test_clean_strips_echo_and_prompt_and_run_distinguishes_unknown_from_empty():
    assert cardkit.clean("show clock\n*19:46:55.307 UTC Fri Dec 25 2026\ncat9300#") == "*19:46:55.307 UTC Fri Dec 25 2026"
    rt = FakeRT({"show clock": RuntimeError("down")})
    assert cardkit.run(rt, "show clock") is None                       # unknown
    assert cardkit.run(FakeRT(), "show iox-service nothing") == ""      # ran, printed nothing
    assert cardkit.run(FakeRT({"show foo": "% Invalid input detected at '^' marker."}), "show foo") is None


def test_every_command_the_cards_issue_is_a_plain_show_and_passes_check_show():
    cmds = ["show clock", "show ntp status", "show ntp associations"] + list(ext_l2stability.CMDS + ext_controlplane.CMDS + ext_physical.CMDS + ext_identity.CMDS_FAST + ext_identity.CMDS_SLOW)
    cmds += ["show interfaces status", "show app-hosting list", "show app-hosting detail appid netclaw_edge", "show app-hosting utilization appid netclaw_edge",
             "show platform resources", "show iox-service", "show platform hardware fed switch active qos queue stats interface AppGigabitEthernet1/0/1",
             "show processes cpu | include CPU utilization", "show environment temperature", "show interfaces counters", "show interfaces counters errors"]
    for c in cmds:
        assert policy.check_show(c) == c
    assert cardkit.run(FakeRT(), "configure terminal") is None and cardkit.run(FakeRT(), "show clock; reload") is None
    rt = FakeRT()
    cardkit.run(rt, "reload")
    assert rt.calls == []                                               # a non-show never reaches the device


# ---------------------------------------------------------------- parsers vs real captures
def test_real_queue_stats_are_bytes_and_summed_per_queue():
    q = D.parse_fed_queues(clean("show_platform_hardware_fed_switch_active_qos_queue_stats_interface_appgigabitethernet1_0_1"))
    assert q["unit"] == "bytes" and q["port"] == 24 and len(q["queues"]) == 8
    assert q["queues"][0]["enqueued"] == 337259 + 1651449796 + 0 and q["queues"][1]["enqueued"] == 26488 and sum(x["dropped"] for x in q["queues"]) == 0
    assert D.parse_fed_queues("") is None and D.parse_fed_queues("% Invalid") is None


def test_real_stp_ntp_ssh_certs_license_apps_resources():
    st = D.parse_stp_roots(clean("show_spanning_tree_detail"))
    assert st["VLAN0001"]["root"].startswith("4255 ") and st["VLAN0001"]["tc_count"] == 2 and st["VLAN0001"]["tc_from"] == "GigabitEthernet1/0/1"
    assert st["VLAN3999"]["root"] == "self"
    assert D.age_seconds("20:33:19") == 20 * 3600 + 33 * 60 + 19
    n = D.parse_ntp_status(clean("show_ntp_status"))
    assert n["state"] == "unsynchronized" and n["stratum"] == 16 and n["never_updated"]
    a = D.parse_ntp_assoc(clean("show_ntp_associations"))
    assert len(a) == 3 and all(x["configured"] and x["reach"] == 0 for x in a)
    ssh = D.parse_ssh(clean("show_ip_ssh"))
    assert ssh["version"] == "2.0" and ssh["weak"] == [] and ssh["modulus"] == 2048
    certs = D.parse_certs(clean("show_crypto_pki_certificates"))
    assert certs[0]["kind"] == "Router Self-Signed Certificate" and certs[0]["subject"] == "netclaw-https" and certs[0]["not_after"] > 2.0e9 and len(certs) >= 8
    lic = D.parse_license(clean("show_license_summary"))
    assert lic["smart_account"] == "<none>" and [u["name"] for u in lic["usage"]] == ["network-advantage", "dna-advantage"]
    assert [x["id"] for x in D.parse_app_list(clean("show_app_hosting_list"))] == ["frr_isis", "frr_ospf", "netclaw_edge"]
    det = D.parse_app_detail(clean("show_app_hosting_detail_appid_netclaw_edge"))
    assert det["state"] == "RUNNING" and det["mem_mb"] == 1888 and det["cpu_pct"] == 41 and det["health_status"] == "0" and det["nets"]["eth1"]["rx_errors"] == 0
    pr = D.parse_platform_resources(clean("show_platform_resources"))
    assert pr["dram_pct"] == 51 and pr["app"]["mem_quota_mb"] == 2048 and pr["app"]["mem_avail_mb"] == 0 and pr["app"]["cpu_avail_pct"] == 12
    assert all(s["state"] == "Running" for s in D.parse_iox_service(clean("show_iox_service")))


def test_real_copp_punt_tcam_counters():
    copp = D.parse_copp(clean("show_policy_map_control_plane"))
    assert copp[0]["name"] == "system-cpp-police-ios-routing" and copp[0]["conformed"] == 41832039 and copp[0]["rate_pps"] == 13000 and all(c["exceeded"] == 0 for c in copp)
    punt = D.parse_punt_causes(clean("show_platform_software_fed_switch_active_punt_cause_summary"))
    assert max(punt, key=lambda p: p["rcvd"])["info"] == "For-us data"
    tc = D.parse_tcam(clean("show_platform_hardware_fed_switch_active_fwd_asic_resource_tcam_utilization"))
    cp = [t for t in tc if t["table"] == "Control Plane"][0]
    assert cp["pct"] == 56.64 and cp["max"] == 512 and any(t["table"] == "CTS Cell Matrix/VPN Label" for t in tc)
    ce = D.parse_counters_errors(clean("show_interfaces_counters_errors"))
    assert ce["Ap1/0/1"]["oversize"] == 583 and ce["Gi1/0/1"]["fcs"] == 0 and len(ce) == 57
    c = D.parse_counters(clean("show_interfaces_counters"))
    assert c["Ap1/0/1"]["in_octets"] == 139002665 and c["Ap1/0/1"]["out_octets"] == 1663774308
    assert D.parse_errdisabled(clean("show_interfaces_status_err_disabled")) == []
    assert D.parse_errdisable_recovery(clean("show_errdisable_recovery")) == {"enabled": [], "interval_s": 300}
    assert D.parse_poe(clean("show_power_inline"))["supported"] is False
    assert D.parse_transceivers(clean("show_interfaces_transceiver_detail")) == {"present": False, "ports": {}}
    assert D.parse_cpu_1min(clean("show_processes_cpu_include_cpu_utilization")) == 4.0 and D.parse_inlet_temp(clean("show_environment_temperature")) == 29.0


# ---------------------------------------------------------------- cards on the real captures
def test_qosq_without_any_policy_shows_hardware_queues_and_default_queue_note():
    d = ext_qosq.collect(FakeRT())
    assert d["available"] and d["ports"][0]["port"] == "Ap1/0/1"                    # app-hosting port first
    assert d["ports"][0]["queues"][0]["share_pct"] > 99 and d["ports"][0]["total_dropped"] == 0
    assert any("default queue" in f["text"] for f in d["findings"]) and d["explain"]


def test_qosq_drop_findings_and_unreadable():
    over = {"show platform hardware fed switch active qos queue stats interface AppGigabitEthernet1/0/1": fixture("show_platform_hardware_fed_switch_active_qos_queue_stats_interface_appgigabitethernet1_0_1").replace(
        " 3       0                    0                    0                    0", " 3       0                    0                    0                    0").split("Hardware Drop Counters")[0]
        + "Hardware Drop Counters\n-----\n Q Drop-TH0 Drop-TH1 Drop-TH2 SBufDrop QebDrop\n (Bytes)\n 0 0 0 100000000 0 0\n 1 0 0 0 0 0\n"}
    d = ext_qosq.collect(FakeRT(over))
    assert sev(d, "warning") or sev(d, "critical")
    cardkit.reset_cache()
    assert ext_qosq.collect(FakeRT({"show interfaces status": RuntimeError("x")}))["available"] is False


def test_ioxapp_is_green_on_the_real_switch_and_honest_about_what_it_cannot_see():
    d = ext_ioxapp.collect(FakeRT())
    assert d["available"] and d["status"] == "green" and d["own"]["state"] == "RUNNING" and d["uptime"] is None and d["restarts"] is None
    assert any("not reported" in f["text"] for f in d["findings"]) and any("memory quota is reserved" in f["text"] for f in d["findings"])
    assert any("uptime" in n for n in d["not_reported"])


def test_ioxapp_red_when_border_not_running_or_iox_down_and_yellow_for_other_app():
    lst = "show app-hosting list", "App id   State\n-----\nnetclaw_edge   STOPPED\nfrr_ospf   RUNNING\n"
    d = ext_ioxapp.collect(FakeRT({lst[0]: lst[1]}))
    assert d["status"] == "red" and sev(d, "critical")
    cardkit.reset_cache()
    d = ext_ioxapp.collect(FakeRT({"show iox-service": "IOx service (CAF)              : Not Running\nIOx service (HA)               : Running\n"}))
    assert d["status"] == "red" and "CAF" in d["line"]
    cardkit.reset_cache()
    d = ext_ioxapp.collect(FakeRT({lst[0]: "App id   State\n-----\nnetclaw_edge   RUNNING\nfrr_ospf   STOPPED\n"}))
    assert d["status"] == "yellow" and "frr_ospf" in d["line"]
    cardkit.reset_cache()
    assert ext_ioxapp.collect(FakeRT({lst[0]: RuntimeError("x")}))["available"] is False


def test_l2stability_clean_on_the_real_switch_and_it_reads_stp_honestly():
    d = ext_l2stability.collect(FakeRT())
    assert d["available"] and not sev(d, "warning") and any(f["severity"] == "ok" and "No Layer 2 problems" in f["text"] for f in d["findings"])
    assert {s["vlan"] for s in d["stp"]} == {"VLAN0001", "VLAN3999"} and d["watching_since"]
    assert d["errdisabled"] == [] and d["macflaps"] == []


def test_l2stability_synthetic_problems_are_found():
    ed = "Port      Name               Status       Reason               Err-disabled Vlans\nGi1/0/5   uplink-x           err-disabled bpduguard\n"
    flap = ("Dec 25 19:00:01.1: %SW_MATM-4-MACFLAP_NOTIF: Host 0011.2233.4455 in vlan 10 is flapping between port Gi1/0/1 and port Gi1/0/2\n"
            "Dec 25 19:00:03.1: %SW_MATM-4-MACFLAP_NOTIF: Host 0011.2233.4455 in vlan 10 is flapping between port Gi1/0/1 and port Gi1/0/2\n")
    storm = ("Key: U - Unicast, B - Broadcast\nInterface       Filter State        Upper        Lower        Current      Action   Type\n"
             "---------       -------------       ---------    ---------    ---------   --------  ----\nGi1/0/7         Blocking            50.00%       40.00%       62.10%      Trap     Broadcast\n")
    psec = "Secure Port  MaxSecureAddr  CurrentAddr  SecurityViolation  Security Action\n-----\nGi1/0/9   1   1   7   Shutdown\n"
    over = {"show interfaces status err-disabled": ed, "show logging | include MACFLAP": flap, "show storm-control": storm, "show port-security": psec}
    d = ext_l2stability.collect(FakeRT(over))
    txt = " | ".join(f["text"] for f in d["findings"])
    assert "Gi1/0/5" in txt and "bpduguard" in txt and "0011.2233.4455" in txt and "Storm control is acting on Gi1/0/7" in txt and "Gi1/0/9" in txt
    assert d["errdisabled"][0]["recovery"].startswith("off") and d["macflaps"][0]["count"] == 2


def test_l2stability_notices_a_root_bridge_change_between_reads():
    rt = FakeRT()
    d1 = ext_l2stability.collect(rt)
    cardkit.reset_cache()
    changed = fixture("show_spanning_tree_detail").replace("Current root has priority 4255, address 0000.0000.0000", "Current root has priority 4096, address 0000.0000.0000")
    rt.over["show spanning-tree detail"] = changed
    d2 = ext_l2stability.collect(rt)
    assert not d1["root_changes"] and d2["root_changes"][0]["vlan"] == "VLAN0001"
    assert any("root bridge for VLAN0001 changed" in f["text"] for f in d2["findings"])


def test_l2stability_unknown_is_not_healthy():
    rt = FakeRT({c: RuntimeError("down") for c in ext_l2stability.CMDS})
    assert ext_l2stability.collect(rt)["available"] is False


def test_controlplane_real_capture_has_no_drops_and_reports_tables():
    d = ext_controlplane.collect(FakeRT())
    assert d["available"] and not sev(d, "warning") and not sev(d, "critical")
    assert d["tcam"][0]["table"] == "Control Plane" and d["punt"][0]["info"] == "For-us data"
    assert any("No control-plane policer" in f["text"] for f in d["findings"]) and any("plenty of room" in f["text"] for f in d["findings"])


def test_controlplane_drops_growth_and_full_tcam():
    t = fixture("show_policy_map_control_plane").replace("exceeded 0 bytes", "exceeded 9000000 bytes", 1)
    tc = fixture("show_platform_hardware_fed_switch_active_fwd_asic_resource_tcam_utilization").replace("56.64%", "93.10%")
    d = ext_controlplane.collect(FakeRT({"show policy-map control-plane": t, "show platform hardware fed switch active fwd-asic resource tcam utilization": tc}))
    texts = [(f["severity"], f["text"]) for f in d["findings"]]
    assert any(s == "critical" and "ios-routing" in x.replace("ios-routing", "ios-routing") and "dropping" in x for s, x in texts)
    assert any(s == "critical" and "Control Plane table is 93.1% full" in x for s, x in texts)


def test_controlplane_punt_rate_appears_on_second_read():
    rt = FakeRT()
    ext_controlplane.collect(rt)
    cardkit.reset_cache()
    k = cardkit.key(rt, "punt:11")
    cardkit._PREV[k] = (cardkit._PREV[k][0] - 10, 1118161 - 1000)
    d = ext_controlplane.collect(rt)
    assert d["punt"][0]["pps"] is not None and 90 <= d["punt"][0]["pps"] <= 110


def test_physical_real_capture_no_optics_no_poe_oversize_noted():
    d = ext_physical.collect(FakeRT())
    assert d["available"] and d["optics"] == {"present": False, "readings": []} and d["poe"]["supported"] is False
    texts = " | ".join(f["text"] for f in d["findings"])
    assert "No optics" in texts and "no PoE" in texts and "larger than its MTU" in texts and "Ready" in texts
    assert d["errors"][0]["port"] == "Ap1/0/1" and d["errors"][0]["oversize"] == 583 and not sev(d, "critical")


DOM = """ITU Channel not available (Wavelength not available),
Transceiver is internally calibrated.
++:high alarm, +:high warning, -:low warning, --:low alarm.

                                High Alarm  High Warn  Low Warn   Low Alarm
             Temperature        Threshold   Threshold  Threshold  Threshold
Port         (Celsius)          (Celsius)   (Celsius)  (Celsius)  (Celsius)
---------    -----------------  ----------  ---------  ---------  ---------
Te1/1/1      32.3               75.0        70.0       0.0        -5.0
Te1/1/2      71.0+              75.0        70.0       0.0        -5.0

                                High Alarm  High Warn  Low Warn   Low Alarm
             Optical            Threshold   Threshold  Threshold  Threshold
Port         Receive Power      (dBm)       (dBm)      (dBm)      (dBm)
---------    -----------------  ----------  ---------  ---------  ---------
Te1/1/1      -3.1               2.0         -1.0       -14.4      -18.0
Te1/1/2      -19.5--            2.0         -1.0       -14.4      -18.0
"""


def test_physical_synthetic_optics_poe_and_stack_problems():
    poe = ("Available:740.0(w)  Used:700.0(w)  Remaining:40.0(w)\n\nInterface Admin  Oper       Power   Device              Class Max\n"
           "--------- ------ ---------- ------- ------------------- ----- ----\nGi1/0/1   auto   on         15.4    Ieee PD             3     30.0\nGi1/0/2   auto   faulty     0.0     n/a                 n/a   30.0\n")
    sw = "Switch#   Role    Mac Address     Priority Version  State \n*1       Active   0000.0000.0000     15     V02     Ready\n 2       Member   0000.0000.0001     14     V02     Progressing\n"
    d = ext_physical.collect(FakeRT({"show interfaces transceiver detail": DOM, "show power inline": poe, "show switch": sw}))
    texts = [(f["severity"], f["text"]) for f in d["findings"]]
    assert any(s == "warning" and "Te1/1/2" in x for s, x in texts) and any(s == "critical" and "Te1/1/2" in x for s, x in texts)
    assert any(s == "critical" and "PoE power budget is 94.6% used" in x for s, x in texts) and any("Gi1/0/2 is faulty" in x for s, x in texts)
    assert any(s == "critical" and "Stack member 2" in x for s, x in texts)
    assert [r["level"] for r in d["optics"]["readings"] if r["port"] == "Te1/1/1"] == ["ok", "ok"]


def test_physical_crc_errors_are_flagged_and_growth_noticed():
    t1 = fixture("show_interfaces_counters_errors").replace("Gi1/0/2                0           0 ", "Gi1/0/2                0          55 ", 1)
    assert t1 != fixture("show_interfaces_counters_errors")
    rt = FakeRT({"show interfaces counters errors": t1})
    ext_physical.collect(rt)
    cardkit.reset_cache()
    t2 = t1.replace("Gi1/0/2                0          55 ", "Gi1/0/2                0         155 ", 1)
    rt.over["show interfaces counters errors"] = t2
    d = ext_physical.collect(rt)
    e = [x for x in d["errors"] if x["port"] == "Gi1/0/2"][0]
    assert e["crc"] == 155 and e["growing"] and any("Gi1/0/2" in f["text"] and "still increasing" in f["text"] for f in sev(d, "warning"))


def test_identity_real_capture_has_no_ntp_and_reads_ssh_certs_licence():
    d = ext_identity.collect(FakeRT())
    assert d["available"] and "ntp" not in d
    texts = " | ".join(f["text"] for f in d["findings"])
    assert "No TACACS+ or RADIUS" in texts and "SSH version 2.0" in texts and "No certificate expires" in texts and "not registered" in texts and "NTP" not in texts
    assert d["certs"][0]["days"] > 30


def test_identity_synthetic_cert_expiry_weak_ssh_and_dead_aaa():
    cert = ("Certificate\n  Status: Available\n  Subject:\n    cn=soon-cert\n  Validity Date: \n    start date: 13:04:29 UTC Dec 25 2020\n"
            "    end   date: 13:04:29 UTC Jan  5 2027\n  Associated Trustpoints: TP1\n")
    ssh = "SSH Enabled - version 1.99\nEncryption Algorithms:aes128-cbc,aes128-ctr\nMAC Algorithms:hmac-sha1,hmac-sha2-256\nKEX Algorithms:curve25519-sha256\nModulus Size : 1024 bits\n"
    aaa = "TACACS: id 1, priority 1, host 10.0.0.5, port 49\n   State: current DEAD, duration 30s\n"
    d = ext_identity._collect(FakeRT({"show crypto pki certificates": cert, "show ip ssh": ssh, "show aaa servers": aaa}), now=lambda: 1798200000)   # 2026-12-25
    texts = [(f["severity"], f["text"]) for f in d["findings"]]
    assert any(s == "warning" and "soon-cert" in x and "expires in" in x for s, x in texts)
    assert any(s == "critical" and "version 1.99" in x for s, x in texts) and any("weak algorithms" in x for s, x in texts)
    assert any(s == "critical" and "TACACS server 10.0.0.5 is DEAD" in x for s, x in texts)


# ---------------------------------------------------------------- findings registry
def test_findings_make_normalises_and_all_findings_concatenates():
    f = findings.make("HIGH", "a\x00b" * 200, "e\x1b[31m")
    assert f["severity"] == "critical" and len(f["text"]) <= 240 and "\x00" not in f["text"] and "\x1b" not in f["evidence"]
    assert findings.make("weird", "x")["severity"] == "info" and findings.worst([f]) == "critical"
    out = findings.all_findings(FakeRT())
    cards = {x["card"] for x in out}
    assert {"ioxapp", "l2stability", "controlplane", "physical", "identity", "qosq", "time"} <= cards
    assert all(set(x) >= {"severity", "text", "evidence", "card", "card_title"} for x in out)
    assert [x["severity"] for x in out] == sorted((x["severity"] for x in out), key=findings.RANK.get)


def test_all_findings_names_an_unreadable_card_instead_of_hiding_it():
    rt = FakeRT({c: RuntimeError("down") for c in ext_l2stability.CMDS})
    out = [x for x in findings.all_findings(rt, ids=("l2stability",))]
    assert out[0]["severity"] == "info" and "could not be read" in out[0]["text"]


# ---------------------------------------------------------------- card contract + front-end safety
def test_cards_register_and_render_into_the_page():
    reg = card_ext.registry()
    for m in CARDS + (__import__("ext_trends"),):
        assert reg[m.ID] is m and m.SECTION in card_ext.SECTIONS and f'id="ext_{m.ID}"' in card_ext.page_html() and f"{m.ID}_body" in m.HTML
    assert card_ext.problems() == []


NODE = shutil.which("node")


@pytest.mark.skipif(not NODE, reason="node not installed")
def test_rendering_escapes_all_device_text_and_the_js_parses(tmp_path):
    evil = '<img src=x onerror=alert(1)>"\''
    harness = r"""
const esc=s=>String(s==null?'':s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const out={};const mk=id=>({innerHTML:''});
globalThis.document={getElementById:id=>out[id]=out[id]||mk(id)};
const mods=JSON.parse(process.argv[2]);const evil=process.argv[3];
const walk=v=>Array.isArray(v)?v.map(walk):(v&&typeof v==='object')?Object.fromEntries(Object.entries(v).map(([k,x])=>[k,walk(x)])):(typeof v==='string'?evil:v);
let bad=[];
for(const m of mods){const f=eval('('+m.js+')');const d=walk(m.data);d.available=true;f(d);
 const h=document.getElementById(m.id+'_body').innerHTML; if(/<img/i.test(h)||/onerror=alert/.test(h.replace(/&lt;img[^]*?&gt;/g,'')))bad.push(m.id); if(!h.length)bad.push(m.id+':empty')}
console.log(JSON.stringify(bad));
"""
    import ext_trends, history
    rt = FakeRT(env={"NETCLAW_EDGE_DATA": str(tmp_path)})
    mods = []
    for m in CARDS + (ext_trends,):
        cardkit.reset_cache()
        data = m.collect(rt)
        assert data["available"], m.ID
        mods.append({"id": m.ID, "js": m.JS, "data": data})
    p = tmp_path / "h.js"
    p.write_text(harness)
    r = subprocess.run([NODE, str(p), json.dumps(mods), evil], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout.strip().splitlines()[-1]) == []


def test_js_has_no_unsafe_sinks():
    import ext_trends
    for m in CARDS + (ext_trends,):
        for bad in ("eval(", "document.write", "insertAdjacentHTML", "outerHTML", "innerHTML+=", "javascript:", "onclick", "style="):
            assert bad not in m.JS, (m.ID, bad)


# ---------------------------------------------------------------- Time card
SYNCED_STATUS = ("Clock is synchronized, stratum 3, reference is 172.31.254.2\nnominal freq is 250.0000 Hz, actual freq is 249.9989 Hz, precision is 2**10\n"
                 "clock offset is -1.5000 msec, root delay is 1.00 msec\nsystem poll interval is 6, last update was 30 sec ago.\n")
SYNCED_ASSOC = ("\n  address         ref clock       st   when   poll reach  delay  offset   disp\n"
                "*~172.31.254.2    10.0.0.1         2     12     64   377  1.000  -1.500  0.500\n"
                " * sys.peer, # selected, + candidate, - outlyer, x falseticker, ~ configured\n")   # SYNTHETIC: layout of a synced association


def _bridge_file(tmp_path, **kw):
    import json as _j
    (tmp_path / "run").mkdir(exist_ok=True)
    (tmp_path / "run" / "timebridge.json").write_text(_j.dumps({"synced": True, "offset_s": 0.4, "last_sync": 1798200000 - 30, "served": 5, "errors": 0, "last_error": None,
                                                              "bind": "172.31.254.2:123", "accuracy": "about 1 second (HTTPS Date header)", **kw}))


def test_clock_and_real_ntp_assoc_parse():
    c = D.parse_show_clock(clean("show_clock")) if False else D.parse_show_clock("show clock\n*19:46:55.307 UTC Fri Dec 25 2026\ncat9300#")
    assert c == {"epoch": 1798228015, "trusted": False}
    a = D.parse_ntp_assoc(clean("show_ntp_associations"))
    assert a[0]["poll"] == 64 and a[0]["when"] == "-" and D.parse_ntp_status(clean("show_ntp_status"))["poll_exp"] == 8
    s = D.parse_ntp_assoc(SYNCED_ASSOC)
    assert s[0]["selected"] and s[0]["configured"] and s[0]["reach"] == 255 and s[0]["offset_ms"] == -1.5


def test_time_card_real_unsynchronized_switch_with_no_bridge(tmp_path):
    rt = FakeRT({"show clock": "*19:46:55.307 UTC Fri Dec 25 2026"}, env={"NETCLAW_EDGE_DATA": str(tmp_path)})
    d = ext_time._collect(rt, now=lambda: 1798228015 + 2)
    assert d["available"] and d["ntp"]["state"] == "unsynchronized" and "none has answered" in d["ntp"]["text"] and d["skew_s"] == 2.0
    assert d["explain"].startswith("Clock is unsynchronized: logs and certificates may be wrong")
    assert [f["severity"] for f in d["findings"]][0] == "warning" and any("bridge is not running" in f["text"] for f in d["findings"])
    assert len(d["servers"]) == 3 and d["servers"][0]["reach_octal"] == "0"


def test_time_card_critical_when_unsynchronized_and_far_off(tmp_path):
    rt = FakeRT({"show clock": "*09:00:00.000 UTC Fri Dec 25 2026"}, env={"NETCLAW_EDGE_DATA": str(tmp_path)})
    d = ext_time._collect(rt, now=lambda: 1798228015)
    assert d["findings"][0]["severity"] == "critical" and abs(d["skew_s"]) > 60


def test_time_card_synced_through_the_bridge(tmp_path):
    _bridge_file(tmp_path)
    over = {"show clock": ".19:46:55.307 UTC Fri Dec 25 2026", "show ntp status": SYNCED_STATUS, "show ntp associations": SYNCED_ASSOC}
    d = ext_time._collect(FakeRT(over, env={"NETCLAW_EDGE_DATA": str(tmp_path)}), now=lambda: 1798200000)
    assert d["ntp"]["state"] == "synchronized" and d["via_bridge"] and d["ntp"]["poll_s"] == 64
    assert d["findings"][0]["severity"] == "ok" and "Border time bridge (about 1 s accuracy)" in d["findings"][0]["text"] and "about 1 s accuracy" in d["explain"]


def test_time_card_skew_flag_and_bridge_problems(tmp_path):
    _bridge_file(tmp_path, synced=False, last_error="no HTTPS source reachable")
    over = {"show clock": ".19:46:55.307 UTC Fri Dec 25 2026", "show ntp status": SYNCED_STATUS, "show ntp associations": SYNCED_ASSOC}
    d = ext_time._collect(FakeRT(over, env={"NETCLAW_EDGE_DATA": str(tmp_path)}), now=lambda: 1798228015 + 20)
    t = [(f["severity"], f["text"]) for f in d["findings"]]
    assert any(s == "warning" and "differs from the Border's by 20 s" in x for s, x in t) and any(s == "warning" and "time bridge has no good time source" in x for s, x in t)


def test_time_card_not_configured_and_unreadable(tmp_path):
    rt = FakeRT({"show ntp status": "%NTP is not enabled.", "show ntp associations": "", "show clock": "*19:46:55.307 UTC Fri Dec 25 2026"}, env={"NETCLAW_EDGE_DATA": str(tmp_path)})
    assert ext_time._collect(rt, now=lambda: 1798228015)["ntp"]["state"] == "not_configured"
    bad = FakeRT({c: RuntimeError("x") for c in ("show clock", "show ntp status", "show ntp associations")}, env={"NETCLAW_EDGE_DATA": str(tmp_path)})
    assert ext_time._collect(bad)["available"] is False


def test_viz_lists_the_time_card():
    import viz_app
    assert "time" in viz_app.EXT_IDS
