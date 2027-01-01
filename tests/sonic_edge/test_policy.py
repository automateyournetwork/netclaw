from policy import allow_read, command_key, looks_like_write, refuse_write


def test_allow_list_is_exact():
    assert allow_read(("show", "version"))
    assert command_key(("show", "platform", "summary")) == "platform"
    assert not allow_read(("show", "version", "|", "grep", "SONiC"))
    assert not allow_read(("config", "reload"))
    assert not allow_read(("show", "runningconfiguration", "all"))


def test_write_markers():
    assert looks_like_write("config vlan add 10")
    assert looks_like_write("sudo reboot")
    assert not looks_like_write("show version")


def test_refuse_write_is_read_only():
    body = refuse_write()
    assert body["ok"] is False
    assert body["mode"] == "read-only"
