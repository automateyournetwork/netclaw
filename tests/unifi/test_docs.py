"""Docs: Principle XI presence, the write-mode posture and no private addresses (spec 305, T044)."""
import ipaddress
import json
import re
import unittest

from common import ROOT


def _read(*parts):
    return ROOT.joinpath(*parts).read_text()


def _flat(*parts):
    """A file as one line without Markdown emphasis, code ticks or comment wrapping."""
    return re.sub(r"\s+", " ", re.sub(r"[*`]", "", _read(*parts)))


DOCS = _flat("docs", "UNIFI.md")
SKILL = _flat("workspace", "skills", "unifi-ops", "SKILL.md")
ENV = _flat(".env.example")

# A dotted quad in RFC 1918 space with its optional prefix length; three-part version strings cannot match.
PRIVATE_IPV4 = re.compile(r"(?<![\d.])(?:10\.\d+|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d+\.\d+(?!\d|\.\d)(?:/\d+)?")


def private_hosts(text):
    """Private host addresses in `text`; a CIDR range with no host bits set (10.0.0.0/8) is allowed."""
    found = []
    for address in PRIVATE_IPV4.findall(text):
        try:
            if "/" in address:
                ipaddress.ip_network(address)
                continue
        except ValueError:
            pass
        found.append(address)
    return found


class PrincipleElevenTest(unittest.TestCase):
    """Principle XI: every surface that lists integrations names UniFi with something specific."""

    def test_prose_surfaces_link_the_guide_and_name_the_skill(self):
        for path in ("README.md", "SOUL.md", "SOUL-SKILLS.md", "TOOLS.md"):
            text = _read(path)
            self.assertIn("docs/UNIFI.md", text, path)
            self.assertIn("unifi-ops", text, path)
        self.assertIn("unifi-mcp", _read("TOOLS.md"))

    def test_skill_and_guide_exist_and_name_the_server(self):
        self.assertRegex(_read("workspace", "skills", "unifi-ops", "SKILL.md"),
                         r'\A---\nname: unifi-ops\ndescription: ".*"\n')
        for text in (SKILL, DOCS):
            self.assertIn("unifi-mcp", text)

    def test_env_example_lists_every_variable_in_the_guide(self):
        names = re.findall(r"^\| `(UNIFI_[A-Z_]+)` \|", _read("docs", "UNIFI.md"), re.M)
        self.assertIn("UNIFI_WRITE_MODE", names)
        env = _read(".env.example")
        self.assertEqual([n for n in names if not re.search(rf"^# ?{n}=", env, re.M)], [])

    def test_registration(self):
        self.assertIn("unifi-mcp", json.loads(_read("config", "openclaw.json"))["mcpServers"])
        defaults = json.loads(_read("config", "mcp-env-defaults.json"))
        self.assertIn('"UNIFI_MCP_PORT": "30033"', json.dumps(defaults))

    def test_catalog_and_installer(self):
        catalog = json.loads(_read("config", "components", "catalog.json"))
        self.assertEqual([c["id"] for c in catalog["components"] if c["id"] == "unifi"], ["unifi"])
        self.assertIn('"unifi|', _read("scripts", "lib", "catalog.sh"))
        self.assertIn("component_install_unifi()", _read("scripts", "lib", "install-steps.sh"))

    def test_hud_has_a_unifi_node(self):
        self.assertIn("id: 'unifi'", _read("ui", "netclaw-visual", "server.js"))


class PostureTest(unittest.TestCase):
    def assertStated(self, pattern, *texts):
        for text in texts:
            self.assertTrue(re.search(pattern, text, re.I), f"not stated: {pattern} in {text[:40]!r}")

    def test_lab_waives_the_second_approver_only(self):
        self.assertStated(r"waives:? (only the second approver|the second approver only)", DOCS, SKILL, ENV)
        self.assertStated(r"no protected-object (feature|concept)", DOCS, SKILL)

    def test_two_person_needs_the_system_unit(self):
        self.assertStated(r"two-person[^.]{0,60}system (unit|form|service)", DOCS, SKILL)
        self.assertStated(r"migrate-system", DOCS)

    def test_the_agent_never_approves_and_the_helper_is_operator_only(self):
        self.assertStated(r"\bnever approve", DOCS, SKILL)
        self.assertStated(r"helper is operator-only\W+(the agent )?never (run|runs) it", DOCS, SKILL)

    def test_apply_is_not_atomic(self):
        self.assertStated(r"apply is not atomic", DOCS, SKILL)

    def test_direct_commit_is_one_opt_in_flag_that_never_gates_locate_or_backups(self):
        self.assertStated(r"UNIFI_ALLOW_DIRECT_COMMIT", DOCS, SKILL, ENV)
        for text in (DOCS, SKILL):
            for action in ("restart", "adopt", "upgrade", "port_action", "block", "unblock", "reconnect"):
                self.assertRegex(text, rf"\b{action}\b")
        self.assertStated(r"Not behind the flag: unifi_device_action locate.{0,80}unifi_backup_action", DOCS)
        self.assertStated(r"Production needs an approved CR first", SKILL)

    def test_agent_sites_does_not_restrict_change_sets(self):
        self.assertStated(r"UNIFI_AGENT_SITES.{0,300}does not (restrict|limit) change sets", DOCS)
        self.assertStated(r"UNIFI_AGENT_SITES.{0,80}not change sets", ENV)

    def test_the_approval_window_runs_from_staging(self):
        self.assertStated(r"UNIFI_APPROVAL_TIMEOUT_SECS\W+(default )?900( s)?\)? runs from "
                          r"(staging|the moment something is staged)", DOCS, SKILL)

    def test_private_api_is_off_in_read_only_on_in_lab_and_an_explicit_value_wins(self):
        self.assertStated(r"off in read-only(,| and) on in lab", DOCS, ENV)
        self.assertStated(r"explicit false (wins|is honoured)", DOCS)
        self.assertStated(r"off by default in read-only", SKILL)
        self.assertStated(r"on in lab unless set false", SKILL)

    def test_no_surface_still_calls_the_integration_read_only_only(self):
        """Lab and two-person exist: a stale "read-only today" line would make the agent refuse a governed change."""
        stale = re.compile(r"read-only today|read-only in this build|mode today: read-only|decline any change request|"
                           r"this build is read-only|read-only agent view", re.I)
        for name in ("README.md", "SOUL.md", "SOUL-SKILLS.md", "TOOLS.md", ".env.example", "ui/netclaw-visual/server.js"):
            for line in (ROOT / name).read_text().splitlines():
                if re.search(r"unifi", line, re.I):
                    self.assertIsNone(stale.search(line), f"{name}: {line[:120]}")

    def test_private_api_is_on_in_two_person(self):
        self.assertStated(r"on in (lab (and|or) )?two-person|on in lab/two-person", DOCS)


class NoPrivateAddressTest(unittest.TestCase):
    def test_the_scan_flags_hosts_and_allows_ranges_and_versions(self):
        sample = "10.1.2.3 192.168.77.20/24 172.16.0.9. 10.0.0.0/8 172.16.0.0/12 10.6.109 127.0.0.1"
        self.assertEqual(private_hosts(sample), ["10.1.2.3", "192.168.77.20/24", "172.16.0.9"])

    def test_docs_hold_no_private_host_address(self):
        for path in ("docs/UNIFI.md", "workspace/skills/unifi-ops/SKILL.md", "specs/305-unifi-mcp/verification.md"):
            self.assertEqual(private_hosts(_read(path)), [], path)


if __name__ == "__main__":
    unittest.main()
