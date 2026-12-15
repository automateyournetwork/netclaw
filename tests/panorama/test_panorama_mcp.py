"""Offline tests for panorama-mcp (spec 228): no Panorama needed.

A fake requests session stands in for Panorama's XML API. Its responses are small synthetic XML
documents shaped like PAN-OS 11.1 answers (names and addresses are invented; 192.0.2.0/24 and
198.51.100.0/24 are documentation ranges), so the real client, the guard, the tools and the MCP
server are exercised without any real rules or log rows on disk.
"""
import asyncio
import contextlib
import io
import json
import os
import re
import stat
import sys
import tempfile
import unittest
from unittest import mock
from xml.sax.saxutils import escape

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SERVER_DIR = os.path.join(ROOT, "mcp-servers", "panorama-mcp")
sys.path.insert(0, SERVER_DIR)
TMP = tempfile.mkdtemp()
for _k in [k for k in os.environ if k.startswith(("PANORAMA_", "PANOS_"))]:
    del os.environ[_k]
os.environ.update({"PANORAMA_HOST": "https://pano.test", "PANORAMA_API_KEY": "SECRETKEY", "PANORAMA_RATE": "0",
                   "PANORAMA_KEY_USER": "api-reader", "PANORAMA_AUDIT_REQUIRED_SINCE": "2099-01-01"})

from panorama_mcp import guard, keygen, panos, probe, tools  # noqa: E402

panos.LOG_POLL = 0   # don't wait between job polls


DG = "/config/devices/entry[@name='localhost.localdomain']/device-group/entry[@name='%s']"


def ok(inner):
    return f"<response status='success'><result>{inner}</result></response>"


def dev(serial, host, ip, connected="yes", extra=""):
    return (f"<entry name='{serial}'><serial>{serial}</serial><connected>{connected}</connected><hostname>{host}</hostname>"
            f"<ip-address>{ip}</ip-address><model>PA-440</model><sw-version>11.1.6</sw-version>"
            f"<app-version>9000-1</app-version>{extra}</entry>")


OPS = {
    "<show><system><info/></system></show>": ok(
        "<system><hostname>PANO-TEST</hostname><ip-address>192.0.2.10</ip-address><model>M-200</model>"
        "<serial>0001</serial><sw-version>11.1.16</sw-version><uptime>1 days</uptime></system>"),
    "<show><high-availability><state/></high-availability></show>": ok(
        "<enabled>yes</enabled><local-info><state>primary-active</state></local-info>"
        "<peer-info><state>secondary-passive</state><conn-status>up</conn-status></peer-info>"
        "<running-sync>synchronized</running-sync>"),
    "<show><devices><all/></devices></show>": ok(
        "<devices>" + dev("010101010111", "SITEA-FW01", "192.0.2.1", extra="<ha><state>active</state><peer><serial>010101010112</serial></peer></ha>")
        + dev("010101010222", "SITEB-FW01", "192.0.2.2", connected="no") + dev("010101010333", "SITEB-FW02", "192.0.2.3") + "</devices>"),
    "<show><devicegroups/></show>": ok(
        "<devicegroups><entry name='DG-A'><devices>"
        "<entry name='010101010111'><serial>010101010111</serial><hostname>SITEA-FW01</hostname><connected>yes</connected>"
        "<shared-policy-status>In Sync</shared-policy-status><last-commit-all-upd-sp>2030/01/05 10:00:00</last-commit-all-upd-sp>"
        "<last-commit-all-state-sp>commit succeeded</last-commit-all-state-sp></entry></devices></entry>"
        "<entry name='DG-B'><devices>"
        "<entry name='010101010222'><serial>010101010222</serial><hostname>SITEB-FW01</hostname><connected>no</connected>"
        "<shared-policy-status>Out of Sync</shared-policy-status></entry>"
        "<entry name='010101010333'><serial>010101010333</serial><hostname>SITEB-FW02</hostname><connected>yes</connected>"
        "<shared-policy-status>In Sync</shared-policy-status></entry></devices></entry></devicegroups>"),
    "<show><template-stack/></show>": ok(
        "<template-stack><entry name='STACK-1'><templates><member>TPL-1</member></templates><devices>"
        "<entry name='010101010111'><serial>010101010111</serial><hostname>SITEA-FW01</hostname><template-status>In Sync</template-status></entry>"
        "</devices></entry></template-stack>"),
    "<show><dg-hierarchy/></show>": ok("<dg-hierarchy><dg name='DG-A'/><dg name='DG-B'/></dg-hierarchy>"),
    "<show><jobs><all/></jobs></show>": ok(
        "<job><tenq>2099/01/01 10:00:00</tenq><id>2</id><type>UploadInstall</type><status>FIN</status><result>FAIL</result>"
        "<tfin>1970/01/01 03:00:00</tfin><filename>wf-1</filename><devices>"
        "<entry><serial-no>010101010111</serial-no><devicename>SITEA-FW01</devicename><result>FAIL</result><details> x </details></entry>"
        "<entry><serial-no>010101010333</serial-no><devicename>SITEB-FW02</devicename><result>OK</result></entry></devices></job>"
        "<job><tenq>2099/01/01 09:00:00</tenq><id>1</id><type>CommitAll</type><status>FIN</status><result>OK</result>"
        "<user>admin1</user><tfin>2099/01/01 09:01:00</tfin></job>"
        "<job><tenq>2000/01/01 09:00:00</tenq><id>0</id><type>Commit</type><status>FIN</status><result>OK</result></job>"),
}
TARGET_OPS = {
    "<show><interface>all</interface></show>": ok(
        "<hw><entry><name>ethernet1/1</name><state>up</state><st>1000/full/up</st><mac>aa</mac></entry>"
        "<entry><name>ethernet1/9</name><state>down</state><st>ukn/ukn/down</st></entry></hw>"
        "<ifnet><entry><name>ethernet1/1</name><zone>INSIDE</zone><ip>192.0.2.1/24</ip><fwd>vr:default</fwd></entry></ifnet>"),
    "<show><routing><route/></routing></show>": ok(
        "<entry><virtual-router>default</virtual-router><destination>0.0.0.0/0</destination><nexthop>192.0.2.254</nexthop>"
        "<flags>A S</flags><interface>ethernet1/1</interface></entry>"
        "<entry><virtual-router>default</virtual-router><destination>198.51.100.0/24</destination><nexthop>192.0.2.253</nexthop>"
        "<flags>A S</flags><interface>ethernet1/1</interface></entry>"),
    "<show><session><info/></session></show>": ok("<num-active>50</num-active><num-max>1000</num-max><cps>3</cps>"),
}
SHARED = {
    "/config/shared/address": ok(
        "<address><entry name='NET-A'><ip-netmask>198.51.100.0/24</ip-netmask></entry>"
        "<entry name='HOST-A'><ip-netmask>198.51.100.7</ip-netmask><description>app server</description></entry>"
        "<entry name='WEB-FQDN'><fqdn>www.example.com</fqdn></entry></address>"),
    "/config/shared/address-group": ok(
        "<address-group><entry name='GRP-INNER'><static><member>HOST-A</member></static></entry>"
        "<entry name='GRP-OUTER'><static><member>GRP-INNER</member><member>WEB-FQDN</member></static></entry></address-group>"),
    "/config/shared/service": ok(
        "<service><entry name='TCP-8443'><protocol><tcp><port>8443,9000-9010</port></tcp></protocol></entry></service>"),
    "/config/shared/pre-rulebase": ok("<pre-rulebase/>"),
}
DGS = {
    "DG-A": ok(
        "<entry name='DG-A'><address><entry name='LOCAL-HOST'><ip-netmask>192.0.2.50</ip-netmask></entry></address>"
        "<pre-rulebase><security><rules>"
        "<entry name='ALLOW-APP' uuid='u1'><from><member>INSIDE</member></from><to><member>DMZ</member></to>"
        "<source><member>LOCAL-HOST</member></source><destination><member>GRP-OUTER</member></destination>"
        "<application><member>ssl</member></application><service><member>TCP-8443</member></service>"
        "<action>allow</action><description>owner: team x</description></entry>"
        "<entry name='DENY-ALL' uuid='u2'><from><member>any</member></from><to><member>any</member></to>"
        "<source><member>any</member></source><destination><member>any</member></destination>"
        "<application><member>any</member></application><service><member>any</member></service>"
        "<action>deny</action><disabled>yes</disabled></entry>"
        "</rules></security>"
        "<nat><rules><entry name='SNAT' uuid='u3'><from><member>INSIDE</member></from><to><member>OUT</member></to>"
        "<source><member>NET-A</member></source><destination><member>any</member></destination><service>any</service>"
        "<source-translation><dynamic-ip-and-port><interface-address><interface>ethernet1/2</interface></interface-address>"
        "</dynamic-ip-and-port></source-translation></entry></rules></nat>"
        "<decryption><rules><entry name='NO-DECRYPT' uuid='u4'><type><ssl-forward-proxy/></type><action>no-decrypt</action>"
        "</entry></rules></decryption>"
        "</pre-rulebase></entry>"),
    "DG-B": ok("<entry name='DG-B'/>"),
}
LOG_ROWS = ("<entry logid='1'><receive_time>2099/01/01 10:00:00</receive_time><device_name>SITEA-FW01</device_name>"
            "<src>192.0.2.50</src><dst>198.51.100.7</dst><dport>8443</dport><app>ssl</app><action>allow</action>"
            "<rule>ALLOW-APP</rule><padding>x</padding></entry>")


REPORTS = {
    "top-applications-summary": "<entry><risk-of-name>4</risk-of-name><name>ssl</name><nsess>374532</nsess>"
                                "<nbytes>48242942261</nbytes><nthreats>0</nthreats></entry>"
                                "<entry><risk-of-name>3</risk-of-name><name>dns-base</name><nsess>553117</nsess>"
                                "<nbytes>192062007</nbytes><nthreats>0</nthreats></entry>",
    "top-src-summary": "<entry><src>192.0.2.50</src><resolved-src>192.0.2.50</resolved-src><src_edl/>"
                       "<srcuser>corp\\jsmith</srcuser><src_dag/><bytes>75863106</bytes><sessions>88541</sessions></entry>",
    "top-rule-summary": "<entry><vsys>vsys1</vsys><serial>010101010111</serial><rule>ALLOW-APP</rule>"
                        "<rule_uuid>u-1</rule_uuid><bytes>999</bytes><sessions>12</sessions></entry>",
}



class Resp:
    def __init__(self, status, text):
        self.status_code, self.content, self.text, self.reason = status, text.encode(), text, "x"


class FakeSession:
    """Stands in for requests.Session: only get() exists. Records every call; any other method fails the test."""

    def __init__(self, base="https://pano.test", key="SECRETKEY", ops=None):
        self.verify, self.headers, self.calls, self.fail_next = True, {}, [], []
        self.report_name, self.report_polls = None, 0
        self.base, self.key, self.ops = base, key, {**OPS, **(ops or {})}
        self.deny_types = set()        # XML API types the admin role lacks
        self.config_log, self.log_params = None, {}

    def __getattr__(self, name):   # post, put, delete, request: never allowed
        raise AssertionError(f"client tried requests.Session.{name}")

    def get(self, url, params=None, timeout=None, allow_redirects=True):
        assert url == self.base + "/api/", url
        assert allow_redirects is False
        p = dict(params or {})
        self.calls.append(p)
        if self.fail_next:
            return Resp(*self.fail_next.pop(0))
        if self.headers.get("X-PAN-KEY") != self.key:
            return Resp(403, "<response status='error' code='403'><result><msg>Invalid Credential</msg></result></response>")
        kind = p.get("type")
        if kind in self.deny_types:
            return Resp(403, f"<response status='error' code='403'><result><msg>API Error: Type [{kind}] not "
                             "authorized for user role.</msg></result></response>")
        if kind == "op":
            table = TARGET_OPS if p.get("target") else self.ops
            if p["cmd"].startswith("<test><security-policy-match>"):
                return Resp(200, ok("<rules><entry name='ALLOW-APP'><index>1</index><action>allow</action>"
                                    "<from><member>INSIDE</member></from></entry></rules>"))
            if p["cmd"] in table:
                return Resp(200, table[p["cmd"]])
            return Resp(200, "<response status='error'><msg><line>unknown command</line></msg></response>")
        if kind == "config":
            x = p["xpath"]
            if x in SHARED:
                return Resp(200, SHARED[x])
            for name, body in DGS.items():
                if x == DG % name:
                    return Resp(200, body)
            return Resp(200, "<response status='error' code='7'><msg>No such node</msg></response>")
        if kind == "log":
            if p.get("action") == "get":
                rows = LOG_ROWS
                if self.config_log and self.log_params.get("log-type") == "config":
                    rows = self.config_log(self.log_params.get("query", ""))
                return Resp(200, ok(f"<job><status>FIN</status></job><log><logs count='1'>{rows}</logs></log>"))
            self.log_params = p
            return Resp(200, ok("<msg>query job enqueued</msg><job>77</job>"))
        if kind == "report":
            if p.get("action") == "get":
                self.report_polls += 1
                if self.report_polls == 1:     # first poll: still running, no report yet
                    return Resp(200, ok("<job><id>88</id><status>ACT</status></job>"))
                body = REPORTS.get(self.report_name, "")
                return Resp(200, ok("<job><id>88</id><status>FIN</status></job>"
                                    "<report name='Top x' start='2030/03/01 00:00:00' end='2030/03/30 23:59:59' "
                                    f"generated-at='2030/04/06 15:00:00'>{body}</report>"))
            self.report_name, self.report_polls = p.get("reportname"), 0
            return Resp(200, ok("<msg><line>Report job enqueued with jobid 88</line></msg><job>88</job>"))
        return Resp(400, "<response status='error'><msg>bad</msg></response>")


class Base(unittest.TestCase):
    def setUp(self):
        panos.reset_client()
        tools.clear_caches()
        self.session = FakeSession()
        patcher = mock.patch("panorama_mcp.panos.requests.Session", return_value=self.session)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(panos.reset_client)
        self.addCleanup(tools.clear_caches)


# ---------------------------------------------------------------- guard (no network at all)

class GuardTests(unittest.TestCase):
    def refused(self, params):
        self.assertIsNotNone(guard.check(params), params)

    def allowed(self, params):
        self.assertIsNone(guard.check(params), params)

    def test_writes_and_other_types_are_refused(self):
        for kind in ("commit", "import", "export", "user-id", "keygen", "report", "version"):
            self.refused({"type": kind})
        for action in ("set", "edit", "delete", "move", "rename", "clone", "override", "multi-config"):
            self.refused({"type": "config", "action": action, "xpath": "/config/shared/address"})
        self.refused({"type": "config", "xpath": "/config/shared/address"})            # no action given
        self.refused({"type": "log", "log-type": "traffic", "action": "delete"})
        self.refused({"type": "op", "cmd": "<show/>", "key": "x"})                       # extra parameter

    def test_only_show_and_test_op_commands(self):
        for cmd in ("<request><restart><system/></restart></request>", "<clear><session><all/></session></clear>",
                    "<set><cli><pager>off</pager></cli></set>", "<delete><config/></delete>", "<debug/>",
                    "<show><config><running/></config></show>", "<show><admins/></show>",
                    "<show><user><ip-user-mapping><all/></ip-user-mapping></user></show>",
                    "<show><system><setting><ssl-decrypt/></setting></system></show>",
                    "<show><global-protect-gateway><current-user/></global-protect-gateway></show>",
                    "<show><running><nat-policy/><resource-monitor/></running></show>",
                    "<show><mystery/></show>", "<test><authentication/></test>", "not xml", ""):
            self.refused({"type": "op", "cmd": cmd})
        for cmd in ("<show><system><info/></system></show>", "<show><devices><all/></devices></show>",
                    "<show><dg-hierarchy/></show>", "<show><jobs><all/></jobs></show>",
                    "<show><routing><route/></routing></show>",
                    "<test><security-policy-match><source>192.0.2.1</source></security-policy-match></test>"):
            self.allowed({"type": "op", "cmd": cmd})
        self.refused({"type": "op", "cmd": "<show><system><info/></system></show>", "target": "1;rm"})
        self.refused({"type": "op", "cmd": "<test><security-policy-match><source><x/></source></security-policy-match></test>"})

    def test_config_paths(self):
        for x in ("/config/mgt-config/users", "/config/shared/certificate", "/config/shared/local-user-database",
                  "/config/devices/entry[@name='localhost.localdomain']/deviceconfig/system",
                  "/config/shared/address/..//mgt-config", "/config/shared/address/*",
                  "/config/devices/entry[@name='localhost.localdomain']/device-group",
                  "/config/devices/entry[@name='localhost.localdomain']/template/entry[@name='T']",
                  "/config/shared/server-profile/radius", "/config/shared/address | /config/mgt-config", "shared"):
            self.refused({"type": "config", "action": "get", "xpath": x})
        for x in ("/config/shared/address", "/config/shared/pre-rulebase/security",
                  DG % "DG-A", DG % "self-service", DG % "DG-A" + "/post-rulebase/nat",
                  "/config/shared/address/entry[@name='HOST-A']"):
            self.allowed({"type": "config", "action": "show", "xpath": x})

    def test_logs(self):
        self.allowed({"type": "log", "log-type": "traffic", "nlogs": 500, "query": "( app eq ssl )"})
        self.refused({"type": "log", "log-type": "traffic", "nlogs": 501})
        self.refused({"type": "log", "log-type": "auth"})
        self.allowed({"type": "log", "action": "get", "job-id": "77"})
        self.refused({"type": "log", "action": "get", "job-id": "77 or 1"})

    def test_reports(self):
        base = {"type": "report", "reporttype": "dynamic", "reportname": "top-src-summary", "async": "yes", "topn": 10}
        self.allowed({**base, "period": "last-calendar-month"})
        self.allowed({**base, "starttime": "2030/03/01 00:00:00", "endtime": "2030/03/30 23:59:59"})
        self.allowed({"type": "report", "action": "get", "job-id": "88"})
        # a device-group scope: a serial-equality query the poller builds is allowed
        self.allowed({**base, "period": "last-hour", "query": "(serial eq '010101010111')"})
        self.allowed({**base, "period": "last-hour",
                      "query": "(serial eq '010101010111') or (serial eq '010101010222')"})
        # anything that isn't exactly serial-eq clauses is refused (no injection surface)
        for bad_q in ("(device_name eq 'FW-01')", "(serial eq '1') or (1 eq 1)",
                      "(serial eq '1'); request restart", "(serial eq 'abc')", "(serial eq '1')  or (serial eq '2')",
                      "(serial eq '1') and (app eq ssl)", "(serial neq '1')", "", "(serial eq '12345678901234567')"):
            self.refused({**base, "period": "last-hour", "query": bad_q})
        for bad in ({**base, "period": "forever"}, {**base, "reportname": "custom-dynamic-report", "period": "last-hour"},
                    {**base, "reportname": "top-src-summary", "period": "last-hour", "cmd": "<type/>"},
                    {**base, "reporttype": "custom", "period": "last-hour"},
                    {**base, "reporttype": "predefined", "period": "last-hour"},
                    {**base, "period": "last-hour", "topn": 51}, {**base, "period": "last-hour", "topn": "x"},
                    {**base, "period": "last-hour", "async": "no"},
                    {**base, "starttime": "2030-03-01", "endtime": "2030/03/30 23:59:59"},
                    {**base, "starttime": "2030/03/01 00:00:00"},
                    {**base, "period": "last-hour", "starttime": "2030/03/01 00:00:00", "endtime": "2030/03/02 00:00:00"},
                    {"type": "report", "action": "get", "job-id": "88 or 1"},
                    {"type": "report", "action": "delete", "job-id": "88"},
                    {"type": "report", "reporttype": "dynamic"}):
            self.refused(bad)
        # report parameters can't ride along on a log query
        self.refused({"type": "log", "log-type": "traffic", "reportname": "top-src-summary"})

    def test_redact(self):
        r = guard.redact({"name": "x", "password": "p", "shared-secret": "s", "nested": [{"auth-key": "k"}]})
        self.assertEqual(r["password"], "<redacted>")
        self.assertEqual(r["shared-secret"], "<redacted>")
        self.assertEqual(r["nested"][0]["auth-key"], "<redacted>")
        self.assertEqual(r["name"], "x")

    def test_redact_keeps_the_pollers_own_words(self):
        # PAN-OS names the shared list would miss (it matches whole words): still hidden here
        own = {"phash": "$5$x", "key-value": "k", "pre-shared": "p", "snmp-community-string": "c",
               "bind-password-enc": "e", "api-key": "a"}
        self.assertEqual(guard.redact({"a": [own]})["a"][0], {k: "<redacted>" for k in own})
        for k in own:
            self.assertTrue(guard.is_secret(k), k)
        # and the shared list is applied as well
        self.assertEqual(guard.redact({"peer": {"authKey": "k", "pwd": "p", "peer-address": "192.0.2.9"}}),
                         {"peer": {"authKey": "<redacted>", "pwd": "<redacted>", "peer-address": "192.0.2.9"}})
        self.assertEqual(guard.redact({"password": "", "secret": None}), {"password": "", "secret": None})


# ---------------------------------------------------------------- client

class ClientTests(Base):
    def test_get_only_key_in_header_never_in_url(self):
        tools.panorama_health()
        self.assertTrue(self.session.calls)
        for p in self.session.calls:
            self.assertNotIn("key", p)
            self.assertNotIn("SECRETKEY", str(p))
        self.assertEqual(self.session.headers["X-PAN-KEY"], "SECRETKEY")

    def test_refused_before_sending(self):
        c = panos.get_client()
        with self.assertRaises(panos.PanError) as e:
            c.op("<request><restart><system/></restart></request>")
        self.assertEqual(e.exception.status, 400)
        with self.assertRaises(panos.PanError):
            c.config("/config/mgt-config/users")
        self.assertEqual(self.session.calls, [])

    def test_bad_key_is_not_retried(self):
        self.session.headers = {}
        c = panos.get_client()
        c.s.headers["X-PAN-KEY"] = "WRONG"
        for _ in range(2):
            with self.assertRaises(panos.PanError) as e:
                c.op("<show><system><info/></system></show>")
            self.assertEqual(e.exception.status, 503)
        self.assertEqual(len(self.session.calls), 1)

    def test_role_permission_error_is_not_fatal(self):
        msg = "<response status='error' code='403'><result><msg>API Error: Type [op] not authorized for user role.</msg></result></response>"
        self.session.fail_next = [(403, msg)]
        c = panos.get_client()
        with self.assertRaises(panos.PanError) as e:
            c.op("<show><system><info/></system></show>")
        self.assertEqual(e.exception.status, 403)
        self.assertIn("XML API permission", str(e.exception))
        c.op("<show><system><info/></system></show>")          # still allowed to try again

    def test_busy_is_retried(self):
        self.session.fail_next = [(503, "busy")]
        panos.get_client().op("<show><system><info/></system></show>")
        self.assertEqual(len(self.session.calls), 2)


# ---------------------------------------------------------------- tools

class ToolTests(Base):
    def test_health(self):
        h = tools.panorama_health()
        self.assertEqual(h["panorama"]["hostname"], "PANO-TEST")
        self.assertEqual(h["ha"]["local_state"], "primary-active")
        self.assertEqual(h["firewalls"]["total"], 3)
        self.assertEqual(h["firewalls"]["disconnected"], ["SITEB-FW01"])
        self.assertEqual(h["firewalls"]["policy_out_of_sync"][0]["name"], "SITEB-FW01")
        self.assertEqual(h["server"]["api_user"], "api-reader")
        self.assertEqual((h["server"]["tls_verified"], h["server"]["host"]), (True, "https://pano.test"))

    def test_firewalls(self):
        r = tools.managed_firewalls()
        self.assertEqual(r["count"], 3)
        a = tools.managed_firewalls(name="sitea")["firewalls"][0]
        self.assertEqual((a["device_group"], a["template_stack"], a["ha"]["state"]), ("DG-A", "STACK-1", "active"))
        self.assertEqual(tools.managed_firewalls(disconnected=True)["firewalls"][0]["serial"], "010101010222")
        self.assertEqual(tools.managed_firewalls(out_of_sync=True)["count"], 1)

    def test_device_groups(self):
        r = tools.device_groups()
        self.assertEqual({g["name"]: g["out_of_sync"] for g in r["device_groups"]}, {"DG-A": 0, "DG-B": 1})
        self.assertEqual(r["template_stacks"][0]["templates"], ["TPL-1"])

    def test_group_query_resolution(self):
        q, scope = tools._group_query("DG-A")
        self.assertEqual(q, "(serial eq '010101010111')")
        self.assertEqual(scope["device_group"], "DG-A")
        self.assertEqual([f["serial"] for f in scope["firewalls"]], ["010101010111"])
        q2, scope2 = tools._group_query("dg-b")
        self.assertEqual(scope2["device_group"], "DG-B")
        self.assertEqual(q2, "(serial eq '010101010222') or (serial eq '010101010333')")
        with self.assertRaises(ValueError):
            tools._group_query("NO-SUCH-GROUP")

    def test_top_report_scoped_to_device_group(self):
        r = tools.top_report(report="rules", period="24h", device_group="DG-A")
        self.assertEqual(r["scope"]["device_group"], "DG-A")
        self.assertEqual([f["serial"] for f in r["scope"]["firewalls"]], ["010101010111"])
        u = tools.top_report(report="rules", period="24h")
        self.assertIsNone(u["scope"]["device_group"])
        self.assertIsNone(u["scope"]["firewalls"])

    def test_group_query_includes_child_groups(self):
        def member(serial):
            return {"name": "fw-" + serial[-3:], "serial": serial}
        state = {"groups": [{"name": "REGION", "devices": []},
                            {"name": "SITE-1", "devices": [member("010101010444")]},
                            {"name": "SITE-1-LAB", "devices": [member("010101010555")]},
                            {"name": "OTHER", "devices": [member("010101010666")]}],
                 "parents": {"REGION": None, "SITE-1": "REGION", "SITE-1-LAB": "SITE-1", "OTHER": None}}
        with mock.patch.object(tools, "_state", return_value=(state, 0)):
            q, scope = tools._group_query("region")          # no firewalls of its own: children's count
            self.assertEqual(q, "(serial eq '010101010444') or (serial eq '010101010555')")
            self.assertEqual([f["device_group"] for f in scope["firewalls"]], ["SITE-1", "SITE-1-LAB"])
            q, _ = tools._group_query("SITE-1-LAB")          # a leaf covers only itself
            self.assertEqual(q, "(serial eq '010101010555')")
            state["groups"][0]["devices"] = []
            state["groups"] = state["groups"][:1]
            with self.assertRaises(ValueError):              # empty and childless: refused
                tools._group_query("REGION")

    def test_jobs(self):
        r = tools.jobs(since="7d")
        self.assertEqual(r["count"], 2)                          # the 2000 job is outside the window
        self.assertEqual(r["by_result"], {"FAIL": 1, "OK": 1})
        fail = tools.jobs(result="fail", since="7d")["jobs"][0]
        self.assertNotIn("finished_at", fail)                    # 1970 placeholder dropped
        self.assertEqual([d["name"] for d in fail["devices"]], ["SITEA-FW01"])   # only failed devices
        self.assertEqual(tools.jobs(device="SITEB-FW02", since="7d")["count"], 1)

    def test_find_rules_resolves_objects_and_groups(self):
        r = tools.find_rules(address="198.51.100.7")              # HOST-A inside GRP-INNER inside GRP-OUTER
        self.assertEqual([x["name"] for x in r["rules"]], ["ALLOW-APP"])
        self.assertIn("destination: GRP-OUTER", r["rules"][0]["matched"])
        self.assertEqual(tools.find_rules(source="192.0.2.50")["count"], 1)   # device-group object LOCAL-HOST
        self.assertEqual(tools.find_rules(destination="192.0.2.50")["count"], 0)
        self.assertEqual(tools.find_rules(address="HOST-A")["count"], 1)       # by object name
        self.assertEqual(tools.find_rules(address="203.0.113.9")["count"], 0)
        self.assertEqual(tools.find_rules(address="203.0.113.9", include_any=True)["count"], 1)  # DENY-ALL via any

    def test_find_rules_filters(self):
        self.assertEqual(tools.find_rules(port=9005)["rules"][0]["name"], "ALLOW-APP")   # 9000-9010
        self.assertEqual(tools.find_rules(port=22)["count"], 0)
        self.assertEqual(tools.find_rules(disabled=True)["rules"][0]["name"], "DENY-ALL")
        self.assertEqual(tools.find_rules(action="deny")["count"], 1)
        self.assertEqual(tools.find_rules(zone="dmz")["count"], 1)
        nat = tools.find_rules(rulebase="nat")["rules"][0]
        self.assertEqual((nat["type"], nat["service"]), ("nat", ["any"]))   # leaf service text becomes a list
        dec = tools.find_rules(rulebase="decryption")["rules"][0]
        self.assertEqual(dec["type"], "decryption")                         # its own <type> can't overwrite
        self.assertIn("rule_type", dec)
        self.assertEqual(tools.find_rules(rulebase="all")["count"], 4)
        with self.assertRaises(ValueError):
            tools.find_rules(rulebase="evil")

    def test_policy_snapshot_is_cached(self):
        tools.find_rules()
        n = len(self.session.calls)
        tools.find_rules(name="x")
        tools.find_object("198.51.100.7")
        self.assertEqual(len(self.session.calls), n)

    def test_find_object(self):
        r = tools.find_object("198.51.100.7")
        rel = {o["name"]: o["relation"] for o in r["address_objects"]}
        self.assertEqual(rel, {"HOST-A": "exact", "NET-A": "contains"})
        self.assertEqual({g["name"] for g in r["groups"]}, {"GRP-INNER", "GRP-OUTER"})
        g = tools.find_object("GRP-OUTER")["objects"][0]
        self.assertEqual(g["expands_to"], ["198.51.100.7/32"])
        self.assertTrue(any("WEB-FQDN" in u for u in g["unresolved"]))
        self.assertEqual(tools.find_object("example.com")["objects"][0]["name"], "WEB-FQDN")
        with self.assertRaises(ValueError):
            tools.find_object(" ")

    def test_policy_match(self):
        r = tools.policy_match("SITEA", "192.0.2.50", "198.51.100.7", 8443)
        self.assertEqual(r["rules"][0]["name"], "ALLOW-APP")
        sent = self.session.calls[-1]
        self.assertEqual(sent["target"], "010101010111")
        self.assertIn("<protocol>6</protocol>", sent["cmd"])
        with self.assertRaises(LookupError):
            tools.policy_match("SITEB", "192.0.2.50", "198.51.100.7")       # two firewalls match
        with self.assertRaises(ValueError):
            tools.policy_match("SITEA-FW01", "192.0.2.50</source><x>", "198.51.100.7")
        with self.assertRaises(ValueError):
            tools.policy_match("SITEA-FW01", "192.0.2.50", "198.51.100.7", application="ssl<x>")

    def test_firewall_show(self):
        i = tools.firewall_show("192.0.2.1", "interfaces")
        self.assertEqual(i["interfaces"][0]["zone"], "INSIDE")
        self.assertEqual(i["interfaces"][1]["state"], "down")
        r = tools.firewall_show("SITEA-FW01", "routes", filter="198.51.100.20")
        self.assertEqual([x["destination"] for x in r["routes"]], ["198.51.100.0/24", "0.0.0.0/0"])   # most specific first
        s = tools.firewall_show("010101010111", "sessions")["sessions"]
        self.assertEqual(s["utilisation_pct"], 5.0)
        with self.assertRaises(ValueError):
            tools.firewall_show("SITEA-FW01", "config")

    def test_log_query_is_built_and_escaped(self):
        q = tools.build_log_query("traffic", address="192.0.2.50", port=8443, application="ssl", action="allow",
                                  rule="ALLOW-APP", firewall="SITEA-FW01", since="30m")
        for part in ("( addr in 192.0.2.50 )", "( port.dst eq 8443 )", "( app eq 'ssl' )", "( action eq allow )",
                     "( rule eq 'ALLOW-APP' )", "( serial eq 010101010111 )", "receive_time geq"):
            self.assertIn(part, q)
        for bad in ({"rule": "x' ) or ( 1"}, {"address": "evil"}, {"action": "allow ) or ( 1"},
                    {"severity": "huge"}, {"contains": "x"}, {"user": "a\"b"}, {"since": "forever"}):
            with self.assertRaises(ValueError, msg=bad):
                tools.build_log_query("traffic", **bad)
        self.assertIn("( description contains 'commit' )", tools.build_log_query("system", contains="commit"))

    def test_logs(self):
        r = tools.logs(address="192.0.2.50")
        row = r["logs"][0]
        self.assertEqual((row["firewall"], row["rule"], row["time"]), ("SITEA-FW01", "ALLOW-APP", "2099/01/01 10:00:00"))
        self.assertNotIn("padding", row)                         # only curated fields
        with self.assertRaises(ValueError):
            tools.logs("auth")

    def test_top_report(self):
        r = tools.top_report("apps", "last_month", top=5)
        sent = [c for c in self.session.calls if c.get("type") == "report"]
        self.assertEqual(sent[0], {"type": "report", "reporttype": "dynamic", "reportname": "top-applications-summary",
                                   "topn": 5, "async": "yes", "period": "last-calendar-month"})
        self.assertEqual(len(sent), 3)                      # submit, one poll still running, one poll FIN
        self.assertEqual((r["report"], r["count"], r["from"]), ("applications", 2, "2030/03/01 00:00:00"))
        first = r["rows"][0]
        self.assertEqual((first["rank"], first["application"], first["sessions"], first["risk"], first["volume"]),
                         (1, "ssl", 374532, 4, "48.2 GB"))

    def test_top_report_rows_and_ranges(self):
        r = tools.top_report("users", start="2030-03-01", end="2030-03-30")
        sent = [c for c in self.session.calls if c.get("type") == "report"][0]
        self.assertEqual((sent["starttime"], sent["endtime"]), ("2030/03/01 00:00:00", "2030/03/30 23:59:59"))
        self.assertNotIn("period", sent)
        row = r["rows"][0]
        self.assertEqual((row["source"], row["user"], row["sessions"]), ("192.0.2.50", "corp\\jsmith", 88541))
        for gone in ("resolved-src", "src_edl", "src_dag"):
            self.assertNotIn(gone, row)

    def test_top_report_names_firewalls(self):
        row = tools.top_report("rules", "7d")["rows"][0]
        self.assertEqual((row["firewall"], row["rule"]), ("SITEA-FW01", "ALLOW-APP"))
        self.assertNotIn("rule_uuid", row)

    def test_top_report_bad_input(self):
        for kw in ({"report": "everything"}, {"period": "forever"}, {"top": 51}, {"top": 0},
                   {"start": "2030-03-01"}, {"start": "2030-03-30", "end": "2030-03-01"},
                   {"start": "2030-01-01", "end": "2030-12-01"}, {"start": "1 Nov", "end": "2030-03-30"}):
            with self.assertRaises(ValueError, msg=kw):
                tools.top_report(**kw)
        self.assertFalse([c for c in self.session.calls if c.get("type") == "report"])

    def test_parse_since(self):
        self.assertLess(tools.parse_since("2h"), tools.parse_since("1h"))
        tools.parse_since("2030-01-01T08:00")
        with self.assertRaises(ValueError):
            tools.parse_since("yesterday-ish")


# ---------------------------------------------------------------- audit comments (config logs)

RB = DG % "DG-A" + "/pre-rulebase/security/rules/entry[@name='%s']"
AUDIT_LOG = [
    # (time, cmd, rule, comment, before, after)
    ("2098/06/01 10:00:00", "set", "OLD-RULE", "", "", ""),
    ("2099/01/02 09:00:00", "set", "APP-OLD", "Firewall Change Request - 319", "", ""),
    ("2099/01/02 09:01:00", "audit-commit", "APP-OLD", "Firewall Change Request \u2013 319,320", "", ""),
    ("2099/01/02 09:05:00", "rename", "APP-OLD", "", "APP-OLD 11111111-2222-3333-4444-555555555555",
     "APP-NEW 11111111-2222-3333-4444-555555555555"),
    ("2099/01/02 09:06:00", "audit-commit", "APP-NEW", "name change", "", ""),
    ("2099/01/02 09:07:00", "edit", "APP-NEW-2", "", "", ""),
    ("2099/01/03 08:00:00", "edit", "RULE-X", "", "", ""),
    ("2099/01/03 09:00:00", "audit-commit", "RULE-Y", "Disabled not used", "", ""),
    ("2099/01/03 10:00:00", "audit-commit", "RULE-Z", "INC 42 fix", "", ""),
    ("2099/01/03 11:00:00", "edit", "RULE-Z", "", "", ""),
    ("2099/01/03 12:00:00", "audit-commit", "ALLOW-APP", "CHG1234 initial", "", ""),
    ("2099/01/04 08:00:00", "move", "RULE-M", "", "", ""),
    ("2099/01/04 09:00:00", "delete", "RULE-D", "", "", ""),
    ("2099/01/04 10:00:00", "rename", "RULE-R1", "", "RULE-R1 99999999-2222-3333-4444-555555555555",
     "RULE-R2 99999999-2222-3333-4444-555555555555"),
]
CLAUSE = re.compile(r"\( (\S+) (contains|eq|neq|geq|leq) '?([^')]*)'? \)")


def audit_rows(entries):
    rows = []
    for i, (t, cmd, rule, comment, before, after) in enumerate(entries):
        rows.append({"seqno": str(i), "receive_time": t, "admin": "ladmin", "cmd": cmd,
                     "path": f"device-group  DG-A pre-rulebase security rules  {rule}", "full-path": RB % rule,
                     "comment": comment, "before-change-preview": before, "after-change-preview": after})
    return rows


def config_log_handler(rows):
    def handler(query):
        hits = []
        for r in rows:
            okay = True
            for field, op, val in CLAUSE.findall(query):
                have = str(r.get(field, ""))
                okay = okay and {"contains": val in have, "eq": have == val, "neq": have != val,
                                 "geq": have >= val, "leq": have <= val}[op]
            if okay:
                hits.append(r)
        hits.sort(key=lambda r: r["receive_time"], reverse=True)
        out = ""
        for r in hits[:500]:
            out += "<entry>" + "".join(f"<{k}>{escape(v)}</{k}>" for k, v in r.items() if v) + "</entry>"
        return out
    return handler


class AuditTests(Base):
    def setUp(self):
        super().setUp()
        self.session.config_log = config_log_handler(audit_rows(AUDIT_LOG))

    def test_rule_audit_comments_follows_renames(self):
        r = tools.rule_audit_comments("APP-NEW")
        self.assertEqual(r["count"], 1)
        res = r["results"][0]
        self.assertEqual(res["names"], ["APP-NEW", "APP-OLD"])
        self.assertEqual(res["uuid"], "11111111-2222-3333-4444-555555555555")
        self.assertEqual(res["verdict"], "ok")
        self.assertEqual(res["latest_comment"]["comment"], "name change")
        self.assertIn("319,320", res["latest_ticket_comment"]["comment"])
        self.assertEqual(res["latest_ticket_comment"]["rule_name"], "APP-OLD")
        self.assertNotIn("APP-NEW-2", {h["rule_name"] for h in res["history"]})     # exact names only
        logs = [c for c in self.session.calls if c.get("type") == "log" and "query" in c]
        self.assertTrue(all(c["log-type"] == "config" for c in logs))

    def test_rule_audit_comment_verdicts(self):
        self.assertEqual(tools.rule_audit_comments("RULE-X")["results"][0]["verdict"], "uncommented")
        self.assertEqual(tools.rule_audit_comments("RULE-Y")["results"][0]["verdict"], "no_ticket")
        z = tools.rule_audit_comments("RULE-Z")["results"][0]
        self.assertEqual((z["verdict"], z["changes_since_last_comment"]), ("changed_since_comment", 1))
        self.assertEqual(tools.rule_audit_comments("OLD-RULE")["results"][0]["verdict"], "before_enforcement")
        self.assertIn("note", tools.rule_audit_comments("NO-SUCH-RULE"))
        self.assertEqual(tools.rule_audit_comments("RULE-M")["results"][0]["verdict"], "moved_only")
        self.assertEqual(tools.rule_audit_comments("RULE-D")["results"][0]["verdict"], "deleted")
        r2 = tools.rule_audit_comments("RULE-R2")["results"]           # only logged under its old name
        self.assertEqual((len(r2), r2[0]["names"], r2[0]["verdict"]), (1, ["RULE-R2", "RULE-R1"], "uncommented"))
        self.assertEqual(tools.rule_audit_comments("RULE-X", device_group="DG-B")["count"], 0)
        for bad in ({"rule": "x' ) or ( 1"}, {"rule": ""}, {"rule": "a", "limit": 0}, {"rule": "a", "since": "ever"}):
            with self.assertRaises(ValueError, msg=bad):
                tools.rule_audit_comments(**bad)

    def test_audit_comment_check(self):
        r = tools.audit_comment_check(since="365d")
        by = {x["rule"]: x for x in r["rules"]}
        self.assertEqual(by["APP-NEW"]["verdict"], "ok")
        self.assertEqual(by["APP-NEW"]["earlier_names"], ["APP-OLD"])
        self.assertNotIn("APP-OLD", by)                                    # folded into the new name
        self.assertEqual(by["RULE-X"]["verdict"], "uncommented")
        self.assertEqual(by["RULE-Y"]["verdict"], "no_ticket")
        self.assertEqual(by["RULE-Z"]["verdict"], "changed_since_comment")
        self.assertEqual(by["OLD-RULE"]["verdict"], "before_enforcement")
        self.assertEqual((by["RULE-M"]["verdict"], by["RULE-D"]["verdict"]), ("moved_only", "deleted"))
        self.assertEqual(by["RULE-R2"]["earlier_names"], ["RULE-R1"])
        self.assertEqual(r["rules"][0]["verdict"], "uncommented")          # worst first
        self.assertEqual(r["counts"]["ok"], 2)
        only = tools.audit_comment_check(since="365d", verdict="no_ticket")
        self.assertEqual([x["rule"] for x in only["rules"]], ["RULE-Y"])
        with self.assertRaises(ValueError):
            tools.audit_comment_check(since="400d")
        with self.assertRaises(ValueError):
            tools.audit_comment_check(verdict="bad")

    def test_never_commented(self):
        r = tools.audit_comment_check(since="365d", never_commented=True)["never_commented"]
        names = {x["rule"] for x in r["rules"]}
        self.assertNotIn("ALLOW-APP", names)
        self.assertIn("DENY-ALL", names)
        self.assertEqual(r["rules_checked"], r["count"] + 1)

    def test_config_rows_pages_past_500(self):
        many = [(f"2099/02/{1 + i // 1000:02d} {(i // 60) % 24:02d}:{i % 60:02d}:00", "edit", "BULK", "", "", "")
                for i in range(1200)]
        self.session.config_log = config_log_handler(audit_rows(many))
        rows, truncated, _ = tools._config_rows("( path contains 'BULK' )")
        self.assertEqual(len(rows), len({r[0] for r in many}))
        self.assertFalse(truncated)
        rows, truncated, _ = tools._config_rows("( path contains 'BULK' )", max_pages=1)
        self.assertEqual((len(rows), truncated), (500, True))

    def test_rule_ref_parses_paths(self):
        self.assertEqual(tools._rule_ref(RB % "R1" + "/service"), ("DG-A", "pre", "security", "R1", "service"))
        self.assertEqual(tools._rule_ref("/config/shared/post-rulebase/nat/rules/entry[@name='N1']"),
                         ("shared", "post", "nat", "N1", None))
        mm = ("device-group/entry[@name='DG-X']/pre-rulebase/security/rules/entry[@name='R2'] => "
              "device-group/entry[@name='DG-Y']/pre-rulebase/security/rules")
        self.assertEqual(tools._rule_ref(mm), ("DG-X", "pre", "security", "R2", None))
        self.assertIsNone(tools._rule_ref("/config/shared/address/entry[@name='A']"))

    def test_logs_show_config_comment(self):
        r = tools.logs("config", since="3650d")
        self.assertIn("comment", {k for row in r["logs"] for k in row})



# ---------------------------------------------------------------- probe

class ProbeTests(Base):
    def test_report(self):
        r = probe.probe()
        self.assertEqual(r["server"], "panorama-mcp")
        self.assertEqual((r["platform"]["product"], r["platform"]["version"], r["platform"]["tested"]),
                         ("Palo Alto Panorama", "11.1.16", True))
        self.assertEqual(set(r["apis"]), {"op", "config", "log", "report"})
        self.assertTrue(all(a["ok"] for a in r["apis"].values()), r["apis"])   # config: 'No such node' is an answer
        self.assertEqual(set(r["tools"]), set(SERVER_TOOLS))
        self.assertTrue(all(t == {"ok": True} for t in r["tools"].values()))
        self.assertEqual((r["checks"]["state"]["firewalls"], r["checks"]["policy_snapshot"]["rules"]), (3, 4))
        text = json.dumps(r)
        for private in ("SECRETKEY", "api-reader", "PANO-TEST", "SITEA-FW01", "ALLOW-APP", "192.0.2.", "pano.test"):
            self.assertNotIn(private, text)

    def test_untested_version(self):
        self.session.ops["<show><system><info/></system></show>"] = ok(
            "<system><hostname>PANO-TEST</hostname><model>M-200</model><sw-version>10.2.9</sw-version></system>")
        self.assertFalse(probe.probe()["platform"]["tested"])

    def test_missing_report_right_marks_top_report(self):
        self.session.deny_types = {"report"}
        r = probe.probe()
        self.assertFalse(r["apis"]["report"]["ok"])
        self.assertIn("XML API permission", r["apis"]["report"]["error"])
        self.assertEqual(r["tools"]["panorama_top_report"], {"ok": False, "needs": ["report"]})
        self.assertEqual([t for t, v in r["tools"].items() if not v["ok"]], ["panorama_top_report"])

    def test_missing_config_right_marks_policy_tools(self):
        self.session.deny_types = {"config"}
        r = probe.probe()
        self.assertEqual({t for t, v in r["tools"].items() if not v["ok"]}, {"panorama_find_rules", "panorama_find_object"})
        self.assertEqual(r["tools"]["panorama_find_rules"]["needs"], ["config"])
        self.assertTrue(r["tools"]["panorama_logs"]["ok"])

    def test_exit_code_follows_the_key(self):
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(probe.main([]), 0)
        self.assertEqual(json.loads(out.getvalue())["server"], "panorama-mcp")
        panos.reset_client()
        self.session.key = "ROTATED"                      # Panorama no longer accepts the stored key
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(probe.main([]), 1)
        self.assertNotIn("SECRETKEY", out.getvalue())



# ---------------------------------------------------------------- keygen (interactive helper)

class KeygenTests(Base):
    PASSWORD = "Typed-Pa55word"

    def run_keygen(self, argv, post=None, lines=()):
        self.env = os.path.join(tempfile.mkdtemp(dir=TMP), ".env")
        if lines:
            with open(self.env, "w") as f:
                f.write("\n".join(lines) + "\n")
        self.post = mock.Mock(return_value=post or Resp(200, ok("<key>SECRETKEY</key>")))
        out, err = io.StringIO(), io.StringIO()
        with mock.patch("panorama_mcp.keygen.requests.post", self.post), \
                mock.patch("panorama_mcp.keygen.getpass.getpass", return_value=self.PASSWORD), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = keygen.main(argv + ["--env-file", self.env])
        return code, out.getvalue() + err.getvalue()

    def env_values(self):
        with open(self.env) as f:
            return dict(ln.split("=", 1) for ln in f.read().splitlines() if "=" in ln and not ln.startswith("#"))

    def test_stores_the_key_through_the_private_writer_and_never_prints_it(self):
        code, printed = self.run_keygen(["api-reader"], lines=["# site settings", "PANORAMA_HOST=https://pano.test",
                                                               "PANORAMA_CA_BUNDLE=/certs/ca.pem", "OTHER=1"])
        self.assertEqual(code, 0, printed)
        self.assertNotIn("SECRETKEY", printed)
        self.assertNotIn(self.PASSWORD, printed)
        self.assertEqual(self.env_values(), {"PANORAMA_HOST": "https://pano.test", "PANORAMA_CA_BUNDLE": "/certs/ca.pem",
                                             "OTHER": "1", "PANORAMA_API_KEY": "SECRETKEY"})
        self.assertEqual(stat.S_IMODE(os.stat(self.env).st_mode), 0o600)
        (url,), kw = self.post.call_args
        self.assertEqual(url, "https://pano.test/api/")                      # the password goes in the body, by POST
        self.assertEqual(kw["data"], {"type": "keygen", "user": "api-reader", "password": self.PASSWORD})
        self.assertFalse(kw["allow_redirects"])
        self.assertEqual(self.session.calls, [{"type": "op", "cmd": "<show><system><info/></system></show>"}])
        with open(self.env) as f:
            self.assertNotIn(self.PASSWORD, f.read())

    def test_new_env_file_from_host_argument(self):
        code, printed = self.run_keygen(["api-reader", "--host", "https://pano.test"])
        self.assertEqual(code, 0, printed)
        self.assertEqual(self.env_values(), {"PANORAMA_HOST": "https://pano.test", "PANORAMA_API_KEY": "SECRETKEY"})
        self.assertEqual(stat.S_IMODE(os.stat(self.env).st_mode), 0o600)

    def test_no_address_and_refused_login_change_nothing(self):
        code, printed = self.run_keygen(["api-reader"])
        self.assertEqual(code, 1)
        self.post.assert_not_called()
        self.assertFalse(os.path.exists(self.env))
        bad = Resp(403, "<response status='error' code='403'><result><msg>Invalid Credential</msg></result></response>")
        code, printed = self.run_keygen(["api-reader", "--host", "https://pano.test"], post=bad)
        self.assertEqual(code, 3)
        self.assertFalse(os.path.exists(self.env))
        self.assertNotIn(self.PASSWORD, printed)


# ---------------------------------------------------------------- settings

class SettingsTests(unittest.TestCase):
    def test_old_panos_names_are_read_when_new_ones_are_unset(self):
        from panorama_mcp import settings
        env = {k: v for k, v in os.environ.items() if not k.startswith("PANORAMA_")}
        env.update({"PANOS_HOSTNAME": "pano-old.test", "PANOS_API_KEY": "OLDKEY"})
        with mock.patch.dict(os.environ, env, clear=True):
            t = settings.TARGETS.resolve()
        self.assertEqual((t["host"], t["api_key"]), ("https://pano-old.test", "OLDKEY"))

    def test_unconfigured_is_a_clear_error(self):
        from panorama_mcp import settings
        from panorama_mcp._compat import UpstreamError
        env = {k: v for k, v in os.environ.items() if not k.startswith(("PANORAMA_", "PANOS_"))}
        with mock.patch.dict(os.environ, env, clear=True), self.assertRaises(UpstreamError) as ctx:
            settings.TARGETS.resolve()
        self.assertIn("PANORAMA_HOST", str(ctx.exception))

    def test_tls_verified_by_default(self):
        from panorama_mcp import settings
        self.assertIs(settings.verify(settings.TARGETS.resolve()), True)
        with mock.patch.dict(os.environ, {"PANORAMA_VERIFY_TLS": "false"}):
            self.assertIs(settings.verify(settings.TARGETS.resolve()), False)


# ---------------------------------------------------------------- MCP server (stdio entry, in memory)

SERVER_TOOLS = {"panorama_health", "panorama_firewalls", "panorama_device_groups", "panorama_jobs", "panorama_find_rules", "panorama_find_object",
                "panorama_policy_match", "panorama_logs", "panorama_top_report", "panorama_rule_audit_comments", "panorama_audit_check", "panorama_firewall_show"}


def _server():
    import importlib.util
    spec = importlib.util.spec_from_file_location("panorama_mcp_server", os.path.join(SERVER_DIR, "server.py"))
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

    def test_tool_call_answers_and_never_carries_the_key(self):
        r = self.run_async(self._client_call(lambda c: c.call_tool("panorama_health", {})))
        self.assertFalse(r.is_error)
        text = r.content[0].text
        self.assertIn("PANO-TEST", text)
        self.assertNotIn("SECRETKEY", text)

    def test_upstream_errors_are_tool_errors(self):
        self.session.key = "ROTATED"
        r = self.run_async(self._client_call(
            lambda c: c.call_tool("panorama_health", {}, raise_on_error=False)))
        self.assertTrue(r.is_error)
        self.assertNotIn("SECRETKEY", r.content[0].text)

    def test_only_get_reaches_panorama(self):
        for name, args in (("panorama_find_rules", {"address": "198.51.100.7"}), ("panorama_logs", {}), ("panorama_device_groups", {})):
            self.run_async(self._client_call(lambda c, n=name, a=args: c.call_tool(n, a)))
        self.assertTrue(self.session.calls)
        for p in self.session.calls:      # FakeSession has only get(); every call passed the guard
            self.assertIsNone(guard.check(p), p)


if __name__ == "__main__":
    unittest.main()
