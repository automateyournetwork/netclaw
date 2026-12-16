"""Selective activation in a customized installation, with the real deployment utility."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from common import ROOT


BUNDLE = ROOT / "workspace/skills/cisco-iq"
DEPLOY = ROOT / "scripts/deploy-skills.py"


def deploy(directory, *args):
    return subprocess.run([sys.executable, "-I", str(DEPLOY), "--source", str(BUNDLE),
                           "--destination", str(directory / "cisco/skills/cisco-iq"),
                           "--backups", str(directory / "backups"), *args],
                          capture_output=True, text=True, check=True).stdout


def customized(directory):
    for agent in ("border", "cisco"):
        old = directory / agent / "skills/local-only"
        old.mkdir(parents=True)
        (old / "SKILL.md").write_text("---\nname: local-only\ndescription: Synthetic local skill\n---\nLocal.\n")
        (directory / agent / "AGENTS.md").write_text("Local policy fixture.\n")
    return {"ownership": "explicit", "entries": {
        "cisco": {"workspace": str(directory / "cisco"), "skills": ["local-only"]},
        "border": {"workspace": str(directory / "border"), "skills": ["local-only"]}}}


def snapshot(directory):
    return {p.relative_to(directory): p.read_bytes() for p in directory.rglob("*") if p.is_file()}


class SelectiveUpgrade(unittest.TestCase):
    def test_selective_deploy_and_rollback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            agents = customized(root)
            config = {"agents": agents, "tools": {"deny": ["terminal"]}, "mcp": {"servers": {"other": {}}}}
            (root / "openclaw.json").write_text(json.dumps(config))
            destination = root / "cisco/skills/cisco-iq"
            before = snapshot(root)
            self.assertIn("8 files", deploy(root, "--preview"))
            self.assertEqual(before, snapshot(root))
            deploy(root)
            self.assertEqual(snapshot(destination), snapshot(BUNDLE))
            self.assertTrue(all((root / path).read_bytes() == data for path, data in before.items()))
            self.assertNotIn("cisco-iq", agents["entries"]["cisco"]["skills"])
            self.assertFalse((root / "border/skills/cisco-iq").exists())
            self.assertIn("unchanged", deploy(root))
            journal, = (root / "backups").glob("deploy-*")
            subprocess.run([sys.executable, "-I", str(DEPLOY), "--restore", str(journal)], check=True,
                           capture_output=True)
            self.assertEqual(snapshot(destination), {})
            self.assertTrue(all((root / path).read_bytes() == data for path, data in before.items()))
