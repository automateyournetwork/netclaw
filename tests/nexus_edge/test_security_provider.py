"""Security lookups retain source age, provenance and independent coverage."""

import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from nxos import answer as local_answer
from nxos import assessment, directory, federation
from nxos.answer import delegated_answer

DEPLOY = Path(__file__).resolve().parents[2] / "deploy/catalyst-edge/nexus"
NOW = 1798675200
VERSION = "10.6(2)"
IDS = ["CVE-2025-1111", "CVE-2025-2222"]


@pytest.fixture
def lab(monkeypatch):
    monkeypatch.syspath_prepend(str(DEPLOY))
    spec = importlib.util.spec_from_file_location("nexus_provider", DEPLOY / "provider.py")
    provider = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(provider)
    # Keep the Cisco module and its path local to the test.
    monkeypatch.syspath_prepend(str(provider.PSIRT))
    clock = [NOW]
    monkeypatch.setattr(
        local_answer,
        "time",
        SimpleNamespace(
            time=lambda: clock[0], strftime=local_answer.time.strftime, gmtime=local_answer.time.gmtime
        ),
    )
    monkeypatch.setattr(federation, "time", SimpleNamespace(time=lambda: clock[0]))
    monkeypatch.setattr(provider, "time", SimpleNamespace(time=lambda: clock[0], monotonic=lambda: clock[0]))
    cisco = {
        "cache": "miss",
        "outcome": "advisories_found",
        "advisory_count": 1,
        "advisories": [
            {"advisory_id": "cisco-sa-example", "cves": list(IDS), "severity": "Critical", "title": "private"}
        ],
    }
    calls = []

    def lookup(platform, release):
        calls.append((platform, release))
        return cisco

    monkeypatch.setitem(sys.modules, "server", SimpleNamespace(check_version=lookup))
    catalog = {
        "catalogVersion": "2026.12.30",
        "dateReleased": "2026-12-30T15:51:05.4745Z",
        "count": 1,
        "vulnerabilities": [{"cveID": IDS[0], "notes": "private"}],
    }
    nvd = {"vulnerabilities": [{"cve": {"id": c, "vulnStatus": "Modified"}} for c in IDS]}
    requests = []
    client = httpx.Client
    status = {"nvd": 200, "kev": 200}

    def respond(request):
        requests.append(request)
        if request.url.host == "services.nvd.nist.gov":
            assert request.url.params["cveIds"] == ",".join(IDS)
            assert request.headers["apiKey"] == "private"
            return httpx.Response(status["nvd"], json=nvd)
        assert (
            str(request.url)
            == "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"
        )
        assert not request.content and request.method == "GET"
        assert not set(request.headers).intersection(("authorization", "cookie", "apikey"))
        assert "private" not in str(request.headers) and "Leaf" not in str(request.headers)
        raw = json.dumps(catalog).encode()
        return httpx.Response(status["kev"], stream=httpx.ByteStream(raw))

    def transport(**kw):
        assert kw["trust_env"] is False and not kw.get("follow_redirects")
        return client(transport=httpx.MockTransport(respond), **kw)

    monkeypatch.setenv("NVD_API_KEY", "private")
    monkeypatch.setattr(provider, "httpx", SimpleNamespace(Client=transport, HTTPError=httpx.HTTPError))
    app = provider.Provider("Leaf")

    def check(role="cve", version=VERSION):
        return app.check(role, {"device": "Leaf", "version": version, "at": clock[0]})

    return SimpleNamespace(**locals())


def test_disk_cache_survives_process_restart_and_dates_dependent_lookups(lab):
    old = lab.check("psirt")
    assert old["observed"] == NOW
    lab.clock[0] += 7200
    lab.cisco.update(cache="hit", cache_age_seconds=7200)
    new = lab.provider.Provider("Leaf")
    for role in ("psirt", "cve"):
        answer = new.check(role, {"device": "Leaf", "version": VERSION, "at": lab.clock[0]})
        assert NOW - 1 <= answer["observed"] <= NOW
        assert not federation.result_recent({"at": lab.clock[0], "result": answer}, lab.clock[0])
        brief = assessment.report(role, answer)
        row = dict(brief, at=answer["observed"], stale=False)
        state, detail = assessment.assessment(role, row, lab.clock[0])
        assert state == "warn" and "Previous result" in detail


@pytest.mark.parametrize("age", [-1, True, None, 86400, 10**300, 4.5, "45"])
def test_invalid_cisco_age_is_never_renewed(lab, age):
    lab.cisco.update(cache="hit", cache_age_seconds=age)
    with pytest.raises(ValueError):
        lab.check()
    assert not lab.requests


def test_in_memory_cache_is_per_release_and_rejects_future_observations(lab):
    first = lab.check()
    lab.clock[0] += 300
    assert lab.check()["observed"] == first["observed"]
    assert len(lab.calls) == 1 and len(lab.requests) == 2
    assert lab.check(version="10.6(3)")["observed"] == NOW + 300
    lab.clock[0] = NOW - 50
    assert lab.check()["observed"] == NOW - 50
    assert len(lab.calls) == 3 and len(lab.requests) == 6


def test_no_cisco_refs_does_not_call_nvd_or_cisa_or_clear_risk(lab):
    lab.cisco.update(
        cache="hit", cache_age_seconds=600, advisory_count=0, advisories=[], outcome="none_published"
    )
    result = lab.check()
    assert result["state"] == "no references" and not lab.requests
    for data in (result, lab.check("psirt")):
        row = dict(assessment.report(data["member"], data), at=data["observed"], stale=False)
        assert assessment.assessment(data["member"], row, NOW)[0] == "unknown"


def test_partial_cisco_input_cannot_become_a_complete_lookup(lab):
    lab.cisco["advisories"][0]["cves"].append("invalid reference")
    assert lab.check("psirt")["truncated"] is True
    assert lab.check()["state"] == "partial"
    lab.cisco["advisories"] *= 2
    lab.cisco["advisory_count"] = 2
    with pytest.raises(ValueError):
        lab.check(version="10.6(3)")


@pytest.mark.parametrize("broken", ["nvd", "kev", "both", "duplicate", "missing"])
def test_lookups_fail_independently_and_can_recover(lab, broken):
    if broken == "both":
        lab.status.update(nvd=503, kev=503)
    elif broken == "duplicate":
        lab.nvd["vulnerabilities"].append(lab.nvd["vulnerabilities"][0])
    elif broken == "missing":
        lab.nvd["vulnerabilities"].pop(0)
    else:
        lab.status[broken] = 503
    result = lab.check()
    assert (result["state"] == "verified") == (broken == "kev")
    assert bool(result["kev"]) == (broken not in ("both", "kev"))
    if result["kev"]:
        assert result["kev"]["ids"] == [IDS[0]]
    if broken != "kev":
        assert IDS[0] in result["missing"]
    lab.status.update(nvd=200, kev=200)
    lab.nvd["vulnerabilities"] = [{"cve": {"id": c, "vulnStatus": "Modified"}} for c in IDS]
    again = lab.check()
    assert again["kev"]["checked"] == again["count"] == 2 and again["state"] == "verified"


@pytest.mark.parametrize(
    "bad", ["duplicate", "date", "future", "empty", "count", "id", "size", "redirect", "partial"]
)
def test_bad_or_unavailable_kev_catalog_is_unknown(lab, bad):
    if bad == "duplicate":
        lab.catalog["vulnerabilities"] *= 2
        lab.catalog["count"] = 2
    elif bad == "date":
        lab.catalog["dateReleased"] = "unavailable"
    elif bad == "future":
        lab.catalog["dateReleased"] = "2099-01-01T00:00:00Z"
    elif bad == "empty":
        lab.catalog.update(count=0, vulnerabilities=[])
    elif bad == "count":
        lab.catalog["count"] = True
    elif bad == "id":
        lab.catalog["vulnerabilities"][0]["cveID"] = "private"
    elif bad == "size":
        lab.catalog["padding"] = "x" * (6 * 1024 * 1024)
    else:
        lab.status["kev"] = 302 if bad == "redirect" else 206
    data = lab.check()
    assert data["count"] == 2 and data["kev"] is None
    row = dict(assessment.report("cve", data), at=NOW, stale=False)
    status, detail = assessment.assessment("cve", row, NOW)
    assert status == "warn" and "CISA KEV coverage unknown" in detail


@pytest.mark.parametrize("listed", [True, False])
def test_local_parent_and_remote_share_coverage_without_copying_source_data(lab, listed):
    if not listed:
        lab.catalog["vulnerabilities"][0]["cveID"] = "CVE-2025-3333"
    data = lab.check()
    expected = f"CISA KEV 2026-12-30 · {int(listed)} of 2 listed."
    report = assessment.report("cve", data)
    assert "private" not in json.dumps(data) and "CVE-" not in json.dumps(report)
    row = dict(report, at=NOW, stale=False)
    state, detail = assessment.assessment("cve", row, NOW)
    assert state == "warn" and expected in detail and len(detail) <= 160
    remote = directory.specialist("cve", "Leaf", json.dumps(data), NOW)
    assert remote["kev"] == report["kev"]
    jobs = [{"code": "cve", "state": "completed", "result": remote}]
    answer = delegated_answer({"enabled": True, "rows": [], "jobs": jobs}, "remote kev")
    assert expected in answer and " · verified · " not in answer
    saved = {"cve": {"at": NOW, "member": "Leaf/cve", "result": data}}
    for question in ("kev", "cisa", "known exploited", "nvd", "cve"):
        answer = federation.member_answer({"federation": {"reports": saved}}, question)
        assert expected in answer and " · verified · " not in answer
        assert (IDS[0] in answer) == listed


@pytest.mark.parametrize(
    "change",
    [
        {"date": "private"},
        {"checked": True},
        {"checked": 3},
        {"ids": [IDS[0]] * 2},
        {"ids": ["CVE-2025-9999"]},
    ],
)
def test_mismatched_or_malformed_coverage_cannot_cross_the_handoff(lab, change):
    data = lab.check()
    data["kev"].update(change)
    assert assessment.report("cve", data)["kev"] is None
    assert directory.specialist("cve", "Leaf", json.dumps(data), NOW)["kev"] is None
