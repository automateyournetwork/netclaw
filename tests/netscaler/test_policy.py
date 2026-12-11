"""ns_policy: the allow-list is the enforcement point, so every class is pinned here."""
import pytest

from ns_policy import DENIED, READ, WRITE, PolicyError, classify, read_arguments, write_arguments

READS = ["lbvserver_get", "lbvserver_stat_get", "service_get", "servicegroup_get", "hanode_get",
         "hanode_stat_get", "sslcertkey_get", "system_stat_get", "systemcpu_stat_get", "systemmemory_stat_get",
         "vpnvserver_get", "aaa_stat_get", "aaasession_get", "lbvserver_service_binding_get",
         "servicegroup_servicegroupmember_binding_get", "nsversion_get", "ns_get_features", "ns_get_modes"]
WRITES = ["lbvserver_add", "lbvserver_update", "lbvserver_delete", "servicegroup_servicegroupmember_binding_add",
          "sslcertkey_update", "service_delete", "ns_save_config", "ns_enable_features", "ns_disable_modes"]
DENIES = ["ns_reboot", "ns_clear_config", "ns_force_ha_failover", "ns_force_ha_sync", "ns_stat_get",
          "systemuser_add", "systemuser_get", "systemcmdpolicy_get", "systemcmdpolicy_add",
          "systemuser_systemcmdpolicy_binding_add", "systemfile_get", "systembackup_get", "systemkek_get",
          "nsrunningconfig_get", "nssavedconfig_get", "sslkeyfile_get", "sslcertfile_get", "nstrace_get",
          "ping_get", "traceroute_get", "cloudcredential_get", "hanode_update", "hafailover_add",
          "nsip_add", "route_delete", "auditsyslogpolicy_add", "lbvserver_stat_add", "nsconfig_update",
          "shell", "lbvserver_enable", "LBVSERVER_GET", "lbvserver_get;rm", "../config_get", "", None, 7,
          "x" * 120]


@pytest.mark.parametrize("name", READS)
def test_reads_are_allowed(name):
    assert classify(name).kind == READ


@pytest.mark.parametrize("name", WRITES)
def test_writes_are_gated_not_allowed(name):
    assert classify(name).kind == WRITE


@pytest.mark.parametrize("name", DENIES)
def test_denied_never_run(name):
    assert classify(name).kind == DENIED


@pytest.mark.parametrize("value", ["a&action=enable", "x?y", "a/b", "a#b", "100%", "a\\b", "a\nb", "q'", 'q"',
                                   "x" * 201])
def test_read_argument_injection_is_refused(value):
    with pytest.raises(PolicyError):
        read_arguments(name=value)
    with pytest.raises(PolicyError):
        read_arguments(filter_expr=value)


def test_read_arguments_keep_nitro_syntax():
    assert read_arguments("web_lb", "name,curstate", "curstate:DOWN", "") == {
        "name": "web_lb", "attrs": "name,curstate", "filter_expr": "curstate:DOWN"}


@pytest.mark.parametrize("payload", [{}, [], {"Name": "x"}, {"name": True}, {"name": None},
                                     {"name": "a\nb"}, {"name": {"nested": 1}}, {f"k{i}": "v" for i in range(65)}])
def test_write_payload_bounds(payload):
    with pytest.raises(PolicyError):
        write_arguments(payload)


def test_write_payload_accepts_flat_nitro_object():
    assert write_arguments({"name": "new_lb", "servicetype": "HTTP", "port": 80, "ipv46": "10.0.0.5"})["port"] == 80


def test_every_upstream_service_tool_is_classified_explicitly():
    # The twelve ns_* tools shipped in the pinned upstream catalogue.
    shipped = ["ns_save_config", "ns_clear_config", "ns_reboot", "ns_get_features", "ns_enable_features",
               "ns_disable_features", "ns_get_modes", "ns_enable_modes", "ns_disable_modes", "ns_force_ha_sync",
               "ns_force_ha_failover", "ns_stat_get"]
    kinds = {name: classify(name).kind for name in shipped}
    assert {n for n, k in kinds.items() if k == READ} == {"ns_get_features", "ns_get_modes"}
    assert kinds["ns_reboot"] == kinds["ns_clear_config"] == kinds["ns_force_ha_failover"] == DENIED
