"""Runtime wiring for the SNMPv3 listener and the opt-in switch-side manifest block."""
import asyncio, json, os, socket, sys
import pytest
from runtime import Runtime
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "scripts"))
import catalyst_edge as ce
from test_snmpv3 import build, SENDER, write_users, AUTHPW, PRIVPW


def free_udp():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def run(env, tmp_path, send=None):
    env = dict(NETCLAW_EDGE_DATA=str(tmp_path), SYSLOG_PORT=str(free_udp()), NETCLAW_EDGE_BIND="127.0.0.1", **env)
    async def go():
        rt = Runtime(env)
        await rt.start_listeners()
        if send:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.sendto(send, ("127.0.0.1", int(env["SNMPTRAP_PORT"]))); s.close()
            for _ in range(50):
                if rt.events.search(limit=5): break
                await asyncio.sleep(0.02)
        for t in rt._udp: t.close()
        return rt
    return asyncio.run(go())


def test_v3_listener_feeds_events_when_users_file_exists(tmp_path):
    write_users(tmp_path)
    port = free_udp()
    rt = run({"SNMPTRAP_PORT": str(port)}, tmp_path, send=build(SENDER, boots=1))
    ev = rt.events.search(limit=5)
    assert rt.snmp_note == "snmpv3" and len(ev) == 1 and ev[0]["source_feed"] == "snmp-trap" and "linkDown" in ev[0]["message"]
    assert json.loads((tmp_path / "snmpv3-engine.json").read_text())["boots"] == 1
    assert AUTHPW not in json.dumps(ev) and rt.feeds.status()["snmp-trap"]["status"] == "ok"


def test_v2c_is_not_accepted_by_default(tmp_path):
    from snmpv3 import tlv, enc_int, enc_str, enc_oid
    vb = tlv(0x30, enc_oid("1.3.6.1.6.3.1.1.4.1.0") + enc_oid("1.3.6.1.6.3.1.1.5.3"))
    v2c = tlv(0x30, enc_int(1) + enc_str(b"public") + tlv(0xA7, enc_int(1) + enc_int(0) + enc_int(0) + tlv(0x30, vb)))
    port = free_udp()
    rt = run({"SNMPTRAP_PORT": str(port)}, tmp_path, send=v2c)      # no users file, no opt-in: nothing listens
    assert rt.events.search(limit=5) == [] and rt.snmp_note.startswith("snmpv3 off")
    write_users(tmp_path)
    rt = run({"SNMPTRAP_PORT": str(free_udp())}, tmp_path)           # v3 on: v2c is dropped by the v3 receiver
    assert rt.snmpv3.handle(v2c, ("1.1.1.1", 1)) == (None, None) and rt.snmpv3.stats["dropped_version"] == 1


def test_v2c_only_with_explicit_opt_in(tmp_path):
    from snmpv3 import tlv, enc_int, enc_str, enc_oid
    vb = tlv(0x30, enc_oid("1.3.6.1.6.3.1.1.4.1.0") + enc_oid("1.3.6.1.6.3.1.1.5.3"))
    v2c = tlv(0x30, enc_int(1) + enc_str(b"public") + tlv(0xA7, enc_int(1) + enc_int(0) + enc_int(0) + tlv(0x30, vb)))
    port = free_udp()
    rt = run({"SNMPTRAP_PORT": str(port), "NETCLAW_EDGE_SNMP_V2C": "1"}, tmp_path, send=v2c)
    assert len(rt.events.search(limit=5)) == 1 and "explicitly" in rt.snmp_note


def test_world_readable_users_file_disables_v3(tmp_path):
    write_users(tmp_path, mode=0o644)
    rt = run({"SNMPTRAP_PORT": str(free_udp())}, tmp_path)
    assert rt.snmpv3 is None and rt.snmp_note.startswith("snmpv3 off")


# ---- switch-side manifest ---------------------------------------------------------------------------------------
def test_manifest_snmpv3_block_is_opt_in_with_placeholders_and_removal():
    m = {e["id"]: e for e in ce.manifest("10.10.20.182", "10.10.20.254", "h")}
    b = m["snmpv3"]
    assert b["opt_in"] is True and b["apply"] and b["remove"]
    text = "\n".join(b["apply"])
    assert "snmp-server group NETCLAW-V3 v3 priv" in text and "auth sha256 <SNMPV3_AUTH_PASSWORD>" in text and "priv aes 128 <SNMPV3_PRIV_PASSWORD>" in text
    assert "version 3 priv netclaw udp-port 162" in text and "v2c" not in text.lower() and "community" not in text.lower()
    assert any("informs" in l for l in b["apply_informs"])
    assert any(l.startswith("no snmp-server user") for l in b["remove"]) and any(l.startswith("no snmp-server group") for l in b["remove"])
    assert m["snmp"]["apply"] == []                                         # the old v2c entry still applies nothing
    assert "UNVERIFIED" in b["purpose"]


def test_render_snmpv3_substitutes_only_from_env_and_refuses_weak():
    b = {e["id"]: e for e in ce.manifest("10.10.20.182", "10.10.20.254", "h")}["snmpv3"]
    out = ce.render_snmpv3(b, {"C9K_SNMPV3_AUTH_PASSWORD": AUTHPW, "C9K_SNMPV3_PRIV_PASSWORD": PRIVPW})
    assert any(AUTHPW in l and PRIVPW in l for l in out) and not any("<SNMPV3" in l for l in out)
    assert not any(AUTHPW in l for l in json.dumps(b).split())              # the manifest itself carries no secret
    for env in ({}, {"C9K_SNMPV3_AUTH_PASSWORD": "short", "C9K_SNMPV3_PRIV_PASSWORD": PRIVPW}):
        with pytest.raises(SystemExit):
            ce.render_snmpv3(b, env)


def test_snmpv3_is_never_in_the_default_install_path():
    src = open(ce.__file__).read()
    assert 'e.get("opt_in")' in src and "a.with_snmpv3" in src
