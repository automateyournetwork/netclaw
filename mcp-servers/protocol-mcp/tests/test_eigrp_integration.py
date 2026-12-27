"""EIGRP interoperability against FRR eigrpd in Docker.

Skipped unless ``NETCLAW_EIGRP_INTEGRATION=1``.  Needs a Docker daemon, the images
``quay.io/frrouting/frr:10.2.1`` and ``python:3.12-slim``, and uses only a private
user-defined bridge network (``--cap-add NET_RAW/NET_ADMIN`` inside containers; no
host privileges).  Everything it creates is removed afterwards.
"""
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import pytest

pytestmark = pytest.mark.skipif(
    os.environ.get("NETCLAW_EIGRP_INTEGRATION") != "1" or shutil.which("docker") is None,
    reason="set NETCLAW_EIGRP_INTEGRATION=1 (requires docker) to run the FRR interop test")

ROOT = Path(__file__).resolve().parents[1]
NET, FRR, SPK = "eigrpval-net", "eigrpval-frr", "eigrpval-spk"
FRR_IMAGE, PY_IMAGE = "quay.io/frrouting/frr:10.2.1", "python:3.12-slim"
FRR_IP, SPK_IP = "10.77.0.10", "10.77.0.20"
FRR_LOOP, SPK_LOOP = "203.0.113.1/32", "192.0.2.2/32"

FRR_CONF = """frr defaults traditional
hostname frr-eigrp
!
router eigrp 100
 network 10.77.0.0/24
 network 203.0.113.1/32
exit
!
"""


def sh(*args, check=True, timeout=60):
    return subprocess.run(args, check=check, capture_output=True, text=True, timeout=timeout)


def vty(*cmds):
    argv = ["docker", "exec", FRR, "vtysh"]
    for c in cmds:
        argv += ["-c", c]
    return sh(*argv).stdout


def wait_for(pred, timeout=40, what=""):
    end = time.time() + timeout
    last = None
    while time.time() < end:
        try:
            last = pred()
            if last:
                return last
        except (FileNotFoundError, json.JSONDecodeError):
            pass
        time.sleep(1)
    raise AssertionError(f"timeout waiting for {what}")


@pytest.fixture(scope="module")
def lab():
    tmp = Path(tempfile.mkdtemp(prefix="eigrp-int-"))
    (tmp / "frr").mkdir()
    (tmp / "out").mkdir()
    for p in (tmp, tmp / "frr", tmp / "out"):
        p.chmod(0o777)
    (tmp / "frr/daemons").write_text(
        'zebra=yes\neigrpd=yes\nvtysh_enable=yes\nzebra_options="  -A 127.0.0.1 -s 90000000"\n'
        'eigrpd_options="  -A 127.0.0.1"\n')
    (tmp / "frr/vtysh.conf").write_text("service integrated-vtysh-config\n")
    (tmp / "frr/frr.conf").write_text(FRR_CONF)
    for f in (tmp / "frr").iterdir():
        f.chmod(0o666)

    def cleanup():
        sh("docker", "rm", "-f", SPK, FRR, check=False)
        sh("docker", "network", "rm", NET, check=False)

    cleanup()
    try:
        sh("docker", "network", "create", "--driver", "bridge", "--subnet", "10.77.0.0/24", NET)
        sh("docker", "run", "-d", "--name", FRR, "--network", NET, "--ip", FRR_IP,
           "--cap-add", "NET_ADMIN", "--cap-add", "NET_RAW", "--cap-add", "SYS_ADMIN",
           "-v", f"{tmp / 'frr'}:/etc/frr", FRR_IMAGE)
        wait_for(lambda: "eigrpd" in sh("docker", "exec", FRR, "ps").stdout, 30, "eigrpd")
        sh("docker", "exec", FRR, "ip", "addr", "add", FRR_LOOP, "dev", "lo")
        sh("docker", "run", "-d", "--name", SPK, "--network", NET, "--ip", SPK_IP,
           "--cap-add", "NET_RAW", "--cap-add", "NET_ADMIN",
           "-v", f"{ROOT}:/app:ro", "-v", f"{tmp / 'out'}:/out", "-w", "/app",
           "-e", "PYTHONDONTWRITEBYTECODE=1", PY_IMAGE,
           "python", "-m", "eigrp", "--asn", "100", "--interface", "eth0",
           "--originate", SPK_LOOP, "--state-file", "/out/state.json", "-v")
        yield tmp
    finally:
        if os.environ.get("NETCLAW_EIGRP_KEEP") != "1":
            cleanup()
            shutil.rmtree(tmp, ignore_errors=True)


def state(tmp):
    return json.loads((tmp / "out/state.json").read_text())


def test_adjacency_and_prefix_exchange_both_sides(lab):
    st = wait_for(lambda: (s := state(lab))["neighbors"] and
                  s["neighbors"][0]["state"] == "up" and s["routes"] and s, 45, "neighbour up + route")
    # our side
    assert st["neighbors"][0]["address"] == FRR_IP
    assert [r["prefix"] for r in st["routes"]] == [FRR_LOOP]
    assert st["routes"][0]["next_hop"] == FRR_IP
    # FRR side
    nbr = wait_for(lambda: SPK_IP in (o := vty("show ip eigrp neighbor")) and o, 20, "FRR neighbour")
    assert SPK_IP in nbr
    topo = wait_for(lambda: SPK_LOOP in (o := vty("show ip eigrp topology")) and o, 20, "FRR topology")
    assert f"via {SPK_IP}" in topo
    # the metric FRR computed from our advertisement matches ours (RD 128256 = Cisco loopback)
    assert "/128256)" in topo


def test_k_value_mismatch_drops_adjacency(lab):
    vty("configure terminal", "router eigrp 100", "metric weights 0 1 1 1 0 0")
    # (FRR's CLI applies its first number to the K1 slot on the wire: this sends K=0,1,1,1,0,0)
    try:
        wait_for(lambda: state(lab)["neighbors"] == [], 30, "adjacency dropped on K mismatch")
    finally:
        vty("configure terminal", "router eigrp 100", "no metric weights")
    wait_for(lambda: (s := state(lab))["neighbors"] and s["neighbors"][0]["state"] == "up", 45,
             "adjacency restored")


def test_speaker_shutdown_is_seen_by_frr(lab):
    wait_for(lambda: SPK_IP in vty("show ip eigrp neighbor"), 20, "FRR sees speaker")
    sh("docker", "stop", "-t", "5", SPK)          # SIGTERM -> goodbye HELLO (K-values 255)
    t0 = time.time()
    wait_for(lambda: SPK_IP not in vty("show ip eigrp neighbor"), 30, "FRR drops neighbour")
    print(f"FRR dropped the speaker {time.time() - t0:.1f}s after stop")
    sh("docker", "start", SPK)
    wait_for(lambda: (s := state(lab))["neighbors"] and s["neighbors"][0]["state"] == "up"
             and s["routes"], 45, "adjacency re-formed after speaker restart")
    wait_for(lambda: SPK_IP in vty("show ip eigrp neighbor"), 20, "FRR sees restarted speaker")


def test_peer_interface_removal_flushes_learned_routes(lab):
    """FRR 10.2.1 does not advertise a withdrawal for `no network <prefix>` (see
    docs/eigrp-speaker.md), so exercise adjacency loss instead: take EIGRP off FRR's
    link and expect the neighbour and everything learned through it to disappear.
    (Run last: FRR does not reliably re-enable the interface afterwards.)"""
    vty("configure terminal", "router eigrp 100", "no network 10.77.0.0/24")
    wait_for(lambda: (s := state(lab))["neighbors"] == [] and s["routes"] == [], 40,
             "neighbour and learned routes flushed")
