import json
import re
import unittest

from common import ROOT, navigator_enable

TEXT = lambda p: (ROOT / p).read_text()
SKILL = "workspace/skills/navigator/SKILL.md"
DOC = "docs/NAVIGATOR.md"


class SkillTests(unittest.TestCase):
    def test_frontmatter(self):
        t = TEXT(SKILL)
        self.assertTrue(t.startswith("---\nname: navigator\n"))
        self.assertIn("requires:\n      - navigator\n", t)

    def test_skill_has_no_approval_path(self):
        t = TEXT(SKILL)
        self.assertIn("Only a person approves", t)
        self.assertIn("Never ask the user for an approval code", t)
        # The agent is never told to run an approval or to call another server on the same devices.
        for bad in (r"change action=approve", r"rudder-approve", r"push-approve", r"apply_config",
                    r"approved_by"):
            self.assertNotRegex(t, bad)

    def test_skill_actions_exist_in_the_contract(self):
        t = TEXT(SKILL)
        actions = set(re.findall(r"\bchange action=(\w+)", t))
        self.assertTrue(actions <= {"propose", "schedule", "status", "apply", "cancel", "list", "investigate"},
                        actions)
        self.assertTrue(set(re.findall(r"\bdevice action=(\w+)", t)) <= {"read", "facts", "compare"})
        self.assertTrue(set(re.findall(r"\binventory action=(\w+)", t)) <= {"list", "show", "query", "platforms"})


class DocTests(unittest.TestCase):
    def test_doc_commands_match_the_script(self):
        t = TEXT(DOC) + TEXT(SKILL)
        sub = {a.dest: a for a in navigator_enable.build_parser()._subparsers._group_actions}["cmd"].choices
        for m in re.finditer(r"scripts/integrations/navigator-enable\.sh (\w+)((?: --[\w-]+)*)", t):
            self.assertIn(m.group(1), sub, m.group(0))
            opts = {o for a in sub[m.group(1)]._actions for o in a.option_strings}
            for flag in re.findall(r"--[\w-]+", m.group(2)):
                self.assertIn(flag, opts, m.group(0))

    def test_registration_contract_matches_code(self):
        contract = TEXT("specs/204-navigator-integration/contracts/registration.md")
        block = json.loads(re.search(r"```json\n(.*?)```", contract, re.S).group(1))
        reg = navigator_enable.registration(ROOT / "x", ROOT / "y")
        self.assertEqual(set(block["navigator"]), set(reg))
        self.assertEqual(set(block["navigator"]["env"]), set(reg["env"]))

    def test_pinned_version_is_the_same_everywhere(self):
        pins = set(re.findall(r"--version (\d+\.\d+\.\d+)", TEXT(DOC) + TEXT("scripts/lib/install-steps.sh")))
        self.assertEqual(len(pins), 1, pins)

    def test_production_goes_through_approval(self):
        for p in (DOC, SKILL):
            self.assertIn("PRODUCTION", TEXT(p))
            self.assertNotIn("refused unless the host", TEXT(p), p)

    def test_catalog_entry(self):
        cat = json.loads(TEXT("config/components/catalog.json"))
        comp = next(c for c in cat["components"] if c["id"] == "navigator")
        self.assertEqual(comp["installer"]["function"], "component_install_navigator")
        self.assertEqual(comp["skills"], ["navigator"])
        self.assertIn("navigator", next(p for p in cat["profiles"] if p["id"] == "full")["components"])
        self.assertTrue(any(e["components"] == ["navigator"] for e in cat["externalIntegrations"]))

    def test_installer_function_installs_nothing(self):
        src = TEXT("scripts/lib/install-steps.sh")
        body = re.search(r"^component_install_navigator\(\) \{.*?^}", src, re.M | re.S).group(0)
        # Only printed instructions: every line that runs is echo / log_* (the text may show commands).
        run_lines = [ln.strip() for ln in body.splitlines()[1:-1]
                     if ln.strip() and not re.match(r"(echo |log_(step|info|warn) |#)", ln.strip())]
        self.assertEqual(run_lines, [])
        for bad in ("_set_env_var", "netclaw_pip_install", "git clone"):
            self.assertNotIn(bad, body)


if __name__ == "__main__":
    unittest.main()
