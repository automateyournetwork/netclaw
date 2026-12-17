"""Offline tests for tines-mcp (spec 231): no Tines tenant needed.

A fake requests session stands in for the Tines REST API with one invented team and two invented
stories, so the real client, the switches and scope checks, the preview/confirm flow, the secret
round trip, the probe and the MCP server are exercised without any real tenant data.
"""
import asyncio
import json
import os
import re
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "mcp-servers", "tines-mcp"))
for _k in [k for k in os.environ if k.startswith("TINES_")]:
    del os.environ[_k]
BASE_ENV = {"TINES_TENANT": "example-tenant.tines.com", "TINES_API_TOKEN": "APIKEYSECRET", "TINES_TEAM_ID": "7"}
os.environ.update(BASE_ENV)

import requests  # noqa: E402

from tines_mcp import client, probe, settings, stories, tools  # noqa: E402
from tines_mcp._compat import UpstreamError  # noqa: E402

URL = "https://example-tenant.tines.com"
HOOK_SECRET = "HOOKSECRET0123456789"


def story_export(name="Interface down triage"):
    return {
        "schema_version": 18, "name": name, "description": "fixture",
        "agents": [
            {"type": "Agents::WebhookAgent", "name": "Receive alert", "guid": "g1", "disabled": False,
             "options": {"path": "netclaw-alert", "secret": HOOK_SECRET, "verbs": "post"}},
            {"type": "Agents::HTTPRequestAgent", "name": "Ask NetBox", "guid": "g2", "disabled": False,
             "options": {"url": "https://netbox.example/api/dcim/devices/?name=<<receive_alert.body.device>>",
                         "headers": {"Authorization": "Token <<CREDENTIAL.netbox>>"}}},
        ],
        "links": [{"source": 0, "receiver": 1}],
    }


class FakeResponse:
    def __init__(self, status, data=None, headers=None):
        self.status_code, self._data, self.headers = status, data, headers or {}
        self.text = json.dumps(data) if data is not None else ""
        self.content = self.text.encode()

    def json(self):
        if self._data is None:
            raise ValueError("no json")
        return self._data


class FakeSession:
    """The Tines API for one team (7) and stories 101 (team 7) and 202 (team 9). Records every request."""

    def __init__(self):
        self.headers, self.calls, self.fail = {}, [], {}
        self.stories = {
            101: {"id": 101, "name": "Interface down triage", "team_id": 7, "folder_id": None, "disabled": False,
                  "locked": False, "change_control_enabled": False, "tags": [], "edited_at": "2026-12-01T00:00:00Z"},
            202: {"id": 202, "name": "Other team story", "team_id": 9, "disabled": False, "locked": False,
                  "change_control_enabled": False},
        }
        self.exports = {101: story_export(), 202: story_export("Other team story")}

    @property
    def routes(self):
        return [(m, u[len(URL):]) for m, u, *_ in self.calls]

    def request(self, method, url, params=None, json=None, timeout=None, allow_redirects=True, headers=None):
        assert allow_redirects is False
        assert url.startswith(URL + "/")
        self.calls.append((method, url, params, json, headers))
        path = url[len(URL):]
        for needle, hit in self.fail.items():
            if needle in path:
                if isinstance(hit, Exception):
                    raise hit
                return hit
        return self.answer(method, path, params or {}, json)

    def answer(self, method, path, q, body):
        meta = {"next_page_number": None, "count": 0}
        if (method, path) == ("GET", "/api/v1/teams"):
            return FakeResponse(200, {"teams": [{"id": 7, "name": "NetOps"}, {"id": 9, "name": "SecOps"}],
                                      "meta": {**meta, "count": 2}})
        if (method, path) == ("GET", "/api/v1/folders"):
            return FakeResponse(200, {"folders": [{"id": 3, "name": "Network", "parent_folder_id": None}], "meta": meta})
        if (method, path) == ("GET", "/api/v1/stories"):
            rows = [s for s in self.stories.values() if not q.get("team_id") or s["team_id"] == q["team_id"]]
            if q.get("search"):
                rows = [s for s in rows if q["search"].lower() in s["name"].lower()]
            return FakeResponse(200, {"stories": rows[: q.get("per_page", 20)], "meta": {**meta, "count": len(rows)}})
        m = re.fullmatch(r"/api/v1/stories/(\d+)(/.*)?", path)
        if m and method == "GET":
            sid, rest = int(m.group(1)), m.group(2) or ""
            if sid not in self.stories:
                return FakeResponse(404, {"error": "not found"})
            if rest == "":
                return FakeResponse(200, dict(self.stories[sid]))
            if rest == "/export":
                return FakeResponse(200, json.loads(json.dumps(self.exports[sid])))
            if rest == "/runs":
                return FakeResponse(200, {"story_runs": [{"guid": "run-1", "duration": 2, "action_count": 2,
                                                          "event_count": 2}], "meta": meta})
            if rest == "/runs/run-1/summary":
                return FakeResponse(200, {"story_run": {"guid": "run-1", "action_count": 2}})
            if rest == "/runs/run-1":
                return FakeResponse(200, {"story_run_events": [{"id": 5001, "action_id": 11, "created_at": "t"},
                                                               {"id": 5002, "action_id": 12, "created_at": "t"}],
                                          "meta": meta})
        if (method, path) == ("GET", "/api/v1/actions"):
            return FakeResponse(200, {"agents": [{"id": 11, "name": "Receive alert", "story_id": 101},
                                                 {"id": 12, "name": "Ask NetBox", "story_id": 101}], "meta": meta})
        if (method, path) == ("GET", "/api/v1/actions/12"):
            return FakeResponse(200, {"id": 12, "story_id": 101})
        if (method, path) == ("GET", "/api/v1/events/5002"):
            return FakeResponse(200, {"id": 5002, "agent_id": 12, "payload": {"status": 200, "password": "leaked"}})
        if (method, path) == ("POST", "/api/v1/stories"):
            return FakeResponse(200, {"id": 303, **body})
        if (method, path) == ("POST", "/api/v1/stories/import"):
            return FakeResponse(200, {"id": 101 if body["mode"] == "versionReplace" else 304, "name": body["new_name"],
                                      "team_id": body["team_id"]})
        if method == "PUT" and m:
            return FakeResponse(200, {**self.stories[int(m.group(1))], **body})
        if (method, path) == ("POST", f"/webhook/netclaw-alert/{HOOK_SECRET}"):
            return FakeResponse(201, {"ok": True})
        if (method, path) == ("POST", "/api/v1/events/5002/reemit"):
            return FakeResponse(204)
        raise AssertionError(f"unexpected request {method} {path}")

    def __getattr__(self, name):   # only request() may be used
        if name in ("get", "post", "put", "delete", "patch", "head", "options", "send"):
            raise AssertionError(f"session.{name} called")
        raise AttributeError(name)


def configure(**env):
    """Apply env on top of BASE_ENV, rebuild settings and the client around a fresh fake."""
    for k in [k for k in os.environ if k.startswith("TINES_")]:
        del os.environ[k]
    os.environ.update({**BASE_ENV, **env})
    settings.get_settings.cache_clear()
    session = FakeSession()
    client.reset_client(client.Tines(session=session))
    return session


class Base(unittest.TestCase):
    env = {}

    def setUp(self):
        self.s = configure(**self.env)
        self.addCleanup(lambda: (client.reset_client(), settings.get_settings.cache_clear()))


# ---------------------------------------------------------------- client

class ClientTests(Base):
    def test_bearer_key_and_no_redirects(self):
        tools.health()
        self.assertEqual(self.s.headers["Authorization"], "Bearer APIKEYSECRET")
        self.s.fail = {"/api/v1/teams": FakeResponse(302, headers={"Location": "https://evil.example/"})}
        with self.assertRaisesRegex(UpstreamError, "redirect"):
            tools.health()

    def test_no_route_deletes_or_touches_credentials(self):
        for kind, method, path in client.ROUTES.values():
            self.assertNotEqual(method, "DELETE", path)
            self.assertNotRegex(path, r"credential|resource|record|user|audit|disable|admin")
            self.assertIn(kind, ("read", "write", "run"))
            self.assertEqual(kind == "read", method == "GET", path)

    def test_ids_are_checked_before_any_request(self):
        c = client.get_client()
        for bad in ("1/../../admin", "1?x=1", "-1", "abc", ""):
            with self.assertRaises(ValueError):
                c.call("stories.get", story_id=bad)
        with self.assertRaises(ValueError):
            c.call("webhook.secret", path="a/b", secret="s")
        self.assertEqual(self.s.calls, [])

    def test_errors_explain_without_the_key(self):
        for status, text in ((401, "TINES_API_TOKEN"), (404, "no access"), (429, "retry after 30"),
                             (422, "bad thing")):
            self.s.fail = {"/api/v1/stories/101": FakeResponse(status, {"error": "bad thing"},
                                                               headers={"Retry-After": "30"})}
            with self.assertRaises(UpstreamError) as e:
                tools.get_story(101)
            self.assertIn(text, str(e.exception))
            self.assertNotIn("APIKEYSECRET", str(e.exception))
        self.s.fail = {"/api/v1/teams": requests.exceptions.ConnectionError("APIKEYSECRET")}
        with self.assertRaises(UpstreamError) as e:
            tools.health()
        self.assertNotIn("APIKEYSECRET", str(e.exception))

    def test_tenant_must_be_https_domain(self):
        self.assertEqual(settings.tenant_url("x.tines.com/"), "https://x.tines.com")
        self.assertEqual(settings.tenant_url("https://x.tines.com/api/v1"), "https://x.tines.com")
        for bad in ("http://x.tines.com", "user@x.tines.com", "x .tines.com"):
            with self.assertRaises(ValueError):
                settings.tenant_url(bad)

    def test_missing_settings(self):
        os.environ.pop("TINES_API_TOKEN")
        with self.assertRaisesRegex(UpstreamError, "TINES_API_TOKEN"):
            client.Tines(session=FakeSession())
        os.environ["TINES_TOKEN"] = "OLDNAME"
        self.assertEqual(client.Tines(session=FakeSession()).session.headers["Authorization"], "Bearer OLDNAME")


# ---------------------------------------------------------------- read tools

class ReadTests(Base):
    def test_health_shows_switches_off_by_default(self):
        h = tools.health()
        self.assertEqual((h["writes"], h["runs"]), ("off", "off"))
        self.assertEqual(h["write_teams"], [7])
        self.assertEqual(h["teams_visible"], 2)

    def test_list_and_get(self):
        rows = tools.list_stories()["stories"]
        self.assertEqual([r["id"] for r in rows], [101])           # default team 7 only
        self.assertEqual(self.s.calls[-1][2]["team_id"], 7)
        with self.assertRaises(ValueError):
            tools.list_stories(status="DROP")
        g = tools.get_story(101)
        self.assertEqual(g["flow"]["webhooks"], ["Receive alert"])
        self.assertNotIn(HOOK_SECRET, json.dumps(g))

    def test_export_redacts_literal_secrets_only(self):
        e = tools.export_story(101)
        text = json.dumps(e)
        self.assertNotIn(HOOK_SECRET, text)
        self.assertEqual(e["redacted_values"], 1)
        self.assertIn("<<CREDENTIAL.netbox>>", text)
        self.assertIn("<<receive_alert.body.device>>", text)

    def test_runs_and_events(self):
        self.assertEqual(tools.list_runs(101)["runs"][0]["guid"], "run-1")
        r = tools.get_run(101, "run-1", include_payloads=False)
        self.assertEqual([e["action"] for e in r["events"]], ["Receive alert", "Ask NetBox"])
        ev = tools.get_event(5002)
        self.assertNotIn("leaked", json.dumps(ev))                  # secret-named payload field redacted

    def test_reads_never_write(self):
        tools.health(); tools.list_teams(include_folders=True); tools.list_stories(); tools.get_story(101)
        tools.export_story(101); tools.list_runs(101); tools.get_run(101, "run-1"); tools.get_event(5002)
        self.assertEqual({m for m, _ in self.s.routes}, {"GET"})

    def test_long_answers_are_cut(self):
        os.environ["TINES_MAX_CHARS"] = "200"
        settings.get_settings.cache_clear()
        out = tools.export_story(101)
        self.assertTrue(out["truncated"])


# ---------------------------------------------------------------- switches

class SwitchedOffTests(Base):
    def test_every_write_and_run_is_refused_before_any_request(self):
        calls = [lambda c: tools.create_story("x", confirm=c), lambda c: tools.update_story(101, {"disabled": True}, c),
                 lambda c: tools.replace_story(101, story_export(), confirm=c), lambda c: tools.run_story(101, {}, confirm=c),
                 lambda c: tools.reemit_event(5002, c)]
        for fn in calls:
            for confirm in (False, True):   # neither a preview nor confirm gets past the switch
                with self.assertRaises(client.NotAllowed):
                    fn(confirm)
        self.assertEqual(self.s.calls, [])

    def test_client_refuses_write_routes_too(self):
        with self.assertRaises(client.NotAllowed):
            client.get_client().call("stories.update", body={"disabled": True}, story_id=101)
        with self.assertRaises(client.NotAllowed):
            client.get_client().call("webhook.secret", path="netclaw-alert", secret="x")
        self.assertEqual(self.s.calls, [])


class WriteTests(Base):
    env = {"TINES_ALLOW_WRITES": "true"}

    def writes(self):
        return [r for r in self.s.routes if r[0] != "GET"]

    def test_create_previews_then_creates(self):
        p = tools.create_story("New triage", story=story_export("New triage") | {"agents": [
            {"type": "Agents::WebhookAgent", "name": "In", "guid": "n1", "options": {"path": "p", "secret": "S3CRETNEW99"}}],
            "links": []})
        self.assertTrue(p["preview"])
        self.assertNotIn("S3CRETNEW99", json.dumps(p))
        self.assertEqual(self.writes(), [])
        r = tools.create_story("Empty one", confirm=True)
        self.assertEqual(r["created"]["id"], 303)
        self.assertEqual(self.writes(), [("POST", "/api/v1/stories")])
        tools.create_story("From export", story=story_export(), confirm=True)
        body = self.s.calls[-1][3]
        self.assertEqual((body["mode"], body["team_id"], body["new_name"]), ("new", 7, "From export"))

    def test_create_refuses_other_teams_and_placeholders(self):
        with self.assertRaisesRegex(client.NotAllowed, "team 9"):
            tools.create_story("x", team_id=9, confirm=True)
        with self.assertRaisesRegex(ValueError, "nothing to restore"):
            tools.create_story("x", story=tools.export_story(101)["export"], confirm=True)
        self.assertEqual(self.writes(), [])

    def test_update_checks_fields_team_and_shows_before(self):
        p = tools.update_story(101, {"disabled": True})
        self.assertEqual(p["before"], {"disabled": False})
        for bad in ({"mode": "TEST"}, {"team_id": 9}, {"disabled": "yes"}, {"keep_events_for": 5}, {}):
            with self.assertRaises(ValueError):
                tools.update_story(101, bad, confirm=True)
        with self.assertRaises(client.NotAllowed):
            tools.update_story(202, {"disabled": True}, confirm=True)
        self.assertEqual(self.writes(), [])
        tools.update_story(101, {"disabled": True}, confirm=True)
        self.assertEqual(self.writes(), [("PUT", "/api/v1/stories/101")])
        self.assertEqual(self.s.calls[-1][3], {"disabled": True})

    def test_replace_round_trips_secrets_and_diffs(self):
        edited = tools.export_story(101)["export"]
        edited["agents"][1]["options"]["url"] = "https://netbox.example/api/dcim/interfaces/"
        p = tools.replace_story(101, edited)
        self.assertEqual(p["diff"]["changed"], [{"action": "Ask NetBox", "guid": "g2", "fields": [], "options": ["url"]}])
        self.assertNotIn(HOOK_SECRET, json.dumps(p))
        self.assertEqual(self.writes(), [])
        tools.replace_story(101, edited, confirm=True)
        body = self.s.calls[-1][3]
        self.assertEqual((body["mode"], body["new_name"], body["team_id"]), ("versionReplace", "Interface down triage", 7))
        self.assertEqual(body["data"]["agents"][0]["options"]["secret"], HOOK_SECRET)   # restored, not the placeholder

    def test_replace_refuses_locked_duplicate_name_and_unmatched_placeholder(self):
        self.s.stories[101]["locked"] = True
        with self.assertRaisesRegex(client.NotAllowed, "locked"):
            tools.replace_story(101, story_export(), confirm=True)
        self.s.stories[101]["locked"] = False
        self.s.stories[103] = {**self.s.stories[101], "id": 103}
        with self.assertRaisesRegex(ValueError, "2 stories"):
            tools.replace_story(101, story_export(), confirm=True)
        del self.s.stories[103]
        bad = story_export()
        bad["agents"].append({"type": "Agents::HTTPRequestAgent", "name": "New", "guid": "g9",
                              "options": {"token": stories.PLACEHOLDER}})
        with self.assertRaisesRegex(ValueError, "New: options.token"):
            tools.replace_story(101, bad, confirm=True)
        self.assertEqual(self.writes(), [])

    def test_change_control_goes_to_a_draft(self):
        self.s.stories[101]["change_control_enabled"] = True
        out = tools.replace_story(101, story_export(), confirm=True)
        self.assertEqual(self.s.calls[-1][3]["draft_name"], "NetClaw edit")
        self.assertIn("change request", out["note"])

    def test_writes_do_not_enable_runs(self):
        with self.assertRaises(client.NotAllowed):
            tools.run_story(101, {}, confirm=True)


class RunTests(Base):
    env = {"TINES_ALLOW_RUN": "true"}

    def test_run_previews_then_posts_to_the_webhook_without_the_api_key(self):
        p = tools.run_story(101, {"device": "edge-1"})
        self.assertTrue(p["preview"])
        self.assertNotIn(HOOK_SECRET, json.dumps(p))
        self.assertFalse(any(m == "POST" for m, _ in self.s.routes))
        r = tools.run_story(101, {"device": "edge-1"}, confirm=True)
        self.assertTrue(r["sent"])
        method, url, _, body, headers = self.s.calls[-1]
        self.assertEqual((method, url), ("POST", f"{URL}/webhook/netclaw-alert/{HOOK_SECRET}"))
        self.assertEqual(body, {"device": "edge-1"})
        self.assertIsNone(headers["Authorization"])                 # the API key is not sent to a webhook

    def test_run_scope(self):
        with self.assertRaises(client.NotAllowed):
            tools.run_story(202, {}, confirm=True)                     # team 9 not allowed
        self.s.stories[101]["disabled"] = True
        with self.assertRaisesRegex(client.NotAllowed, "disabled"):
            tools.run_story(101, {}, confirm=True)
        self.s.stories[101]["disabled"] = False
        os.environ["TINES_RUN_STORY_IDS"] = "999"
        settings.get_settings.cache_clear()
        with self.assertRaisesRegex(client.NotAllowed, "TINES_RUN_STORY_IDS"):
            tools.run_story(101, {}, confirm=True)
        self.assertFalse(any(m == "POST" for m, _ in self.s.routes))

    def test_story_without_webhook_or_several(self):
        self.s.exports[101]["agents"] = self.s.exports[101]["agents"][1:]
        self.s.exports[101]["links"] = []
        with self.assertRaisesRegex(LookupError, "no enabled webhook"):
            tools.run_story(101, {}, confirm=True)
        self.s.exports[101] = story_export()
        self.s.exports[101]["agents"].append({**story_export()["agents"][0], "name": "Second", "guid": "g3"})
        with self.assertRaisesRegex(LookupError, "several"):
            tools.run_story(101, {}, confirm=True)
        tools.run_story(101, {}, webhook="Receive alert", confirm=True)

    def test_reemit(self):
        self.assertTrue(tools.reemit_event(5002)["preview"])
        tools.reemit_event(5002, confirm=True)
        self.assertEqual(self.s.routes[-1], ("POST", "/api/v1/events/5002/reemit"))

    def test_runs_do_not_enable_writes(self):
        with self.assertRaises(client.NotAllowed):
            tools.update_story(101, {"disabled": True}, confirm=True)


# ---------------------------------------------------------------- settings and probe

class SettingsTests(unittest.TestCase):
    def tearDown(self):
        configure()
        client.reset_client()

    def test_defaults_and_lists(self):
        configure()
        s = settings.get_settings()
        self.assertFalse(s.allow_writes or s.allow_run)
        self.assertEqual(s.write_teams(), (7,))
        configure(TINES_ALLOWED_TEAM_IDS="7, 9", TINES_ALLOW_WRITES="TRUE")
        self.assertEqual(settings.get_settings().write_teams(), (7, 9))
        self.assertTrue(settings.get_settings().allow_writes)
        os.environ["TINES_ALLOWED_TEAM_IDS"] = "7,abc"
        settings.get_settings.cache_clear()
        with self.assertRaises(ValueError):
            settings.get_settings()


class ProbeTests(Base):
    def test_probe_reads_only_and_leaks_nothing(self):
        r = probe.probe()
        self.assertTrue(all(a["ok"] for a in r["apis"].values()), r)
        self.assertEqual({m for m, _ in self.s.routes}, {"GET"})
        text = json.dumps(r)
        for secret in ("APIKEYSECRET", HOOK_SECRET, "Interface down triage"):
            self.assertNotIn(secret, text)

    def test_probe_exit_code(self):
        with mock.patch("sys.stdout"):
            self.assertEqual(probe.main([]), 0)
        self.s.fail = {"/api/v1/teams": FakeResponse(401)}
        with mock.patch("sys.stdout"):
            self.assertEqual(probe.main([]), 1)


# ---------------------------------------------------------------- MCP server

SERVER_TOOLS = {"tines_health", "tines_list_teams", "tines_list_stories", "tines_get_story", "tines_export_story",
                "tines_list_runs", "tines_get_run", "tines_get_event", "tines_create_story", "tines_update_story",
                "tines_replace_story", "tines_run_story", "tines_reemit_event"}
READ_TOOLS = {t for t in SERVER_TOOLS if t.split("_")[1] in ("health", "list", "get", "export")}


def _server():
    import importlib
    sys.path.insert(0, os.path.join(ROOT, "mcp-servers", "tines-mcp"))
    return importlib.import_module("server").mcp


class ServerTests(Base):
    async def _with_client(self, fn):
        from fastmcp import Client
        async with Client(_server()) as c:
            return await fn(c)

    def call(self, fn):
        return asyncio.run(self._with_client(fn))

    def test_tools_and_annotations(self):
        listed = self.call(lambda c: c.list_tools())
        self.assertEqual({t.name for t in listed}, SERVER_TOOLS)
        for t in listed:
            self.assertEqual(t.annotations.read_only_hint, t.name in READ_TOOLS, t.name)
            if t.name not in READ_TOOLS:
                self.assertIn("confirm", t.input_schema["properties"], t.name)
                self.assertIs(t.input_schema["properties"]["confirm"].get("default"), False, t.name)

    def test_manifest_within_ceiling(self):
        listed = self.call(lambda c: c.list_tools())
        manifest = json.dumps([t.model_dump(exclude_none=True) for t in listed])
        self.assertLess(len(manifest) / 4, 5000, f"about {len(manifest) // 4} tokens")   # NetClaw's 5,000-token ceiling

    def test_calls_answer_and_errors_are_tool_errors_without_the_key(self):
        r = self.call(lambda c: c.call_tool("tines_health", {}))
        self.assertFalse(r.is_error)
        self.assertEqual(json.loads(r.content[0].text)["writes"], "off")
        r = self.call(lambda c: c.call_tool("tines_update_story", {"story_id": 101, "changes": {"disabled": True},
                                                                   "confirm": True}, raise_on_error=False))
        self.assertTrue(r.is_error)
        self.assertIn("TINES_ALLOW_WRITES", r.content[0].text)
        self.s.fail = {"/api/v1/teams": FakeResponse(401)}
        r = self.call(lambda c: c.call_tool("tines_health", {}, raise_on_error=False))
        self.assertTrue(r.is_error)
        self.assertNotIn("APIKEYSECRET", r.content[0].text)


if __name__ == "__main__":
    unittest.main()
