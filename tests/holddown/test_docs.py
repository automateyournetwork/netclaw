import json
import re
import unittest
from pathlib import Path

from common import ROOT, holddown_enable

SKILL = "workspace/skills/holddown/SKILL.md"
DOC = "docs/HOLDDOWN.md"
SPEC = "specs/234-holddown-integration"


def text(path):
    return (ROOT / path).read_text()


class SkillTests(unittest.TestCase):
    def test_frontmatter(self):
        self.assertTrue(text(SKILL).startswith("---\nname: holddown\n"))

    def test_the_agent_is_told_not_to_approve_or_go_round(self):
        for rule in ("Only a person approves", "Never run `holddown approve`", "No other way in"):
            self.assertIn(rule, text(SKILL))


class DocTests(unittest.TestCase):
    def test_commands_match_the_script(self):
        sub = holddown_enable.build_parser()._subparsers._group_actions[0].choices
        for path in (DOC, SKILL, f"{SPEC}/quickstart.md"):
            found = re.findall(r"scripts/integrations/holddown-enable\.sh (\w+)([^\n#`]*)", text(path))
            self.assertTrue(found, path)
            for command, rest in found:
                known = {o for a in sub[command]._actions for o in a.option_strings}
                self.assertLessEqual(set(re.findall(r"--[\w-]+", rest)), known, (path, command))

    def test_registration_contract_matches_the_code(self):
        here, there = [json.loads(b)["junos-mcp"] for b in
                       re.findall(r"```json\n(.*?)```", text(f"{SPEC}/contracts/registration.md"), re.S)]
        self.assertEqual(here, holddown_enable.local_entry({}, Path("<absolute path of holddown>"), None))
        self.assertEqual(there, holddown_enable.bastion_entry(
            {"env": {}, "cwd": "/"}, "<user>@<bastion>", Path("<absolute path of the agent key>")))

    def test_one_version_pin(self):
        pins = [set(re.findall(r"holddown==([\d.]+\d)", text(p)))
                for p in (DOC, "scripts/lib/install-steps.sh", f"{SPEC}/quickstart.md")]
        self.assertEqual(len(pins[0]), 1)
        self.assertTrue(all(p == pins[0] for p in pins), pins)


class CatalogTests(unittest.TestCase):
    def test_component(self):
        cat = json.loads(text("config/components/catalog.json"))
        comp = next(c for c in cat["components"] if c["id"] == "holddown")
        self.assertEqual(comp["installer"]["function"], "component_install_holddown")
        self.assertEqual(comp["skills"], ["holddown"])
        self.assertIn("holddown", next(p for p in cat["profiles"] if p["id"] == "full")["components"])
        self.assertTrue(any(e["components"] == ["holddown"] for e in cat["externalIntegrations"]))

    def test_installer_function_only_prints(self):
        body = re.search(r"^component_install_holddown\(\) \{\n(.*?)^}", text("scripts/lib/install-steps.sh"),
                         re.M | re.S).group(1)
        for line in filter(None, map(str.strip, body.splitlines())):
            self.assertRegex(line, r"^(echo |log_(step|info|warn) |#)")
            self.assertNotRegex(line, r"\$\(|;|&&|\|\||>")


if __name__ == "__main__":
    unittest.main()
