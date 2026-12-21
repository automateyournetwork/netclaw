"""Docs: the proxmox-ops skill delegates audit and change-request handling by reference (spec 286, T028)."""
import importlib.util
import re
import unittest

from common import ROOT

SKILLS = ROOT / "workspace" / "skills"
SKILL = (SKILLS / "proxmox-ops" / "SKILL.md").read_text()


class SkillReferencesTest(unittest.TestCase):
    def test_skill_references_gait_and_servicenow_skills_that_exist(self):
        for name in ("gait-session-tracking", "servicenow-change-workflow"):
            self.assertIn(f"`{name}`", SKILL)
            self.assertTrue((SKILLS / name / "SKILL.md").is_file(), name)

    def test_servicenow_steps_are_referenced_not_copied(self):
        self.assertNotIn("list_incidents", SKILL)
        self.assertNotIn("create_change_request", SKILL)

    def test_frontmatter_description_is_a_quoted_single_line(self):
        self.assertRegex(SKILL, re.compile(r'\A---\nname: proxmox-ops\ndescription: ".*"\n', re.S))

    def test_every_read_tool_is_named_in_the_docs_and_the_skill(self):
        spec = importlib.util.spec_from_file_location("proxmox_enable", ROOT / "scripts" / "proxmox_enable.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        self.assertEqual(len(module.READ_TOOLS), 36)
        for name, text in (("skill", SKILL), ("docs", (ROOT / "docs" / "PROXMOX.md").read_text())):
            self.assertEqual([t for t in module.READ_TOOLS if f"`{t}`" not in text], [], name)

    def test_direct_commit_switch_tools_and_refusal_are_documented(self):
        spec = importlib.util.spec_from_file_location("proxmox_enable", ROOT / "scripts" / "proxmox_enable.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        docs = (ROOT / "docs" / "PROXMOX.md").read_text()
        for name, text in (("skill", SKILL), ("docs", docs)):
            self.assertEqual([t for t in module.DIRECT_TOOLS if f"`{t}`" not in text], [], name)
            self.assertIn("PROXMOX_ALLOW_DIRECT_COMMIT", text)
            self.assertIn("--allow-direct-commit", text)
        self.assertIn("direct-commit tools are disabled on this server", SKILL)
        for text in (SKILL, docs, (ROOT / "specs" / "286-proxmox-mcp" / "data-model.md").read_text()):
            self.assertIn("`create_snapshot`", text)
            self.assertIn("`stop_task`", text)
            self.assertIn("PROXMOX_AGENT_GUESTS", text)
        for text in (SKILL, docs):
            self.assertIn("allows", text)
            self.assertIn("`stop` or `suspend` mode", text)
        for rule in ("change request", "GAIT"):
            self.assertIn(rule, SKILL + docs)

    def test_narrowing_the_guest_selector_is_documented_as_narrowing_reads(self):
        self.assertIn("guest-level reads", SKILL)
        self.assertIn("guest-level reads", (ROOT / "docs" / "PROXMOX.md").read_text())


if __name__ == "__main__":
    unittest.main()
