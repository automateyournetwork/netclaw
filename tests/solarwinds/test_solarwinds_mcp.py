"""Offline tests for solarwinds-mcp (spec 229): no SolarWinds needed.

A fake requests session stands in for the SWIS JSON API and answers with small synthetic rows (names
are invented; 192.0.2.0/24 is a documentation range), so the real client, the guard, the tools, the
probe and the MCP server are exercised without any real node data.
"""
import asyncio
import base64
import hashlib
import json
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

import requests

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SERVER_DIR = os.path.join(ROOT, "mcp-servers", "solarwinds-mcp")
sys.path.insert(0, SERVER_DIR)
for _k in [k for k in os.environ if k.startswith("SOLARWINDS_")]:
    del os.environ[_k]
os.environ.update({"SOLARWINDS_HOST": "orion.test", "SOLARWINDS_USERNAME": "'EXAMPLE\\svc-test'",
                   "SOLARWINDS_PASSWORD": "SECRETPASS", "SOLARWINDS_CA_BUNDLE": "/certs/swis.pem"})

from solarwinds_mcp import guard, probe, settings, swis, tools  # noqa: E402
from solarwinds_mcp._compat import UpstreamError  # noqa: E402

MAX = 5000
QUERY_URL = "https://orion.test:17774/SolarWinds/InformationService/v3/Json/Query"


def q(swql, limit=501, maximum=MAX):
    return guard.check_query(swql, limit, maximum)


# ---------------------------------------------------------------- guard (no network at all)

class AllowedTests(unittest.TestCase):
    def test_plain_selects_pass_unchanged_when_they_have_top(self):
        for swql in (
            "SELECT TOP 10 Caption, IPAddress FROM Orion.Nodes",
            "select top 10 n.Caption from Orion.Nodes n where n.Status = 2 order by n.Caption",
            "SELECT TOP 5 n.Caption, i.Name, i.InPercentUtil FROM Orion.Nodes n "
            "INNER JOIN Orion.NPM.Interfaces i ON i.NodeID = n.NodeID WHERE i.InPercentUtil >= @pct",
            "SELECT TOP 1 COUNT(*) AS Total FROM Orion.Nodes",
            "SELECT TOP 20 Vendor, COUNT(NodeID) AS N FROM Orion.Nodes GROUP BY Vendor HAVING COUNT(NodeID) > 1",
            "SELECT TOP 50 e.EventTime, ToLocal(e.EventTime) AS LocalTime, e.Message FROM Orion.Events e "
            "WHERE e.EventTime >= @start AND e.Message LIKE '%down%'",
            "SELECT TOP 10 n.Caption, n.CustomProperties.City FROM Orion.Nodes n",
            "SELECT TOP 10 Speed * 8 / 1000 AS Kbps, (InBandwidth + OutBandwidth) * 2 AS Both FROM Orion.NPM.Interfaces",
            "SELECT TOP 10 [Caption], [n].[IPAddress] FROM [Orion.Nodes] n",
            "SELECT TOP 5000 NodeID FROM Orion.Nodes",
            "SELECT TOP 10 FullName FROM Metadata.Entity WHERE FullName LIKE '%Credential%'",   # only a string
            "SELECT TOP 3 Caption FROM Orion.Nodes WHERE Caption = 'it''s; -- /* not a comment */ DELETE'",
            "SELECT TOP 3 Name, IsKey FROM Metadata.Property WHERE EntityName = @name",
            "SELECT TOP 10 AccountID, AuditEventMessage FROM Orion.AuditingEvents",
            "SELECT TOP 3 Caption FROM Orion.Nodes WHERE NodeID IN (SELECT NodeID FROM Orion.NPM.Interfaces)",
        ):
            self.assertEqual(q(swql), swql, swql)
            self.assertEqual(guard.check(swql), swql)

    def test_top_is_written_in_when_missing(self):
        self.assertEqual(q("SELECT Caption FROM Orion.Nodes"), "SELECT TOP 501 Caption FROM Orion.Nodes")
        self.assertEqual(q("  select\n Caption from Orion.Nodes", limit=11), "  select TOP 11\n Caption from Orion.Nodes")
        self.assertEqual(q("SELECT DISTINCT Vendor FROM Orion.Nodes", limit=7),
                         "SELECT DISTINCT TOP 7 Vendor FROM Orion.Nodes")
        # the inner SELECT is left alone; only the outer one needs the limit
        self.assertEqual(q("SELECT Caption FROM Orion.Nodes WHERE NodeID IN (SELECT NodeID FROM Orion.NPM.Interfaces)",
                           limit=3),
                         "SELECT TOP 3 Caption FROM Orion.Nodes WHERE NodeID IN (SELECT NodeID FROM Orion.NPM.Interfaces)")
        # each side of a UNION gets one
        self.assertEqual(q("SELECT Caption FROM Orion.Nodes UNION ALL (SELECT Caption FROM Orion.Nodes) "
                           "UNION SELECT TOP 2 Name FROM Orion.NPM.Interfaces", limit=9),
                         "SELECT TOP 9 Caption FROM Orion.Nodes UNION ALL (SELECT Caption FROM Orion.Nodes) "
                         "UNION SELECT TOP 2 Name FROM Orion.NPM.Interfaces")

    def test_top_over_the_maximum_is_refused(self):
        for swql in ("SELECT TOP 5001 Caption FROM Orion.Nodes", "SELECT TOP 999999999 Caption FROM Orion.Nodes",
                     "SELECT TOP 0 Caption FROM Orion.Nodes", "SELECT TOP 50 PERCENT Caption FROM Orion.Nodes",
                     "SELECT TOP (10) Caption FROM Orion.Nodes", "SELECT TOP @n Caption FROM Orion.Nodes",
                     "SELECT TOP 1.5 Caption FROM Orion.Nodes",
                     "SELECT TOP 5 Caption FROM Orion.Nodes UNION ALL SELECT TOP 6000 Caption FROM Orion.Nodes",
                     "SELECT DISTINCT TOP 9000 Caption FROM Orion.Nodes", "SELECT TOP 9000 DISTINCT Caption FROM Orion.Nodes"):
            with self.assertRaises(guard.GuardError, msg=swql):
                q(swql)
        self.assertEqual(q("SELECT TOP 20 Caption FROM Orion.Nodes", maximum=20), "SELECT TOP 20 Caption FROM Orion.Nodes")
        with self.assertRaises(guard.GuardError):
            q("SELECT TOP 21 Caption FROM Orion.Nodes", maximum=20)


class RefusalTests(unittest.TestCase):
    def refused(self, swql, text=None):
        for fn in (guard.check, q):   # the client's own check and the caller's check both refuse
            with self.assertRaises(guard.GuardError, msg=swql) as ctx:
                fn(swql)
            if text:
                self.assertIn(text, str(ctx.exception), swql)

    def test_only_select(self):
        for swql in ("", "   ", "UPDATE Orion.Nodes SET Caption = 'x'", "DELETE FROM Orion.Nodes",
                     "INSERT INTO Orion.Nodes (Caption) VALUES ('x')", "INVOKE Orion.Nodes.Unmanage",
                     "EXEC sp_who", "WITH x AS (SELECT 1) SELECT 1", "(SELECT TOP 1 Caption FROM Orion.Nodes)",
                     "DROP TABLE Nodes", "CREATE Orion.Nodes", "EXPLAIN SELECT 1", "Orion.Nodes"):
            self.refused(swql)
        for bad in (None, 5, ["SELECT 1"], b"SELECT 1"):
            with self.assertRaises(guard.GuardError):
                guard.check(bad)

    def test_one_statement(self):
        for swql in ("SELECT TOP 1 Caption FROM Orion.Nodes; DELETE FROM Orion.Nodes",
                     "SELECT TOP 1 Caption FROM Orion.Nodes;", ";SELECT 1",
                     "SELECT TOP 1 Caption FROM Orion.Nodes ; SELECT TOP 1 Caption FROM Orion.Nodes"):
            self.refused(swql, "one statement")

    def test_verbs_anywhere(self):
        for swql in ("SELECT TOP 1 Caption FROM Orion.Nodes WHERE 1 = 1 UPDATE Orion.Nodes SET Caption = 'x'",
                     "SELECT TOP 1 Caption INTO Copy FROM Orion.Nodes",
                     "SELECT TOP 1 Caption FROM Orion.Nodes WHERE NodeID IN (DELETE FROM Orion.Nodes)",
                     "SELECT TOP 1 Caption FROM Orion.Nodes UNION invoke Orion.Nodes.Unmanage",
                     "SELECT TOP 1 Caption FROM Orion.Nodes WHERE exec = 1",
                     "SELECT TOP 1 [DELETE] FROM Orion.Nodes", "sElEcT TOP 1 Caption FROM Orion.Nodes mErGe x",
                     "SELECT TOP 1 Caption FROM Orion.Nodes\nTRUNCATE\tTABLE x",
                     "SELECT TOP 1 BulkUpdate FROM Orion.Nodes", "SELECT TOP 1 Caption FROM Orion.Nodes ALTER x"):
            self.refused(swql, "only reads")

    def test_comments(self):
        for swql in ("SELECT TOP 1 Caption FROM Orion.Nodes -- WHERE 1=1",
                     "SELECT TOP 1 Caption FROM Orion.Nodes /* x */",
                     "SELECT/**/TOP 1 Caption FROM Orion.Nodes",
                     "SELECT TOP 1 Comm/**/unity FROM Orion.Nodes",
                     "SELECT TOP 1 Caption FROM Orion./**/Credential",
                     "SELECT TOP 1 Caption FROM Orion.Nodes --\n; DELETE FROM Orion.Nodes",
                     "SELECT TOP 1 Caption FROM Orion.Nodes WHERE 1 = 1 */ x",
                     "SELECT TOP 1 Caption --' FROM Orion.Credential\n FROM Orion.Nodes"):
            self.refused(swql, "comments")

    def test_credential_entities(self):
        for entity in ("Orion.Credential", "Orion.CredentialProperty", "Orion.Credentials", "Orion.SNMPv3Credentials",
                       "Orion.Accounts", "Orion.UserSettings", "Orion.NodeSettings", "Orion.WebsiteSettings",
                       "Orion.Settings", "Orion.WebSettings", "Cirrus.ConnectionProfiles", "Cirrus.NodePasswords",
                       "Cirrus.GlobalSettings", "NCM.ConnectionProfiles", "Orion.APM.Credential",
                       "Orion.VIM.VCenterCredentials", "Orion.DiscoveryProfiles", "Orion.ActionsProperties",
                       "Orion.SMTPServer", "Orion.NPM.SomethingSettings", "Orion.OAuthClients", "Orion.SharedSecrets",
                       "Orion.ApiTokens"):
            for swql in (f"SELECT TOP 1 ID FROM {entity}", f"SELECT TOP 1 x.ID FROM {entity} x",
                         f"SELECT TOP 1 n.Caption FROM Orion.Nodes n JOIN {entity} c ON c.NodeID = n.NodeID",
                         f"SELECT TOP 1 n.Caption FROM Orion.Nodes n LEFT OUTER JOIN {entity} AS c ON c.NodeID = n.NodeID",
                         f"SELECT TOP 1 ID FROM {entity.upper()}", f"SELECT TOP 1 ID FROM {entity.lower()}",
                         f"SELECT TOP 1 ID FROM [{entity}]",
                         f"SELECT TOP 1 ID FROM {entity.replace('.', ' . ')}",
                         f"SELECT TOP 1 ID FROM {entity.replace('.', chr(10) + '.' + chr(9))}",
                         f"SELECT TOP 1 ID FROM {'.'.join('[' + p + ']' for p in entity.split('.'))}",
                         f"SELECT TOP 1 COUNT(*) AS N FROM {entity}"):
                self.refused(swql, "not readable")

    def test_nested_and_union_and_navigation(self):
        for swql in (
            "SELECT TOP 1 Caption FROM Orion.Nodes WHERE NodeID IN (SELECT NodeID FROM Orion.NodeSettings)",
            "SELECT TOP 1 Caption FROM Orion.Nodes WHERE NodeID IN "
            "(SELECT NodeID FROM Orion.NPM.Interfaces WHERE InterfaceID IN (SELECT ID FROM Orion.Credential))",
            "SELECT TOP 1 x.V FROM (SELECT TOP 1 Name AS V FROM Orion.Credential) x",
            "SELECT TOP 1 Caption FROM Orion.Nodes UNION ALL SELECT TOP 1 Name FROM Orion.Accounts",
            "SELECT TOP 1 Caption FROM Orion.Nodes UNION (SELECT TOP 1 Name FROM oRiOn.CrEdEnTiAl)",
            "SELECT TOP 1 n.Caption, n.NodeSettings.SettingValue FROM Orion.Nodes n",       # navigation property
            "SELECT TOP 1 n.Caption, n.SNMPv3Credentials.Username FROM Orion.Nodes n",
            "SELECT TOP 1 n.Caption FROM Orion.Nodes n WHERE n.Credentials.Name = 'x'",
            "SELECT TOP 1 n.Caption FROM Orion.Nodes n ORDER BY n.Account.Name",
            "SELECT TOP 1 (SELECT TOP 1 SettingValue FROM Orion.NodeSettings) AS V FROM Orion.Nodes",
        ):
            self.refused(swql, "not readable")

    def test_credential_columns(self):
        for column in ("Community", "RWCommunity", "ROCommunity", "community", "COMMUNITY", "n.Community",
                       "[Community]", "n.[RWCommunity]", "Password", "EnablePassword", "PasswordHash", "password",
                       "SNMPV3AuthKey", "SNMPV3PrivKey", "RWSNMPV3AuthKey", "AuthenticationKey", "PrivacyKey",
                       "SharedSecret", "ClientSecret", "Passphrase", "PrivateKey", "private_key", "ApiKey",
                       "AccessToken", "Pwd", "CommunityString", "AgentSharedSecret"):
            for swql in (f"SELECT TOP 1 {column} FROM Orion.Nodes n",
                         f"SELECT TOP 1 Caption, {column} AS X FROM Orion.Nodes n",
                         f"SELECT TOP 1 Caption FROM Orion.Nodes n WHERE {column} LIKE 'a%'",
                         f"SELECT TOP 1 Caption FROM Orion.Nodes n ORDER BY {column}",
                         f"SELECT TOP 1 SUBSTRING({column}, 1, 1) AS C FROM Orion.Nodes n",
                         f"SELECT TOP 1 MAX( {column} ) AS C FROM Orion.Nodes n GROUP BY Vendor",
                         f"SELECT TOP 1 Caption + '-' + {column} AS C FROM Orion.Nodes n"):
                self.refused(swql, "not readable")
        # an alias can't dress a refused name up, and a harmless column can't take a secret's name
        self.refused("SELECT TOP 1 Caption AS Password FROM Orion.Nodes")

    def test_select_star(self):
        for swql in ("SELECT * FROM Orion.Nodes", "SELECT TOP 5 * FROM Orion.Nodes", "select\n*\nfrom Orion.Nodes",
                     "SELECT n.* FROM Orion.Nodes n", "SELECT TOP 1 n.Caption, i.* FROM Orion.Nodes n JOIN Orion.NPM.Interfaces i ON 1 = 1",
                     "SELECT TOP 1 Caption, * FROM Orion.Nodes", "SELECT DISTINCT * FROM Orion.Nodes",
                     "SELECT TOP 1 Caption FROM Orion.Nodes WHERE NodeID IN (SELECT * FROM Orion.NPM.Interfaces)",
                     "SELECT TOP 1 x.Caption FROM (SELECT * FROM Orion.Nodes) x", "SELECT [n].* FROM Orion.Nodes n",
                     "SELECT TOP 1 SUM(*) AS S FROM Orion.Nodes", "SELECT ALL * FROM Orion.Nodes"):
            self.refused(swql, "SELECT * is not allowed")

    def test_odd_characters_and_shapes(self):
        for swql in ('SELECT TOP 1 "Community" FROM Orion.Nodes', "SELECT TOP 1 `Community` FROM Orion.Nodes",
                     "SELECT TOP 1 Caption FROM Orion.Nodes WHERE Caption = 'open", "SELECT TOP 1 Caption FROM Orion.Nodes)",
                     "SELECT TOP 1 (Caption FROM Orion.Nodes", "SELECT TOP 1 Caption FROM Orion.Nodes WHERE a = {x}",
                     "SELECT TOP 1 Caption FROM Orion.Nodes # x", "SELECT TOP 1 Caption FROM Orion.Nodes\x00",
                     "SELECT TOP 1 Caption FROM Orion.Nodes n", "SELECT TOP 1 Ｃommunity FROM Orion.Nodes",
                     "SELECT TOP 1 Caption FROM Orion.Nodes WHERE a = 1 | 2", "SELECT TOP 1 Caption FROM [Orion.[Nodes]]",
                     "SELECT TOP 1 Caption FROM Orion.Nodes \\ x"):
            self.refused(swql)
        self.refused("SELECT TOP 1 Caption FROM Orion.Nodes WHERE Caption = '" + "x" * 20000 + "'", "longer than")

    def test_parameters(self):
        self.assertEqual(guard.check_parameters({"node": "core-sw-01", "n": 5, "f": 1.5, "b": True, "none": None}),
                         {"node": "core-sw-01", "n": 5, "f": 1.5, "b": True, "none": None})
        self.assertEqual(guard.check_parameters(None), {})
        # a value is data: it may say anything, because it never becomes SWQL
        self.assertEqual(guard.check_parameters({"v": "'; DELETE FROM Orion.Nodes --"})["v"], "'; DELETE FROM Orion.Nodes --")
        for bad in ({"a b": 1}, {"1a": 1}, {"a": [1]}, {"a": {"b": 1}}, {"": 1}, {"swql": "x"}, {"a": "x" * 2001},
                    {"a;b": 1}, [1], "x"):
            with self.assertRaises(guard.GuardError, msg=str(bad)[:40]):
                guard.check_parameters(bad)


class RedactTests(unittest.TestCase):
    def test_secret_names(self):
        for k in ("Community", "RWCommunity", "ROCommunity", "Password", "EnablePassword", "SNMPV3AuthKey",
                  "SNMPV3PrivKey", "PrivacyKey", "AuthenticationKey", "SharedSecret", "Passphrase", "PrivateKey",
                  "ApiKey", "AccessToken", "CredentialID", "n.Community", "community_string"):
            self.assertTrue(guard.is_secret(k), k)
        for k in ("Caption", "IPAddress", "NodeID", "Vendor", "IsKey", "Status", "Message", "EngineVersion",
                  "InPercentUtil", "Keyboard", "Description"):
            self.assertFalse(guard.is_secret(k), k)

    def test_redact_nested(self):
        out = guard.redact([{"Caption": "core-sw-01", "Community": "c0mm", "RWCommunity": "rw", "SNMPV3AuthKey": "k",
                             "Password": "", "Inner": {"SharedSecret": "s", "Keep": 1, "IsKey": True}}])
        self.assertEqual(out, [{"Caption": "core-sw-01", "Community": "<redacted>", "RWCommunity": "<redacted>",
                                "SNMPV3AuthKey": "<redacted>", "Password": "",
                                "Inner": {"SharedSecret": "<redacted>", "Keep": 1, "IsKey": True}}])


class NcmConfigTests(unittest.TestCase):
    def test_device_configuration_text_is_refused(self):
        for swql in ("SELECT TOP 1 Config FROM Cirrus.ConfigArchive",
                     "SELECT TOP 1 c.NodeID FROM Cirrus.ConfigArchive c",
                     "SELECT TOP 1 n.NodeID, c.[Config] FROM Cirrus.Nodes n JOIN Cirrus.ConfigArchive c ON c.NodeID = n.NodeID"):
            with self.assertRaises(guard.GuardError, msg=swql):
                q(swql)

    def test_other_ncm_inventory_still_works(self):
        q("SELECT TOP 5 NodeID, NodeCaption FROM Cirrus.Nodes")


# ---------------------------------------------------------------- client, tools, probe (fake SWIS)

LEAKY = {"Caption": "core-sw-01.example.com", "Community": "c0mmunity-ro", "RWCommunity": "c0mmunity-rw",
         "SNMPV3AuthKey": "AuthKeyValue1",
         "Notes": "line vty 0 4\n password 7 0822455D0A16544541\nsnmp-server community S3cretComm RO"}


class FakeResponse:
    def __init__(self, status, data=None, text=None):
        self.status_code, self._data = status, data
        self.text = text if text is not None else json.dumps(data) if data is not None else ""

    def json(self):
        if self._data is None:
            raise ValueError("no json")
        return self._data


class FakeSession:
    """Answers SWQL from synthetic rows; records every request. Only post() exists."""

    def __init__(self, nodes=42, version="2026.2.1"):
        self.calls, self.headers, self.auth, self.fail = [], {}, None, {}
        self.nodes, self.version = nodes, version

    @property
    def queries(self):
        return [(c[1], c[2]) for c in self.calls]

    def post(self, url, json=None, timeout=None, verify=None, allow_redirects=True):
        assert allow_redirects is False
        swql, params = json["query"], json["parameters"]
        self.calls.append((url, swql, params, verify))
        for needle, hit in self.fail.items():
            if needle in swql:
                if isinstance(hit, Exception):
                    raise hit
                return hit
        return FakeResponse(200, {"results": self.rows(swql, params)})

    def rows(self, swql, p):
        if "COUNT(NodeID)" in swql:
            return [{"Nodes": self.nodes}]
        if "Orion.Engines" in swql:
            return [{"EngineVersion": "2020.2.6", "ServerType": "Additional"},
                    {"EngineVersion": self.version, "ServerType": "Primary"}]
        if "Metadata.Entity" in swql and "pattern" in p:
            return [{"FullName": "Orion.NPM.Interfaces", "Description": "Interfaces"}]
        if "Metadata.Property" in swql and "name" in p:
            return ([{"Name": "Caption", "Type": "System.String", "IsNavigable": False, "Description": ""}]
                    if p["name"] == "Orion.Nodes" else [])
        if "leaky" in swql:
            return [dict(LEAKY)]
        if "wide" in swql:
            return [{"NodeID": n, "Caption": "x" * 1000} for n in range(50)]
        top = re.search(r"\bTOP (\d+)\b", swql)
        if top:   # any other SELECT: as many rows as TOP asks for, up to the 10 the fake holds
            return [{"NodeID": n} for n in range(1, min(int(top.group(1)), 10) + 1)]
        raise AssertionError(f"unexpected query (no TOP): {swql}")

    def __getattr__(self, name):   # anything but post() must never be called
        if name in ("get", "put", "delete", "patch", "request", "head", "options", "send"):
            raise AssertionError(f"session.{name} called")
        raise AttributeError(name)


def fresh(**kw):
    session = FakeSession(**kw)
    swis.reset_client(swis.Swis(session=session))
    return session


class Base(unittest.TestCase):
    def setUp(self):
        self.s = fresh()
        self.addCleanup(swis.reset_client)


class ClientTests(Base):
    def test_only_the_query_endpoint_is_ever_called(self):
        tools.solarwinds_health()
        tools.list_entities("Interface")
        tools.describe_entity("Orion.Nodes")
        tools.query_swql("SELECT Caption FROM Orion.Nodes")
        tools.orion_version()
        probe.probe()
        self.assertGreater(len(self.s.calls), 8)
        self.assertEqual({c[0] for c in self.s.calls}, {QUERY_URL})
        for _, swql, _, _ in self.s.calls:   # everything the server itself asks passes its own guard
            self.assertEqual(guard.check(swql), swql)
        client = swis.get_client()   # there is no way to name another SWIS endpoint
        self.assertEqual([m for m in dir(client) if not m.startswith("_") and callable(getattr(client, m))], ["query"])
        for verb in ("invoke", "create", "update", "delete", "bulkupdate", "bulkdelete", "post", "read"):
            self.assertFalse(hasattr(client, verb), verb)

    def test_guard_runs_inside_the_client(self):
        for swql in ("DELETE FROM Orion.Nodes", "SELECT TOP 1 Community FROM Orion.Nodes",
                     "SELECT TOP 1 Name FROM Orion.Credential", "SELECT * FROM Orion.Nodes",
                     "SELECT TOP 1 Caption FROM Orion.Nodes; SELECT 1",
                     "SELECT TOP 1 Config FROM Cirrus.ConfigArchive"):
            with self.assertRaises(guard.GuardError, msg=swql):
                swis.get_client().query(swql)
        self.assertEqual(self.s.calls, [])   # nothing left the server

    def test_account_and_tls(self):
        self.assertEqual(self.s.auth, ("EXAMPLE\\svc-test", "SECRETPASS"))   # quotes around DOMAIN\user are stripped
        tools.solarwinds_health()
        self.assertEqual(self.s.calls[-1][3], "/certs/swis.pem")
        t = {"name": "x", "host": "https://orion2.test/", "port": 8443, "username": "u", "password": "p",
             "ca_bundle": "", "verify_tls": True}
        c = swis.Swis(t, session=FakeSession())
        self.assertEqual((c.url, c.verify), ("https://orion2.test:8443/SolarWinds/InformationService/v3/Json", True))
        self.assertIs(swis.Swis({**t, "verify_tls": False}, session=FakeSession()).verify, False)
        self.assertEqual(settings.swis_url({"host": "[2001:db8::10]"}),
                         "https://[2001:db8::10]:17774/SolarWinds/InformationService/v3/Json")
        with self.assertRaises(swis.SwisError) as ctx:
            swis.Swis({"name": "x", "host": "orion.test", "username": "u"}, session=FakeSession())
        self.assertEqual(ctx.exception.status, 503)

    def test_errors_are_explained(self):
        cases = (("COUNT", FakeResponse(401, text="no"), 502, "rejected the credentials of the service account"),
                 ("COUNT", FakeResponse(403, text="no"), 502, "rejected the credentials"),
                 ("COUNT", FakeResponse(400, text="Cannot resolve property Nope"), 400, "Cannot resolve property"),
                 ("COUNT", FakeResponse(500, text="boom"), 502, "HTTP 500"),
                 ("COUNT", FakeResponse(302, text=""), 502, "HTTP 302"),
                 ("COUNT", FakeResponse(200, text="<html>"), 502, "not a SWIS query result"),
                 ("COUNT", requests.exceptions.ConnectTimeout("to orion.test SECRETPASS"), 504, "Cannot reach"),
                 ("COUNT", requests.exceptions.SSLError("bad cert"), 502, "TLS error"))
        for needle, hit, status, text in cases:
            self.s.fail = {needle: hit}
            with self.assertRaises(swis.SwisError) as ctx:
                tools.solarwinds_health()
            self.assertEqual(ctx.exception.status, status, text)
            self.assertIn(text, str(ctx.exception))
            self.assertNotIn("SECRETPASS", str(ctx.exception))
            self.assertNotIn("svc-test", str(ctx.exception))

    def test_upstream_diagnostics_do_not_echo_private_response_text(self):
        detail = "Cannot resolve property Nope on core-sw-01 with SECRETPASS"
        for status in (400, 500):
            self.s.fail = {"COUNT": FakeResponse(status, text=detail)}
            with self.assertRaises(swis.SwisError) as ctx:
                tools.solarwinds_health()
            for private in ("SECRETPASS", "core-sw-01"):
                self.assertNotIn(private, str(ctx.exception))
            if status == 400:
                self.assertIn("Cannot resolve property", str(ctx.exception))

    def test_answers_are_redacted(self):
        row = swis.get_client().query("SELECT TOP 1 Caption, Notes FROM Orion.Nodes WHERE Vendor = 'leaky'")[0]
        self.assertEqual((row["Community"], row["RWCommunity"], row["SNMPV3AuthKey"]), ("<redacted>",) * 3)
        self.assertEqual(row["Caption"], "core-sw-01.example.com")


def _pem(der):
    """A PEM block around arbitrary bytes (the fingerprint code never parses the certificate)."""
    return "-----BEGIN CERTIFICATE-----\n" + base64.encodebytes(der).decode() + "-----END CERTIFICATE-----\n"


class PinningSession(FakeSession):
    """A session whose first `tls_failures` posts fail certificate verification, and that records mounts."""

    def __init__(self, tls_failures=1):
        super().__init__()
        self.tls_failures, self.mounted = tls_failures, []

    def mount(self, prefix, adapter):
        self.mounted.append((prefix, adapter))

    def post(self, url, json=None, timeout=None, verify=None, allow_redirects=True):
        if self.tls_failures > 0 and verify is not False:
            self.tls_failures -= 1
            self.calls.append((url, json["query"], json["parameters"], verify))
            raise requests.exceptions.SSLError("certificate verify failed SECRETPASS")
        return super().post(url, json=json, timeout=timeout, verify=verify, allow_redirects=allow_redirects)


class PinningTests(unittest.TestCase):
    """The stock SWIS certificate can't pass ordinary verification: it is pinned when it is in the CA bundle."""
    OWN, OTHER = b"the server's own certificate", b"some other certificate"

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.bundle = os.path.join(d.name, "swis.pem")
        with open(self.bundle, "w") as f:
            f.write("# exported from the Orion server\n" + _pem(self.OWN))
        self.fp = hashlib.sha256(self.OWN).hexdigest()
        self.target = {"name": "x", "host": "orion.test", "port": 17774, "username": "u", "password": "SECRETPASS",
                       "ca_bundle": self.bundle, "verify_tls": True}

    def test_bundle_fingerprints(self):
        self.assertEqual(swis.bundle_fingerprints(self.bundle), {self.fp})
        with open(self.bundle, "a") as f:
            f.write(_pem(self.OTHER))
        self.assertEqual(swis.bundle_fingerprints(self.bundle), {self.fp, hashlib.sha256(self.OTHER).hexdigest()})
        self.assertEqual(swis.bundle_fingerprints("/nonexistent/swis.pem"), set())
        self.assertEqual(swis.bundle_fingerprints(None), set())

    def test_own_certificate_in_the_bundle_is_pinned(self):
        s = PinningSession()
        c = swis.Swis(self.target, session=s)
        with mock.patch.object(swis, "peer_fingerprint", return_value=self.fp) as peer:
            self.assertEqual(c.query("SELECT COUNT(NodeID) AS Nodes FROM Orion.Nodes"), [{"Nodes": 42}])
            c.query("SELECT COUNT(NodeID) AS Nodes FROM Orion.Nodes")
        peer.assert_called_once_with("orion.test", 17774)   # asked once, then the pin stays
        self.assertEqual(c.pinned, self.fp)
        self.assertEqual([(p, type(a), a.fingerprint) for p, a in s.mounted], [("https://", swis.PinnedAdapter, self.fp)])
        # first try verified against the bundle; after the pin the adapter checks the fingerprint instead
        self.assertEqual([call[3] for call in s.calls], [self.bundle, False, False])

    def test_another_certificate_is_still_refused(self):
        for seen in (hashlib.sha256(self.OTHER).hexdigest(), None):
            s = PinningSession()
            c = swis.Swis(self.target, session=s)
            with mock.patch.object(swis, "peer_fingerprint", return_value=seen):
                with self.assertRaises(swis.SwisError) as ctx:
                    c.query("SELECT COUNT(NodeID) AS Nodes FROM Orion.Nodes")
            self.assertIn("TLS error", str(ctx.exception))
            self.assertNotIn("SECRETPASS", str(ctx.exception))
            self.assertEqual((c.pinned, s.mounted, len(s.calls)), (None, [], 1))   # no retry, nothing sent again

    def test_no_pin_without_a_bundle_or_with_verification_off(self):
        for change in ({"ca_bundle": ""}, {"ca_bundle": "/nonexistent/swis.pem"}):
            s = PinningSession()
            c = swis.Swis({**self.target, **change}, session=s)
            with mock.patch.object(swis, "peer_fingerprint", return_value=self.fp) as peer:
                with self.assertRaises(swis.SwisError):
                    c.query("SELECT COUNT(NodeID) AS Nodes FROM Orion.Nodes")
            peer.assert_not_called()
            self.assertEqual((c.pinned, s.mounted), (None, []))

    def test_a_failure_after_the_pin_is_not_pinned_again(self):
        s = PinningSession()
        c = swis.Swis(self.target, session=s)
        with mock.patch.object(swis, "peer_fingerprint", return_value=self.fp) as peer:
            c.query("SELECT COUNT(NodeID) AS Nodes FROM Orion.Nodes")
            s.fail = {"COUNT": requests.exceptions.SSLError("fingerprint mismatch")}
            with self.assertRaises(swis.SwisError) as ctx:
                c.query("SELECT COUNT(NodeID) AS Nodes FROM Orion.Nodes")
        self.assertIn("TLS error", str(ctx.exception))
        peer.assert_called_once()

    def test_adapter_hands_the_fingerprint_to_urllib3(self):
        a = swis.PinnedAdapter(self.fp)
        self.assertEqual(a.poolmanager.connection_pool_kw.get("assert_fingerprint"), self.fp)

    def test_proxy_pool_uses_the_same_certificate_pin(self):
        adapter = swis.PinnedAdapter(self.fp)
        pool = adapter.proxy_manager_for("http://proxy.test:8080")
        self.assertEqual(pool.connection_pool_kw.get("assert_fingerprint"), self.fp)

    def test_peer_fingerprint_reads_the_presented_certificate(self):
        with mock.patch.object(swis.ssl, "get_server_certificate", return_value=_pem(self.OWN)) as get:
            self.assertEqual(swis.peer_fingerprint("orion.test", 17774), self.fp)
        self.assertEqual(get.call_args.args[0], ("orion.test", 17774))
        with mock.patch.object(swis.ssl, "get_server_certificate", side_effect=OSError("refused")):
            self.assertIsNone(swis.peer_fingerprint("orion.test", 17774))


def _self_signed(directory, name):
    """A self-signed certificate shaped like the one SWIS generates (CN=SolarWinds-Orion, no host name)."""
    import datetime
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "SolarWinds-Orion")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=1)).sign(key, hashes.SHA256()))
    cert_path, key_path = os.path.join(directory, name + ".pem"), os.path.join(directory, name + ".key")
    with open(cert_path, "wb") as f:
        f.write(cert.public_bytes(serialization.Encoding.PEM))
    with open(key_path, "wb") as f:
        f.write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL,
                                  serialization.NoEncryption()))
    return cert_path, key_path


class _Swis(__import__("http.server").server.BaseHTTPRequestHandler):
    def do_POST(self):
        self.server.seen.append(self.headers.get("Authorization"))
        self.rfile.read(int(self.headers.get("Content-Length") or 0))
        body = json.dumps({"results": [{"Nodes": 7}]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def _tls_server(cert_path, key_path):
    import http.server
    import ssl as _ssl
    import threading
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Swis)
    srv.seen = []
    ctx = _ssl.SSLContext(_ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(cert_path, key_path)
    srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


try:
    import cryptography  # noqa: F401  (installed with fastmcp; builds the test certificates)
    HAVE_CRYPTOGRAPHY = True
except ImportError:
    HAVE_CRYPTOGRAPHY = False


@unittest.skipUnless(HAVE_CRYPTOGRAPHY, "cryptography is needed to make test certificates")
class PinningOverRealTlsTests(unittest.TestCase):
    """End to end over real TLS on 127.0.0.1: the pin is enforced by urllib3 on every new connection."""

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.own, self.other = _self_signed(d.name, "own"), _self_signed(d.name, "other")

    def server(self, pair):
        srv = _tls_server(*pair)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        return srv

    def client(self, srv, bundle):
        session = requests.Session()
        session.trust_env = False   # no proxy for 127.0.0.1
        t = {"name": "x", "host": f"127.0.0.1:{srv.server_address[1]}", "username": "u", "password": "SECRETPASS",
             "ca_bundle": bundle, "verify_tls": True}
        return swis.Swis(t, session=session)

    def test_own_certificate_is_pinned_and_answers(self):
        srv = self.server(self.own)
        c = self.client(srv, self.own[0])
        self.assertEqual(c.query("SELECT COUNT(NodeID) AS Nodes FROM Orion.Nodes"), [{"Nodes": 7}])
        self.assertIsNotNone(c.pinned)
        self.assertEqual(len(srv.seen), 1)   # the failed first attempt sent nothing

    def test_certificate_not_in_the_bundle_is_refused_and_sends_nothing(self):
        srv = self.server(self.other)
        c = self.client(srv, self.own[0])
        with self.assertRaises(swis.SwisError) as ctx:
            c.query("SELECT COUNT(NodeID) AS Nodes FROM Orion.Nodes")
        self.assertIn("TLS error", str(ctx.exception))
        self.assertIsNone(c.pinned)
        self.assertEqual(srv.seen, [])

    def test_pin_refuses_a_different_certificate_later(self):
        good, bad = self.server(self.own), self.server(self.other)
        c = self.client(good, self.own[0])
        c.query("SELECT COUNT(NodeID) AS Nodes FROM Orion.Nodes")
        # the same client now reaches a server presenting another certificate (as a man in the middle would)
        c.url = c.url.replace(str(good.server_address[1]), str(bad.server_address[1]))
        with self.assertRaises(swis.SwisError) as ctx:
            c.query("SELECT COUNT(NodeID) AS Nodes FROM Orion.Nodes")
        self.assertIn("TLS error", str(ctx.exception))
        self.assertEqual(bad.seen, [])   # no request, so no credentials, reached it


class ToolTests(Base):
    def test_health(self):
        h = tools.solarwinds_health()
        self.assertEqual((h["status"], h["nodes_visible"], h["tls_verified"]), ("ok", 42, True))
        self.assertNotIn("warning", h)
        self.assertEqual(tools.orion_version(), "2026.2.1")
        with mock.patch.dict(os.environ, {"SOLARWINDS_VERIFY_TLS": "false"}):
            h = tools.solarwinds_health()
        self.assertFalse(h["tls_verified"])
        self.assertIn("SOLARWINDS_CA_BUNDLE", h["warning"])

    def test_query_adds_top_and_caps_rows(self):
        out = tools.query_swql("SELECT NodeID FROM Orion.Nodes", max_rows=2)
        self.assertEqual(self.s.queries[-1][0], "SELECT TOP 3 NodeID FROM Orion.Nodes")
        self.assertEqual((out["count"], out["truncated"], len(out["results"])), (3, True, 2))
        out = tools.query_swql("SELECT TOP 3 NodeID FROM Orion.Nodes", max_rows=5)
        self.assertEqual((out["count"], out["truncated"], len(out["results"])), (3, False, 3))
        tools.query_swql("SELECT NodeID FROM Orion.Nodes")
        self.assertIn("TOP 501 ", self.s.queries[-1][0])
        tools.query_swql("SELECT NodeID FROM Orion.Nodes", max_rows=999999)   # never above the maximum
        self.assertIn("TOP 5000 ", self.s.queries[-1][0])
        tools.query_swql("SELECT TOP 2 NodeID FROM Orion.Nodes WHERE Caption = @c", {"c": "x'; DELETE"})
        self.assertEqual(self.s.queries[-1][1], {"c": "x'; DELETE"})   # values travel as parameters

    def test_query_size_cap(self):
        out = tools.query_swql("SELECT TOP 50 NodeID, Caption FROM Orion.Nodes WHERE Vendor = 'wide'")
        self.assertEqual((out["count"], out["truncated"], len(out["results"])), (50, False, 50))   # under the cap
        with mock.patch.object(tools, "get_settings", lambda: settings.Settings(query_max_chars=3000)):
            out = tools.query_swql("SELECT TOP 50 NodeID, Caption FROM Orion.Nodes WHERE Vendor = 'wide'")
        self.assertEqual((len(out["results"]), out["truncated"]), (2, True))
        self.assertLess(len(json.dumps(out["results"])), 3000)
        self.assertIn("answer cut at 2 rows", out["note"])

    def test_oversized_first_row_is_reported_without_returning_it(self):
        with mock.patch.object(tools, "get_settings", lambda: settings.Settings(query_max_chars=512)):
            out = tools.query_swql("SELECT TOP 50 NodeID, Caption FROM Orion.Nodes WHERE Vendor = 'wide'")
        self.assertTrue(out["truncated"])
        self.assertEqual(out["results"], [])
        self.assertIn("answer cut at 0 rows", out["note"])
        self.assertLessEqual(len(json.dumps(out)), 512)

    def test_query_refusals_send_nothing(self):
        for swql, params in (("SELECT * FROM Orion.Nodes", None), ("UPDATE Orion.Nodes SET Caption = 'x'", None),
                             ("SELECT TOP 1 PasswordHash FROM Orion.Accounts", None),
                             ("SELECT TOP 9999 NodeID FROM Orion.Nodes", None),
                             ("SELECT TOP 1 NodeID FROM Orion.Nodes", {"a": ["x"]})):
            with self.assertRaises(guard.GuardError, msg=swql):
                tools.query_swql(swql, params)
        self.assertEqual(self.s.calls, [])

    def test_metadata(self):
        self.assertEqual(tools.list_entities("Interface")["count"], 1)
        self.assertEqual(self.s.queries[-1][1], {"pattern": "%Interface%"})
        self.assertEqual(tools.describe_entity("Orion.Nodes")["properties"][0]["Name"], "Caption")
        with self.assertRaises(LookupError):
            tools.describe_entity("Orion.Nope")


class ProbeTests(Base):
    def test_report(self):
        r = probe.probe()
        self.assertEqual(r["server"], "solarwinds-mcp")
        self.assertEqual(r["platform"], {"product": "SolarWinds Orion Platform", "version": "2026.2.1", "tested": True,
                                         "tested_on": ["2026.2"]})
        self.assertTrue(all(a["ok"] for a in r["apis"].values()), r["apis"])
        self.assertTrue(all(t == {"ok": True} for t in r["tools"].values()))
        self.assertEqual(set(r["tools"]), SERVER_TOOLS)
        self.assertTrue(r["tls_verified"])
        self.assertEqual(r["notes"], [])
        text = json.dumps(r)
        for private in ("SECRETPASS", "svc-test", "orion.test", "core-sw-01"):
            self.assertNotIn(private, text)

    def test_untested_version(self):
        fresh(version="2024.4.1")
        p = probe.probe()["platform"]
        self.assertEqual((p["version"], p["tested"]), ("2024.4.1", False))

    def test_one_api_failing_marks_the_right_tools(self):
        self.s.fail = {"Metadata.Entity": FakeResponse(403, text="no")}
        r = probe.probe()
        self.assertTrue(r["apis"]["swis"]["ok"])
        self.assertFalse(r["apis"]["metadata"]["ok"])
        self.assertEqual(r["tools"]["solarwinds_list_entities"], {"ok": False, "needs": ["metadata"]})
        self.assertEqual(r["tools"]["solarwinds_describe_entity"], {"ok": False, "needs": ["metadata"]})
        self.assertEqual(r["tools"]["solarwinds_query"], {"ok": True})
        self.assertEqual(r["tools"]["solarwinds_health"], {"ok": True})

    def test_probe_connection_errors_omit_host(self):
        for exc in (requests.exceptions.SSLError(), requests.exceptions.ConnectTimeout()):
            self.s.fail = {"SELECT": exc}
            report = probe.probe()
            self.assertFalse(report["apis"]["swis"]["ok"])
            self.assertNotIn("orion.test", json.dumps(report))

    def test_login_failure_and_exit_code(self):
        self.s.fail = {"SELECT": FakeResponse(401, text="no")}
        r = probe.probe()
        self.assertFalse(r["apis"]["swis"]["ok"])
        self.assertFalse(any(t["ok"] for t in r["tools"].values()))
        self.assertIsNone(r["platform"]["version"])
        with mock.patch("builtins.print"):
            self.assertEqual(probe.main([]), 1)
            self.s.fail = {}
            self.assertEqual(probe.main([]), 0)

    def test_tls_off_is_noted(self):
        with mock.patch.dict(os.environ, {"SOLARWINDS_VERIFY_TLS": "false"}):
            fresh()
            r = probe.probe()
        self.assertFalse(r["tls_verified"])
        self.assertTrue(any("SOLARWINDS_CA_BUNDLE" in n for n in r["notes"]))

    def test_unconfigured_exit_code(self):
        swis.reset_client()
        with mock.patch.dict(os.environ, {"SOLARWINDS_HOST": ""}), mock.patch("builtins.print") as out:
            self.assertEqual(probe.main([]), 1)
        self.assertIn("SOLARWINDS_HOST", out.call_args[0][0])


class SettingsTests(unittest.TestCase):
    def test_unconfigured_is_a_clear_error(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith("SOLARWINDS_")}
        with mock.patch.dict(os.environ, env, clear=True), self.assertRaises(UpstreamError) as ctx:
            settings.TARGETS.resolve()
        self.assertIn("SOLARWINDS_HOST", str(ctx.exception))

    def test_tls_verified_by_default(self):
        env = {k: v for k, v in os.environ.items() if k != "SOLARWINDS_CA_BUNDLE"}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertIs(settings.verify(settings.TARGETS.resolve()), True)   # system CAs
        self.assertEqual(settings.verify(settings.TARGETS.resolve()), "/certs/swis.pem")
        with mock.patch.dict(os.environ, {"SOLARWINDS_VERIFY_TLS": "false"}):
            self.assertIs(settings.verify(settings.TARGETS.resolve()), False)

    def test_port(self):
        with mock.patch.dict(os.environ, {"SOLARWINDS_PORT": "8443"}):
            self.assertEqual(settings.swis_url(settings.TARGETS.resolve()),
                             "https://orion.test:8443/SolarWinds/InformationService/v3/Json")


# ---------------------------------------------------------------- MCP server (stdio entry, in memory)

SERVER_TOOLS = {"solarwinds_health", "solarwinds_query", "solarwinds_list_entities", "solarwinds_describe_entity"}


def _server():
    import importlib.util
    spec = importlib.util.spec_from_file_location("solarwinds_mcp_server", os.path.join(SERVER_DIR, "server.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.mcp


class ServerTests(Base):
    def run_async(self, coro):
        return asyncio.run(coro)

    async def _client_call(self, fn):
        from fastmcp import Client
        async with Client(_server()) as c:
            return await fn(c)

    def test_tool_list_is_the_read_only_set(self):
        listed = self.run_async(self._client_call(lambda c: c.list_tools()))
        self.assertEqual({t.name for t in listed}, SERVER_TOOLS)
        for t in listed:
            self.assertTrue(t.annotations.read_only_hint, t.name)
            self.assertFalse(t.annotations.destructive_hint, t.name)

    def test_manifest_within_ceiling(self):
        listed = self.run_async(self._client_call(lambda c: c.list_tools()))
        manifest = json.dumps([t.model_dump(exclude_none=True) for t in listed])
        self.assertLess(len(manifest) / 4, 5000, f"about {len(manifest) // 4} tokens")   # NetClaw's 5,000-token ceiling

    def test_tool_call_answers_and_never_carries_the_password(self):
        r = self.run_async(self._client_call(lambda c: c.call_tool("solarwinds_health", {})))
        self.assertFalse(r.is_error)
        text = r.content[0].text
        self.assertEqual(json.loads(text)["nodes_visible"], 42)
        self.assertNotIn("SECRETPASS", text)

    def test_query_with_parameters(self):
        r = self.run_async(self._client_call(lambda c: c.call_tool(
            "solarwinds_query", {"swql": "SELECT NodeID FROM Orion.Nodes WHERE Vendor = @v",
                                 "parameters": {"v": "Cisco"}, "max_rows": 2})))
        self.assertFalse(r.is_error)
        self.assertEqual(self.s.queries[-1], ("SELECT TOP 3 NodeID FROM Orion.Nodes WHERE Vendor = @v", {"v": "Cisco"}))

    def test_refusals_and_upstream_errors_are_tool_errors(self):
        r = self.run_async(self._client_call(lambda c: c.call_tool(
            "solarwinds_query", {"swql": "SELECT TOP 1 Community FROM Orion.Nodes"}, raise_on_error=False)))
        self.assertTrue(r.is_error)
        self.assertIn("refused", r.content[0].text)
        self.s.fail = {"COUNT": FakeResponse(401, text="no")}
        r = self.run_async(self._client_call(lambda c: c.call_tool("solarwinds_health", {}, raise_on_error=False)))
        self.assertTrue(r.is_error)
        self.assertNotIn("SECRETPASS", r.content[0].text)

    def test_answers_are_scrubbed_by_value(self):
        r = self.run_async(self._client_call(lambda c: c.call_tool(
            "solarwinds_query", {"swql": "SELECT TOP 1 Caption, Notes FROM Orion.Nodes WHERE Vendor = 'leaky'"})))
        text = r.content[0].text
        for secret in ("c0mmunity", "AuthKeyValue1", "S3cretComm", "0822455D0A16544541"):
            self.assertNotIn(secret, text)


if __name__ == "__main__":
    unittest.main()
