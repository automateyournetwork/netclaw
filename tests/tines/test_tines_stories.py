"""Offline tests for tines_mcp.stories (spec 231): export redaction, secret restore, diff, shape checks."""
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "mcp-servers", "tines-mcp"))

from tines_mcp import stories  # noqa: E402

P = stories.PLACEHOLDER


def export():
    return {
        "name": "Interface down triage", "description": "fixture",
        "agents": [
            {"type": "Agents::WebhookAgent", "name": "Receive alert", "guid": "g1", "disabled": False,
             "options": {"path": "netclaw-alert", "secret": "WEBHOOKSECRET123", "verbs": "post"}},
            {"type": "Agents::HTTPRequestAgent", "name": "Ask NetBox", "guid": "g2",
             "options": {"url": "https://netbox.example/api/", "method": "get",
                         "headers": {"Authorization": "Token <<CREDENTIAL.netbox>>", "x-api-key": "LITERALKEY999"},
                         "password": "<<CREDENTIAL.netbox_pw>>"}},
        ],
        "links": [{"source": 0, "receiver": 1}],
    }


class RedactTests(unittest.TestCase):
    def test_literal_secrets_are_replaced_references_are_kept(self):
        out, n = stories.redact_export(export())
        self.assertEqual(n, 2)
        self.assertEqual(out["agents"][0]["options"]["secret"], P)
        self.assertEqual(out["agents"][1]["options"]["headers"]["x-api-key"], P)
        self.assertEqual(out["agents"][1]["options"]["password"], "<<CREDENTIAL.netbox_pw>>")
        self.assertEqual(out["agents"][0]["options"]["path"], "netclaw-alert")
        self.assertNotIn("WEBHOOKSECRET123", repr(out))
        self.assertNotIn("LITERALKEY999", repr(out))

    def test_the_original_is_not_changed(self):
        data = export()
        stories.redact_export(data)
        self.assertEqual(data["agents"][0]["options"]["secret"], "WEBHOOKSECRET123")


class RestoreTests(unittest.TestCase):
    def test_placeholders_are_filled_from_the_current_story(self):
        redacted, _ = stories.redact_export(export())
        redacted["agents"][1]["options"]["url"] = "https://netbox.example/api/dcim/"
        out = stories.restore_secrets(redacted, export())
        self.assertEqual(out["agents"][0]["options"]["secret"], "WEBHOOKSECRET123")
        self.assertEqual(out["agents"][1]["options"]["headers"]["x-api-key"], "LITERALKEY999")
        self.assertEqual(out["agents"][1]["options"]["url"], "https://netbox.example/api/dcim/")

    def test_a_placeholder_with_no_original_is_refused(self):
        redacted, _ = stories.redact_export(export())
        redacted["agents"].append({"type": "Agents::HTTPRequestAgent", "name": "New", "guid": "g9",
                                   "options": {"token": P}})
        with self.assertRaisesRegex(ValueError, "New: options.token"):
            stories.restore_secrets(redacted, export())

    def test_a_placeholder_outside_options_is_refused(self):
        redacted, _ = stories.redact_export(export())
        redacted["description"] = P
        with self.assertRaisesRegex(ValueError, "outside action options"):
            stories.restore_secrets(redacted, export())


class ShapeAndDiffTests(unittest.TestCase):
    def test_check_export(self):
        stories.check_export(export())
        for bad in ([], {"agents": []}, {"agents": [{"type": "x"}]},
                    {"agents": [{"type": "Agents::EventTransformationAgent"}], "links": [{"source": 0, "receiver": 4}]}):
            with self.assertRaises(ValueError):
                stories.check_export(bad)

    def test_diff_names_added_removed_and_changed_options(self):
        new = export()
        new["agents"][1]["options"]["url"] = "https://other.example/"
        new["agents"][0]["disabled"] = True
        new["agents"].append({"type": "Agents::EventTransformationAgent", "name": "Shape", "guid": "g3", "options": {}})
        d = stories.diff(export(), new)
        self.assertEqual(d["added"], ["Shape"])
        self.assertEqual(d["removed"], [])
        by = {c["guid"]: c for c in d["changed"]}
        self.assertEqual(by["g2"]["options"], ["url"])
        self.assertEqual(by["g1"]["fields"], ["disabled"])

    def test_summary_and_webhooks(self):
        s = stories.summary(export())
        self.assertEqual(s["webhooks"], ["Receive alert"])
        self.assertEqual(s["links"], [{"from": "Receive alert", "to": "Ask NetBox"}])
        self.assertNotIn("WEBHOOKSECRET123", repr(s))
        self.assertEqual(stories.webhooks(export())[0]["secret"], "WEBHOOKSECRET123")


if __name__ == "__main__":
    unittest.main()
