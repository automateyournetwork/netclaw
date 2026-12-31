"""Exact, one-way compatibility for reviewed pre-manifest releases. Never migrate stored graphs."""
import json

from .graph import require

# Each row ties an old registry to its *own* onboarding code and the operations
# actually present in that release. Never accept arbitrary old or mixed source pins.
V320 = "581d7496f1aeb51c736059022f43da2de4507fb87c7c79d009d5db7d09c6cc7f"
V321 = "6170466e9482c551093509ff10bd517f6cea7d731fb92d0fa91bb098090de628"
V322 = "0b7027b27716101b8913b6f0347bc8fc42022779596a6a4e39b423ad982e61f4"
ONBOARDING = {
    V320: None,
    V321: "164c5da9daf10b587a3e692534f9a87417ff1f810a05de3a498c2eb1e9e582e6",
    V322: "3211122e59c5ead37ee5d643ce18ad78f3a5ef154b1c347620425dd9b830122d",
}
CURRENT = {
    "registry.py": "60a36d42f3e90dde72a1cda5cab87b6a199cf419e35847da53a2a2218664f9e1",
    "packs.py": "56ac1307daec5e7ec716b77cef8480d00f94570a5380692048df0a829fb1d853",
    "onboarding.py": "1ec3f334f245ef6dea4eda56b291efef80f09f125af1a7e431298a009aa44d15",
}
BASE = {"subnet-calculator.summary", "cml-admin.capacity", "cml-topology-builder.links",
        "pyats-state-compare.snapshot", "pyats-state-compare.compare", "cml-node-operations.booted",
        "pyats-routing.bgp", "pyats-network.management", "pyats-health-check.cpu", "pyats-health-check.memory",
        "pyats-health-check.version", "pyats-topology.cdp", "cml-lab-lifecycle.status"}
EXPORTS = {"network-data-analysis.rows", "result-analysis.limits"}
FLEET = {"pyats-parallel-ops.bgp", "pyats-upgrade-readiness.images", "pyats-platform-health.resources"}
ALLOWED = {V320: BASE, V321: BASE | EXPORTS, V322: BASE | EXPORTS | FLEET}
REVIEW = "Operation contracts, provider, baseline or skill changed. Review a new version."
CONDITIONAL = "compatible · CML ERROR requires review"


def _same(left, right):
    # Python treats True == 1. The saved JSON definition distinguishes them.
    return json.dumps(left, sort_keys=True, allow_nan=False) == json.dumps(right, sort_keys=True, allow_nan=False)


def check(saved, fresh):
    if _same(saved, fresh):
        return "exact"
    old = saved.get("sources", {}).get("registry.py")
    selected = {s["op"] for s in fresh["steps"][:-1]}
    require(old in ALLOWED and selected <= ALLOWED[old], REVIEW)
    sources = dict(fresh["sources"])
    required = {"registry.py", "packs.py"}
    if selected & EXPORTS:
        required.add("onboarding.py")
    require(all(sources.get(file) == CURRENT[file] for file in required), REVIEW)
    del sources["packs.py"]
    sources["registry.py"] = old
    if selected & EXPORTS:
        sources["onboarding.py"] = ONBOARDING[old]
    require(_same(saved, dict(fresh, sources=sources)), REVIEW)
    if old == V320 and "cml-lab-lifecycle.status" in selected:
        return CONDITIONAL
    return "compatible"


def guard(registry_pin, status):
    """Check the actual validated observation before either engine gets a readiness result."""
    # 321 added an alert for ERROR. Neither the former silent verdict nor a new
    # interpretation is authorized on 320. Admit only unchanged, known states.
    if registry_pin == V320:
        require(status["state"] in {"DEFINED", "STARTING", "STARTED", "STOPPING", "STOPPED", "WIPED"},
                "CML ERROR or unsupported lab state. This version predates the ERROR alert. "
                "Review a new version to include that alert.")
