import pytest
from auth import AuthError
from eos import device, environment


@pytest.fixture
def reply(monkeypatch):
    sent = []

    def use(privilege, hostname="leaf-a"):
        def run(cfg, commands, text=False):
            sent.append(commands)
            return [{"hostname": hostname}, {"privilegeLevel": privilege}]

        monkeypatch.setattr(device, "run", run)
        return sent

    return use


@pytest.mark.parametrize("privilege,expected", [(15, 15), (14, 1), (1, 1), (None, 1)])
def test_only_level_15_becomes_approver(env, reply, privilege, expected):
    sent = reply(privilege)
    assert device.level(device.settings(environment(env), "operator", "pw")) == expected
    assert not any("enable" in c for commands in sent for c in commands)


def test_another_switch_is_refused(env, reply):
    reply(15, hostname="leaf-z")
    with pytest.raises(AuthError):
        device.level(device.settings(environment(env), "operator", "pw"))


def test_service_account_and_odd_names_never_reach_the_switch(env, reply):
    sent = reply(15)
    check = device.checker(environment(env))
    for name in ("collector", "Collector", "a b", "x;reload", ""):
        assert check(name, "pw") is None
    assert sent == []


def test_viewer_cannot_open_the_change_driver(env, reply, rejects):
    reply(1)
    rejects("privilege", device.Switch, environment(env), "viewer", "pw")
